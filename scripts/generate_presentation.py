from __future__ import annotations

import argparse
from pathlib import Path
from typing import Sequence

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml import parse_xml
from pptx.oxml.ns import nsdecls
from pptx.util import Inches, Pt

# ---------------------------------------------------------------------------
# Color Palette & Typography Constants (Matches Agency ReportLab PDF Theme)
# ---------------------------------------------------------------------------

NAVY = RGBColor(0x10, 0x2A, 0x43)
SLATE_DARK = RGBColor(0x24, 0x3B, 0x53)
SLATE_MID = RGBColor(0x48, 0x65, 0x81)
SLATE_LIGHT = RGBColor(0xF0, 0xF4, 0xF8)
BG_LIGHT = RGBColor(0xF8, 0xFA, 0xFC)
BORDER_GRAY = RGBColor(0xBC, 0xCC, 0xDC)
TEXT_DARK = RGBColor(0x1F, 0x29, 0x33)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)

CRIMSON = RGBColor(0xB9, 0x1C, 0x1C)
CRIMSON_BG = RGBColor(0xFE, 0xE2, 0xE2)
AMBER = RGBColor(0xB4, 0x53, 0x09)
AMBER_BG = RGBColor(0xFE, 0xF3, 0xC7)
EMERALD = RGBColor(0x15, 0x80, 0x3D)
EMERALD_BG = RGBColor(0xDC, 0xFC, 0xE7)
BLUE = RGBColor(0x1D, 0x4E, 0xD8)
BLUE_BG = RGBColor(0xDB, 0xEA, 0xFE)
PURPLE = RGBColor(0x6D, 0x28, 0xD9)
PURPLE_BG = RGBColor(0xED, 0xE9, 0xFE)

FONT_NAME = "Calibri"
SLIDE_W = Inches(13.333)
SLIDE_H = Inches(7.5)
TOTAL_SLIDES = 10


# ---------------------------------------------------------------------------
# Low-Level Drawing & Styling Helpers
# ---------------------------------------------------------------------------


def _set_slide_bg(slide, color: RGBColor) -> None:
    bg = slide.background
    fill = bg.fill
    fill.solid()
    fill.fore_color.rgb = color


def _set_speaker_notes(slide, notes_text: str) -> None:
    notes_slide = slide.notes_slide
    tf = notes_slide.notes_text_frame
    tf.text = notes_text.strip()


def _add_rect(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    fill_color: RGBColor,
    border_color: RGBColor | None = None,
    border_pt: float = 0.75,
    rounded: bool = False,
):
    shape_type = MSO_SHAPE.ROUNDED_RECTANGLE if rounded else MSO_SHAPE.RECTANGLE
    shape = slide.shapes.add_shape(
        shape_type,
        Inches(left),
        Inches(top),
        Inches(width),
        Inches(height),
    )
    if rounded and shape.adjustments:
        shape.adjustments[0] = 0.06
    shape.fill.solid()
    shape.fill.fore_color.rgb = fill_color
    if border_color is not None:
        shape.line.color.rgb = border_color
        shape.line.width = Pt(border_pt)
    else:
        shape.line.fill.background()
    return shape


def _add_textbox(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    text: str = "",
    font_size: float = 11,
    bold: bool = False,
    italic: bool = False,
    color: RGBColor = TEXT_DARK,
    align: PP_ALIGN = PP_ALIGN.LEFT,
    valign: MSO_ANCHOR = MSO_ANCHOR.TOP,
):
    box = slide.shapes.add_textbox(
        Inches(left), Inches(top), Inches(width), Inches(height)
    )
    tf = box.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = valign
    tf.margin_left = Inches(0.05)
    tf.margin_right = Inches(0.05)
    tf.margin_top = Inches(0.03)
    tf.margin_bottom = Inches(0.03)
    if text:
        p = tf.paragraphs[0]
        p.alignment = align
        run = p.add_run()
        run.text = text
        run.font.name = FONT_NAME
        run.font.size = Pt(font_size)
        run.font.bold = bold
        run.font.italic = italic
        run.font.color.rgb = color
    return box


def _add_bullets(
    tf,
    items: Sequence[tuple[str, str]],
    font_size: float = 10.5,
    space_after: float = 5,
    text_color: RGBColor = TEXT_DARK,
    lead_color: RGBColor = NAVY,
) -> None:
    tf.word_wrap = True
    for idx, (lead, body) in enumerate(items):
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        p.space_after = Pt(space_after)
        p.line_spacing = 1.15

        r_bullet = p.add_run()
        r_bullet.text = "• "
        r_bullet.font.name = FONT_NAME
        r_bullet.font.size = Pt(font_size)
        r_bullet.font.bold = True
        r_bullet.font.color.rgb = lead_color

        if lead:
            r_lead = p.add_run()
            r_lead.text = lead + " "
            r_lead.font.name = FONT_NAME
            r_lead.font.size = Pt(font_size)
            r_lead.font.bold = True
            r_lead.font.color.rgb = lead_color

        r_body = p.add_run()
        r_body.text = body
        r_body.font.name = FONT_NAME
        r_body.font.size = Pt(font_size)
        r_body.font.color.rgb = text_color


def _add_header_and_footer(
    slide,
    slide_num: int,
    kicker: str,
    title: str,
    headline: str,
) -> None:
    _set_slide_bg(slide, BG_LIGHT)

    _add_rect(slide, 0.0, 0.0, 13.333, 0.92, fill_color=NAVY)
    _add_rect(slide, 0.0, 0.92, 13.333, 0.05, fill_color=BLUE)

    _add_textbox(
        slide,
        0.5,
        0.08,
        11.5,
        0.24,
        text=kicker.upper(),
        font_size=8.5,
        bold=True,
        color=RGBColor(0x93, 0xC5, 0xFD),
    )
    _add_textbox(
        slide,
        0.5,
        0.30,
        12.3,
        0.52,
        text=title,
        font_size=21,
        bold=True,
        color=WHITE,
    )

    _add_textbox(
        slide,
        0.5,
        1.03,
        12.33,
        0.36,
        text=headline,
        font_size=11.5,
        italic=True,
        color=SLATE_DARK,
    )

    _add_rect(slide, 0.5, 7.02, 12.333, 0.015, fill_color=BORDER_GRAY)
    _add_textbox(
        slide,
        0.5,
        7.06,
        9.5,
        0.30,
        text="Packaging Artwork Revision Brief Assistant  |  Dancing Fish Berry Crunch (480 g -> 600 g)",
        font_size=8.5,
        color=SLATE_MID,
    )
    _add_textbox(
        slide,
        11.2,
        7.06,
        1.63,
        0.30,
        text=f"Slide {slide_num} of {TOTAL_SLIDES}",
        font_size=8.5,
        bold=True,
        color=SLATE_DARK,
        align=PP_ALIGN.RIGHT,
    )


def _add_card(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    title: str,
    accent_color: RGBColor = NAVY,
    fill_color: RGBColor = WHITE,
    border_color: RGBColor = BORDER_GRAY,
    title_size: float = 12,
):
    _add_rect(
        slide,
        left,
        top,
        width,
        height,
        fill_color=fill_color,
        border_color=border_color,
        border_pt=0.9,
        rounded=True,
    )
    _add_rect(slide, left + 0.08, top + 0.02, width - 0.16, 0.07, fill_color=accent_color)
    _add_textbox(
        slide,
        left + 0.14,
        top + 0.14,
        width - 0.28,
        0.34,
        text=title,
        font_size=title_size,
        bold=True,
        color=accent_color,
    )
    body = _add_textbox(
        slide,
        left + 0.14,
        top + 0.48,
        width - 0.28,
        height - 0.56,
    )
    return body.text_frame


