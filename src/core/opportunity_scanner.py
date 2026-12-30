"""
Opportunity Scanner Agent.

Orchestrates the full lead-to-partnership pipeline:
1. Scrape leads from Google Maps and/or LinkedIn
2. Evaluate each lead against the ICP (fit scoring)
3. Filter to high-fit leads (verdict: pursue)
4. Generate personalized outreach messages
5. Generate partnership proposals (.docx)
6. Export results (CSV + JSON summary)

This is the "contract agent": it scans opportunities, evaluates fit, and
prepares proposals worth pursuing, Explee-style.
"""

import json
import os
from dataclasses import dataclass
from datetime import datetime
from typing import Dict, List, Optional, Any, Tuple

from src.core.scraper import GoogleMapsScraper
from src.core.linkedin_scraper import LinkedInScraper
from src.services.fit_evaluation_service import FitEvaluationService, ICPProfile, FitResult
from src.services.outreach_service import OutreachService, OutreachMessage
from src.services.proposal_service import ProposalService
from src.services.export_service import ExportService
from src.utils.logger import get_logger

logger = get_logger(__name__)


@dataclass
class PipelineConfig:
    """Configuration for the opportunity scanner pipeline."""

    google_maps_query: Optional[str] = None
    google_maps_max_results: int = 50
    linkedin_query: Optional[str] = None
    linkedin_max_results: int = 20
    linkedin_email: Optional[str] = None
    linkedin_password: Optional[str] = None
    icp: Optional[ICPProfile] = None
    sender_name: str = "Partnership Team"
    sender_company: str = "Your Agency"
    service_offering: Optional[str] = None
    proposal_format: str = "docx"
    enrich_emails: bool = False
    output_dir: str = "pipeline_output"
    min_fit_score: int = 40  # Only pursue leads above this score


@dataclass
class PipelineResult:
    """Complete result of a pipeline run."""

    job_id: str
    created_at: str
    raw_leads: List[Dict[str, Any]]
    fit_results: List[FitResult]
    outreach_messages: List[OutreachMessage]
    proposal_paths: List[str]
    summary: Dict[str, Any]
    csv_path: Optional[str]
    json_path: Optional[str]


