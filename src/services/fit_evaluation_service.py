"""
Fit Evaluation Service.

Evaluates scraped leads against an Ideal Customer Profile (ICP) to determine
whether they are worth pursuing for partnership/outreach. Produces a fit score
(0-100), a verdict (pursue/monitor/skip), and reasoning that drives the
outreach and proposal generators.
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any

from src.utils.logger import get_logger

logger = get_logger(__name__)


@dataclass
class ICPProfile:
    """Ideal Customer Profile definition."""

    # Industries we want to target
    target_industries: List[str] = field(default_factory=lambda: [
        "restaurant", "cafe", "hotel", "spa", "salon", "clinic",
        "dental", "medical", "law", "accounting", "real estate",
        "gym", "fitness", "retail", "boutique", "pharmacy",
        "auto repair", "plumbing", "electrical", "hvac",
        "cleaning", "logistics", "construction",
    ])
    # Industries to avoid
    excluded_industries: List[str] = field(default_factory=lambda: [
        "government", "school", "university", "non-profit", "charity",
    ])
    # Preferred company size (employee count ranges)
    target_sizes: List[str] = field(default_factory=lambda: [
        "1-10", "11-50", "51-200", "2-10", "10-50",
    ])
    # Preferred locations (city/country substrings)
    target_locations: List[str] = field(default_factory=lambda: [
        "lagos", "abuja", "port harcourt", "nigeria",
        "new york", "london", "toronto", "lagos, ng",
    ])
    # Minimum lead score (from Google Maps scoring) to consider
    min_lead_score: int = 40
    # Businesses WITHOUT a website are prime targets for web/digital services
    prefer_no_website: bool = True
    # Minimum rating (if available)
    min_rating: Optional[float] = None
    # Decision-maker titles to look for on LinkedIn
    decision_maker_titles: List[str] = field(default_factory=lambda: [
        "ceo", "founder", "owner", "director", "manager",
        "head of", "partner", "principal", "president",
    ])


@dataclass
class FitResult:
    """Result of evaluating a lead against the ICP."""

    lead_id: str
    lead_name: str
    fit_score: int  # 0-100
    verdict: str  # "pursue", "monitor", "skip"
    reasons: List[str] = field(default_factory=list)
    matched_industry: Optional[str] = None
    matched_location: Optional[str] = None
    has_decision_maker: bool = False
    decision_maker_name: Optional[str] = None
    decision_maker_title: Optional[str] = None
    outreach_angle: Optional[str] = None  # Suggested angle for outreach
    priority: str = "medium"  # "high", "medium", "low"


class FitEvaluationService:
    """
    Scores leads against an ICP and recommends whether to pursue them.

    Scoring factors:
    - Industry match (target vs excluded)
    - Location match
    - Company size
    - Website presence/absence (opportunity signal)
    - Lead score from scraping
    - Rating and reviews
    - Decision-maker presence (from LinkedIn)
    """

    def __init__(self, icp: Optional[ICPProfile] = None):
        self.icp = icp or ICPProfile()

    def evaluate(
        self,
        lead: Dict[str, Any],
        linkedin_person: Optional[Dict[str, Any]] = None,
        linkedin_company: Optional[Dict[str, Any]] = None,
    ) -> FitResult:
        """
        Evaluate a single lead against the ICP.

        Args:
            lead: Business data dict (from Google Maps scraping)
            linkedin_person: Optional LinkedIn person data (decision maker)
            linkedin_company: Optional LinkedIn company data

        Returns:
            FitResult with score, verdict, and reasoning
        """
        name = lead.get("name", "Unknown")
        lead_id = f"{name}_{lead.get('address', '')}".replace(" ", "_")[:60]

        score = 0
        reasons: List[str] = []
        matched_industry: Optional[str] = None
        matched_location: Optional[str] = None
        has_dm = False
        dm_name = None
        dm_title = None

        # --- Industry match ---
        category = (lead.get("category") or "").lower()
        industry = (linkedin_company.get("industry", "") if linkedin_company else "").lower()

        for target in self.icp.target_industries:
            if target.lower() in category or target.lower() in industry:
                matched_industry = target
                score += 25
                reasons.append(f"Industry matches target: {target}")
                break

        for excluded in self.icp.excluded_industries:
            if excluded.lower() in category or excluded.lower() in industry:
                score -= 40
                reasons.append(f"Excluded industry: {excluded}")
                break

        # --- Location match ---
        address = (lead.get("address") or "").lower()
        location = (lead.get("location") or "") if linkedin_company else ""
        location = str(location).lower()

        for loc in self.icp.target_locations:
            if loc.lower() in address or loc.lower() in location:
                matched_location = loc
                score += 20
                reasons.append(f"Location matches target: {loc}")
                break

        # --- Company size ---
        size = (linkedin_company.get("company_size", "") if linkedin_company else "")
        if size:
            size_lower = size.lower()
            for target_size in self.icp.target_sizes:
                if target_size.lower() in size_lower:
                    score += 10
                    reasons.append(f"Company size fits: {size}")
                    break

        # --- Website absence (opportunity for web/digital services) ---
        website = lead.get("website", "N/A")
        website_valid = lead.get("website_valid", False)
        no_website = website == "N/A" or not website or not website_valid

        if self.icp.prefer_no_website and no_website:
            score += 20
            reasons.append("No valid website: prime web/digital services target")
        elif website_valid:
            score += 5
            reasons.append("Has live website: may need optimization/services")

        # --- Email presence (valuable for outreach) ---
        email = lead.get("email", "N/A")
        email_valid = lead.get("email_valid", False)
        if email_valid and email and email != "N/A":
            score += 5
            reasons.append("Email found: direct outreach channel")

        # --- Base lead score from scraping ---
        lead_score = lead.get("lead_score", 0)
        if isinstance(lead_score, (int, float)):
            if lead_score >= self.icp.min_lead_score:
                score += 15
                reasons.append(f"High lead score: {lead_score}")
            else:
                score -= 10
                reasons.append(f"Low lead score: {lead_score}")

        # --- Rating ---
        rating = lead.get("rating", "N/A")
        if rating != "N/A":
            try:
                r = float(rating)
                if self.icp.min_rating is not None and r >= self.icp.min_rating:
                    score += 10
                    reasons.append(f"Good rating: {r}")
                elif self.icp.min_rating is not None and r < self.icp.min_rating:
                    score -= 5
                    reasons.append(f"Low rating: {r}")
            except (ValueError, TypeError):
                pass

        # --- Reviews ---
        reviews = lead.get("reviews", "N/A")
        if reviews != "N/A":
            try:
                rv = int(reviews)
                if rv >= 50:
                    score += 5
                    reasons.append("Established with many reviews")
                elif rv < 10:
                    score += 5
                reasons.append("New business: may need marketing help")
            except (ValueError, TypeError):
                pass

        # --- Decision-maker from LinkedIn ---
        if linkedin_person:
            headline = (linkedin_person.get("headline", "") or "").lower()
            current_company = (linkedin_person.get("current_company", "") or "").lower()
            person_name = linkedin_person.get("name", "")

            for title in self.icp.decision_maker_titles:
                if title in headline:
                    has_dm = True
                    dm_name = person_name
                    dm_title = linkedin_person.get("headline", "")
                    score += 15
                    reasons.append(f"Decision-maker found: {person_name} ({dm_title})")
                    break

        # Clamp score to 0-100
        score = max(0, min(100, score))

        # --- Verdict ---
        if score >= 70:
            verdict = "pursue"
            priority = "high"
        elif score >= 40:
            verdict = "monitor"
            priority = "medium"
        else:
            verdict = "skip"
            priority = "low"

        # --- Outreach angle ---
        outreach_angle = self._suggest_outreach_angle(
            no_website=no_website,
            has_dm=has_dm,
            lead_score=lead_score,
            category=category,
        )

        return FitResult(
            lead_id=lead_id,
            lead_name=name,
            fit_score=score,
            verdict=verdict,
            reasons=reasons,
            matched_industry=matched_industry,
            matched_location=matched_location,
            has_decision_maker=has_dm,
            decision_maker_name=dm_name,
            decision_maker_title=dm_title,
            outreach_angle=outreach_angle,
            priority=priority,
        )

    def evaluate_batch(
        self,
        leads: List[Dict[str, Any]],
        linkedin_people: Optional[Dict[str, Dict[str, Any]]] = None,
        linkedin_companies: Optional[Dict[str, Dict[str, Any]]] = None,
    ) -> List[FitResult]:
        """
        Evaluate a batch of leads.

        Args:
            leads: List of business data dicts
            linkedin_people: Optional dict mapping lead name -> LinkedIn person data
            linkedin_companies: Optional dict mapping lead name -> LinkedIn company data

        Returns:
            List of FitResult sorted by fit score (highest first)
        """
        results: List[FitResult] = []
        linkedin_people = linkedin_people or {}
        linkedin_companies = linkedin_companies or {}

        for lead in leads:
            name = lead.get("name", "")
            person = linkedin_people.get(name)
            company = linkedin_companies.get(name)
            result = self.evaluate(lead, person, company)
            results.append(result)

        results.sort(key=lambda r: r.fit_score, reverse=True)
        return results

    def _suggest_outreach_angle(
        self,
        no_website: bool,
        has_dm: bool,
        lead_score: int,
        category: str,
    ) -> str:
        """Suggest the best outreach angle for this lead."""
        if no_website and lead_score >= 60:
            return "website_gap"  # No website, pitch web presence
        if no_website:
            return "website_basic"  # No website, basic web presence pitch
        if has_dm and lead_score >= 50:
            return "decision_maker_partnership"  # Has DM, direct partnership
        if "restaurant" in category or "cafe" in category:
            return "hospitality_digital"  # Hospitality, digital ordering/presence
        return "general_partnership"  # Generic partnership outreach

    def get_pursue_leads(self, results: List[FitResult]) -> List[FitResult]:
        """Filter to leads marked 'pursue'."""
        return [r for r in results if r.verdict == "pursue"]

    def get_summary(self, results: List[FitResult]) -> Dict[str, Any]:
        """Get summary statistics for a batch of fit evaluations."""
        total = len(results)
        pursue = len([r for r in results if r.verdict == "pursue"])
        monitor = len([r for r in results if r.verdict == "monitor"])
        skip = len([r for r in results if r.verdict == "skip"])
        avg_score = sum(r.fit_score for r in results) / total if total else 0
        with_dm = len([r for r in results if r.has_decision_maker])
        return {
            "total": total,
            "pursue": pursue,
            "monitor": monitor,
            "skip": skip,
            "avg_fit_score": round(avg_score, 1),
            "with_decision_maker": with_dm,
            "pursue_rate": round(pursue / total * 100, 1) if total else 0,
        }
