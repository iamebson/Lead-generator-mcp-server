"""
Scraping Tools for MCP Server.

Implements Google Maps scraping, LinkedIn scraping, fit evaluation,
outreach generation, and proposal generation as MCP tools.
"""

import json
import sys
import os

# Ensure project root is in path for imports
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from mcp_server.config import DEFAULT_CONFIG

# Set up logging
import logging
logger = logging.getLogger(__name__)


def register_scraping_tools(mcp) -> None:
    """
    Register all scraping-related tools with the MCP server.

    Args:
        mcp: FastMCP server instance to register tools with
    """

    # ------------------------------------------------------------------
    # Existing: Google Maps scraping
    # ------------------------------------------------------------------

    @mcp.tool()
    async def scrape_google_maps(query: str, max_results: int = None,
                                  enrich_emails: bool = False) -> str:
        """
        Scrape business leads from Google Maps.

        Extracts comprehensive business information including name, address, phone,
        website, rating, and review count. Results are automatically validated and
        scored for lead quality.

        Args:
            query: Search query (e.g., 'coffee shops in Seattle', 'plumbers in NYC')
            max_results: Maximum number of results to scrape (default: 100, max: 500)
            enrich_emails: If True, crawl each lead's website for a public email

        Returns:
            str: JSON string containing success, query, results_count, results, error
        """
        import sys
        import os

        src_path = os.path.join(project_root, 'src')
        if src_path not in sys.path:
            sys.path.insert(0, src_path)

        try:
            from core.scraper import GoogleMapsScraper
        except ImportError as e:
            error_msg = f"Failed to import scraper: {str(e)}"
            logger.error(error_msg)
            return json.dumps({
                "success": False,
                "error": error_msg,
                "query": query,
                "results": []
            })

        if max_results is None:
            max_results = DEFAULT_CONFIG.default_scrape_results

        logger.info(f"Scraping tool called: query='{query}', max_results={max_results}, enrich_emails={enrich_emails}")

        if not query or not query.strip():
            error_msg = "Error: Query parameter cannot be empty"
            logger.error(error_msg)
            return json.dumps({
                "success": False,
                "error": error_msg,
                "query": query,
                "results": []
            })

        if max_results < DEFAULT_CONFIG.min_scrape_results or max_results > DEFAULT_CONFIG.max_scrape_results:
            error_msg = f"Error: max_results must be between {DEFAULT_CONFIG.min_scrape_results} and {DEFAULT_CONFIG.max_scrape_results}, got {max_results}"
            logger.error(error_msg)
            return json.dumps({
                "success": False,
                "error": error_msg,
                "query": query,
                "results": []
            })

        try:
            scraper = GoogleMapsScraper(
                headless=DEFAULT_CONFIG.headless_browser,
                slow_mo=DEFAULT_CONFIG.browser_slow_mo,
                enrich_emails=enrich_emails
            )

            validated_data = scraper.scrape(
                query=query,
                max_results=max_results,
                enrich_emails=enrich_emails
            )

            logger.info(f"Successfully scraped {len(validated_data)} businesses")

            return json.dumps({
                "success": True,
                "query": query,
                "results_count": len(validated_data),
                "results": validated_data
            }, indent=2)

        except Exception as e:
            error_msg = f"Error scraping Google Maps: {str(e)}"
            logger.error(error_msg, exc_info=True)
            return json.dumps({
                "success": False,
                "error": error_msg,
                "query": query,
                "results": []
            })

    # ------------------------------------------------------------------
    # New: LinkedIn scraping
    # ------------------------------------------------------------------

    @mcp.tool()
    async def scrape_linkedin_companies(query: str, max_results: int = 20,
                                         linkedin_email: str = None,
                                         linkedin_password: str = None) -> str:
        """
        Scrape company profiles from LinkedIn search results.

        WARNING: LinkedIn has active legal/enforcement against scraping.
        Prefer the official LinkedIn API where possible. Keep volume low.

        Args:
            query: Search query (e.g., 'software companies in Lagos', 'restaurants in NYC')
            max_results: Maximum number of companies to return (default: 20, max: 100)
            linkedin_email: LinkedIn email for login (optional)
            linkedin_password: LinkedIn password for login (optional)

        Returns:
            str: JSON string with company data
        """
        src_path = os.path.join(project_root, 'src')
        if src_path not in sys.path:
            sys.path.insert(0, src_path)

        try:
            from core.linkedin_scraper import LinkedInScraper
        except ImportError as e:
            error_msg = f"Failed to import LinkedIn scraper: {str(e)}"
            logger.error(error_msg)
            return json.dumps({
                "success": False,
                "error": error_msg,
                "query": query,
                "results": []
            })

        if max_results < 1 or max_results > 100:
            return json.dumps({
                "success": False,
                "error": "max_results must be between 1 and 100",
                "query": query,
                "results": []
            })

        try:
            scraper = LinkedInScraper(
                headless=False,  # LinkedIn blocks headless more aggressively
                slow_mo=200,
                linkedin_email=linkedin_email,
                linkedin_password=linkedin_password,
            )
            results = scraper.search_companies(query=query, max_results=max_results)

            return json.dumps({
                "success": True,
                "query": query,
                "results_count": len(results),
                "results": results,
                "warning": "LinkedIn scraping may violate ToS. Use official API for production."
            }, indent=2)

        except Exception as e:
            error_msg = f"Error scraping LinkedIn: {str(e)}"
            logger.error(error_msg, exc_info=True)
            return json.dumps({
                "success": False,
                "error": error_msg,
                "query": query,
                "results": []
            })

    # ------------------------------------------------------------------
    # New: Fit evaluation
    # ------------------------------------------------------------------

    @mcp.tool()
    async def evaluate_lead_fit(leads_json: str,
                                icp_json: str = None) -> str:
        """
        Evaluate leads against an Ideal Customer Profile (ICP) to determine
        which are worth pursuing for partnership.

        Args:
            leads_json: JSON string of lead data (list of business dicts)
            icp_json: Optional JSON string defining ICP overrides

        Returns:
            str: JSON string with fit results sorted by score
        """
        src_path = os.path.join(project_root, 'src')
        if src_path not in sys.path:
            sys.path.insert(0, src_path)

        try:
            from services.fit_evaluation_service import FitEvaluationService, ICPProfile
        except ImportError as e:
            error_msg = f"Failed to import fit evaluation: {str(e)}"
            logger.error(error_msg)
            return json.dumps({"success": False, "error": error_msg})

        try:
            leads = json.loads(leads_json)
        except json.JSONDecodeError as e:
            return json.dumps({"success": False, "error": f"Invalid leads_json: {str(e)}"})

        icp = ICPProfile()
        if icp_json:
            try:
                icp_overrides = json.loads(icp_json)
                for k, v in icp_overrides.items():
                    if hasattr(icp, k):
                        setattr(icp, k, v)
            except json.JSONDecodeError as e:
                return json.dumps({"success": False, "error": f"Invalid icp_json: {str(e)}"})

        service = FitEvaluationService(icp)
        results = service.evaluate_batch(leads)

        summary = service.get_summary(results)

        return json.dumps({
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
                }
                for r in results
            ]
        }, indent=2)

    # ------------------------------------------------------------------
    # New: Outreach message generation
    # ------------------------------------------------------------------

    @mcp.tool()
    async def generate_outreach(leads_json: str,
                                fit_results_json: str,
                                channel: str = "email",
                                sender_name: str = "Partnership Team",
                                sender_company: str = "Your Agency") -> str:
        """
        Generate personalized partnership outreach messages for qualified leads.

        Args:
            leads_json: JSON string of lead data (list of business dicts)
            fit_results_json: JSON string of fit results (from evaluate_lead_fit)
            channel: 'email', 'linkedin', or 'phone'
            sender_name: Your name
            sender_company: Your company name

        Returns:
            str: JSON string with generated messages
        """
        src_path = os.path.join(project_root, 'src')
        if src_path not in sys.path:
            sys.path.insert(0, src_path)

        try:
            from services.outreach_service import OutreachService
        except ImportError as e:
            error_msg = f"Failed to import outreach service: {str(e)}"
            logger.error(error_msg)
            return json.dumps({"success": False, "error": error_msg})

        try:
            leads = json.loads(leads_json)
            fit_results_raw = json.loads(fit_results_json)
        except json.JSONDecodeError as e:
            return json.dumps({"success": False, "error": f"Invalid JSON: {str(e)}"})

        # Reconstruct FitResult-like objects from JSON
        class _FitResult:
            def __init__(self, d):
                self.lead_name = d.get("lead_name", "")
                self.lead_id = d.get("lead_id", "")
                self.fit_score = d.get("fit_score", 0)
                self.verdict = d.get("verdict", "skip")
                self.reasons = d.get("reasons", [])
                self.outreach_angle = d.get("outreach_angle", "general_partnership")
                self.has_decision_maker = d.get("has_decision_maker", False)
                self.decision_maker_name = d.get("decision_maker_name")
                self.decision_maker_title = d.get("decision_maker_title")

        fit_results = [_FitResult(r) for r in fit_results_raw]

        service = OutreachService(sender_name=sender_name, sender_company=sender_company)
        messages = service.generate_batch(leads, fit_results, channel=channel)

        return json.dumps({
            "success": True,
            "channel": channel,
            "count": len(messages),
            "messages": [service.to_dict(m) for m in messages]
        }, indent=2)

    # ------------------------------------------------------------------
    # New: Proposal generation
    # ------------------------------------------------------------------

    @mcp.tool()
    async def generate_proposals(leads_json: str,
                                 fit_results_json: str,
                                 sender_name: str = "Partnership Team",
                                 sender_company: str = "Your Agency",
                                 service_offering: str = None,
                                 format: str = "docx",
                                 output_dir: str = "proposals") -> str:
        """
        Generate partnership proposal documents (.docx or .pdf) for qualified leads.

        Args:
            leads_json: JSON string of lead data
            fit_results_json: JSON string of fit results
            sender_name: Your name
            sender_company: Your company name
            service_offering: Description of services offered
            format: Proposal format, "docx" (Word) or "pdf"
            output_dir: Directory to save proposal files

        Returns:
            str: JSON string with paths to generated proposal files
        """
        fmt = (format or "docx").strip().lower()
        if fmt not in ("docx", "pdf"):
            return json.dumps({"success": False, "error": "Invalid format. Use 'docx' or 'pdf'."})

        src_path = os.path.join(project_root, 'src')
        if src_path not in sys.path:
            sys.path.insert(0, src_path)

        try:
            from services.proposal_service import ProposalService
        except ImportError as e:
            error_msg = f"Failed to import proposal service: {str(e)}"
            logger.error(error_msg)
            return json.dumps({"success": False, "error": error_msg})

        try:
            leads = json.loads(leads_json)
            fit_results_raw = json.loads(fit_results_json)
        except json.JSONDecodeError as e:
            return json.dumps({"success": False, "error": f"Invalid JSON: {str(e)}"})

        class _FitResult:
            def __init__(self, d):
                self.lead_name = d.get("lead_name", "")
                self.lead_id = d.get("lead_id", "")
                self.fit_score = d.get("fit_score", 0)
                self.verdict = d.get("verdict", "skip")
                self.reasons = d.get("reasons", [])
                self.outreach_angle = d.get("outreach_angle", "general_partnership")
                self.has_decision_maker = d.get("has_decision_maker", False)
                self.decision_maker_name = d.get("decision_maker_name")
                self.decision_maker_title = d.get("decision_maker_title")

        fit_results = [_FitResult(r) for r in fit_results_raw]

        service = ProposalService(
            sender_name=sender_name,
            sender_company=sender_company,
            output_dir=output_dir,
        )

        # Only generate for 'pursue' verdicts
        pursue = [r for r in fit_results if r.verdict == "pursue"]
        pursue_leads = [l for l in leads if l.get("name", "") in {r.lead_name for r in pursue}]

        paths = service.generate_batch(
            leads=pursue_leads,
            fit_results=pursue,
            service_offering=service_offering,
            format=fmt,
        )

        return json.dumps({
            "success": True,
            "count": len(paths),
            "proposal_paths": paths,
            "output_dir": output_dir
        }, indent=2)

    # ------------------------------------------------------------------
    # New: Full pipeline (opportunity scanner)
    # ------------------------------------------------------------------

    @mcp.tool()
    async def run_opportunity_scanner(google_maps_query: str = None,
                                      linkedin_query: str = None,
                                      google_maps_max_results: int = 50,
                                      linkedin_max_results: int = 20,
                                      linkedin_email: str = None,
                                      linkedin_password: str = None,
                                      headless: bool = False,
                                      sender_name: str = "Partnership Team",
                                      sender_company: str = "Your Agency",
                                      service_offering: str = None,
                                      proposal_format: str = "docx",
                                      enrich_emails: bool = False,
                                      output_dir: str = "pipeline_output") -> str:
        """
        Run the full lead-to-proposal pipeline (Opportunity Scanner agent).

        Scrapes leads from Google Maps and/or LinkedIn, evaluates fit against
        an ICP, generates outreach messages, and creates partnership proposals.

        Args:
            google_maps_query: Google Maps search query
            linkedin_query: LinkedIn search query
            google_maps_max_results: Max Google Maps results
            linkedin_max_results: Max LinkedIn results
            linkedin_email: LinkedIn email (optional)
            linkedin_password: LinkedIn password (optional)
            headless: Run browsers headless (visible recommended)
            sender_name: Your name
            sender_company: Your company name
            service_offering: Description of services offered
            proposal_format: Proposal format, "docx" (Word) or "pdf"
            enrich_emails: If True, crawl each lead's website for a public email
            output_dir: Output directory for results

        Returns:
            str: JSON string with pipeline results
        """
        fmt = (proposal_format or "docx").strip().lower()
        if fmt not in ("docx", "pdf"):
            return json.dumps({"success": False, "error": "Invalid proposal_format. Use 'docx' or 'pdf'."})

        src_path = os.path.join(project_root, 'src')
        if src_path not in sys.path:
            sys.path.insert(0, src_path)

        try:
            from core.opportunity_scanner import OpportunityScanner, PipelineConfig, ICPProfile
        except ImportError as e:
            error_msg = f"Failed to import opportunity scanner: {str(e)}"
            logger.error(error_msg)
            return json.dumps({"success": False, "error": error_msg})

        icp = ICPProfile()
        config = PipelineConfig(
            google_maps_query=google_maps_query,
            google_maps_max_results=google_maps_max_results,
            linkedin_query=linkedin_query,
            linkedin_max_results=linkedin_max_results,
            linkedin_email=linkedin_email,
            linkedin_password=linkedin_password,
            icp=icp,
            sender_name=sender_name,
            sender_company=sender_company,
            service_offering=service_offering,
            proposal_format=fmt,
            enrich_emails=enrich_emails,
            output_dir=output_dir,
        )

        scanner = OpportunityScanner(config)
        result = scanner.run_pipeline(headless=headless)

        return json.dumps({
            "success": True,
            "job_id": result.job_id,
            "created_at": result.created_at,
            "summary": result.summary,
            "raw_leads_count": len(result.raw_leads),
            "pursue_leads": len(result.outreach_messages),
            "proposals_generated": len(result.proposal_paths),
            "csv_path": result.csv_path,
            "json_path": result.json_path,
            "proposal_paths": result.proposal_paths,
        }, indent=2)

    logger.info("Registered scraping tools: scrape_google_maps, scrape_linkedin_companies, "
                "evaluate_lead_fit, generate_outreach, generate_proposals, run_opportunity_scanner")