def _add_kpi_box(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    value: str,
    label: str,
    detail: str,
    accent: RGBColor = NAVY,
    bg: RGBColor = WHITE,
) -> None:
    _add_rect(
        slide,
        left,
        top,
        width,
        height,
        fill_color=bg,
        border_color=BORDER_GRAY,
        border_pt=0.9,
        rounded=True,
    )
    _add_rect(slide, left, top + 0.10, 0.08, height - 0.20, fill_color=accent)
    _add_textbox(
        slide,
        left + 0.18,
        top + 0.08,
        width - 0.26,
        0.42,
        text=value,
        font_size=20,
        bold=True,
        color=accent,
    )
    _add_textbox(
        slide,
        left + 0.18,
        top + 0.48,
        width - 0.26,
        0.26,
        text=label,
        font_size=10,
        bold=True,
        color=NAVY,
    )
    _add_textbox(
        slide,
        left + 0.18,
        top + 0.72,
        width - 0.26,
        height - 0.78,
        text=detail,
        font_size=8.5,
        color=SLATE_MID,
    )


def _set_cell_border(cell, hex_color: str = "BCCCDC", width_emu: int = 6350) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    for edge in ("lnL", "lnR", "lnT", "lnB"):
        existing = tc_pr.find(f"{{http://schemas.openxmlformats.org/drawingml/2006/main}}{edge}")
        if existing is not None:
            tc_pr.remove(existing)
        ln = parse_xml(
            f'<a:{edge} {nsdecls("a")} w="{width_emu}" cap="flat" cmpd="sng" algn="ctr">'
            f'<a:solidFill><a:srgbClr val="{hex_color}"/></a:solidFill>'
            f"</a:{edge}>"
        )
        tc_pr.append(ln)


def _add_styled_table(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    headers: Sequence[str],
    rows: Sequence[Sequence[str]],
    col_widths: Sequence[float],
    header_fill: RGBColor = NAVY,
    font_size: float = 9.0,
    header_size: float = 9.5,
    col_fills: dict[int, RGBColor] | None = None,
    bold_first_col: bool = True,
):
    table_shape = slide.shapes.add_table(
        len(rows) + 1,
        len(headers),
        Inches(left),
        Inches(top),
        Inches(width),
        Inches(height),
    )
    table = table_shape.table
    for idx, cw in enumerate(col_widths):
        table.columns[idx].width = Inches(cw)

    for c_idx, h_text in enumerate(headers):
        cell = table.cell(0, c_idx)
        cell.fill.solid()
        cell.fill.fore_color.rgb = header_fill
        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
        cell.margin_left = Inches(0.07)
        cell.margin_right = Inches(0.07)
        cell.margin_top = Inches(0.05)
        cell.margin_bottom = Inches(0.05)
        _set_cell_border(cell, "243B53", 6350)

        p = cell.text_frame.paragraphs[0]
        p.alignment = PP_ALIGN.LEFT
        run = p.add_run()
        run.text = h_text
        run.font.name = FONT_NAME
        run.font.size = Pt(header_size)
        run.font.bold = True
        run.font.color.rgb = WHITE

    for r_idx, row_vals in enumerate(rows, start=1):
        default_bg = WHITE if r_idx % 2 == 1 else SLATE_LIGHT
        for c_idx, val in enumerate(row_vals):
            cell = table.cell(r_idx, c_idx)
            cell.fill.solid()
            if col_fills and c_idx in col_fills:
                cell.fill.fore_color.rgb = col_fills[c_idx]
            else:
                cell.fill.fore_color.rgb = default_bg
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.margin_left = Inches(0.07)
            cell.margin_right = Inches(0.07)
            cell.margin_top = Inches(0.04)
            cell.margin_bottom = Inches(0.04)
            _set_cell_border(cell, "BCCCDC", 6350)

            p = cell.text_frame.paragraphs[0]
            p.alignment = PP_ALIGN.LEFT
            p.line_spacing = 1.08
            run = p.add_run()
            run.text = val
            run.font.name = FONT_NAME
            run.font.size = Pt(font_size)
            run.font.bold = bold_first_col and c_idx == 0
            run.font.color.rgb = NAVY if (bold_first_col and c_idx == 0) else TEXT_DARK

    return table


def _add_flow_node(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    title: str,
    subtitle: str,
    fill_color: RGBColor,
    border_color: RGBColor,
    title_color: RGBColor = WHITE,
    sub_color: RGBColor = WHITE,
) -> None:
    shape = _add_rect(
        slide,
        left,
        top,
        width,
        height,
        fill_color=fill_color,
        border_color=border_color,
        border_pt=1.5,
        rounded=True,
    )
    tf = shape.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.margin_left = Inches(0.08)
    tf.margin_right = Inches(0.08)
    tf.margin_top = Inches(0.05)
    tf.margin_bottom = Inches(0.05)

    p1 = tf.paragraphs[0]
    p1.alignment = PP_ALIGN.CENTER
    r1 = p1.add_run()
    r1.text = title
    r1.font.name = FONT_NAME
    r1.font.size = Pt(9.5)
    r1.font.bold = True
    r1.font.color.rgb = title_color

    p2 = tf.add_paragraph()
    p2.alignment = PP_ALIGN.CENTER
    r2 = p2.add_run()
    r2.text = subtitle
    r2.font.name = FONT_NAME
    r2.font.size = Pt(8)
    r2.font.color.rgb = sub_color


def _add_arrow(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    direction: str = "right",
    color: RGBColor = SLATE_MID,
) -> None:
    shape_type = (
        MSO_SHAPE.RIGHT_ARROW if direction == "right" else MSO_SHAPE.DOWN_ARROW
    )
    arrow = slide.shapes.add_shape(
        shape_type, Inches(left), Inches(top), Inches(width), Inches(height)
    )
    arrow.fill.solid()
    arrow.fill.fore_color.rgb = color
    arrow.line.fill.background()


# ---------------------------------------------------------------------------
# Slide Builders (Slides 1 through 10)
# ---------------------------------------------------------------------------


