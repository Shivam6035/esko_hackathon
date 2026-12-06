from __future__ import annotations

import argparse
from datetime import date
from pathlib import Path
from typing import Any

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, StyleSheet1, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

# ---------------------------------------------------------------------------
# Color Palette (Matches Agency Brief PDF & 10-Slide Presentation Theme)
# ---------------------------------------------------------------------------

NAVY = colors.HexColor("#102A43")
SLATE_DARK = colors.HexColor("#243B53")
SLATE_MID = colors.HexColor("#486581")
SLATE_LIGHT = colors.HexColor("#F0F4F8")
ROW_ALT = colors.HexColor("#F8FAFC")
BORDER = colors.HexColor("#BCCCDC")
TEXT_DARK = colors.HexColor("#1F2933")
WHITE = colors.white

BLUE = colors.HexColor("#1D4ED8")
EMERALD = colors.HexColor("#15803D")
EMERALD_BG = colors.HexColor("#ECFDF5")
AMBER = colors.HexColor("#B45309")
AMBER_BG = colors.HexColor("#FFFBEB")

# Usable portrait A4 width: 595.27 pt - (34 + 34) pt margins = 527.27 pt
CONTENT_W = 527.0


# ---------------------------------------------------------------------------
# Styles & Page Chrome
# ---------------------------------------------------------------------------


def _build_styles() -> dict[str, ParagraphStyle]:
    base: StyleSheet1 = getSampleStyleSheet()
    return {
        "banner_kicker": ParagraphStyle(
            "BannerKicker",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=7.5,
            leading=9.5,
            textColor=colors.HexColor("#93C5FD"),
        ),
        "banner_title": ParagraphStyle(
            "BannerTitle",
            parent=base["Heading1"],
            fontName="Helvetica-Bold",
            fontSize=15,
            leading=18.5,
            textColor=WHITE,
            spaceBefore=1,
            spaceAfter=1,
        ),
        "banner_sub": ParagraphStyle(
            "BannerSub",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=8.3,
            leading=10.5,
            textColor=colors.HexColor("#E2E8F0"),
        ),
        "meta_key": ParagraphStyle(
            "MetaKey",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=7.5,
            leading=9.5,
            textColor=SLATE_MID,
        ),
        "meta_val": ParagraphStyle(
            "MetaVal",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=7.8,
            leading=9.8,
            textColor=NAVY,
        ),
        "section": ParagraphStyle(
            "SectionHeading",
            parent=base["Heading2"],
            fontName="Helvetica-Bold",
            fontSize=10.2,
            leading=12.5,
            textColor=NAVY,
            spaceBefore=7,
            spaceAfter=4,
        ),
        "body": ParagraphStyle(
            "MemoBody",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=8.0,
            leading=10.8,
            textColor=TEXT_DARK,
        ),
        "bullet": ParagraphStyle(
            "MemoBullet",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=7.8,
            leading=10.4,
            textColor=TEXT_DARK,
            leftIndent=9,
            firstLineIndent=-9,
            spaceAfter=3.5,
        ),
        "th": ParagraphStyle(
            "TableHeader",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=7.6,
            leading=9.5,
            textColor=WHITE,
        ),
        "cell": ParagraphStyle(
            "TableCell",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=7.5,
            leading=9.8,
            textColor=TEXT_DARK,
        ),
        "cell_bold": ParagraphStyle(
            "TableCellBold",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=7.5,
            leading=9.8,
            textColor=NAVY,
        ),
        "callout_title": ParagraphStyle(
            "CalloutTitle",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=8.0,
            leading=10.0,
            textColor=NAVY,
            spaceAfter=2,
        ),
    }


def _draw_footer(canvas, doc, memo_date: str, pages_seen: list[int]) -> None:
    pages_seen.append(doc.page)
    canvas.saveState()
    canvas.setStrokeColor(BORDER)
    canvas.setLineWidth(0.5)
    canvas.line(doc.leftMargin, 9.5 * mm, doc.pagesize[0] - doc.rightMargin, 9.5 * mm)

    canvas.setFont("Helvetica", 7.2)
    canvas.setFillColor(SLATE_MID)
    canvas.drawString(
        doc.leftMargin,
        5.8 * mm,
        f"Packaging Artwork Revision Brief Assistant  |  Executive Summary Memo  |  {memo_date}",
    )
    canvas.drawRightString(
        doc.pagesize[0] - doc.rightMargin,
        5.8 * mm,
        f"Page {doc.page}",
    )
    canvas.restoreState()


