"""
Extended Web API for the Lead Generator.

Adds endpoints for LinkedIn scraping, fit evaluation, outreach generation,
proposal generation, and the full opportunity scanner pipeline.
"""

import os
import sys
import uuid
import threading
import json
from datetime import datetime
from typing import Dict, Any, Optional, List

# Ensure project root is importable when run from web/
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)
SRC_PATH = os.path.join(PROJECT_ROOT, "src")
if SRC_PATH not in sys.path:
    sys.path.insert(0, SRC_PATH)

from fastapi import FastAPI, BackgroundTasks, HTTPException
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from pydantic import BaseModel, Field

from core.scraper import GoogleMapsScraper
from services.export_service import ExportService
from core.linkedin_scraper import LinkedInScraper
from services.fit_evaluation_service import FitEvaluationService, ICPProfile
from services.outreach_service import OutreachService
from services.proposal_service import ProposalService
from core.opportunity_scanner import OpportunityScanner, PipelineConfig

app = FastAPI(title="Lead Generator Web UI", version="2.0.0")

JOBS_DIR = os.path.join(PROJECT_ROOT, "web", "jobs")
LOGS_DIR = os.path.join(PROJECT_ROOT, "web", "logs")
PROPOSALS_DIR = os.path.join(PROJECT_ROOT, "web", "proposals")
PIPELINE_DIR = os.path.join(PROJECT_ROOT, "web", "pipeline")
os.makedirs(JOBS_DIR, exist_ok=True)
os.makedirs(LOGS_DIR, exist_ok=True)
os.makedirs(PROPOSALS_DIR, exist_ok=True)
os.makedirs(PIPELINE_DIR, exist_ok=True)

# In-memory job store
JOBS: Dict[str, Dict[str, Any]] = {}
JOBS_LOCK = threading.Lock()
JOB_LOG_FILE = os.path.join(LOGS_DIR, "jobs.jsonl")


def _append_job_log(job: Dict[str, Any]) -> None:
    try:
        with open(JOB_LOG_FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps(job) + "\n")
    except Exception:
        pass