def build_slide_01_executive_summary(prs: Presentation) -> None:
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    _set_slide_bg(slide, BG_LIGHT)

    _add_rect(slide, 0.0, 0.0, 13.333, 2.35, fill_color=NAVY)
    _add_rect(slide, 0.0, 2.35, 13.333, 0.07, fill_color=BLUE)

    _add_textbox(
        slide,
        0.55,
        0.24,
        12.2,
        0.30,
        text="HACKATHON TECHNICAL & BUSINESS BRIEFING  |  PROBLEM 1: ARTWORK CHANGE REQUEST TO REVISION BRIEF",
        font_size=9.5,
        bold=True,
        color=RGBColor(0x93, 0xC5, 0xFD),
    )
    _add_textbox(
        slide,
        0.55,
        0.56,
        12.2,
        0.72,
        text="Packaging Artwork Revision Brief Assistant",
        font_size=32,
        bold=True,
        color=WHITE,
    )
    _add_textbox(
        slide,
        0.55,
        1.30,
        12.2,
        0.48,
        text="Turning ambiguous product change emails and print artwork into audit-grade, zero-guesswork agency revision briefs in minutes.",
        font_size=14,
        italic=True,
        color=RGBColor(0xE2, 0xE8, 0xF0),
    )

    pills = [
        "LangGraph (StateGraph + SqliteSaver)",
        "Gemini 2.5 Pro / Flash",
        "PyMuPDF + Pillow",
        "8 Deterministic CPG Rules",
        "ReportLab PDF + Streamlit",
    ]
    px = 0.55
    for pill in pills:
        pw = max(1.85, len(pill) * 0.088 + 0.30)
        box = _add_rect(
            slide, px, 1.86, pw, 0.34, fill_color=SLATE_DARK, border_color=BLUE, border_pt=0.75, rounded=True
        )
        p = box.text_frame.paragraphs[0]
        p.alignment = PP_ALIGN.CENTER
        r = p.add_run()
        r.text = pill
        r.font.name = FONT_NAME
        r.font.size = Pt(8.5)
        r.font.bold = True
        r.font.color.rgb = WHITE
        px += pw + 0.12

    tf_biz = _add_card(
        slide,
        0.55,
        2.62,
        5.98,
        2.35,
        title="For Business & Team Leads",
        accent_color=EMERALD,
    )
    _add_bullets(
        tf_biz,
        [
            ("Eliminates manual handoff risk:", "Reads current packaging artwork alongside informal product emails to uncover hidden regulatory changes."),
            ("Stops costly print recalls:", "Catches dual-panel weights, servings math, invalidated GTIN barcodes, and contradictory front-of-pack claims."),
            ("Full brand-manager sign-off:", "Asks targeted questions for missing lab data and locks untouched elements before exporting print-ready briefs."),
        ],
        font_size=10.5,
        space_after=6,
        lead_color=EMERALD,
    )

    tf_tech = _add_card(
        slide,
        6.80,
        2.62,
        5.98,
        2.35,
        title="For the Technical Team",
        accent_color=BLUE,
    )
    _add_bullets(
        tf_tech,
        [
            ("Stateful 6-stage LangGraph pipeline:", "Parallel ingestion fan-out, pure-Python compliance rules, and dual native interrupt() checkpoints."),
            ("Hybrid perception:", "PyMuPDF vector coordinate snapping for print PDFs + two-pass high-res zoomed OCR for raster PNG/JPG."),
            ("Crash-safe persistence:", "SqliteSaver with strict msgpack allowlist (LANGGRAPH_STRICT_MSGPACK=true) survives browser/server restarts."),
        ],
        font_size=10.5,
        space_after=6,
        lead_color=BLUE,
    )

    kpis = [
        ("ZERO", "Regulatory Hallucination", "Hard lock prevents guessing lab nutrition values or GTIN digits.", CRIMSON),
        ("8 RULES", "100% Ripple Recall", "Pure-Python CPG_01..CPG_08 catch cascades identically every run.", BLUE),
        ("6-COL + CROPS", "Audit Traceability", "Every brief row cites Email Line / User Q# + cropped pack thumbnail.", AMBER),
        ("27 TESTS", "Verified Offline (~1.5s)", "Automated pytest suite covers ingestion, rules, SQLite & PDF export.", EMERALD),
    ]
    kx = 0.55
    for val, lbl, det, col in kpis:
        _add_kpi_box(slide, kx, 5.18, 2.93, 1.68, val, lbl, det, accent=col)
        kx += 3.10

    _add_textbox(
        slide,
        0.55,
        7.04,
        12.2,
        0.30,
        text="Dancing Fish Granola Co. — Berry Crunch (480 g -> 600 g)  |  Slide 1 of 10",
        font_size=8.5,
        color=SLATE_MID,
        align=PP_ALIGN.RIGHT,
    )

    _set_speaker_notes(
        slide,
        "Delivery cue: Open to the whole room before splitting technical and business detail.\n\n"
        "Whenever a consumer brand updates a pack's weight, recipe, or tagline, the brand manager gets an informal "
        "email from product and has to turn it into airtight instructions for an external design agency. Getting that "
        "handoff wrong causes print recalls, retail rejections, and weeks of rework. We built the Packaging Artwork "
        "Revision Brief Assistant — an AI workflow that reads the current artwork and the email, catches hidden "
        "regulatory ripple effects automatically, asks targeted questions where lab data is missing, and puts the "
        "brand manager in full sign-off control before exporting an agency-ready PDF, CSV, and Markdown brief.",
    )


def build_slide_02_business_problem(prs: Presentation) -> None:
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    _add_header_and_footer(
        slide,
        2,
        "Problem Framing",
        "The Business Problem — Hidden Risks Inside Everyday Emails",
        "Casual product emails hide cascading legal, structural, and brand dependencies across every panel of a package.",
    )

    _add_rect(slide, 0.5, 1.48, 12.33, 1.02, fill_color=AMBER_BG, border_color=AMBER, border_pt=1.0, rounded=True)
    _add_textbox(
        slide,
        0.66,
        1.53,
        12.0,
        0.24,
        text="SAMPLE PRODUCT-TEAM EMAIL (DANCING FISH BERRY CRUNCH, 480 g):",
        font_size=8.5,
        bold=True,
        color=AMBER,
    )
    _add_textbox(
        slide,
        0.66,
        1.76,
        12.0,
        0.70,
        text=(
            '"Hi team, we are moving Berry Crunch from 480 g to 600 g from the next production run. '
            "We are also simplifying the recipe: the oil is now sunflower oil only, and we are replacing the honey with date syrup. "
            'Please remove the line \'Start tapping, swishing & shaking your tail fins!\' as marketing is replacing it with '
            "'Berry good mornings start with a splash of crunch'. The new barcode is coming from the GS1 team next week, so leave that empty for now.\""
        ),
        font_size=9.2,
        italic=True,
        color=TEXT_DARK,
    )

    headers = [
        "Email Request",
        "Obvious Direct Edit",
        "Hidden Cascading Impact (Missed Manually)",
        "Business / Compliance Risk If Missed",
    ]
    rows = [
        [
            "480 g -> 600 g",
            "Update Front-of-Pack net weight.",
            "Update Back-of-Pack weight separately; recalculate servings per pack (12 -> 15 at 40 g); check imperial oz; verify pouch dieline (+25% volume).",
            "Dual-weight contradiction on shelf; misprinted serving count; mechanical artwork fails pouch fit.",
        ],
        [
            "Sunflower oil only",
            "Remove secondary oil (rapeseed) from ingredients.",
            "Verify descending ingredient weight order; invalidate Total & Saturated Fat in Nutrition Table; scan for oil claims.",
            "Outdated fat declarations and non-compliant ingredient weight ordering.",
        ],
        [
            "Honey -> Date syrup",
            "Swap sweetener wording in ingredients list.",
            "Scan whole pack for 'Sweetened with Honey' badges or bee icons; check QUID % (9%); invalidate Sugars/Calories; check Vegan badge eligibility.",
            "Severe mislabeling fine (claiming honey when absent) or illegal AI-guessed sugar figures.",
        ],
        [
            "Tagline copy swap",
            "Replace front marketing banner text.",
            "Check verbatim punctuation mismatches ('&' vs 'and', dropped '!') and character-length reflow inside fixed banner frame.",
            "Designer edits wrong line or breaks front-panel typography alignment.",
        ],
        [
            "GS1 barcode next week",
            "Leave barcode area blank.",
            "Strip old 480 g EAN/UPC digits completely; specify exact agency quiet-zone placeholder text.",
            "Retail checkout rejection if old 480 g GTIN prints on a 600 g pouch.",
        ],
    ]
    _add_styled_table(
        slide,
        left=0.5,
        top=2.66,
        width=12.33,
        height=4.18,
        headers=headers,
        rows=rows,
        col_widths=[1.75, 2.15, 4.78, 3.65],
        font_size=9.0,
        header_size=9.5,
        col_fills={3: CRIMSON_BG},
    )

    _set_speaker_notes(
        slide,
        "Delivery cue: Call out 2–3 rows in the table — do not read every cell verbatim.\n\n"
        "A packaging file isn't a flat poster; it's a multi-panel technical blueprint with cut lines, folds, and linked "
        "legal declarations. Look at this realistic email for Dancing Fish Berry Crunch: moving from 480 g to 600 g, "
        "switching to sunflower oil only, swapping honey for date syrup, updating a tagline, and holding the barcode "
        "for GS1. What the email doesn't say is that 480 g appears on both front and back panels, servings per pack "
        "jump from 12 to 15, the nutrition table is now legally invalid, a front-of-pack honey badge becomes a "
        "mislabeling violation, and a 25% weight jump may require a new pouch dieline.",
    )


