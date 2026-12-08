import io
import re
from datetime import datetime
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter, portrait
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from src.governance.letterhead import (
    IST_TZ,
    REGULAR_FONT,
    BOLD_FONT,
    get_letterhead_config,
    clean_pdf_text,
    Page1LetterheadBlock,
    draw_letterhead_footer,
)


def build_pharma_brief_pdf(
    sponsor: str,
    drug_name: str,
    user_role: str,
    sanitized_query: str,
    result: dict,
    signed_off_hash: str | None = None,
) -> bytes:
    cfg = get_letterhead_config()
    generated_ist = datetime.now(IST_TZ).strftime("%d-%b-%Y %I:%M %p IST")

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=portrait(letter),
        leftMargin=36,
        rightMargin=36,
        topMargin=16,
        bottomMargin=34,
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "BriefTitle",
        parent=styles["Heading1"],
        fontName=BOLD_FONT,
        fontSize=11.0,
        textColor=colors.HexColor("#1A2B4C"),
        spaceBefore=2,
        spaceAfter=4,
    )
    section_style = ParagraphStyle(
        "SectionHeading",
        parent=styles["Heading2"],
        fontName=BOLD_FONT,
        fontSize=9.5,
        textColor=colors.HexColor("#1A2B4C"),
        spaceBefore=5,
        spaceAfter=2,
    )
    body_style = ParagraphStyle(
        "GovernedBody",
        parent=styles["Normal"],
        fontName=REGULAR_FONT,
        fontSize=8.3,
        leading=10.8,
        textColor=colors.HexColor("#1E293B"),
        spaceAfter=2.5,
    )
    cell_style = ParagraphStyle(
        "TableCell",
        parent=styles["Normal"],
        fontName=REGULAR_FONT,
        fontSize=7.4,
        leading=9.4,
        textColor=colors.HexColor("#1E293B"),
    )

    metrics = result.get("eval_metrics", {})
    audit_rec = result.get("audit_record", {})
    gate_label = "PASS" if metrics.get("passed_gate") else "WARN"
    pii_label = ", ".join(result.get("pii_flags", [])) or "Clean (0 Leaks)"

    story = [
        Page1LetterheadBlock(cfg=cfg, generated_at_ist=generated_ist, width=540, height=62),
        Spacer(1, 3),
        Paragraph("REGULATED CLINICAL & PHARMACOVIGILANCE INTELLIGENCE BRIEF", title_style),
    ]

    # Governance & Audit Metadata Grid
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
            ("FONTSIZE", (0, 0), (-1, -1), 7.3),
            ("TEXTCOLOR", (0, 0), (-1, -1), colors.HexColor("#1E293B")),
            ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#F1F5F9")),
            ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#F1F5F9")),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
            ("SPAN", (1, 3), (3, 3)),
            ("PADDING", (0, 0), (-1, -1), 2.5),
        ])
    )
    story.extend([meta_table, Spacer(1, 4)])

    # 1. Governed Query
    story.append(Paragraph("1. Governed Query (PII/PHI Sanitized)", section_style))
    story.append(Paragraph(clean_pdf_text(sanitized_query), body_style))

    # 2. Grounded Synthesis
    story.append(Paragraph("2. Grounded Regulatory & Safety Synthesis", section_style))
    for para in str(result.get("answer", "")).split("\n"):
        cleaned_line = re.sub(r"^#+\s*", "", para).strip()
        if cleaned_line:
            story.append(Paragraph(clean_pdf_text(cleaned_line), body_style))

    # 3. Compact Structured Source Lineage Table (fits cleanly on Page 1)
    story.append(Paragraph("3. Verified Source Evidence & Lineage", section_style))
    src_rows = [
        [
            Paragraph("<b>Source ID & Origin</b>", cell_style),
            Paragraph("<b>Grounded Record Excerpt</b>", cell_style),
        ]
    ]
    for doc_item in result.get("retrieved_docs", []):
        left_cell = (
            f"<b>[{clean_pdf_text(doc_item['doc_id'])}]</b><br/>"
            f"{clean_pdf_text(doc_item['source_type'])} (Rel: {doc_item['relevance_score']})"
        )
        right_cell = clean_pdf_text(doc_item["content"])
        src_rows.append([Paragraph(left_cell, cell_style), Paragraph(right_cell, cell_style)])

    src_table = Table(src_rows, colWidths=[125, 415], repeatRows=1)
    src_table.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E2E8F0")),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("PADDING", (0, 0), (-1, -1), 2.5),
        ])
    )
    story.append(src_table)

    def _on_page(canvas, d):
        draw_letterhead_footer(canvas, d, cfg)

    doc.build(story, onFirstPage=_on_page, onLaterPages=_on_page)
    buf.seek(0)
    return buf.getvalue()
