import io
import re
from datetime import datetime
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter, portrait
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, KeepTogether
from src.governance.letterhead import (
    IST_TZ,
    REGULAR_FONT,
    BOLD_FONT,
    get_letterhead_config,
    clean_pdf_text,
    Page1LetterheadBlock,
    draw_letterhead_footer,
)


def _safe_default_cfg() -> dict:
    try:
        return get_letterhead_config()
    except Exception:
        return {
            "header_company": "PHARMA REGULATED AI & RAG COPILOT",
            "header_tagline": "Governed Clinical Trials & Pharmacovigilance Intelligence",
            "founder_name": "T A Srinivas",
            "founder_title": "Lead AI Architect",
            "header_address": "Visakhapatnam, Andhra Pradesh, India",
            "username": "tasrinivass@gmail.com",
            "phone": "",
            "qr_label": "Verify",
            "footer_company": "Pharma Regulated AI Copilot",
            "footer_founder": "T A Srinivas",
            "footer_services": "21 CFR Part 11 Governed Clinical & PV Intelligence",
            "footer_contact": "tasrinivass@gmail.com",
        }


def build_pharma_brief_pdf(
    sponsor: str,
    drug_name: str,
    user_role: str,
    sanitized_query: str,
    result: dict,
    signed_off_hash: str | None = None,
) -> bytes:
    cfg = _safe_default_cfg()
    generated_ist = datetime.now(IST_TZ).strftime("%d-%b-%Y %I:%M %p IST")

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=portrait(letter),
        leftMargin=36,
        rightMargin=36,
        topMargin=24,
        bottomMargin=42,
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "BriefTitle",
        parent=styles["Heading1"],
        fontName=BOLD_FONT,
        fontSize=12.5,
        textColor=colors.HexColor("#1A2B4C"),
        spaceBefore=6,
        spaceAfter=6,
    )
    section_style = ParagraphStyle(
        "SectionHeading",
        parent=styles["Heading2"],
        fontName=BOLD_FONT,
        fontSize=10.5,
        textColor=colors.HexColor("#1A2B4C"),
        spaceBefore=10,
        spaceAfter=4,
    )
    body_style = ParagraphStyle(
        "GovernedBody",
        parent=styles["Normal"],
        fontName=REGULAR_FONT,
        fontSize=9.5,
        leading=13.5,
        textColor=colors.HexColor("#1E293B"),
        spaceAfter=6,
    )
    caption_style = ParagraphStyle(
        "EvidenceCaption",
        parent=styles["Normal"],
        fontName=REGULAR_FONT,
        fontSize=8.5,
        leading=11.5,
        textColor=colors.HexColor("#334155"),
        spaceAfter=4,
    )

    metrics = result.get("eval_metrics", {})
    audit_rec = result.get("audit_record", {})
    gate_label = "PASS" if metrics.get("passed_gate") else "WARN"
    pii_label = ", ".join(result.get("pii_flags", [])) or "Clean (0 Leaks)"

    story = [
        Page1LetterheadBlock(cfg=cfg, generated_at_ist=generated_ist, width=540, height=68),
        Spacer(1, 8),
        Paragraph("REGULATED CLINICAL & PHARMACOVIGILANCE INTELLIGENCE BRIEF", title_style),
    ]

    # Governance & Audit Metadata Table
    meta_rows = [
        ["Sponsor / Drug Product", f"{sponsor} / {drug_name}", "Active RBAC Role", user_role],
        ["Agent Execution Route", result.get("route", "N/A"), "PII / PHI Guardrail", pii_label],
        [
            "Grounding Faithfulness",
            f"{metrics.get('faithfulness', 0.0)} ({gate_label}) | Coverage: {metrics.get('citation_coverage', 'N/A')}",
            "21 CFR Part 11 Sign-Off",
            f"Signed ({signed_off_hash[:12]}...)" if signed_off_hash else "Pending Reviewer Sign-Off",
        ],
        [
            "Audit Record SHA-256",
            audit_rec.get("record_hash", "N/A"),
            "",
            "",
        ],
    ]
    meta_table = Table(meta_rows, colWidths=[115, 165, 110, 150])
    meta_table.setStyle(
        TableStyle([
            ("FONTNAME", (0, 0), (-1, -1), REGULAR_FONT),
            ("FONTNAME", (0, 0), (0, -1), BOLD_FONT),
            ("FONTNAME", (2, 0), (2, -1), BOLD_FONT),
            ("FONTSIZE", (0, 0), (-1, -1), 7.8),
            ("TEXTCOLOR", (0, 0), (-1, -1), colors.HexColor("#1E293B")),
            ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#F1F5F9")),
            ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#F1F5F9")),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
            ("SPAN", (1, 3), (3, 3)),
            ("PADDING", (0, 0), (-1, -1), 4),
        ])
    )
    story.extend([meta_table, Spacer(1, 10)])

    # 1. Governed Query
    story.append(Paragraph("1. Governed Query (PII/PHI Sanitized)", section_style))
    story.append(Paragraph(clean_pdf_text(sanitized_query), body_style))

    # 2. Grounded Synthesis
    story.append(Paragraph("2. Grounded Regulatory & Safety Synthesis", section_style))
    for para in str(result.get("answer", "")).split("\n"):
        cleaned_line = re.sub(r"^#+\s*", "", para).strip()
        if cleaned_line:
            story.append(Paragraph(clean_pdf_text(cleaned_line), body_style))

    # 3. Retrieved Evidence Citations
    story.append(Paragraph("3. Verified Source Evidence & Lineage", section_style))
    for doc_item in result.get("retrieved_docs", []):
        header_line = (
            f"<b>[{clean_pdf_text(doc_item['doc_id'])}]</b> | "
            f"{clean_pdf_text(doc_item['source_type'])} | "
            f"Relevance: {doc_item['relevance_score']}"
        )
        story.append(
            KeepTogether([
                Paragraph(header_line, caption_style),
                Paragraph(clean_pdf_text(doc_item["content"]), caption_style),
                Spacer(1, 3),
            ])
        )

    def _on_page(canvas, d):
        draw_letterhead_footer(canvas, d, cfg)

    doc.build(story, onFirstPage=_on_page, onLaterPages=_on_page)
    buf.seek(0)
    return buf.getvalue()