def build_slide_03_why_naive_fails(prs: Presentation) -> None:
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    _add_header_and_footer(
        slide,
        3,
        "Architectural Motivation",
        "Why a Naive One-Shot AI Wrapper Fails in CPG Packaging",
        "Dropping a PDF and email into one vision prompt fails in four predictable ways — each directly solved by our architecture.",
    )

    headers = [
        "Failure Mode",
        "Naive One-Shot Multimodal Prompt",
        "Our Hybrid Verification Architecture",
    ]
    rows = [
        [
            "1. Fine-Print OCR Fidelity",
            "Compressing a full high-res packaging sheet blurs 6-point ingredients, decimal numbers, and QUID percentages (e.g., Wildflower Honey 9%).",
            "Hybrid Ingestion: Exact PyMuPDF vector text & bounding-box snapping for print PDFs; two-pass full-pack + zoomed fine-print OCR for raster PNG/JPG.",
        ],
        [
            "2. Inconsistent Ripple Recall",
            "Probabilistic prompting remembers servings math on one run and silently forgets GTIN holds, dual weights, or honey icons on the next.",
            "Deterministic CPG Engine: 8 pure-Python packaging rules (CPG_01–CPG_08) execute identically every run with unit-tested 100% recall.",
        ],
        [
            "3. Regulated Data Hallucination",
            "LLMs try to be helpful by estimating new calories, fat, or sugars after a recipe change — creating immediate recall and legal liability.",
            "Hard Regulatory Lock (CPG_05): Physically blocks nutrition estimation until the brand manager supplies lab figures or approves a TBD hold.",
        ],
        [
            "4. Zero Governance or Audit Trail",
            "Outputs a static text dump with no row-level approval, no visual location proof, and a generic unverified 'do not change' list.",
            "Dual-Interrupt HITL Governance: Row-by-row Accept/Edit/Reject, cropped visual thumbnails per row, and computed Inventory - ActiveEdits lock manifest.",
        ],
    ]
    _add_styled_table(
        slide,
        left=0.5,
        top=1.55,
        width=12.33,
        height=4.05,
        headers=headers,
        rows=rows,
        col_widths=[2.35, 4.85, 5.13],
        font_size=10.0,
        header_size=10.5,
        col_fills={1: CRIMSON_BG, 2: EMERALD_BG},
    )

    _add_rect(slide, 0.5, 5.82, 12.33, 1.00, fill_color=NAVY, rounded=True)
    _add_textbox(
        slide,
        0.72,
        5.92,
        11.9,
        0.26,
        text="CORE ARCHITECTURAL THESIS",
        font_size=9.0,
        bold=True,
        color=RGBColor(0x93, 0xC5, 0xFD),
    )
    _add_textbox(
        slide,
        0.72,
        6.18,
        11.9,
        0.54,
        text="Use multimodal LLMs where flexibility is essential (visual layout & messy human emails), pure Python where correctness is non-negotiable (math & CPG regulations), and native LangGraph interrupts where human accountability is legally required.",
        font_size=11.0,
        bold=True,
        color=WHITE,
    )

    _set_speaker_notes(
        slide,
        "Delivery cue: Look toward the engineers when framing architectural trade-offs.\n\n"
        "It's tempting to drop a PDF and an email into one vision prompt and ask for a table. That fails in production "
        "for four reasons. First, compressing a full pack blurs 6-point ingredients and percentages. Second, probabilistic "
        "prompts remember servings math on one run and forget barcode rules on the next. Third, LLMs try to be helpful "
        "by guessing new calorie or sugar figures — which is a legal liability. And fourth, a raw text dump gives the "
        "brand manager zero visual proof or approval governance. Every piece of our architecture solves one of these "
        "four failure modes.",
    )


def build_slide_04_architecture(prs: Presentation) -> None:
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    _add_header_and_footer(
        slide,
        4,
        "System Architecture",
        "End-to-End 6-Stage Stateful LangGraph Pipeline",
        "Parallel multimodal ingestion, deterministic CPG compliance rules, dual SQLite interrupts, and agency export in one clean Python repo.",
    )

    legend = [
        ("Vision / LLM Node", BLUE),
        ("Pure-Python Deterministic", EMERALD),
        ("SQLite HITL Interrupt", AMBER),
        ("Agency Export Engine", PURPLE),
    ]
    lx = 0.5
    for lbl, col in legend:
        _add_rect(slide, lx, 1.48, 0.22, 0.22, fill_color=col, rounded=True)
        _add_textbox(slide, lx + 0.26, 1.46, 2.35, 0.26, text=lbl, font_size=9, bold=True, color=SLATE_DARK)
        lx += 2.65

    _add_rect(slide, 0.5, 1.82, 12.33, 2.88, fill_color=WHITE, border_color=BORDER_GRAY, border_pt=0.9, rounded=True)

    _add_flow_node(slide, 0.68, 2.86, 0.92, 0.80, "START", "PDF/PNG\n+ Email", NAVY, NAVY)
    _add_arrow(slide, 1.66, 3.11, 0.30, 0.30)

    _add_flow_node(
        slide, 2.02, 2.02, 2.05, 1.12,
        "1. ingest_artwork", "PyMuPDF + Gemini Pro\n+ Pillow Crops (Parallel A)",
        BLUE, NAVY,
    )
    _add_flow_node(
        slide, 2.02, 3.38, 2.05, 1.12,
        "2. extract_email", "Gemini Flash + Regex\nLine Quotes (Parallel B)",
        BLUE, NAVY,
    )
    _add_arrow(slide, 4.13, 3.11, 0.30, 0.30)

    _add_flow_node(
        slide, 4.49, 2.58, 1.95, 1.36,
        "3 & 4. align_and_ripple", "Cross-Modal Diff +\n8 CPG Rules\n(Pure Python)",
        EMERALD, SLATE_DARK,
    )
    _add_arrow(slide, 6.50, 3.11, 0.30, 0.30)

    _add_flow_node(
        slide, 6.86, 2.58, 1.72, 1.36,
        "5. INTERRUPT 1", "human_qa_interrupt\nResolve Conflicts &\nMissing Lab Data",
        AMBER, SLATE_DARK,
    )
    _add_arrow(slide, 8.64, 3.11, 0.28, 0.30)

    _add_flow_node(
        slide, 8.98, 2.02, 1.85, 1.12,
        "6A. synthesize_brief", "6-Col Draft + Crops +\nDo-Not-Change Diff",
        BLUE, NAVY,
    )
    _add_arrow(slide, 9.78, 3.17, 0.24, 0.20, direction="down")
    _add_flow_node(
        slide, 8.98, 3.40, 1.85, 1.12,
        "6B. INTERRUPT 2", "hitl_brief_review\nAccept / Edit / Reject\n(Loop Until Signed)",
        AMBER, SLATE_DARK,
    )
    _add_arrow(slide, 10.89, 3.81, 0.28, 0.30)

    _add_flow_node(
        slide, 11.23, 3.30, 1.42, 1.24,
        "6C. Export", "Landscape PDF\n+ CSV + MD\n-> END",
        PURPLE, NAVY,
    )

    _add_textbox(
        slide,
        6.72,
        4.04,
        2.15,
        0.52,
        text="*Skips Interrupt 1 automatically if 0 open questions exist.",
        font_size=7.5,
        italic=True,
        color=SLATE_MID,
        align=PP_ALIGN.CENTER,
    )

    cards = [
        (
            "Why No Vector Database?",
            EMERALD,
            [
                ("Exhaustive audit beats top-k RAG:", "Packaging QA must check every element and every rule — approximate retrieval risks silently missing omitted barcodes or honey claims."),
                ("Compact structured state:", "A single SKU decomposes into ~15–40 typed ArtworkElement objects evaluated deterministically in milliseconds."),
            ],
        ),
        (
            "Strict Pydantic v2 Data Contracts",
            BLUE,
            [
                ("Zero schema drift:", "ArtworkInventory, EmailChangeIntent, OpenQuestion, RevisionBriefRow, and DoNotChangeItem enforce typed handoffs across all 6 stages."),
                ("Parallel reducer safety:", "Disjoint state keys + operator.add reducers on audit_log prevent parallel branch write collisions."),
            ],
        ),
        (
            "Single-Process SqliteSaver Durability",
            PURPLE,
            [
                ("Zero external infra needed:", "Thread checkpoints persist cleanly in storage/brief_state.sqlite with strict msgpack allowlist."),
                ("Enterprise-ready swap:", "LangGraph checkpointer interface swaps directly to PostgresSaver in one function for multi-user deployment."),
            ],
        ),
    ]
    cx = 0.5
    for title, col, bullets in cards:
        tf = _add_card(slide, cx, 4.86, 3.96, 2.02, title=title, accent_color=col, title_size=11)
        _add_bullets(tf, bullets, font_size=9.2, space_after=4, lead_color=col)
        cx += 4.185

    _set_speaker_notes(
        slide,
        "Delivery cue: Trace left-to-right quickly; save deep dives for Slides 5–7.\n\n"
        "Instead of a one-shot prompt, we engineered a 6-stage stateful LangGraph pipeline in a single clean Python repo. "
        "Stages 1 and 2 run in parallel — extracting the artwork inventory and parsing the email simultaneously. Stages "
        "3 and 4 run pure-Python conflict detection and deterministic CPG rules. Stage 5 pauses at our first "
        "human-in-the-loop interrupt for missing specs. Stage 6 synthesizes the 6-column brief, pauses at a second "
        "interrupt for row-by-row sign-off, and exports the final agency package. Notice there is no vector database "
        "here by design — packaging QA needs exhaustive rule coverage, not approximate retrieval.",
    )


