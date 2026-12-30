"""
Proposal Service.

Generates professional partnership proposals as .docx documents (and optionally
PDF), tailored to each qualified lead using fit evaluation results and outreach
angle.
"""

import os
from datetime import datetime
from typing import Dict, Any, Optional, List

from docx import Document
from docx.shared import Pt, Inches, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.section import WD_SECTION

from src.utils.logger import get_logger

logger = get_logger(__name__)


class ProposalService:
    """
    Generates partnership proposal documents (.docx) for qualified leads.

    Each proposal is personalized with the lead's details, the recommended
    outreach angle, service scope, timeline, and pricing placeholder.
    """

    PRIMARY_COLOR = RGBColor(0x0E, 0xA5, 0xE9)  # blue
    DARK_COLOR = RGBColor(0x0B, 0x12, 0x20)     # dark navy

    def __init__(
        self,
        sender_name: str = "Partnership Team",
        sender_company: str = "Your Agency",
        output_dir: str = "proposals",
    ):
        self.sender_name = sender_name
        self.sender_company = sender_company
        self.output_dir = output_dir
        os.makedirs(output_dir, exist_ok=True)

    def generate(
        self,
        lead: Dict[str, Any],
        fit_result,
        outreach_message=None,
        service_offering: Optional[str] = None,
    ) -> str:
        """
        Generate a partnership proposal .docx for a lead.

        Args:
            lead: Business data dict
            fit_result: FitResult from fit evaluation
            outreach_message: Optional OutreachMessage for context
            service_offering: Description of services offered

        Returns:
            Path to the generated .docx file
        """
        doc = Document()

        # --- Page setup ---
        section = doc.sections[0]
        section.page_width = Inches(8.5)
        section.page_height = Inches(11)

        # --- Styles ---
        self._setup_styles(doc)

        # --- Header ---
        self._add_header(doc)

        # --- Title ---
        title = doc.add_heading("Partnership Proposal", level=0)
        title.alignment = WD_ALIGN_PARAGRAPH.CENTER

        subtitle = doc.add_paragraph()
        subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = subtitle.add_run(f"Prepared for {lead.get('name', 'Valued Partner')}")
        run.bold = True
        run.font.size = Pt(14)
        run.font.color.rgb = self.PRIMARY_COLOR

        date_para = doc.add_paragraph()
        date_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
        date_run = date_para.add_run(datetime.now().strftime("%B %d, %Y"))
        date_run.italic = True
        date_run.font.size = Pt(10)
        date_run.font.color.rgb = RGBColor(0x8B, 0x9A, 0xB3)

        doc.add_paragraph()

        # --- Introduction ---
        doc.add_heading("1. Introduction", level=1)
        name = lead.get("name", "your business")
        category = lead.get("category", "business")
        city = (lead.get("address", "").split(",")[0] if lead.get("address") else "your area")

        intro = doc.add_paragraph()
        intro.add_run(
            f"We are pleased to present this partnership proposal to {name}, a "
            f"{category} based in {city}. At {self.sender_company}, we specialize "
            f"in helping local businesses grow through digital presence and strategic "
            f"partnerships."
        )

        # --- Why this partnership ---
        doc.add_heading("2. Why Partner With Us?", level=1)
        reasons = fit_result.reasons if hasattr(fit_result, "reasons") else []
        if reasons:
            doc.add_paragraph("Based on our evaluation, here is why {name} is a strong fit:".format(name=name))
            for reason in reasons:
                p = doc.add_paragraph(style="List Bullet")
                p.add_run(reason)
        else:
            doc.add_paragraph(
                f"{name} operates in a market where digital presence and local "
                f"partnerships can drive meaningful growth."
            )

        # --- Proposed services ---
        doc.add_heading("3. Proposed Services", level=1)
        default_offering = (
            "Digital presence audit and website development, "
            "local SEO optimization, online reputation management, "
            "and strategic partnership enablement."
        )
        offering = service_offering or default_offering
        doc.add_paragraph(offering)

        # --- Scope of work ---
        doc.add_heading("4. Scope of Work", level=1)
        scope_items = [
            "Initial consultation and business needs assessment",
            "Digital presence audit (website, listings, reviews)",
            "Custom solution design and proposal",
            "Implementation and launch",
            "Ongoing support and performance reporting",
        ]
        for item in scope_items:
            p = doc.add_paragraph(style="List Bullet")
            p.add_run(item)

        # --- Timeline ---
        doc.add_heading("5. Timeline", level=1)
        timeline = [
            ("Week 1", "Discovery and audit"),
            ("Weeks 2-3", "Solution design and approval"),
            ("Weeks 4-6", "Implementation"),
            ("Week 7", "Launch and training"),
            ("Week 8+", "Ongoing support and optimization"),
        ]
        table = doc.add_table(rows=1, cols=2)
        table.style = "Light Grid Accent 1"
        hdr = table.rows[0].cells
        hdr[0].text = "Phase"
        hdr[1].text = "Focus"
        for phase, focus in timeline:
            row = table.add_row().cells
            row[0].text = phase
            row[1].text = focus

        # --- Investment ---
        doc.add_heading("6. Investment", level=1)
        doc.add_paragraph(
            "Investment is customized based on the scope of services selected. "
            "We will provide a detailed quote following the discovery phase. "
            "Flexible payment options are available."
        )

        # --- Next steps ---
        doc.add_heading("7. Next Steps", level=1)
        next_steps = [
            "Schedule a discovery call to discuss goals",
            "Review and sign the partnership agreement",
            "Begin the digital presence audit",
            "Launch your optimized online presence",
        ]
        for step in next_steps:
            p = doc.add_paragraph(style="List Number")
            p.add_run(step)

        # --- Contact ---
        doc.add_heading("8. Contact", level=1)
        contact = doc.add_paragraph()
        contact.add_run(f"{self.sender_name}\n{self.sender_company}\n")
        contact.add_run("Email: partnership@yourcompany.com\n")
        contact.add_run("Phone: +1 (555) 000-0000")

        doc.add_paragraph()
        closing = doc.add_paragraph()
        closing.add_run("We look forward to partnering with {name}.".format(name=name))
        closing.runs[0].italic = True

        signature = doc.add_paragraph()
        signature.add_run(f"Best regards,\n{self.sender_name}\n{self.sender_company}")

        # --- Save ---
        safe_name = "".join(c if c.isalnum() or c in (" ", "-", "_") else "_" for c in name)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"proposal_{safe_name}_{timestamp}.docx"
        filepath = os.path.join(self.output_dir, filename)
        doc.save(filepath)

        logger.info("Proposal generated: %s", filepath)
        return filepath

    def generate_batch(
        self,
        leads: List[Dict[str, Any]],
        fit_results: List,
        outreach_messages: Optional[List[Dict[str, Any]]] = None,
        service_offering: Optional[str] = None,
    ) -> List[str]:
        """Generate proposals for a batch of leads."""
        filepaths: List[str] = []
        msg_map = {}
        if outreach_messages:
            for m in outreach_messages:
                msg_map[m.get("lead_name", "")] = m

        fit_map = {r.lead_name: r for r in fit_results}

        for lead in leads:
            name = lead.get("name", "")
            fit = fit_map.get(name)
            msg = msg_map.get(name)
            if fit:
                path = self.generate(lead, fit, msg, service_offering=service_offering)
                filepaths.append(path)

        return filepaths

    # --- Internal helpers ---

    def _setup_styles(self, doc: Document) -> None:
        """Configure document styles."""
        style = doc.styles["Normal"]
        style.font.name = "Calibri"
        style.font.size = Pt(11)

        for i in range(1, 10):
            try:
                h = doc.styles[f"Heading {i}"]
                h.font.color.rgb = self.PRIMARY_COLOR
                h.font.name = "Calibri"
            except KeyError:
                pass

    def _add_header(self, doc: Document) -> None:
        """Add a colored header block."""
        header = doc.add_paragraph()
        header.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = header.add_run(self.sender_company.upper())
        run.bold = True
        run.font.size = Pt(16)
        run.font.color.rgb = self.PRIMARY_COLOR

        sub = doc.add_paragraph()
        sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = sub.add_run("Strategic Partnerships · Digital Growth")
        run.font.size = Pt(10)
        run.font.color.rgb = RGBColor(0x8B, 0x9A, 0xB3)

        # Add a bottom border to the header paragraph
        from docx.oxml.ns import qn
        from docx.oxml import OxmlElement
        p = sub._p
        pPr = p.get_or_add_pPr()
        pBdr = OxmlElement("w:pBdr")
        bottom = OxmlElement("w:bottom")
        bottom.set(qn("w:val"), "single")
        bottom.set(qn("w:sz"), "12")
        bottom.set(qn("w:space"), "4")
        bottom.set(qn("w:color"), "0EA5E9")
        pBdr.append(bottom)
        pPr.append(pBdr)