from datetime import UTC, datetime
from html import escape
from io import BytesIO
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

from backend.core.logger import get_logger

logger = get_logger(__name__)

_DISCLAIMER = (
    "Disclaimer: Generated automatically from SEC 10-K excerpts for research purposes only. "
    "Quotes are verified to appear verbatim in the retrieved filing text; logical entailment "
    "is not guaranteed. This report is not investment advice."
)


def render_pdf_bytes(data: dict) -> bytes:
    """Render a research report dict into PDF bytes using ReportLab."""
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=letter,
        leftMargin=0.75 * inch,
        rightMargin=0.75 * inch,
        topMargin=0.75 * inch,
        bottomMargin=0.75 * inch,
        title=f"{data.get('ticker', 'UNKNOWN')} Equity Research Report",
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "ReportTitle", parent=styles["Title"], textColor=colors.HexColor("#1a365d")
    )
    heading_style = ParagraphStyle(
        "SectionHeading",
        parent=styles["Heading2"],
        textColor=colors.HexColor("#2b6cb0"),
        spaceBefore=12,
        spaceAfter=6,
    )
    citation_style = ParagraphStyle(
        "Citation",
        parent=styles["BodyText"],
        fontSize=9,
        textColor=colors.HexColor("#4a5568"),
        leftIndent=14,
        spaceAfter=6,
    )
    disclaimer_style = ParagraphStyle(
        "Disclaimer",
        parent=styles["BodyText"],
        fontSize=8,
        textColor=colors.HexColor("#718096"),
        spaceBefore=16,
    )

    ticker = escape(str(data.get("ticker", "UNKNOWN")))
    recommendation = escape(str(data.get("recommendation", "HOLD")))
    confidence = float(data.get("confidence", 0.0) or 0.0)
    date_str = datetime.now(UTC).strftime("%Y-%m-%d")

    story = [
        Paragraph(f"{ticker} — Institutional Equity Research Report", title_style),
        Spacer(1, 0.1 * inch),
        Paragraph(
            f"<b>Recommendation:</b> {recommendation} &nbsp;|&nbsp; "
            f"<b>Confidence:</b> {confidence:.2f} &nbsp;|&nbsp; "
            f"<b>Date (UTC):</b> {date_str}",
            styles["BodyText"],
        ),
        Spacer(1, 0.15 * inch),
    ]

    feedback = data.get("committee_feedback") or data.get("thesis")
    if feedback:
        story.append(Paragraph("Committee Summary & Feedback", heading_style))
        story.append(Paragraph(escape(str(feedback)), styles["BodyText"]))

    sections = [
        ("Bull Case", data.get("bull_case", [])),
        ("Bear Case", data.get("bear_case", [])),
        ("Risk Factors", data.get("risk_factors", [])),
        ("Valuation", data.get("valuation", [])),
    ]
    for title, claims in sections:
        story.append(Paragraph(title, heading_style))
        if not claims:
            story.append(Paragraph("No verified claims for this section.", styles["BodyText"]))
            continue
        for item in claims:
            claim_text = escape(str(item.get("claim", "")))
            quote_text = escape(str(item.get("quote", "")))
            source = escape(str(item.get("source_document", "")))
            section = escape(str(item.get("section", "")))
            story.append(Paragraph(f"• {claim_text}", styles["BodyText"]))
            if quote_text:
                story.append(
                    Paragraph(f'"{quote_text}" — {source}, {section}', citation_style)
                )

    story.append(Paragraph(_DISCLAIMER, disclaimer_style))
    doc.build(story)
    return buffer.getvalue()


def generate_pdf_report(data: dict, output_path: str) -> str:
    """Write a real PDF equity research report to output_path and return the path."""
    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    pdf_bytes = render_pdf_bytes(data)
    target.write_bytes(pdf_bytes)
    logger.info("pdf_report_generated", path=str(target), bytes=len(pdf_bytes))
    return str(target)