def build_slide_05_ingestion(prs: Presentation) -> None:
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    _add_header_and_footer(
        slide,
        5,
        "Stages 1 & 2 — Parallel Ingestion",
        "Hybrid Artwork Perception & Atomic Email Parsing",
        "High-precision extraction engineered specifically for dense 6-point food labels and casual human emails.",
    )

    tf_left = _add_card(
        slide,
        0.5,
        1.52,
        6.02,
        5.32,
        title="Stage 1: Hybrid Artwork Ingestion (artwork_parser.py + cropper.py)",
        accent_color=BLUE,
        title_size=12,
    )
    _add_bullets(
        tf_left,
        [
            ("Vector Print PDF Path (PyMuPDF):", "Extracts embedded vector text blocks and exact normalized [0.0, 1.0] coordinates programmatically. Gemini 2.5 Pro classifies panels (front/back/side), categories, and visual icons, then _match_vector_bbox() snaps text back to true vector boxes (similarity >= 0.78) for 100% spelling & numeric fidelity."),
            ("Raster PNG / JPG Two-Pass Path:", "Pass 1 maps full-pack layout and 0–1000 bounding boxes. Pass 2 (_refine_raster_fine_print) automatically crops unscaled high-res zoom tiles over dense fine-print categories (ingredients, nutrition_table, allergens, barcode, servings) and re-transcribes verbatim."),
            ("Visual Crop Grounding (Pillow):", "Slices every bounding box with safe edge clamping (16 px padding, capped thumbnail width) into storage/crops/ PNGs and base64 strings embedded in both Streamlit and the agency PDF."),
            ("Zero-Wi-Fi Demo Resilience:", "DEMO_CACHE_MODE persists and replays verified cached_inventory.json fixtures instantly during live presentations."),
        ],
        font_size=10.0,
        space_after=8,
        lead_color=BLUE,
    )

    tf_right = _add_card(
        slide,
        6.81,
        1.52,
        6.02,
        5.32,
        title="Stage 2: Atomic Email Parsing (email_parser.py)",
        accent_color=EMERALD,
        title_size=12,
    )
    _add_bullets(
        tf_right,
        [
            ("Sentence-Level Line Numbering:", "Splits pasted single-paragraph emails on sentence boundaries ([Line 1], [Line 2]...) and normalizes curly smart quotes from Outlook/Gmail so verbatim citations always resolve cleanly."),
            ("Atomic Typed Decomposition:", "Breaks compound sentences ('oil is now sunflower oil only, and we are replacing honey with date syrup') into independent typed EmailChangeIntent objects (weight_change, oil_change, sweetener_swap, copy_change, barcode_deferred)."),
            ("Status & Provenance Tagging:", "Labels every intent as confirmed, partial_spec, or deferred_placeholder while locking exact email_quote and email_line_number provenance."),
            ("Deterministic Weight Fallback:", "Regex helpers (_extract_grams) deterministically extract grams and convert kilograms (0.6 kg -> 600.0 g) from verbatim quotes if an LLM omits numeric fields."),
            ("Concurrent State Safety:", "Runs in parallel with Stage 1 from START using disjoint state keys and additive audit_log reducers."),
        ],
        font_size=10.0,
        space_after=8,
        lead_color=EMERALD,
    )

    _set_speaker_notes(
        slide,
        "Delivery cue: Emphasize separating exact character transcription from semantic layout understanding.\n\n"
        "Getting fine print right is where most vision pipelines break. If the input is a print PDF, we extract exact "
        "vector text and coordinates programmatically using PyMuPDF, let Gemini 2.5 Pro handle semantic panel "
        "classification, and snap text elements back to the true vector bounding boxes. If the input is a raster PNG "
        "or JPG, we run a second high-resolution zoomed crop pass specifically over ingredients, nutrition tables, "
        "allergens, and barcodes. Meanwhile, our email parser splits compound sentences into atomic typed intents, "
        "normalizes smart quotes, preserves exact line numbers for provenance, and backs up weight extraction with "
        "deterministic regex.",
    )