def _styled_table(
    headers: list[str],
    rows: list[list[str]],
    col_widths: list[float],
    styles: dict[str, ParagraphStyle],
    header_bg: colors.Color = NAVY,
    highlight_col: int | None = None,
    highlight_bg: colors.Color = EMERALD_BG,
) -> Table:
    data: list[list[Any]] = [
        [Paragraph(h, styles["th"]) for h in headers]
    ]
    for row in rows:
        data.append(
            [
                Paragraph(val, styles["cell_bold"] if idx == 0 else styles["cell"])
                for idx, val in enumerate(row)
            ]
        )

    tbl = Table(data, colWidths=col_widths, repeatRows=1)
    tbl_style: list[tuple[Any, ...]] = [
        ("BACKGROUND", (0, 0), (-1, 0), header_bg),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("BOX", (0, 0), (-1, -1), 0.65, header_bg),
        ("INNERGRID", (0, 0), (-1, -1), 0.35, BORDER),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 5.5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5.5),
    ]
    for r_idx in range(1, len(data)):
        if r_idx % 2 == 0:
            tbl_style.append(("BACKGROUND", (0, r_idx), (-1, r_idx), ROW_ALT))
        if highlight_col is not None:
            tbl_style.append(
                ("BACKGROUND", (highlight_col, r_idx), (highlight_col, r_idx), highlight_bg)
            )
    tbl.setStyle(TableStyle(tbl_style))
    return tbl


# ---------------------------------------------------------------------------
# Main PDF Builder
# ---------------------------------------------------------------------------


