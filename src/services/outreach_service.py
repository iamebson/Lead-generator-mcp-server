"""
Outreach Service.

Generates personalized partnership outreach messages for qualified leads.
Uses fit evaluation results to tailor the message angle (website gap,
decision-maker partnership, hospitality digital, general).
"""

from typing import Dict, Any, Optional, List
from dataclasses import dataclass

from src.utils.logger import get_logger

logger = get_logger(__name__)


@dataclass
class OutreachMessage:
    """A generated outreach message."""

    lead_name: str
    lead_category: str
    lead_location: str
    contact_name: Optional[str]
    contact_title: Optional[str]
    email: Optional[str]
    subject: str
    body: str
    angle: str
    channel: str  # "email", "linkedin", "phone"


class OutreachService:
    """
    Generates personalized partnership outreach messages.

    Supports multiple angles based on fit evaluation:
    - website_gap: Lead has no website, pitch web presence
    - website_basic: Basic website pitch
    - decision_maker_partnership: Direct to decision maker
    - hospitality_digital: For restaurants/cafes
    - general_partnership: Generic partnership
    """

    GENERIC_LOCALS = {
        "admin", "support", "info", "contact", "hello", "sales", "marketing",
        "webmaster", "postmaster", "noreply", "no-reply", "billing", "help",
        "service", "office", "team", "careers", "jobs",
    }

    def __init__(self, sender_name: str = "Partnership Team", sender_company: str = "Your Agency"):
        self.sender_name = sender_name
        self.sender_company = sender_company

    def generate(
        self,
        lead: Dict[str, Any],
        fit_result,
        channel: str = "email",
        email: Optional[str] = None,
    ) -> OutreachMessage:
        """
        Generate an outreach message for a lead.

        Args:
            lead: Business data dict
            fit_result: FitResult from fit evaluation
            channel: "email", "linkedin", or "phone"
            email: Enriched email address (optional)

        Returns:
            OutreachMessage with subject and body
        """
        name = lead.get("name", "there")
        category = lead.get("category", "business")
        address = lead.get("address", "")
        city = address.split(",")[0] if address else "your area"
        angle = fit_result.outreach_angle or "general_partnership"
        dm_name = fit_result.decision_maker_name
        dm_title = fit_result.decision_maker_title

        salutation = dm_name if dm_name else "there"

        # If we have an email, derive a first-name salutation and reference it.
        email_first_name = None
        if email:
            local = email.split("@")[0]
            email_first_name = local.split(".")[0].capitalize() if local else None
            if email_first_name and email_first_name.lower() not in self.GENERIC_LOCALS:
                salutation = email_first_name

        if angle == "website_gap":
            subject, body = self._website_gap_message(name, category, city, salutation, dm_title)
        elif angle == "website_basic":
            subject, body = self._website_basic_message(name, category, city, salutation)
        elif angle == "decision_maker_partnership":
            subject, body = self._dm_partnership_message(name, category, city, salutation, dm_title)
        elif angle == "hospitality_digital":
            subject, body = self._hospitality_message(name, category, city, salutation)
        else:
            subject, body = self._general_partnership_message(name, category, city, salutation)

        # Personalize with lead details
        body = body.replace("{sender_name}", self.sender_name)
        body = body.replace("{sender_company}", self.sender_company)
        body = body.replace("{lead_name}", name)
        body = body.replace("{category}", category)
        body = body.replace("{city}", city)

        subject = subject.replace("{lead_name}", name).replace("{city}", city)

        # Add a direct contact line when we have an email
        if email:
            body += f"\n\nBest way to reach me: {email}"

        return OutreachMessage(
            lead_name=name,
            lead_category=category,
            lead_location=city,
            contact_name=dm_name,
            contact_title=dm_title,
            email=email,
            subject=subject,
            body=body,
            angle=angle,
            channel=channel,
        )

    def generate_batch(
        self,
        leads: List[Dict[str, Any]],
        fit_results: List,
        channel: str = "email",
    ) -> List[OutreachMessage]:
        """Generate outreach messages for a batch of leads."""
        messages: List[OutreachMessage] = []
        fit_map = {r.lead_name: r for r in fit_results}

        for lead in leads:
            name = lead.get("name", "")
            fit = fit_map.get(name)
            if fit:
                email = lead.get("email") or lead.get("email_address")
                messages.append(self.generate(lead, fit, channel=channel, email=email))

        return messages

    # --- Message templates ---

    def _website_gap_message(
        self, name, category, city, salutation, dm_title
    ) -> tuple[str, str]:
        subject = f"Quick question about {name}'s online presence"
        body = f"""Hi {salutation},

I was looking up {name} in {city} and noticed you don't have a live website yet. As a {category}, you're likely losing customers who search online before visiting.

I help local businesses like {name} get online fast with a simple, mobile-friendly website that showcases your services, hours, and location, so customers can find and contact you easily.

Would you be open to a 10-minute call this week to see what that could look like for {name}?

Best regards,
{self.sender_name}
{self.sender_company}"""

        return subject, body

    def _website_basic_message(
        self, name, category, city, salutation
    ) -> tuple[str, str]:
        subject = f"Helping {name} get more local customers"
        body = f"""Hi {salutation},

I came across {name} while searching for {category} in {city}. You have a website, but I noticed a few opportunities to help it convert more local visitors into customers.

I work with businesses in {city} to improve their online presence, from site speed and mobile experience to local search visibility, so you capture more of the demand already searching for {category}.

Would you be open to a brief conversation about this?

Best regards,
{self.sender_name}
{self.sender_company}"""

        return subject, body

    def _dm_partnership_message(
        self, name, category, city, salutation, dm_title
    ) -> tuple[str, str]:
        title_str = f" {dm_title}" if dm_title else ""
        subject = f"Partnership opportunity for {name}"
        body = f"""Hi {salutation}{title_str},

I've been following {name}'s work in the {category} space in {city}, and I think there's a strong partnership opportunity between {self.sender_company} and your business.

We help {category} businesses in {city} grow through digital channels, and I'd love to explore how we could support {name}'s growth goals.

Are you open to a short introductory call next week?

Best regards,
{self.sender_name}
{self.sender_company}"""

        return subject, body

    def _hospitality_message(
        self, name, category, city, salutation
    ) -> tuple[str, str]:
        subject = f"More diners for {name} in {city}"
        body = f"""Hi {salutation},

I was looking up great places to eat in {city} and found {name}. As a {category}, you likely rely on foot traffic and word-of-mouth, but many diners now discover and choose restaurants online first.

I help hospitality businesses in {city} improve their online presence so they show up when people search for places to eat, from online listings and reviews to a simple booking-friendly website.

Would you be open to a quick chat about bringing more diners through {name}'s doors?

Best regards,
{self.sender_name}
{self.sender_company}"""

        return subject, body

    def _general_partnership_message(
        self, name, category, city, salutation
    ) -> tuple[str, str]:
        subject = f"Partnership idea for {name}"
        body = f"""Hi {salutation},

I came across {name}, a {category} in {city}, and thought there could be a valuable partnership between our businesses.

At {self.sender_company}, we work with local businesses like yours to help them reach more customers and grow. I'd love to learn more about what you're working on and see if there's a fit.

Are you open to a brief introductory call?

Best regards,
{self.sender_name}
{self.sender_company}"""

        return subject, body

    def to_dict(self, message: OutreachMessage) -> Dict[str, Any]:
        """Convert OutreachMessage to a dictionary."""
        return {
            "lead_name": message.lead_name,
            "lead_category": message.lead_category,
            "lead_location": message.lead_location,
            "contact_name": message.contact_name,
            "contact_title": message.contact_title,
            "email": message.email,
            "subject": message.subject,
            "body": message.body,
            "angle": message.angle,
            "channel": message.channel,
        }