def build_slide_06_aligner_and_rules(prs: Presentation) -> None:
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    _add_header_and_footer(
        slide,
        6,
        "Stages 3 & 4 — Deterministic Verification Core",
        "Cross-Modal Aligner & 8 Deterministic CPG Ripple Rules",
        "LLMs handle messy language and layout; pure Python enforces non-negotiable packaging math and regulations.",
    )

    tf_align = _add_card(
        slide,
        0.5,
        1.50,
        3.82,
        5.36,
        title="Stage 3: Cross-Modal Aligner",
        accent_color=CRIMSON,
        title_size=11.5,
    )
    _add_bullets(
        tf_align,
        [
            ("Artwork as Ground Truth:", "Audits every email intent against all printed occurrences across panels before any edit is drafted."),
            ("Multi-Panel Discovery:", "Links weight changes to BOTH Front (480 g e) and Back (Net Weight: 480 g) panels automatically."),
            ("ALIGN_WEIGHT_CONFLICT:", "Halts if email cites wrong current weight (e.g., 500 g vs printed 480 g)."),
            ("ALIGN_OIL_CONFLICT:", "Flags if pack already uses only target oil or lacks the cited oil."),
            ("ALIGN_SWEETENER_CONFLICT:", "Flags if cited sweetener (e.g., maple syrup) is absent from printed ingredients."),
            ("ALIGN_COPY_MISMATCH:", "Fuzzy match (>=65%) catches '&' vs 'and' or missing '!' quotes so agencies never hunt for wrong copy."),
        ],
        font_size=9.3,
        space_after=6,
        lead_color=CRIMSON,
    )

    headers = ["Rule ID", "Trigger", "Deterministic Python Check", "Compliance / Agency Error Prevented"]
    rows = [
        ["CPG_01_WEIGHT_MULTI", "weight_change", "Tracks all net_weight panels; converts imperial oz/lb (g / 28.3495).", "Updating grams while leaving old back-panel or oz weight."],
        ["CPG_02_SERVINGS_MATH", "weight_change", "Computes new_g / serving_g (600/40 = 15) or flags fractional rounding.", "Printing 12 servings on a 600 g pouch."],
        ["CPG_03_PACK_DIELINE", "Weight shift >= 15%", "Flags fill-weight delta (+25% on 480 -> 600 g) for gusset/dieline check.", "Releasing edits onto an undersized pouch dieline."],
        ["CPG_04_GTIN_HOLD", "weight OR barcode", "Strips old barcode; elevates to Conflict if weight email omitted GS1.", "Printing a 600 g pouch with old 480 g retail GTIN."],
        ["CPG_05_NUTRITION_LOCK", "Any recipe swap", "Invalidates Fat/Carbs/Sugars/Energy; hard refusal to guess lab numbers.", "Illegal AI-hallucinated Nutrition Facts values."],
        ["CPG_06_ING_ORDER", "oil OR sweetener", "Detects QUID % (Honey 9%), checks descending weight order & allergen oils.", "Dropping mandatory QUID % or outdated allergen text."],
        ["CPG_07_VEGAN_HONEY", "Removing honey", "Scans whole pack for honey/bee claims; checks dairy/egg before Vegan prompt.", "Leaving honey claim on date-syrup pack or false Vegan claim."],
        ["CPG_08_COPY_FIT", "copy_change", "Flags dropped terminal punctuation (!) and >= 20% character-length shift.", "Unexpected punctuation loss or banner text overflow."],
    ]
    _add_styled_table(
        slide,
        left=4.48,
        top=1.50,
        width=8.35,
        height=5.36,
        headers=headers,
        rows=rows,
        col_widths=[1.85, 1.32, 2.78, 2.40],
        header_fill=SLATE_DARK,
        font_size=8.4,
        header_size=8.8,
    )

    _set_speaker_notes(
        slide,
        "Delivery cue: Emphasize the core engineering thesis — LLMs for perception, pure Python for compliance.\n\n"
        "This is the heart of the system. First, our cross-modal aligner treats the artwork as ground truth — flagging "
        "if the email cites the wrong current weight, names an oil that isn't on the pack, or misquotes a tagline. "
        "Next, eight deterministic Python rules — CPG_01 through CPG_08 — run every single time with 100% repeatability. "
        "They handle servings math, flag dieline shifts at 15% or more, enforce a GTIN hold even if the email forgets "
        "barcodes, hard-lock the nutrition table so the AI never guesses lab values, check honey QUID percentages, "
        "scan the whole pack for honey claims and vegan eligibility, and flag banner copy length shifts.",
    )


def build_slide_07_hitl_governance(prs: Presentation) -> None:
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    _add_header_and_footer(
        slide,
        7,
        "Stages 5 & 6 — Human-in-the-Loop Governance",
        "Dual-Interrupt HITL Checkpoints & Crash-Safe State Recovery",
        "Humans stay firmly in control at every regulatory decision point — backed by persistent SQLite thread checkpoints.",
    )

    tf_g1 = _add_card(
        slide,
        0.5,
        1.52,
        6.00,
        2.95,
        title="Gate 1 — Interrupt 1: Brand Manager Q&A (human_qa_interrupt)",
        accent_color=AMBER,
        fill_color=WHITE,
        title_size=11.5,
    )
    _add_bullets(
        tf_g1,
        [
            ("Side-by-side evidence cards:", "Groups conflicts and missing regulated specs by topic, showing exact Current Artwork Evidence right beside the Product Team Email quote."),
            ("Fast guided resolution:", "One-click suggested options plus custom overrides (e.g., pasting final lab nutrition values or choosing a TBD hold)."),
            ("Smart conditional bypass:", "Automatically skips Interrupt 1 when an email produces zero conflicts or missing specs (verified in unit tests)."),
            ("Provenance capture:", "Every submitted decision is tagged as User Answer (Q#) and fed into Stage 6A synthesis."),
        ],
        font_size=9.7,
        space_after=5,
        lead_color=AMBER,
    )

    tf_g2 = _add_card(
        slide,
        6.83,
        1.52,
        6.00,
        2.95,
        title="Gate 2 — Interrupt 2: Row-by-Row Review (hitl_brief_review)",
        accent_color=BLUE,
        fill_color=WHITE,
        title_size=11.5,
    )
    _add_bullets(
        tf_g2,
        [
            ("Visual thumbnail inspection:", "Displays cropped artwork thumbnails directly next to every proposed change row alongside risk badges (Regulatory High, Brand Medium, Copy Low)."),
            ("Three governance actions:", "Accept as-is, Edit inline (refine wording, panel location, or typography note), or Reject."),
            ("Reject -> Do-Not-Change sync:", "Rejecting a row removes it from active agency edits and automatically appends it to the Do-Not-Change manifest with reviewer rationale."),
            ("Zero unreviewed leaks:", "Finalization stays locked until zero rows remain pending and finalize_now=True."),
        ],
        font_size=9.7,
        space_after=5,
        lead_color=BLUE,
    )

    guarantees = [
        (
            "Replay-Safe interrupt() Design",
            EMERALD,
            [
                ("Zero duplicate side effects:", "Neither interrupt node performs LLM calls or disk writes before calling interrupt(), making LangGraph node replay on Command(resume=...) 100% idempotent."),
            ],
        ),
        (
            "Conditional Loop Gate (No while Loop)",
            PURPLE,
            [
                ("Safe multi-turn review:", "route_after_review routes cleanly back to hitl_brief_review when saving partial progress, letting brand managers iterate across sessions safely."),
            ],
        ),
        (
            "Cold-Restart SQLite Recovery",
            NAVY,
            [
                ("Strict msgpack serialization:", "JsonPlusSerializer registers all Pydantic models in ALLOWED_MSGPACK_MODULES under LANGGRAPH_STRICT_MSGPACK=true. Reload any thread_id in the sidebar after a crash or refresh."),
            ],
        ),
    ]
    gx = 0.5
    for title, col, bullets in guarantees:
        tf = _add_card(slide, gx, 4.70, 3.96, 2.16, title=title, accent_color=col, title_size=10.8)
        _add_bullets(tf, bullets, font_size=9.3, space_after=4, lead_color=col)
        gx += 4.185

    _set_speaker_notes(
        slide,
        "Delivery cue: Connect directly to risk governance for the team lead and checkpoint mechanics for architects.\n\n"
        "AI should surface risks, never approve print plates autonomously. Our workflow uses two native LangGraph "
        "interrupt() checkpoints persisted in SQLite. At Interrupt 1, the brand manager resolves only genuine conflicts "
        "and missing lab specs — with artwork evidence shown right next to the email quote. At Interrupt 2, they review "
        "every proposed row and click Accept, Edit inline, or Reject. Critically, rejecting a row removes it from the "
        "active brief and automatically appends it to the Do-Not-Change manifest with their rationale. Because state "
        "persists after every step, closing the browser or restarting the server never loses progress.",
    )