def _load_job_logs() -> List[Dict[str, Any]]:
    """Load every persisted job record (one JSON object per line)."""
    records: List[Dict[str, Any]] = []
    if not os.path.exists(JOB_LOG_FILE):
        return records
    try:
        with open(JOB_LOG_FILE, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    records.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
    except OSError:
        pass
    return records


def _find_job(job_id: str) -> Optional[Dict[str, Any]]:
    """Return a job from memory, falling back to the persisted log (last state)."""
    with JOBS_LOCK:
        job = JOBS.get(job_id)
    if job is not None:
        return job
    found: Optional[Dict[str, Any]] = None
    for record in _load_job_logs():
        if record.get("id") == job_id:
            found = record
    return found


def _resolve_output_dir(path: str) -> str:
    """Resolve a relative output directory against the project root."""
    if os.path.isabs(path):
        return path
    return os.path.join(PROJECT_ROOT, path)


class ScrapeRequest(BaseModel):
    query: str = Field(..., description="Google Maps search query")
    max_results: int = Field(default=10, ge=1, le=500)
    headless: bool = Field(default=False)
    slow_mo: int = Field(default=50, ge=0)
    enrich_emails: bool = Field(default=False, description="Crawl each lead's website for a public email")


class FitEvaluateRequest(BaseModel):
    leads_json: str = Field(..., description="JSON string of lead data list")
    icp_json: Optional[str] = Field(default=None, description="Optional ICP overrides JSON")


class OutreachRequest(BaseModel):
    leads_json: str = Field(..., description="JSON string of lead data list")
    fit_results_json: str = Field(..., description="JSON string of fit results")
    channel: str = Field(default="email")
    sender_name: str = Field(default="Partnership Team")
    sender_company: str = Field(default="Your Agency")


class ProposalRequest(BaseModel):
    leads_json: str = Field(..., description="JSON string of lead data list")
    fit_results_json: str = Field(..., description="JSON string of fit results")
    sender_name: str = Field(default="Partnership Team")
    sender_company: str = Field(default="Your Agency")
    service_offering: Optional[str] = Field(default=None)
    format: str = Field(default="docx", description="Proposal format: docx or pdf")
    output_dir: str = Field(default="proposals")


class PipelineRequest(BaseModel):
    google_maps_query: Optional[str] = Field(default=None)
    linkedin_query: Optional[str] = Field(default=None)
    google_maps_max_results: int = Field(default=50, ge=1, le=500)
    linkedin_max_results: int = Field(default=20, ge=1, le=100)
    linkedin_email: Optional[str] = Field(default=None)
    linkedin_password: Optional[str] = Field(default=None)
    headless: bool = Field(default=False)
    sender_name: str = Field(default="Partnership Team")
    sender_company: str = Field(default="Your Agency")
    service_offering: Optional[str] = Field(default=None)
    proposal_format: str = Field(default="docx", description="Proposal format: docx or pdf")
    output_dir: str = Field(default="web/pipeline")


# =====================================================================
# Existing Google Maps endpoints (unchanged)
# =====================================================================

def _run_scrape(job_id: str, query: str, max_results: int, headless: bool, slow_mo: int, enrich_emails: bool):
    with JOBS_LOCK:
        JOBS[job_id]["status"] = "running"
        JOBS[job_id]["started_at"] = datetime.now().isoformat()
    try:
        scraper = GoogleMapsScraper(headless=headless, slow_mo=slow_mo, enrich_emails=enrich_emails)
        results = scraper.scrape(query=query, max_results=max_results, enrich_emails=enrich_emails)
        csv_path = None
        if results:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"leads_{job_id[:8]}_{timestamp}.csv"
            csv_path = os.path.join(JOBS_DIR, filename)
            ExportService.export_to_csv(results, filename=csv_path)
        with JOBS_LOCK:
            JOBS[job_id]["status"] = "completed"
            JOBS[job_id]["completed_at"] = datetime.now().isoformat()
            JOBS[job_id]["results"] = results
            JOBS[job_id]["results_count"] = len(results)
            JOBS[job_id]["csv_path"] = csv_path
            JOBS[job_id]["error"] = None
        _append_job_log(JOBS[job_id])
    except Exception as exc:
        with JOBS_LOCK:
            JOBS[job_id]["status"] = "failed"
            JOBS[job_id]["completed_at"] = datetime.now().isoformat()
            JOBS[job_id]["error"] = str(exc)
            JOBS[job_id]["results"] = []
            JOBS[job_id]["results_count"] = 0
            JOBS[job_id]["csv_path"] = None
        _append_job_log(JOBS[job_id])


@app.get("/", response_class=HTMLResponse)
async def index() -> str:
    """Serve the single-page web UI."""
    html_path = os.path.join(os.path.dirname(__file__), "static", "index.html")
    with open(html_path, "r", encoding="utf-8") as f:
        return f.read()


@app.post("/api/scrape")
async def start_scrape(req: ScrapeRequest, background_tasks: BackgroundTasks):
    if not req.query or not req.query.strip():
        raise HTTPException(status_code=400, detail="Query cannot be empty")
    job_id = str(uuid.uuid4())
    job_record = {
        "id": job_id, "query": req.query.strip(), "max_results": req.max_results,
        "headless": req.headless, "slow_mo": req.slow_mo, "enrich_emails": req.enrich_emails,
        "status": "pending",
        "created_at": datetime.now().isoformat(), "started_at": None,
        "completed_at": None, "results": [], "results_count": 0,
        "csv_path": None, "error": None,
    }
    with JOBS_LOCK:
        JOBS[job_id] = job_record
    _append_job_log(job_record)
    background_tasks.add_task(_run_scrape, job_id, req.query.strip(),
                              req.max_results, req.headless, req.slow_mo, req.enrich_emails)
    return JSONResponse({"job_id": job_id, "status": "pending"})


@app.get("/api/scrape/{job_id}")
async def get_scrape(job_id: str):
    job = _find_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    results = job.get("results")
    csv_path = job.get("csv_path")
    if (not results) and csv_path and os.path.exists(csv_path):
        import csv
        rows = []
        try:
            with open(csv_path, "r", encoding="utf-8", newline="") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    if "lead_score" in row:
                        try: row["lead_score"] = int(row["lead_score"])
                        except ValueError: pass
                    if "rating" in row:
                        try: row["rating"] = float(row["rating"])
                        except (ValueError, TypeError): row["rating"] = "N/A"
                    if "reviews" in row:
                        try: row["reviews"] = int(row["reviews"])
                        except ValueError: pass
                    for bkey in ("phone_valid", "website_valid"):
                        if bkey in row:
                            row[bkey] = str(row[bkey]).strip().lower() in ("true", "1", "yes")
                    rows.append(row)
        except Exception:
            pass
        results = rows
    response = {
        "id": job["id"], "type": job.get("type", "scrape"),
        "query": job.get("query", ""), "max_results": job.get("max_results"),
        "headless": job.get("headless"), "slow_mo": job.get("slow_mo"),
        "status": job.get("status"),
        "created_at": job.get("created_at"), "started_at": job.get("started_at"),
        "completed_at": job.get("completed_at"),
        "results_count": job.get("results_count", len(results) if results else 0),
        "error": job.get("error"),
        "has_csv": bool(csv_path and os.path.exists(csv_path)),
    }
    if job["status"] == "completed" and results is not None:
        response["results"] = results
    return JSONResponse(response)


@app.get("/api/download/{job_id}")
async def download_csv(job_id: str):
    job = _find_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    csv_path = job.get("csv_path")
    if not csv_path or not os.path.exists(csv_path):
        raise HTTPException(status_code=404, detail="CSV file not available")
    return FileResponse(path=csv_path, media_type="text/csv", filename=os.path.basename(csv_path))


@app.get("/api/jobs")
async def list_jobs():
    with JOBS_LOCK:
        jobs = list(JOBS.values())
    persisted = _load_job_logs()
    seen = {j["id"] for j in jobs}
    for p in persisted:
        if p["id"] not in seen:
            jobs.append(p)
    by_id: Dict[str, Dict[str, Any]] = {}
    for j in jobs:
        by_id[j["id"]] = j
    jobs = list(by_id.values())
    jobs.sort(key=lambda j: j.get("created_at", ""), reverse=True)
    light = []
    for j in jobs:
        light.append({
            "id": j["id"],
            "query": j.get("query") or j.get("google_maps_query") or j.get("linkedin_query") or "",
            "google_maps_query": j.get("google_maps_query"),
            "linkedin_query": j.get("linkedin_query"),
            "status": j.get("status", "unknown"),
            "results_count": j.get("results_count", 0),
            "created_at": j.get("created_at"),
            "error": j.get("error"),
            "type": j.get("type", "scrape"),
            "proposals_count": len(j.get("proposal_paths") or []),
        })
    return JSONResponse(light)


# =====================================================================
# New: Fit evaluation endpoint
# =====================================================================

@app.post("/api/fit/evaluate")
async def fit_evaluate(req: FitEvaluateRequest):
    try:
        leads = json.loads(req.leads_json)
    except json.JSONDecodeError as e:
        raise HTTPException(status_code=400, detail=f"Invalid leads_json: {str(e)}")

    icp = ICPProfile()
    if req.icp_json:
        try:
            overrides = json.loads(req.icp_json)
            for k, v in overrides.items():
                if hasattr(icp, k):
                    setattr(icp, k, v)
        except json.JSONDecodeError as e:
            raise HTTPException(status_code=400, detail=f"Invalid icp_json: {str(e)}")

    service = FitEvaluationService(icp)
    results = service.evaluate_batch(leads)
    summary = service.get_summary(results)

    return JSONResponse({
        "success": True,
        "total_leads": len(leads),
        "summary": summary,
        "results": [
            {
                "lead_name": r.lead_name,
                "fit_score": r.fit_score,
                "verdict": r.verdict,
                "priority": r.priority,
                "reasons": r.reasons,
                "outreach_angle": r.outreach_angle,
                "has_decision_maker": r.has_decision_maker,
                "decision_maker_name": r.decision_maker_name,
                "decision_maker_title": r.decision_maker_title,
            }
            for r in results
        ]
    })


# =====================================================================
# New: Outreach generation endpoint
# =====================================================================

@app.post("/api/outreach/generate")
async def outreach_generate(req: OutreachRequest):
    try:
        leads = json.loads(req.leads_json)
        fit_results_raw = json.loads(req.fit_results_json)
    except json.JSONDecodeError as e:
        raise HTTPException(status_code=400, detail=f"Invalid JSON: {str(e)}")

    class _FitResult:
        def __init__(self, d):
            self.lead_name = d.get("lead_name", "")
            self.fit_score = d.get("fit_score", 0)
            self.verdict = d.get("verdict", "skip")
            self.reasons = d.get("reasons", [])
            self.outreach_angle = d.get("outreach_angle", "general_partnership")
            self.has_decision_maker = d.get("has_decision_maker", False)
            self.decision_maker_name = d.get("decision_maker_name")
            self.decision_maker_title = d.get("decision_maker_title")

    fit_results = [_FitResult(r) for r in fit_results_raw]

    service = OutreachService(sender_name=req.sender_name, sender_company=req.sender_company)
    messages = service.generate_batch(leads, fit_results, channel=req.channel)

    return JSONResponse({
        "success": True,
        "channel": req.channel,
        "count": len(messages),
        "messages": [service.to_dict(m) for m in messages]
    })


# =====================================================================
# New: Proposal generation endpoint
# =====================================================================

@app.post("/api/proposals/generate")
async def proposals_generate(req: ProposalRequest):
    try:
        leads = json.loads(req.leads_json)
        fit_results_raw = json.loads(req.fit_results_json)
    except json.JSONDecodeError as e:
        raise HTTPException(status_code=400, detail=f"Invalid JSON: {str(e)}")

    class _FitResult:
        def __init__(self, d):
            self.lead_name = d.get("lead_name", "")
            self.fit_score = d.get("fit_score", 0)
            self.verdict = d.get("verdict", "skip")
            self.reasons = d.get("reasons", [])
            self.outreach_angle = d.get("outreach_angle", "general_partnership")
            self.has_decision_maker = d.get("has_decision_maker", False)
            self.decision_maker_name = d.get("decision_maker_name")
            self.decision_maker_title = d.get("decision_maker_title")

    fit_results = [_FitResult(r) for r in fit_results_raw]

    fmt = (req.format or "docx").strip().lower()
    if fmt not in ("docx", "pdf"):
        raise HTTPException(status_code=400, detail="Invalid format. Use 'docx' or 'pdf'.")

    service = ProposalService(
        sender_name=req.sender_name,
        sender_company=req.sender_company,
        output_dir=_resolve_output_dir(req.output_dir),
    )

    pursue = [r for r in fit_results if r.verdict == "pursue"]
    pursue_names = {r.lead_name for r in pursue}
    pursue_leads = [l for l in leads if l.get("name", "") in pursue_names]

    paths = service.generate_batch(
        leads=pursue_leads,
        fit_results=pursue,
        service_offering=req.service_offering,
        format=fmt,
    )

    return JSONResponse({
        "success": True,
        "count": len(paths),
        "proposal_paths": paths,
        "output_dir": req.output_dir,
    })


# =====================================================================
# New: Full pipeline endpoint
# =====================================================================

def _run_pipeline(job_id: str, req_dict: Dict[str, Any]):
    with JOBS_LOCK:
        JOBS[job_id]["status"] = "running"
        JOBS[job_id]["started_at"] = datetime.now().isoformat()
    try:
        config = PipelineConfig(
            google_maps_query=req_dict.get("google_maps_query"),
            google_maps_max_results=req_dict.get("google_maps_max_results", 50),
            linkedin_query=req_dict.get("linkedin_query"),
            linkedin_max_results=req_dict.get("linkedin_max_results", 20),
            linkedin_email=req_dict.get("linkedin_email"),
            linkedin_password=req_dict.get("linkedin_password"),
            sender_name=req_dict.get("sender_name", "Partnership Team"),
            sender_company=req_dict.get("sender_company", "Your Agency"),
            service_offering=req_dict.get("service_offering"),
            proposal_format=req_dict.get("proposal_format", "docx"),
            output_dir=_resolve_output_dir(req_dict.get("output_dir", "web/pipeline")),
        )
        scanner = OpportunityScanner(config)
        result = scanner.run_pipeline(headless=req_dict.get("headless", False))

        with JOBS_LOCK:
            JOBS[job_id]["status"] = "completed"
            JOBS[job_id]["completed_at"] = datetime.now().isoformat()
            JOBS[job_id]["results"] = {
                "summary": result.summary,
                "leads": result.raw_leads,
                "fit_results": [
                    {
                        "lead_name": r.lead_name,
                        "matched_industry": r.matched_industry,
                        "fit_score": r.fit_score,
                        "verdict": r.verdict,
                        "priority": r.priority,
                        "reasons": r.reasons,
                        "outreach_angle": r.outreach_angle,
                        "has_decision_maker": r.has_decision_maker,
                        "decision_maker_name": r.decision_maker_name,
                        "decision_maker_title": r.decision_maker_title,
                    }
                    for r in result.fit_results
                ],
                "outreach_messages": [
                    {
                        "lead_name": m.lead_name,
                        "lead_category": m.lead_category,
                        "lead_location": m.lead_location,
                        "contact_name": m.contact_name,
                        "contact_title": m.contact_title,
                        "subject": m.subject,
                        "body": m.body,
                        "angle": m.angle,
                        "channel": m.channel,
                    }
                    for m in result.outreach_messages
                ],
            }
            JOBS[job_id]["results_count"] = result.summary.get("pursue_leads", 0)
            JOBS[job_id]["csv_path"] = result.csv_path
            JOBS[job_id]["json_path"] = result.json_path
            JOBS[job_id]["proposal_paths"] = result.proposal_paths
            JOBS[job_id]["error"] = None
        _append_job_log(JOBS[job_id])
    except Exception as exc:
        with JOBS_LOCK:
            JOBS[job_id]["status"] = "failed"
            JOBS[job_id]["completed_at"] = datetime.now().isoformat()
            JOBS[job_id]["error"] = str(exc)
        _append_job_log(JOBS[job_id])


@app.post("/api/pipeline/run")
async def pipeline_run(req: PipelineRequest, background_tasks: BackgroundTasks):
    if not req.google_maps_query and not req.linkedin_query:
        raise HTTPException(status_code=400, detail="At least one of google_maps_query or linkedin_query is required")

    job_id = str(uuid.uuid4())
    job_record = {
        "id": job_id, "type": "pipeline", "status": "pending",
        "google_maps_query": req.google_maps_query,
        "linkedin_query": req.linkedin_query,
        "created_at": datetime.now().isoformat(), "started_at": None,
        "completed_at": None, "results": {}, "results_count": 0,
        "csv_path": None, "json_path": None, "proposal_paths": [],
        "error": None,
    }
    with JOBS_LOCK:
        JOBS[job_id] = job_record
    _append_job_log(job_record)

    req_dict = {
        "google_maps_query": req.google_maps_query,
        "linkedin_query": req.linkedin_query,
        "google_maps_max_results": req.google_maps_max_results,
        "linkedin_max_results": req.linkedin_max_results,
        "linkedin_email": req.linkedin_email,
        "linkedin_password": req.linkedin_password,
        "headless": req.headless,
        "sender_name": req.sender_name,
        "sender_company": req.sender_company,
        "service_offering": req.service_offering,
        "proposal_format": req.proposal_format,
        "output_dir": req.output_dir,
    }

    background_tasks.add_task(_run_pipeline, job_id, req_dict)
    return JSONResponse({"job_id": job_id, "status": "pending"})


@app.get("/api/pipeline/{job_id}")
async def pipeline_status(job_id: str):
    job = _find_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return JSONResponse({
        "id": job["id"],
        "type": job.get("type", "pipeline"),
        "google_maps_query": job.get("google_maps_query"),
        "linkedin_query": job.get("linkedin_query"),
        "status": job.get("status"),
        "created_at": job.get("created_at"),
        "started_at": job.get("started_at"),
        "completed_at": job.get("completed_at"),
        "results": job.get("results", {}),
        "results_count": job.get("results_count", 0),
        "csv_path": job.get("csv_path"),
        "json_path": job.get("json_path"),
        "proposal_paths": job.get("proposal_paths") or [],
        "has_csv": bool(job.get("csv_path") and os.path.exists(job["csv_path"])),
        "error": job.get("error"),
    })


@app.get("/api/download/proposal/{filename}")
async def download_proposal(filename: str):
    safe_name = os.path.basename(filename)
    candidates = [
        os.path.join(PROPOSALS_DIR, safe_name),
        os.path.join(PIPELINE_DIR, "proposals", safe_name),
        os.path.join(PROJECT_ROOT, "pipeline_output", "proposals", safe_name),
    ]
    for file_path in candidates:
        if os.path.exists(file_path):
            is_pdf = safe_name.lower().endswith(".pdf")
            return FileResponse(
                path=file_path,
                media_type=(
                    "application/pdf" if is_pdf
                    else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                ),
                filename=safe_name,
            )
    raise HTTPException(status_code=404, detail="Proposal file not found")