class OpportunityScanner:
    """
    The contract agent: scans opportunities, evaluates fit, prepares proposals.

    Usage:
        scanner = OpportunityScanner()
        result = scanner.run_pipeline(
            google_maps_query="restaurants in Lagos",
            linkedin_query="CEO restaurant Lagos",
        )
    """

    def __init__(self, config: Optional[PipelineConfig] = None):
        self.config = config or PipelineConfig()
        self.config.icp = self.config.icp or ICPProfile()
        self.fit_service = FitEvaluationService(self.config.icp)
        self.outreach_service = OutreachService(
            sender_name=self.config.sender_name,
            sender_company=self.config.sender_company,
        )
        self.proposal_service = ProposalService(
            sender_name=self.config.sender_name,
            sender_company=self.config.sender_company,
            output_dir=os.path.join(self.config.output_dir, "proposals"),
        )
        self.job_id = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.output_dir = self.config.output_dir
        os.makedirs(self.output_dir, exist_ok=True)

        logger.info("Opportunity Scanner initialized (job_id=%s)", self.job_id)

    def run_pipeline(
        self,
        google_maps_query: Optional[str] = None,
        linkedin_query: Optional[str] = None,
        headless: bool = False,
        enrich_emails: bool = False,
    ) -> PipelineResult:
        """
        Run the complete lead-to-proposal pipeline.

        Args:
            google_maps_query: Google Maps search query (uses config if None)
            linkedin_query: LinkedIn search query (uses config if None)
            headless: Run browsers headless (visible recommended for Google Maps)
            enrich_emails: If True, crawl each lead's website for a public email

        Returns:
            PipelineResult with all outputs
        """
        gm_query = google_maps_query or self.config.google_maps_query
        li_query = linkedin_query or self.config.linkedin_query

        logger.info("=" * 60)
        logger.info("OPPORTUNITY SCANNER - Pipeline run %s", self.job_id)
        logger.info("Google Maps query: %s", gm_query)
        logger.info("LinkedIn query: %s", li_query)
        logger.info("Enrich emails: %s", enrich_emails)
        logger.info("=" * 60)

        # --- Step 1: Scrape leads ---
        raw_leads: List[Dict[str, Any]] = []
        linkedin_people: Dict[str, Dict[str, Any]] = {}
        linkedin_companies: Dict[str, Dict[str, Any]] = {}

        if gm_query:
            logger.info("[1/5] Scraping Google Maps: %s", gm_query)
            gm_scraper = GoogleMapsScraper(headless=headless, slow_mo=100)
            gm_results = gm_scraper.scrape(
                query=gm_query,
                max_results=self.config.google_maps_max_results,
                enrich_emails=enrich_emails,
            )
            raw_leads.extend(gm_results)
            logger.info("Google Maps: %d leads scraped", len(gm_results))

        if li_query:
            logger.info("[1/5] Scraping LinkedIn: %s", li_query)
            li_scraper = LinkedInScraper(
                headless=headless,
                slow_mo=150,
                linkedin_email=self.config.linkedin_email,
                linkedin_password=self.config.linkedin_password,
            )
            li_results = li_scraper.search_companies(
                query=li_query,
                max_results=self.config.linkedin_max_results,
            )
            # Treat LinkedIn company results as leads too
            for company in li_results:
                company["source"] = "linkedin"
                company["website"] = company.get("website", "N/A")
                raw_leads.append(company)
                linkedin_companies[company.get("name", "")] = company

            logger.info("LinkedIn: %d companies scraped", len(li_results))

        # Deduplicate by name
        seen_names = set()
        deduped_leads = []
        for lead in raw_leads:
            name = lead.get("name", "").strip().lower()
            if name and name not in seen_names:
                seen_names.add(name)
                deduped_leads.append(lead)
        raw_leads = deduped_leads
        logger.info("Total unique leads after dedup: %d", len(raw_leads))

        # --- Step 2: Fit evaluation ---
        logger.info("[2/5] Evaluating fit against ICP...")
        fit_results = self.fit_service.evaluate_batch(
            leads=raw_leads,
            linkedin_people=linkedin_people,
            linkedin_companies=linkedin_companies,
        )
        logger.info(
            "Fit evaluation complete: %d pursue, %d monitor, %d skip",
            len(self.fit_service.get_pursue_leads(fit_results)),
            len([r for r in fit_results if r.verdict == "monitor"]),
            len([r for r in fit_results if r.verdict == "skip"]),
        )

        # --- Step 3: Filter to pursue ---
        pursue_results = self.fit_service.get_pursue_leads(fit_results)
        pursue_names = {r.lead_name for r in pursue_results}
        pursue_leads = [l for l in raw_leads if l.get("name", "").strip() in pursue_names]

        logger.info("[3/5] %d leads qualify for outreach", len(pursue_leads))

        # --- Step 4: Generate outreach messages ---
        outreach_messages: List[OutreachMessage] = []
        if pursue_leads:
            logger.info("[4/5] Generating outreach messages...")
            outreach_messages = self.outreach_service.generate_batch(
                leads=pursue_leads,
                fit_results=pursue_results,
                channel="email",
            )
            logger.info("Generated %d outreach messages", len(outreach_messages))

        # --- Step 5: Generate proposals ---
        proposal_paths: List[str] = []
        if pursue_leads:
            logger.info("[5/5] Generating proposals...")
            outreach_dicts = [self._om_to_dict(m) for m in outreach_messages]
            proposal_paths = self.proposal_service.generate_batch(
                leads=pursue_leads,
                fit_results=pursue_results,
                outreach_messages=outreach_dicts,
                service_offering=self.config.service_offering,
                format=self.config.proposal_format,
            )
            logger.info("Generated %d proposals", len(proposal_paths))

        # --- Step 6: Export ---
        summary = self.fit_service.get_summary(fit_results)
        summary["job_id"] = self.job_id
        summary["created_at"] = datetime.now().isoformat()
        summary["google_maps_query"] = gm_query
        summary["linkedin_query"] = li_query
        summary["pursue_leads"] = len(pursue_leads)
        summary["proposals_generated"] = len(proposal_paths)

        csv_path = self._export_csv(pursue_leads, pursue_results, outreach_messages)
        json_path = self._export_json(fit_results, outreach_messages, proposal_paths, summary)

        result = PipelineResult(
            job_id=self.job_id,
            created_at=datetime.now().isoformat(),
            raw_leads=raw_leads,
            fit_results=fit_results,
            outreach_messages=outreach_messages,
            proposal_paths=proposal_paths,
            summary=summary,
            csv_path=csv_path,
            json_path=json_path,
        )

        logger.info("=" * 60)
        logger.info("Pipeline complete. Summary: %s", json.dumps(summary, indent=2))
        logger.info("=" * 60)

        return result

    def run_pipeline_from_leads(
        self,
        leads: List[Dict[str, Any]],
        linkedin_companies: Optional[Dict[str, Dict[str, Any]]] = None,
    ) -> PipelineResult:
        """
        Run fit evaluation + outreach + proposals on already-scraped leads.

        Useful when you already have leads from your Google Maps scraper tool
        and want to evaluate, outreach, and propose.
        """
        logger.info("[2/5] Evaluating fit for %d pre-scraped leads...", len(leads))
        fit_results = self.fit_service.evaluate_batch(
            leads=leads,
            linkedin_people={},
            linkedin_companies=linkedin_companies or {},
        )

        pursue_results = self.fit_service.get_pursue_leads(fit_results)
        pursue_names = {r.lead_name for r in pursue_results}
        pursue_leads = [l for l in leads if l.get("name", "").strip() in pursue_names]

        outreach_messages = []
        if pursue_leads:
            outreach_messages = self.outreach_service.generate_batch(
                leads=pursue_leads,
                fit_results=pursue_results,
                channel="email",
            )

        proposal_paths = []
        if pursue_leads:
            outreach_dicts = [self._om_to_dict(m) for m in outreach_messages]
            proposal_paths = self.proposal_service.generate_batch(
                leads=pursue_leads,
                fit_results=pursue_results,
                outreach_messages=outreach_dicts,
                service_offering=self.config.service_offering,
                format=self.config.proposal_format,
            )

        summary = self.fit_service.get_summary(fit_results)
        summary["job_id"] = self.job_id
        summary["created_at"] = datetime.now().isoformat()
        summary["pursue_leads"] = len(pursue_leads)
        summary["proposals_generated"] = len(proposal_paths)

        csv_path = self._export_csv(pursue_leads, pursue_results, outreach_messages)
        json_path = self._export_json(fit_results, outreach_messages, proposal_paths, summary)

        return PipelineResult(
            job_id=self.job_id,
            created_at=datetime.now().isoformat(),
            raw_leads=leads,
            fit_results=fit_results,
            outreach_messages=outreach_messages,
            proposal_paths=proposal_paths,
            summary=summary,
            csv_path=csv_path,
            json_path=json_path,
        )

    # --- Export helpers ---

    def _export_csv(
        self,
        pursue_leads: List[Dict[str, Any]],
        pursue_results: List[FitResult],
        outreach_messages: List[OutreachMessage],
    ) -> Optional[str]:
        """Export pursued leads with fit scores to CSV."""
        if not pursue_leads:
            return None

        fit_map = {r.lead_name: r for r in pursue_results}
        msg_map = {m.lead_name: m for m in outreach_messages}

        rows = []
        for lead in pursue_leads:
            name = lead.get("name", "")
            fit = fit_map.get(name)
            msg = msg_map.get(name)
            row = {
                "name": lead.get("name", ""),
                "category": lead.get("category", ""),
                "address": lead.get("address", ""),
                "phone": lead.get("phone", ""),
                "website": lead.get("website", ""),
                "rating": lead.get("rating", ""),
                "reviews": lead.get("reviews", ""),
                "lead_score": lead.get("lead_score", 0),
                "fit_score": fit.fit_score if fit else 0,
                "verdict": fit.verdict if fit else "",
                "outreach_angle": fit.outreach_angle if fit else "",
                "contact_name": fit.decision_maker_name if fit else "",
                "contact_title": fit.decision_maker_title if fit else "",
                "outreach_subject": msg.subject if msg else "",
                "source": lead.get("source", "google_maps"),
            }
            rows.append(row)

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = os.path.join(self.output_dir, f"pursue_leads_{self.job_id}_{timestamp}.csv")
        ExportService.export_to_csv(rows, filename=filename)
        logger.info("CSV exported: %s (%d rows)", filename, len(rows))
        return filename

    def _export_json(
        self,
        fit_results: List[FitResult],
        outreach_messages: List[OutreachMessage],
        proposal_paths: List[str],
        summary: Dict[str, Any],
    ) -> Optional[str]:
        """Export full pipeline results to JSON."""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = os.path.join(self.output_dir, f"pipeline_result_{self.job_id}_{timestamp}.json")

        data = {
            "summary": summary,
            "fit_results": [
                {
                    "lead_id": r.lead_id,
                    "lead_name": r.lead_name,
                    "fit_score": r.fit_score,
                    "verdict": r.verdict,
                    "reasons": r.reasons,
                    "matched_industry": r.matched_industry,
                    "matched_location": r.matched_location,
                    "has_decision_maker": r.has_decision_maker,
                    "decision_maker_name": r.decision_maker_name,
                    "decision_maker_title": r.decision_maker_title,
                    "outreach_angle": r.outreach_angle,
                    "priority": r.priority,
                }
                for r in fit_results
            ],
            "outreach_messages": [self._om_to_dict(m) for m in outreach_messages],
            "proposal_paths": proposal_paths,
        }

        with open(filename, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)

        logger.info("JSON exported: %s", filename)
        return filename

    @staticmethod
    def _om_to_dict(message: OutreachMessage) -> Dict[str, Any]:
        return {
            "lead_name": message.lead_name,
            "lead_category": message.lead_category,
            "lead_location": message.lead_location,
            "contact_name": message.contact_name,
            "contact_title": message.contact_title,
            "subject": message.subject,
            "body": message.body,
            "angle": message.angle,
            "channel": message.channel,
        }