def build_slide_08_deliverables(prs: Presentation) -> None:
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    _add_header_and_footer(
        slide,
        8,
        "Stage 6C — Agency Handoff Package",
        "Agency Deliverables & Grounded 'Do Not Change' Manifest",
        "Zero-ambiguity handoff files formatted for both external design studios and automated enterprise workflow tools.",
    )

    deliverables = [
        ("Landscape A4 PDF (ReportLab)", CRIMSON, "Executive KPI strip, exact 6-column table with embedded cropped visual thumbnails inside Location, XML-safe text, and amber reviewer exclusions."),
        ("Exact 6-Column CSV", EMERALD, "Strict UTF-8 schema (Element, Current value, New value, Location, Reason, Source) for direct import into Jira, Asana, or Esko WebCenter."),
        ("Structured Markdown Brief", BLUE, "Clean pipe-escaped tables and locked manifest ready to paste directly into agency emails, Slack threads, or Confluence audit logs."),
    ]
    dx = 0.5
    for title, col, desc in deliverables:
        _add_rect(slide, dx, 1.48, 3.96, 1.15, fill_color=WHITE, border_color=BORDER_GRAY, border_pt=0.9, rounded=True)
        _add_rect(slide, dx, 1.48, 0.10, 1.15, fill_color=col)
        _add_textbox(slide, dx + 0.18, 1.54, 3.68, 0.28, text=title, font_size=10.8, bold=True, color=col)
        _add_textbox(slide, dx + 0.18, 1.82, 3.68, 0.76, text=desc, font_size=8.7, color=TEXT_DARK)
        dx += 4.185

    headers = [
        "Element",
        "Current value on artwork",
        "New value",
        "Location on artwork (+ Crop)",
        "Reason for change",
        "Source",
    ]
    rows = [
        [
            "Net Weight (Front)",
            "480 g e",
            "600 g e",
            "Front panel, bottom-left [cropped thumbnail]",
            "Pack net weight upsize (480 g -> 600 g).",
            'Email (Line 1): "moving Berry Crunch from 480 g to 600 g"',
        ],
        [
            "Net Weight (Back)",
            "Net Weight: 480 g",
            "Net Weight: 600 g",
            "Back panel, bottom-right [cropped thumbnail]",
            "Keep back weight aligned with front (CPG_01).",
            'Email (Line 1): "moving Berry Crunch from 480 g to 600 g"',
        ],
        [
            "Servings Per Pack",
            "12 servings per pack (40 g)",
            "15 servings per pack (keep 40 g serving)",
            "Back panel, top of Nutrition [cropped thumbnail]",
            "Recalculated via CPG_02 (600 / 40 = 15).",
            "User Answer (Q1): Confirm 15 servings",
        ],
        [
            "Nutrition Table",
            "Energy 452 kcal | Fat 17.4 g | Sugars 14.8 g",
            "HOLD — Pending Lab Analysis (do not print old values)",
            "Back panel, right column [cropped thumbnail]",
            "Recipe swap invalidates lab figures (CPG_05).",
            "User Answer (Q4): Hold table pending lab report",
        ],
        [
            "Barcode (EAN-13)",
            "5060123456789",
            "Remove old barcode; white box 'HOLD — Insert GS1 Barcode'",
            "Back panel, bottom-left quiet zone [cropped thumbnail]",
            "Weight change requires new GS1 GTIN (CPG_04).",
            "Email (Line 4) | User Answer (Q3)",
        ],
    ]
    _add_styled_table(
        slide,
        left=0.5,
        top=2.78,
        width=12.33,
        height=2.82,
        headers=headers,
        rows=rows,
        col_widths=[1.48, 2.05, 2.45, 2.15, 2.10, 2.10],
        font_size=8.2,
        header_size=8.6,
    )

    _add_rect(slide, 0.5, 5.74, 12.33, 1.12, fill_color=AMBER_BG, border_color=AMBER, border_pt=1.0, rounded=True)
    _add_textbox(
        slide,
        0.68,
        5.82,
        11.95,
        0.26,
        text="GROUNDED 'ELEMENTS THE DESIGNER MUST NOT CHANGE' MANIFEST (COMPUTED: ArtworkInventory - ActiveEdits)",
        font_size=9.5,
        bold=True,
        color=AMBER,
    )
    _add_textbox(
        slide,
        0.68,
        6.10,
        11.95,
        0.68,
        text=(
            "• Untouched Pack Elements: Automatically locks Dancing Fish Granola Co. Logo, Storage Instructions, Recycling marks, and unchanged ingredients.\n"
            "• Explicit Reviewer Exclusions (Amber-Highlighted in UI & PDF): Any Q&A opt-out or Interrupt 2 rejection (e.g., 'Keep Suitable for Vegetarians — "
            "deferring Vegan claim pending cross-contamination sign-off') is preserved with full audit rationale."
        ),
        font_size=9.2,
        color=TEXT_DARK,
    )

    _set_speaker_notes(
        slide,
        "Delivery cue: Highlight the visual thumbnails inside the Location column and the computed lock list.\n\n"
        "When the brand manager clicks Finalize, we generate three synchronized deliverables: a landscape ReportLab PDF, "
        "an exact 6-column CSV ready for Jira or Esko WebCenter, and a clean Markdown brief. Two details agencies love: "
        "first, every row in the PDF embeds a cropped thumbnail of that exact spot on the artwork inside the Location "
        "column so designers never hunt across panels. Second, the Do-Not-Change list is never hardcoded — it's "
        "computed deterministically as the full Artwork Inventory minus active edits, with explicit reviewer rejections "
        "highlighted in amber.",
    )


def build_slide_09_testing_and_stress(prs: Presentation) -> None:
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    _add_header_and_footer(
        slide,
        9,
        "Quality Assurance & Generalizability",
        "Verification, Stress Testing & Engineering Quality",
        "Proved reliable across 27 automated offline tests and hostile edge-case emails — not just a happy-path demo.",
    )

    headers = ["Test Module", "Tests", "Engineering Behaviours Verified Offline"]
    rows = [
        [
            "tests/test_ingestion.py",
            "10",
            "PyMuPDF PDF & Pillow PNG rendering, padded/clamped crops, base64 integrity, PDF vector bbox snapping, raster fine-print zoom pass, DEMO_CACHE_MODE, smart-quote line numbers, and gram/kg regex fallbacks.",
        ],
        [
            "tests/test_cpg_rules.py",
            "7",
            "All 8 rules (CPG_01–CPG_08), hidden GS1 conflict on omitted barcode, imperial oz conversion, fractional servings rounding, dairy non-vegan guard, aligner mismatches, and automatic LangGraph wiring.",
        ],
        [
            "tests/test_graph_hitl.py",
            "5",
            "Interrupt 1 Q&A pause/resume, multi-turn Interrupt 2 loop protection, Accept/Edit/Reject governance, Reject -> Do-Not-Change sync, 3-process cold-restart SQLite recovery, and 0-question Q&A bypass.",
        ],
        [
            "tests/test_exporter.py",
            "5",
            "Exact 6-column CSV contract, Markdown pipe escaping, Landscape A4 PDF geometry, embedded crop_b64 & crop_path image XObjects, proportional thumbnail scaling, corrupt-image fallback, and XML escaping.",
        ],
        [
            "TOTAL SUITE",
            "27",
            "100% passing offline in ~1.5 seconds with $0.00 LLM API spend.",
        ],
    ]
    _add_styled_table(
        slide,
        left=0.5,
        top=1.52,
        width=7.15,
        height=4.05,
        headers=headers,
        rows=rows,
        col_widths=[2.05, 0.70, 4.40],
        font_size=8.6,
        header_size=9.2,
    )

    _add_kpi_box(slide, 0.50, 5.74, 2.28, 1.12, "27 / 27", "Pytest Passing", "Zero flaky mocks; real PDFs & SQLite.", EMERALD)
    _add_kpi_box(slide, 2.93, 5.74, 2.28, 1.12, "~1.5 sec", "Full Suite Speed", "Fast regression check on every edit.", BLUE)
    _add_kpi_box(slide, 5.36, 5.74, 2.29, 1.12, "$0.00", "CI API Spend", "Runs completely offline in tmp_path.", PURPLE)

    tf_s1 = _add_card(
        slide,
        7.88,
        1.52,
        4.95,
        2.55,
        title="Stress Test 1: Conflicting Premises (UI Preset)",
        accent_color=CRIMSON,
        fill_color=WHITE,
        title_size=11.0,
    )
    _add_bullets(
        tf_s1,
        [
            ("Hostile email input:", "PM writes from memory citing wrong current weight (500 g vs printed 480 g), nonexistent palm oil & maple syrup, and misquoted copy ('and' vs '&', dropped '!')."),
            ("Rules triggered automatically:", "ALIGN_WEIGHT_CONFLICT, ALIGN_SWEETENER_CONFLICT, ALIGN_COPY_MISMATCH, plus fractional 16.25 servings rounding."),
            ("Result:", "System halts and exposes every contradiction side-by-side instead of forwarding broken instructions."),
        ],
        font_size=9.2,
        space_after=5,
        lead_color=CRIMSON,
    )

    tf_s2 = _add_card(
        slide,
        7.88,
        4.26,
        4.95,
        2.60,
        title="Stress Test 2: Omitted GS1 Barcode (UI Preset)",
        accent_color=AMBER,
        fill_color=WHITE,
        title_size=11.0,
    )
    _add_bullets(
        tf_s2,
        [
            ("Hostile email input:", "PM treats a 480 g -> 580 g upsize + oil/honey reformulation as a 'super quick artwork tweak' and completely omits any mention of a new barcode."),
            ("Rules triggered automatically:", "Elevates CPG_04_GTIN_HOLD to a red regulatory Conflict, flags fractional 14.50 servings, +20.8% dieline shift, nutrition lock, and honey/vegan checks."),
            ("Result:", "Prevents shipping a 580 g pouch carrying a 480 g retail GTIN."),
        ],
        font_size=9.2,
        space_after=5,
        lead_color=AMBER,
    )

    _set_speaker_notes(
        slide,
        "Delivery cue: Mention the 1.5-second zero-API test runtime to signal engineering maturity.\n\n"
        "We didn't just test the happy path. The repository ships with 27 automated offline pytest tests covering PDF "
        "and PNG cropping, vector snapping, all 8 CPG rules, multi-turn interrupt loops, three-process cold-restart "
        "SQLite recovery, and ReportLab XML escaping — all running in about 1.5 seconds with zero API spend. We also "
        "built two hostile stress-test emails directly into the UI dropdown: one full of conflicting weights, wrong "
        "ingredients, and misquoted copy, and another that changes weight from 480 g to 580 g while completely "
        "forgetting to mention a new barcode.",
    )