def generate_exec_memo_pdf(
    output_path: Path,
    memo_date: str | None = None,
) -> tuple[Path, int]:
    """Generate the single-page boardroom Executive Summary Memo PDF."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    effective_date = memo_date or date.today().strftime("%B %d, %Y")
    styles = _build_styles()

    doc = SimpleDocTemplate(
        str(output_path),
        pagesize=A4,
        leftMargin=34,
        rightMargin=34,
        topMargin=22,
        bottomMargin=30,
        title="Executive Memorandum - Packaging Artwork Revision Brief Assistant",
        author="Packaging AI Hackathon Team",
    )

    story: list[Any] = []

    # 1. Top Executive Navy Banner
    banner_content = [
        [
            Paragraph("EXECUTIVE MEMORANDUM  |  LEADERSHIP &amp; ENGINEERING BRIEFING", styles["banner_kicker"]),
        ],
        [
            Paragraph("Packaging Artwork Revision Brief Assistant", styles["banner_title"]),
        ],
        [
            Paragraph(
                "ROI, Compliance Governance &amp; Production Roadmap  —  Dancing Fish Berry Crunch (480 g to 600 g)",
                styles["banner_sub"],
            ),
        ],
    ]
    banner = Table(banner_content, colWidths=[CONTENT_W])
    banner.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), NAVY),
                ("LINEBELOW", (0, -1), (-1, -1), 2.5, BLUE),
                ("TOPPADDING", (0, 0), (-1, 0), 7),
                ("BOTTOMPADDING", (0, -1), (-1, -1), 7),
                ("TOPPADDING", (0, 1), (-1, -1), 1),
                ("BOTTOMPADDING", (0, 0), (-1, -2), 1),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
                ("RIGHTPADDING", (0, 0), (-1, -1), 10),
            ]
        )
    )
    story.append(banner)

    # 2. Compact Memo Metadata Strip
    meta_rows = [
        [
            Paragraph("TO:", styles["meta_key"]),
            Paragraph("Leadership &amp; Engineering Leads", styles["meta_val"]),
            Paragraph("DATE:", styles["meta_key"]),
            Paragraph(effective_date, styles["meta_val"]),
        ],
        [
            Paragraph("FROM:", styles["meta_key"]),
            Paragraph("Packaging AI Hackathon Team", styles["meta_val"]),
            Paragraph("STATUS:", styles["meta_key"]),
            Paragraph(
                '<font color="#15803D"><b>Prototype Complete (27/27 Tests Passing)</b></font>',
                styles["meta_val"],
            ),
        ],
    ]
    meta_tbl = Table(meta_rows, colWidths=[44, 219.5, 48, 215.5])
    meta_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), SLATE_LIGHT),
                ("BOX", (0, 0), (-1, -1), 0.5, BORDER),
                ("LINEBELOW", (0, 0), (-1, 0), 0.35, BORDER),
                ("TOPPADDING", (0, 0), (-1, -1), 3.5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.append(meta_tbl)
    story.append(Spacer(1, 6))

    # 3. Executive Overview Callout
    overview_box = Table(
        [
            [
                Paragraph("EXECUTIVE OVERVIEW", styles["callout_title"]),
            ],
            [
                Paragraph(
                    "Translating informal product-team change emails into print-ready design agency briefs is a high-friction, "
                    "high-liability bottleneck in CPG packaging operations. We built the <b>Packaging Artwork Revision Brief Assistant</b> — "
                    "a 6-stage stateful LangGraph application that ingests current artwork files (PDF/PNG/JPG) alongside product emails, "
                    "enforces 8 deterministic CPG compliance rules, pauses for brand-manager sign-off at two auditable gates, and exports "
                    "synchronized deliverables (<b>Landscape A4 PDF with cropped visual thumbnails, exact 6-column CSV, and Markdown</b>) "
                    "plus a grounded <b>Do Not Change</b> manifest.",
                    styles["body"],
                ),
            ],
        ],
        colWidths=[CONTENT_W],
    )
    overview_box.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), ROW_ALT),
                ("BOX", (0, 0), (-1, -1), 0.5, BORDER),
                ("LINEBEFORE", (0, 0), (0, -1), 3.0, BLUE),
                ("TOPPADDING", (0, 0), (-1, 0), 5),
                ("BOTTOMPADDING", (0, 0), (-1, 0), 1),
                ("TOPPADDING", (0, 1), (-1, 1), 1),
                ("BOTTOMPADDING", (0, 1), (-1, 1), 6),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )
    story.append(overview_box)

    # 4. Section 1 — Operational ROI & Agency Velocity
    story.append(Paragraph("1. Operational ROI &amp; Agency Velocity", styles["section"]))
    roi_headers = [
        "Operational Metric",
        "Current Manual Handoff",
        "Assisted Workflow (Prototype)",
        "Business Impact",
    ]
    roi_rows = [
        [
            "Brief Preparation Time",
            "2–4 hours per SKU across brand &amp; regulatory teams",
            "<b>Under 5 minutes</b> (parallel ingestion + guided Q&amp;A)",
            "<b>~90% reduction</b> in prep effort per packaging revision",
        ],
        [
            "Agency Clarification Loops",
            "Multi-day back-and-forth over vague panel locations",
            "<b>Cropped visual thumbnails</b> inside Location + verbatim quotes",
            "Eliminates designer guesswork before Illustrator layout starts",
        ],
        [
            "System Integration Friction",
            "Unstructured email threads and manual copy-paste",
            "Exact <b>6-column CSV</b> + Landscape PDF + Markdown brief",
            "Direct import into Jira, Asana, or Esko WebCenter",
        ],
        [
            "Verification &amp; QA Cost",
            "Manual spot checks with zero regression suite",
            "<b>27 automated offline tests</b> running in ~1.5 s ($0 API)",
            "Fast regression safety on every rule or model update",
        ],
    ]
    story.append(
        _styled_table(
            headers=roi_headers,
            rows=roi_rows,
            col_widths=[108, 128, 151, 140],
            styles=styles,
            header_bg=NAVY,
            highlight_col=3,
            highlight_bg=EMERALD_BG,
        )
    )

    # 5. Section 2 — Compliance & Legal Risk Reduction
    story.append(Paragraph("2. Compliance &amp; Legal Risk Reduction", styles["section"]))
    story.append(
        Paragraph(
            "Naive one-shot AI prompts fail in regulated food packaging because they blur 6-point fine print, miss implicit cascades, "
            "and invent missing nutrition values. Our architecture cleanly separates <b>probabilistic perception</b> (PyMuPDF vector "
            "extraction + Gemini 2.5 Pro/Flash) from <b>deterministic compliance enforcement</b> (pure Python):",
            styles["body"],
        )
    )
    story.append(Spacer(1, 3.5))

    compliance_bullets = [
        "<b>• Zero Hallucination on Regulated Data (CPG_05_NUTRITION_LOCK):</b> Whenever a recipe changes (e.g., oil simplification or honey-to-date-syrup swap), the engine physically blocks AI estimation of calories, fat, or sugars — requiring lab-verified user input or an explicit <i>TBD — Pending Lab Analysis</i> agency hold.",
        "<b>• 100% Recall Across 8 Deterministic CPG Rules (CPG_01–CPG_08):</b> Pure Python automatically catches dual-panel net weights, exact or fractional servings math (480 g to 600 g shifts 12 to 15 servings at 40 g), dieline alerts at weight shifts of 15%+, mandatory QUID % checks, whole-pack honey claim &amp; Vegan eligibility scans, copy length/punctuation checks, and GS1 barcode invalidation — even when an email omits the barcode entirely.",
        "<b>• Artwork-as-Ground-Truth Conflict Trapping:</b> Before drafting a single row, the cross-modal aligner flags premise errors (wrong current weight, absent ingredients, misquoted taglines) side-by-side with artwork evidence so faulty emails never reach print vendors.",
        "<b>• Dual Human-in-the-Loop Governance &amp; Crash Recovery:</b> Two native LangGraph <i>interrupt()</i> checkpoints persisted in SQLite require explicit sign-off. Rejecting a row at Gate 2 automatically locks it into the amber-highlighted <b>Do Not Change</b> manifest with reviewer rationale; browser refreshes and cold restarts recover seamlessly by <i>thread_id</i>.",
    ]
    for b in compliance_bullets:
        story.append(Paragraph(b, styles["bullet"]))

    # 6. Section 3 — Production Roadmap
    story.append(Paragraph("3. Production Roadmap (Post-Hackathon)", styles["section"]))
    road_headers = [
        "Phase &amp; Timeline",
        "Core Technical &amp; Operational Deliverables",
        "Success Gate",
    ]
    road_rows = [
        [
            "Phase 1: Internal Pilot<br/><font color='#486581'><i>Weeks 1–3</i></font>",
            "Swap <i>SqliteSaver</i> for managed <b>PostgreSQL</b> (<i>PostgresSaver</i>); move crops/PDFs to encrypted S3/GCS; add SSO; wrap graph behind FastAPI async workers.",
            "Live pilot across 1 brand line (10–15 SKUs) tracking turnaround time &amp; agency feedback.",
        ],
        [
            "Phase 2: Enterprise Integration<br/><font color='#486581'><i>Weeks 4–8</i></font>",
            "Connect CSV/PDF outputs directly to <b>Esko WebCenter / DAM</b> and PLM master specs; externalize FSSAI, FDA &amp; EU FIC thresholds into declarative YAML rule registries.",
            "Automated ticket creation and bi-directional status sync with agency workflow tools.",
        ],
        [
            "Phase 3: Full Lifecycle Loop<br/><font color='#486581'><i>Quarter 2</i></font>",
            "Add <b>Launch-Readiness Artwork Verification</b> on returned agency PDFs (vector font height in mm, claim-vs-nutrition math, veg/allergen marks) + batch multi-SKU runs.",
            "End-to-end closed-loop packaging governance from change email to print-plate approval.",
        ],
    ]
    story.append(
        _styled_table(
            headers=road_headers,
            rows=road_rows,
            col_widths=[108, 269, 150],
            styles=styles,
            header_bg=SLATE_DARK,
        )
    )
    story.append(Spacer(1, 7))

    # 7. Bottom Recommendation & Sign-Off Strip
    rec_box = Table(
        [
            [
                Paragraph(
                    '<font color="#B45309"><b>RECOMMENDED NEXT STEP — APPROVE 3-WEEK PHASE 1 PILOT:</b></font> '
                    "Launching a focused pilot on one brand line requires minimal infrastructure investment while immediately "
                    "validating time savings, agency adoption, and regulatory error capture on live SKUs. The team is ready "
                    "to demonstrate the Berry Crunch run and both stress-test scenarios live on demand.",
                    styles["body"],
                ),
            ]
        ],
        colWidths=[CONTENT_W],
    )
    rec_box.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), AMBER_BG),
                ("BOX", (0, 0), (-1, -1), 0.65, AMBER),
                ("LINEBEFORE", (0, 0), (0, -1), 3.5, AMBER),
                ("TOPPADDING", (0, 0), (-1, -1), 5.5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5.5),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )
    story.append(rec_box)

    pages_seen: list[int] = []
    on_page = lambda canvas, d: _draw_footer(canvas, d, effective_date, pages_seen)
    doc.build(story, onFirstPage=on_page, onLaterPages=on_page)

    page_count = max(pages_seen) if pages_seen else 1
    return output_path, page_count


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Export the 1-page Executive Summary Memo as a styled ReportLab PDF."
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("storage/exports/Executive_Summary_Memo.pdf"),
        help="Target output path for the generated PDF.",
    )
    parser.add_argument(
        "--date",
        type=str,
        default=None,
        help="Optional date label (e.g., 'December 6, 2026'). Defaults to today.",
    )
    args = parser.parse_args()

    out_path, page_count = generate_exec_memo_pdf(args.output, memo_date=args.date)
    if page_count != 1:
        raise RuntimeError(
            f"Expected a single-page memo, but ReportLab rendered {page_count} pages at {out_path}."
        )
    print(f"Successfully generated 1-page Executive Summary Memo PDF: {out_path.resolve()}")


if __name__ == "__main__":
    main()