def build_slide_10_impact_and_roadmap(prs: Presentation) -> None:
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    _add_header_and_footer(
        slide,
        10,
        "Business Impact & Next Steps",
        "Operational ROI, Production Roadmap & Live Demo Flow",
        "Ready to demo today — with a low-friction architectural path from hackathon prototype to enterprise packaging ops.",
    )

    _add_kpi_box(
        slide, 0.50, 1.48, 3.96, 1.15,
        "2-4 hrs -> <5 min", "Brief Turnaround Time",
        "~90% reduction in brand-manager cross-panel auditing per SKU.",
        EMERALD,
    )
    _add_kpi_box(
        slide, 4.685, 1.48, 3.96, 1.15,
        "Top 4 Recall Risks", "Compliance Guardrails",
        "Catches dual weights, stale servings, missing GTINs & honey claims.",
        CRIMSON,
    )
    _add_kpi_box(
        slide, 8.87, 1.48, 3.96, 1.15,
        "100% Auditable", "Governance Trail",
        "Email lines, user answers, reviewer edits & SQLite thread logs.",
        BLUE,
    )

    tf_road = _add_card(
        slide,
        0.50,
        2.82,
        6.10,
        4.04,
        title="Production Roadmap (Post-Hackathon)",
        accent_color=NAVY,
        title_size=11.8,
    )
    _add_bullets(
        tf_road,
        [
            ("Phase 1 — Internal Pilot (Weeks 1–3):", "Swap SqliteSaver for managed PostgreSQL (PostgresSaver); move crops/PDFs to encrypted S3/GCS; add SSO; expose graph behind FastAPI async workers for a 10–15 SKU brand pilot."),
            ("Phase 2 — Enterprise Connectors (Weeks 4–8):", "Wire CSV/PDF deliverables directly into Esko WebCenter / DAM and PLM master product specs; externalize FSSAI, FDA, and EU FIC rule thresholds into declarative YAML registries."),
            ("Phase 3 — Closed-Loop Launch Readiness (Q2):", "Pair our extraction backbone with automated Launch-Readiness Verification on returned agency PDFs (vector font height in mm, claim-vs-nutrition math, mandatory veg/allergen marks) + batch multi-SKU runs."),
        ],
        font_size=9.8,
        space_after=9,
        lead_color=NAVY,
    )

    tf_demo = _add_card(
        slide,
        6.83,
        2.82,
        6.00,
        4.04,
        title="Live Demo Walkthrough (3 Minutes)",
        accent_color=PURPLE,
        fill_color=WHITE,
        title_size=11.8,
    )
    _add_bullets(
        tf_demo,
        [
            ("0:00 – 0:40 | Upload & Presets:", "Select Default Berry Crunch, inspect side-by-side artwork preview + extracted pack ground truth, click Analyze."),
            ("0:40 – 1:30 | Interrupt 1 (CPG Ripples):", "Show 12 -> 15 servings math, locked Nutrition Table (no hallucination), Front Honey conflict & Vegan eligibility check."),
            ("1:30 – 2:15 | Interrupt 2 (HITL Governance):", "Inspect cropped thumbnails, Edit one row inline, Reject one row -> watch it lock in amber under Do Not Change."),
            ("2:15 – 2:45 | Agency PDF Export:", "Click Approve & Finalize -> open Landscape ReportLab PDF with embedded crops and Do-Not-Change manifest."),
            ("2:45 – 3:00 | Stress Test 2 (Omitted GS1):", "Switch preset to Omitted GS1 Barcode -> show CPG_04_GTIN_HOLD firing as a red regulatory conflict live."),
        ],
        font_size=9.6,
        space_after=7,
        lead_color=PURPLE,
    )

    _set_speaker_notes(
        slide,
        "Delivery cue: Close the slides cleanly and transition straight into your open Streamlit browser tab.\n\n"
        "Operationally, this compresses brief prep from two to four hours per SKU — plus days of agency back-and-forth — "
        "down to under five minutes while eliminating the four most expensive print-recall triggers. Post-hackathon, the "
        "exact same extraction backbone plugs straight into a launch-readiness compliance checker for FSSAI and FDA "
        "rules, swaps SQLite for PostgreSQL, and connects to DAM systems like Esko WebCenter. Let's switch to the live "
        "app and walk through Berry Crunch plus our omitted-barcode stress test in three minutes.",
    )


# ---------------------------------------------------------------------------
# Entry Point
# ---------------------------------------------------------------------------


def generate_deck(output_path: Path) -> Path:
    prs = Presentation()
    prs.slide_width = SLIDE_W
    prs.slide_height = SLIDE_H

    build_slide_01_executive_summary(prs)
    build_slide_02_business_problem(prs)
    build_slide_03_why_naive_fails(prs)
    build_slide_04_architecture(prs)
    build_slide_05_ingestion(prs)
    build_slide_06_aligner_and_rules(prs)
    build_slide_07_hitl_governance(prs)
    build_slide_08_deliverables(prs)
    build_slide_09_testing_and_stress(prs)
    build_slide_10_impact_and_roadmap(prs)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(output_path))
    return output_path


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate the styled 10-slide Packaging Artwork Revision Brief PowerPoint deck."
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("storage/exports/Packaging_Artwork_Revision_Brief_Deck.pptx"),
        help="Target output path for the generated .pptx file.",
    )
    args = parser.parse_args()

    out = generate_deck(args.output)
    print(f"Successfully generated 10-slide deck with speaker notes: {out.resolve()}")


if __name__ == "__main__":
    main()