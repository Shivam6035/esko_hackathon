

from __future__ import annotations

import sys
import uuid
from pathlib import Path
from typing import Any

# Ensure project root is importable when running `streamlit run app/streamlit_app.py`
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

# import os
# import streamlit as st

# try:
#     for _k, _v in st.secrets.items():
#         if isinstance(_v, str) and _k not in os.environ:
#             os.environ[_k] = _v
# except Exception:
#     pass

import os
import streamlit as st

def _sync_streamlit_secrets() -> list[str]:
    found_keys: list[str] = []
    try:
        for _k, _v in st.secrets.items():
            if isinstance(_v, str):
                found_keys.append(_k)
                if _v.strip():
                    os.environ[_k] = _v.strip()
            elif hasattr(_v, "items"):
                for _nk, _nv in _v.items():
                    if isinstance(_nv, str):
                        found_keys.append(f"{_k}.{_nk}")
                        if _nv.strip():
                            os.environ[_nk] = _nv.strip()
    except Exception:
        pass
    return found_keys

_SYNCED_SECRET_KEYS = _sync_streamlit_secrets()
from PIL import Image, ImageDraw

from app.components.artwork_viewer import render_artwork_viewer
from app.components.locked_panel import render_locked_panel
from app.components.qa_panel import render_qa_panel
from app.components.review_table import build_six_column_dataframe, render_review_table
from src.config import settings
from src.graph.workflow import (
    extract_interrupt_payload,
    get_brief_graph,
    resume_brief_run,
    start_brief_run,
    thread_config,
)
from src.ingestion.cropper import crop_inventory_elements
from src.schemas import (
    ArtworkElement,
    ArtworkInventory,
    BoundingBox,
    EmailChangeIntent,
)

st.set_page_config(
    page_title="Packaging Artwork Revision Brief Assistant",
    page_icon="📦",
    layout="wide",
)

# ---------------------------------------------------------------------------
# Email Presets (Reads Disk Files First, Falls Back to Built-In Strings)
# ---------------------------------------------------------------------------

_FALLBACK_EMAILS: dict[str, str] = {
    "default": (
        "Hi team, we are moving Berry Crunch from 480 g to 600 g from the next production run. "
        "We are also simplifying the recipe: the oil is now sunflower oil only, and we are replacing the honey with date syrup. "
        'Please remove the line "Start tapping, swishing & shaking your tail fins!" as marketing is replacing it with new copy '
        '"Berry good mornings start with a splash of crunch". '
        "The new barcode is coming from the GS1 team next week, so leave that empty for now."
    ),
    "stress_01": (
        "Hi team, we are upsizing Berry Crunch from 500 g to 650 g for the next retail run. "
        "We are also cleaning up the recipe: remove the palm oil so the oil is now sunflower oil only, "
        "and replace the maple syrup with date syrup. "
        'Please delete the tagline "Start tapping, swishing and shaking your tail fins" and replace it with '
        '"Berry good mornings start with a splash of crunch". '
        "The GS1 team will send the new barcode next Friday, so keep that space blank for now."
    ),
    "stress_02": (
        "Hi team, quick update for the upcoming retail promo run of Berry Crunch: we are moving the pack "
        "from 480 g to 580 g to fit the new shelf display, and simplifying the recipe so the oil is sunflower oil only "
        "and we are replacing the honey with date syrup. Leave the rest of the pack layout and copy as-is — "
        "this should be a super quick artwork tweak!"
    ),
}


def _read_text_or_fallback(path: Path, fallback_key: str) -> str:
    if path.exists() and path.is_file():
        content = path.read_text(encoding="utf-8").strip()
        if content:
            return content
    return _FALLBACK_EMAILS[fallback_key]


def _load_email_presets() -> dict[str, dict[str, str]]:
    """Return ordered demo presets mapping display labels to key, text, and trap summary."""
    return {
        "Default Berry Crunch (480 g -> 600 g)": {
            "key": "default",
            "text": _read_text_or_fallback(
                settings.sample_inputs_dir / "product_email.txt", "default"
            ),
            "caption": (
                "Standard hackathon brief: 480 g -> 600 g (12 -> 15 servings), sunflower oil only, "
                "honey -> date syrup (QUID + Vegan + Honey claim scan), copy swap, and GS1 barcode hold."
            ),
        },
        "Stress Test 1: Conflicting Premises (500 g, Palm Oil, Maple Syrup)": {
            "key": "stress_01",
            "text": _read_text_or_fallback(
                settings.stress_tests_dir / "stress_01_conflicting_premises.txt", "stress_01"
            ),
            "caption": (
                "Triggers ALIGN_WEIGHT_CONFLICT (500 g vs 480 g), ALIGN_SWEETENER_CONFLICT (maple syrup missing), "
                "ALIGN_COPY_MISMATCH ('and' vs '&', missing '!'), and fractional servings (16.25)."
            ),
        },
        "Stress Test 2: Omitted GS1 Barcode (480 g -> 580 g)": {
            "key": "stress_02",
            "text": _read_text_or_fallback(
                settings.stress_tests_dir / "stress_02_omitted_gtin_and_ripples.txt", "stress_02"
            ),
            "caption": (
                "Escalates CPG_04_GTIN_HOLD as a regulatory conflict because email omits new barcode on a weight change, "
                "plus fractional servings (14.50), dieline (+20.8%), nutrition lock, and honey/vegan ripples."
            ),
        },
    }


def _on_email_preset_change() -> None:
    """Sync the editable email text area immediately when the preset dropdown changes."""
    presets = _load_email_presets()
    selected = st.session_state.get("email_preset_selector")
    if selected in presets:
        st.session_state["email_text_input"] = presets[selected]["text"]


# ---------------------------------------------------------------------------
# Cached Graph & Persistence Helpers
# ---------------------------------------------------------------------------


@st.cache_resource(show_spinner=False)
def load_compiled_graph():
    """Keep a single SqliteSaver-backed LangGraph instance across Streamlit reruns."""
    return get_brief_graph()


def _discover_sample_artwork() -> Path | None:
    supported = {".pdf", ".png", ".jpg", ".jpeg", ".webp"}
    if not settings.sample_inputs_dir.exists():
        return None
    for f in sorted(settings.sample_inputs_dir.iterdir()):
        if f.is_file() and f.suffix.lower() in supported:
            return f
    return None


def _save_uploaded_artwork(uploaded_file, thread_id: str) -> Path:
    upload_dir = settings.storage_dir / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    safe_name = Path(uploaded_file.name).name
    target = upload_dir / f"{thread_id}_{safe_name}"
    target.write_bytes(uploaded_file.getvalue())
    return target


def _create_offline_demo_pack_image(target_path: Path) -> Path:
    """
    Generate a crisp visual 2-panel Berry Crunch 480 g mockup PNG so Offline Demo Mode
    displays real cropped element thumbnails in both the Streamlit UI and ReportLab PDF.
    """
    target_path.parent.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGB", (1400, 900), color=(250, 247, 240))
    draw = ImageDraw.Draw(img)

    # Front Panel (Left) & Back Panel (Right)
    draw.rectangle([30, 30, 680, 870], fill=(242, 234, 218), outline=(16, 42, 67), width=4)
    draw.rectangle([720, 30, 1370, 870], fill=(255, 255, 255), outline=(16, 42, 67), width=4)

    # Panel headers
    draw.rectangle([50, 50, 660, 130], fill=(16, 42, 67))
    draw.text((80, 80), "DANCING FISH GRANOLA CO. — BERRY CRUNCH (FRONT PANEL)", fill=(255, 255, 255))
    draw.rectangle([740, 50, 1350, 110], fill=(36, 59, 83))
    draw.text((770, 72), "BERRY CRUNCH — BACK OF PACK (NUTRITION & INGREDIENTS)", fill=(255, 255, 255))

    # Front elements
    draw.rectangle([470, 150, 650, 220], fill=(220, 252, 231), outline=(21, 128, 61), width=2)
    draw.text((488, 178), "Suitable for Vegetarians", fill=(21, 128, 61))

    draw.rectangle([70, 280, 640, 370], fill=(254, 243, 199), outline=(180, 83, 9), width=2)
    draw.text((90, 315), "Start tapping, swishing & shaking your tail fins!", fill=(120, 53, 15))

    draw.rectangle([360, 410, 650, 495], fill=(254, 249, 195), outline=(202, 138, 4), width=2)
    draw.text((380, 442), "Sweetened with Wildflower Honey", fill=(133, 77, 14))

    draw.rectangle([65, 740, 260, 835], fill=(219, 234, 254), outline=(29, 78, 216), width=3)
    draw.text((115, 778), "480 g e", fill=(30, 58, 138))

    # Back elements
    draw.rectangle([750, 140, 1340, 215], fill=(241, 245, 249), outline=(71, 85, 105), width=2)
    draw.text((770, 170), "12 servings per pack  (Serving size: 40 g)", fill=(15, 23, 42))

    draw.rectangle([750, 240, 1340, 430], fill=(248, 250, 252), outline=(100, 116, 139), width=2)
    draw.text((770, 265), "INGREDIENTS:", fill=(15, 23, 42))
    draw.text((770, 295), "Rolled Oats (54%), Rapeseed & Sunflower Oil,", fill=(30, 41, 59))
    draw.text((770, 325), "Wildflower Honey (9%), Freeze-Dried Berries (8%),", fill=(30, 41, 59))
    draw.text((770, 355), "Pumpkin Seeds, Sea Salt.", fill=(30, 41, 59))

    draw.rectangle([750, 455, 1340, 620], fill=(248, 250, 252), outline=(100, 116, 139), width=2)
    draw.text((770, 478), "NUTRITION INFORMATION (per 100 g):", fill=(15, 23, 42))
    draw.text((770, 510), "Energy: 452 kcal  |  Fat: 17.4 g  |  Sat Fat: 2.1 g", fill=(30, 41, 59))
    draw.text((770, 540), "Carbs: 58.2 g  |  Sugars: 14.8 g  |  Protein: 11.2 g", fill=(30, 41, 59))

    draw.rectangle([750, 650, 1030, 775], fill=(255, 255, 255), outline=(15, 23, 42), width=2)
    for x in range(775, 1005, 8):
        w = 4 if (x // 8) % 3 == 0 else 2
        draw.rectangle([x, 668, x + w, 740], fill=(15, 23, 42))
    draw.text((825, 748), "5 060123 456789", fill=(15, 23, 42))

    draw.rectangle([1080, 680, 1340, 775], fill=(219, 234, 254), outline=(29, 78, 216), width=3)
    draw.text((1115, 720), "Net Weight: 480 g", fill=(30, 58, 138))

    draw.rectangle([750, 795, 1340, 850], fill=(241, 245, 249), outline=(148, 163, 184), width=1)
    draw.text((770, 816), "Store in a cool, dry place. Reseal pouch after opening.", fill=(51, 65, 85))

    img.save(target_path, format="PNG")
    return target_path


def _build_offline_demo_intents(preset_key: str) -> list[EmailChangeIntent]:
    """Return preset-matched atomic intents so all 3 demo scenarios work offline."""
    if preset_key == "stress_01":
        return [
            EmailChangeIntent(
                intent_id="intent_01",
                change_type="weight_change",
                summary="Upsize pack net weight from 500 g to 650 g.",
                old_value_mentioned="500 g",
                new_value_mentioned="650 g",
                numeric_old_g=500.0,
                numeric_new_g=650.0,
                status="confirmed",
                email_quote="Hi team, we are upsizing Berry Crunch from 500 g to 650 g for the next retail run.",
                email_line_number=1,
            ),
            EmailChangeIntent(
                intent_id="intent_02",
                change_type="oil_change",
                summary="Remove palm oil so oil is sunflower oil only.",
                old_value_mentioned="palm oil",
                new_value_mentioned="sunflower oil only",
                status="partial_spec",
                email_quote="We are also cleaning up the recipe: remove the palm oil so the oil is now sunflower oil only, and replace the maple syrup with date syrup.",
                email_line_number=2,
            ),
            EmailChangeIntent(
                intent_id="intent_03",
                change_type="sweetener_swap",
                summary="Replace maple syrup with date syrup.",
                old_value_mentioned="maple syrup",
                new_value_mentioned="date syrup",
                status="partial_spec",
                email_quote="We are also cleaning up the recipe: remove the palm oil so the oil is now sunflower oil only, and replace the maple syrup with date syrup.",
                email_line_number=2,
            ),
            EmailChangeIntent(
                intent_id="intent_04",
                change_type="copy_change",
                summary="Replace front marketing tagline.",
                old_value_mentioned="Start tapping, swishing and shaking your tail fins",
                new_value_mentioned="Berry good mornings start with a splash of crunch",
                status="confirmed",
                email_quote='Please delete the tagline "Start tapping, swishing and shaking your tail fins" and replace it with "Berry good mornings start with a splash of crunch".',
                email_line_number=3,
            ),
            EmailChangeIntent(
                intent_id="intent_05",
                change_type="barcode_deferred",
                summary="Keep barcode space blank for GS1 barcode arriving next Friday.",
                old_value_mentioned="current barcode",
                new_value_mentioned="Keep space blank for GS1 barcode arriving next Friday",
                status="deferred_placeholder",
                email_quote="The GS1 team will send the new barcode next Friday, so keep that space blank for now.",
                email_line_number=4,
            ),
        ]

    if preset_key == "stress_02":
        return [
            EmailChangeIntent(
                intent_id="intent_01",
                change_type="weight_change",
                summary="Move pack net weight from 480 g to 580 g for retail promo run.",
                old_value_mentioned="480 g",
                new_value_mentioned="580 g",
                numeric_old_g=480.0,
                numeric_new_g=580.0,
                status="confirmed",
                email_quote="Hi team, quick update for the upcoming retail promo run of Berry Crunch: we are moving the pack from 480 g to 580 g to fit the new shelf display, and simplifying the recipe so the oil is sunflower oil only and we are replacing the honey with date syrup.",
                email_line_number=1,
            ),
            EmailChangeIntent(
                intent_id="intent_02",
                change_type="oil_change",
                summary="Simplify oil blend to sunflower oil only.",
                old_value_mentioned="oil blend",
                new_value_mentioned="sunflower oil only",
                status="partial_spec",
                email_quote="Hi team, quick update for the upcoming retail promo run of Berry Crunch: we are moving the pack from 480 g to 580 g to fit the new shelf display, and simplifying the recipe so the oil is sunflower oil only and we are replacing the honey with date syrup.",
                email_line_number=1,
            ),
            EmailChangeIntent(
                intent_id="intent_03",
                change_type="sweetener_swap",
                summary="Replace honey with date syrup.",
                old_value_mentioned="honey",
                new_value_mentioned="date syrup",
                status="partial_spec",
                email_quote="Hi team, quick update for the upcoming retail promo run of Berry Crunch: we are moving the pack from 480 g to 580 g to fit the new shelf display, and simplifying the recipe so the oil is sunflower oil only and we are replacing the honey with date syrup.",
                email_line_number=1,
            ),
        ]

    # Default Berry Crunch preset
    return [
        EmailChangeIntent(
            intent_id="intent_01",
            change_type="weight_change",
            summary="Move pack net weight from 480 g to 600 g.",
            old_value_mentioned="480 g",
            new_value_mentioned="600 g",
            numeric_old_g=480.0,
            numeric_new_g=600.0,
            status="confirmed",
            email_quote="Hi team, we are moving Berry Crunch from 480 g to 600 g from the next production run.",
            email_line_number=1,
        ),
        EmailChangeIntent(
            intent_id="intent_02",
            change_type="oil_change",
            summary="Simplify oil blend to sunflower oil only.",
            old_value_mentioned="oil blend",
            new_value_mentioned="sunflower oil only",
            status="partial_spec",
            email_quote="We are also simplifying the recipe: the oil is now sunflower oil only, and we are replacing the honey with date syrup.",
            email_line_number=2,
        ),
        EmailChangeIntent(
            intent_id="intent_03",
            change_type="sweetener_swap",
            summary="Replace honey with date syrup.",
            old_value_mentioned="honey",
            new_value_mentioned="date syrup",
            status="partial_spec",
            email_quote="We are also simplifying the recipe: the oil is now sunflower oil only, and we are replacing the honey with date syrup.",
            email_line_number=2,
        ),
        EmailChangeIntent(
            intent_id="intent_04",
            change_type="copy_change",
            summary="Replace front marketing tagline.",
            old_value_mentioned="Start tapping, swishing & shaking your tail fins!",
            new_value_mentioned="Berry good mornings start with a splash of crunch",
            status="confirmed",
            email_quote='Please remove the line "Start tapping, swishing & shaking your tail fins!" as marketing is replacing it with new copy "Berry good mornings start with a splash of crunch".',
            email_line_number=3,
        ),
        EmailChangeIntent(
            intent_id="intent_05",
            change_type="barcode_deferred",
            summary="Remove current barcode and hold empty for GS1.",
            old_value_mentioned="current barcode",
            new_value_mentioned="Leave empty for GS1 barcode arriving next week",
            status="deferred_placeholder",
            email_quote="The new barcode is coming from the GS1 team next week, so leave that empty for now.",
            email_line_number=4,
        ),
    ]


def _build_offline_demo_overrides(
    thread_id: str,
    preset_key: str = "default",
) -> tuple[str, dict[str, Any]]:
    """Build realistic Berry Crunch fixture + real cropped thumbnails for zero-API live demos."""
    demo_img_path = _create_offline_demo_pack_image(
        settings.storage_dir / "uploads" / "demo_berry_crunch_480g.png"
    )
    W, H = 1400.0, 900.0

    def _box(x0: float, y0: float, x1: float, y1: float) -> BoundingBox:
        return BoundingBox(page=1, x0=x0 / W, y0=y0 / H, x1=x1 / W, y1=y1 / H)

    raw_inv = ArtworkInventory(
        product_name="Dancing Fish Berry Crunch Granola",
        source_file=str(demo_img_path),
        page_count=1,
        net_weight_g=480.0,
        serving_size_g=40.0,
        declared_servings_per_pack=12.0,
        ingredients_raw=(
            "Ingredients: Rolled Oats (54%), Rapeseed & Sunflower Oil, "
            "Wildflower Honey (9%), Freeze-Dried Berries (8%), Pumpkin Seeds, Sea Salt."
        ),
        elements=[
            ArtworkElement(
                element_id="el_fop_weight_01",
                category="net_weight",
                panel="front",
                location_label="Front panel, bottom-left",
                exact_text="480 g e",
                bbox=_box(65, 740, 260, 835),
            ),
            ArtworkElement(
                element_id="el_bop_weight_02",
                category="net_weight",
                panel="back",
                location_label="Back panel, bottom-right",
                exact_text="Net Weight: 480 g",
                bbox=_box(1080, 680, 1340, 775),
            ),
            ArtworkElement(
                element_id="el_bop_servings_01",
                category="servings",
                panel="back",
                location_label="Back panel, top of Nutrition block",
                exact_text="12 servings per pack (Serving size: 40 g)",
                bbox=_box(750, 140, 1340, 215),
            ),
            ArtworkElement(
                element_id="el_bop_ingredients_01",
                category="ingredients",
                panel="back",
                location_label="Back panel, upper-mid block",
                exact_text=(
                    "Ingredients: Rolled Oats (54%), Rapeseed & Sunflower Oil, "
                    "Wildflower Honey (9%), Freeze-Dried Berries (8%), Pumpkin Seeds, Sea Salt."
                ),
                bbox=_box(750, 240, 1340, 430),
            ),
            ArtworkElement(
                element_id="el_bop_nutrition_01",
                category="nutrition_table",
                panel="back",
                location_label="Back panel, lower-mid Nutrition Table",
                exact_text="Energy 452 kcal | Fat 17.4 g | Sat Fat 2.1 g | Carbs 58.2 g | Sugars 14.8 g per 100 g",
                bbox=_box(750, 455, 1340, 620),
            ),
            ArtworkElement(
                element_id="el_fop_copy_01",
                category="marketing_copy",
                panel="front",
                location_label="Front panel, center banner",
                exact_text="Start tapping, swishing & shaking your tail fins!",
                bbox=_box(70, 280, 640, 370),
            ),
            ArtworkElement(
                element_id="el_fop_honey_claim_01",
                category="flavor_claim",
                panel="front",
                location_label="Front panel, mid-right callout burst",
                exact_text="Sweetened with Wildflower Honey",
                visual_description="Golden honey callout box",
                bbox=_box(360, 410, 650, 495),
            ),
            ArtworkElement(
                element_id="el_fop_badge_veg_01",
                category="dietary_badge",
                panel="front",
                location_label="Front panel, top-right corner",
                exact_text="Suitable for Vegetarians",
                visual_description="Green vegetarian badge",
                bbox=_box(470, 150, 650, 220),
            ),
            ArtworkElement(
                element_id="el_bop_barcode_01",
                category="barcode",
                panel="back",
                location_label="Back panel, bottom-left quiet zone",
                exact_text="5060123456789",
                visual_description="EAN-13 barcode",
                bbox=_box(750, 650, 1030, 775),
            ),
            ArtworkElement(
                element_id="el_fop_logo_01",
                category="brand_asset",
                panel="front",
                location_label="Front panel, top header",
                exact_text="Dancing Fish Granola Co.",
                visual_description="Brand header banner and logo",
                bbox=_box(50, 50, 660, 130),
            ),
            ArtworkElement(
                element_id="el_bop_storage_01",
                category="legal_storage",
                panel="back",
                location_label="Back panel, footer strip",
                exact_text="Store in a cool, dry place. Reseal pouch after opening.",
                bbox=_box(750, 795, 1340, 850),
            ),
        ],
    )

    cropped_inv = crop_inventory_elements(demo_img_path, raw_inv, run_id=thread_id)
    intents = _build_offline_demo_intents(preset_key)
    return str(demo_img_path), {"inventory": cropped_inv, "email_intents": intents}


def _render_stage_stepper(stage: str) -> None:
    steps = [
        ("1. Upload & Ingest", stage == "idle"),
        ("2. Q&A Interrupt", stage == "qa_resolution"),
        ("3. HITL Brief Review", stage == "brief_review"),
        ("4. Finalized & Export", stage == "finalized"),
    ]
    cols = st.columns(4)
    for col, (label, active) in zip(cols, steps):
        if active:
            col.success(f"**▶ {label}**")
        else:
            col.info(label)


def _render_finalized_deliverables(state_values: dict[str, Any], thread_id: str) -> None:
    st.subheader("Step 4 — Finalized Agency Revision Brief")
    st.success(
        f"Workflow finalized and persisted to SQLite checkpoint (`{thread_id}`). "
        "Download the agency deliverables below."
    )

    rows = state_values.get("draft_rows") or []
    locks = state_values.get("do_not_change") or []
    bundle = state_values.get("export_bundle")

    if bundle is not None:
        md_path = Path(bundle.markdown_path if hasattr(bundle, "markdown_path") else bundle["markdown_path"])
        csv_path = Path(bundle.csv_path if hasattr(bundle, "csv_path") else bundle["csv_path"])
        raw_pdf = bundle.pdf_path if hasattr(bundle, "pdf_path") else bundle.get("pdf_path")
        pdf_path = Path(raw_pdf) if raw_pdf else None

        d1, d2, d3 = st.columns(3)
        if pdf_path and pdf_path.exists():
            d1.download_button(
                "📄 Download Agency PDF (with Thumbnails)",
                data=pdf_path.read_bytes(),
                file_name=pdf_path.name,
                mime="application/pdf",
                type="primary",
                use_container_width=True,
            )
        if csv_path.exists():
            d2.download_button(
                "📊 Download 6-Column CSV",
                data=csv_path.read_bytes(),
                file_name=csv_path.name,
                mime="text/csv",
                use_container_width=True,
            )
        if md_path.exists():
            d3.download_button(
                "📝 Download Markdown Brief",
                data=md_path.read_bytes(),
                file_name=md_path.name,
                mime="text/markdown",
                use_container_width=True,
            )

    st.markdown("### Approved 6-Column Revision Brief")
    st.dataframe(build_six_column_dataframe(rows), use_container_width=True, hide_index=True)

    st.markdown("---")
    render_locked_panel(locks, key_prefix=f"final_locks_{thread_id}")


# ---------------------------------------------------------------------------
# Main Application Flow
# ---------------------------------------------------------------------------


def main() -> None:
    graph = load_compiled_graph()

    if "active_thread_id" not in st.session_state:
        st.session_state["active_thread_id"] = None
    if "recent_threads" not in st.session_state:
        st.session_state["recent_threads"] = []

    st.title("📦 Packaging Artwork Revision Brief Assistant")
    st.caption(
        "LangGraph Dual-Interrupt Workflow · Deterministic CPG Ripple Engine · "
        "Visual Crop Grounding · Agency PDF/CSV/MD Export"
    )

    # -----------------------------------------------------------------------
    # Sidebar: Run Controls & SQLite Checkpoint Thread Recovery
    # -----------------------------------------------------------------------
    with st.sidebar:
        st.header("Workflow Controls")
        active_tid: str | None = st.session_state.get("active_thread_id")

        if active_tid:
            st.success(f"Active Thread: `{active_tid}`")
            if st.button("➕ Start New Brief Run", use_container_width=True):
                st.session_state["active_thread_id"] = None
                st.rerun()
        else:
            st.info("No active run. Start a new analysis below.")

        st.divider()
        st.subheader("Resume Saved SQLite Thread")
        resume_tid = st.text_input(
            "Enter existing thread_id",
            value="",
            placeholder="e.g., ui_a1b2c3d4",
        ).strip()
        if st.button("Load Checkpoint Thread", use_container_width=True) and resume_tid:
            snap = graph.get_state(thread_config(resume_tid))
            if snap and snap.values:
                st.session_state["active_thread_id"] = resume_tid
                if resume_tid not in st.session_state["recent_threads"]:
                    st.session_state["recent_threads"].insert(0, resume_tid)
                st.rerun()
            else:
                st.error(f"No saved checkpoint found for thread `{resume_tid}`.")

        if st.session_state["recent_threads"]:
            st.caption("Recent session threads:")
            for tid in st.session_state["recent_threads"][:5]:
                if st.button(f"↩ {tid}", key=f"switch_{tid}", use_container_width=True):
                    st.session_state["active_thread_id"] = tid
                    st.rerun()

        st.divider()
        st.caption(f"SQLite Store: `{settings.sqlite_db_path.name}`")
        st.caption(f"Vision Model: `{settings.vision_model}`")

    # -----------------------------------------------------------------------
    # Determine Current Stage From Persisted LangGraph Checkpoint
    # -----------------------------------------------------------------------
    active_tid = st.session_state.get("active_thread_id")
    interrupt_payload: dict[str, Any] | None = None
    state_values: dict[str, Any] = {}
    current_stage = "idle"

    if active_tid:
        snapshot = graph.get_state(thread_config(active_tid))
        state_values = snapshot.values if snapshot and snapshot.values else {}
        interrupt_payload = extract_interrupt_payload(graph, active_tid)

        if interrupt_payload:
            current_stage = str(interrupt_payload.get("stage", "qa_resolution"))
        elif state_values.get("finalized"):
            current_stage = "finalized"
        elif state_values:
            current_stage = str(state_values.get("phase", "idle"))

    _render_stage_stepper(current_stage)
    st.markdown("")

    # -----------------------------------------------------------------------
    # Stage 0 (Idle): Upload Artwork & Select Product Email Preset
    # -----------------------------------------------------------------------
    if current_stage == "idle":
        st.subheader("Step 1 — Provide Current Artwork & Product Team Email")
        sample_art = _discover_sample_artwork()

        presets = _load_email_presets()
        preset_labels = list(presets.keys())
        if (
            "email_preset_selector" not in st.session_state
            or st.session_state["email_preset_selector"] not in presets
        ):
            st.session_state["email_preset_selector"] = preset_labels[0]
        if "email_text_input" not in st.session_state:
            st.session_state["email_text_input"] = presets[
                st.session_state["email_preset_selector"]
            ]["text"]

        col_left, col_right = st.columns([1.0, 1.15], gap="large")
        with col_left:
            mode_options = ["Upload Artwork File (PDF / PNG / JPG)"]
            if sample_art:
                mode_options.append(f"Use Sample Artwork ({sample_art.name})")
            mode_options.append("Offline Berry Crunch Demo (Mockup + Zero API Calls)")

            input_mode = st.radio("Artwork Source", options=mode_options, index=0)
            uploaded = None
            if input_mode.startswith("Upload"):
                uploaded = st.file_uploader(
                    "Current Packaging Artwork",
                    type=["pdf", "png", "jpg", "jpeg", "webp"],
                )
            elif input_mode.startswith("Use Sample") and sample_art:
                st.success(f"Ready to parse: `{sample_art}`")
            else:
                st.info(
                    "Generates a 2-panel Berry Crunch 480 g visual pack with real cropped thumbnails "
                    "and executes all 8 deterministic CPG ripple rules + dual interrupts offline "
                    "for whichever email preset you choose on the right."
                )

        with col_right:
            selected_preset_label = st.selectbox(
                "One-Click Email Preset (for Live Demos & Stress Testing)",
                options=preset_labels,
                key="email_preset_selector",
                on_change=_on_email_preset_change,
            )
            active_preset = presets[selected_preset_label]
            st.caption(active_preset["caption"])

            email_text = st.text_area(
                "Product Team Change Request Email",
                key="email_text_input",
                height=190,
            )

        if st.button("🚀 Analyze Artwork & Detect CPG Ripples", type="primary", use_container_width=True):
            if not email_text.strip():
                st.error("Please enter the product team change email.")
                return

            new_tid = f"ui_{uuid.uuid4().hex[:8]}"
            overrides: dict[str, Any] | None = None

            if input_mode.startswith("Offline"):
                artwork_path, overrides = _build_offline_demo_overrides(
                    thread_id=new_tid,
                    preset_key=active_preset["key"],
                )
            elif input_mode.startswith("Use Sample") and sample_art:
                artwork_path = str(sample_art)
            else:
                if uploaded is None:
                    st.error("Please upload a packaging artwork file (PDF/PNG/JPG) or choose Demo Mode.")
                    return
                artwork_path = str(_save_uploaded_artwork(uploaded, new_tid))

            with st.spinner("Running parallel artwork ingestion, email extraction, and CPG ripple rules..."):
                try:
                    start_brief_run(
                        graph=graph,
                        thread_id=new_tid,
                        artwork_path=artwork_path,
                        email_text=email_text,
                        initial_overrides=overrides,
                    )
                except Exception as exc:
                    st.error(f"Pipeline execution failed: {exc}")
                    return

            st.session_state["active_thread_id"] = new_tid
            st.session_state["recent_threads"].insert(0, new_tid)
            st.rerun()
        return

    # -----------------------------------------------------------------------
    # Active Run View: Tabbed Workspace (Active Gate + Artwork + Locks + Audit)
    # -----------------------------------------------------------------------
    assert active_tid is not None
    tab_action, tab_artwork, tab_locks, tab_audit = st.tabs(
        [
            "🎯 Active Workflow Step",
            "🖼️ Artwork & Extracted Inventory",
            f"🔒 Do Not Change ({len(state_values.get('do_not_change') or [])})",
            "📜 Audit Trail & Email Intents",
        ]
    )

    with tab_action:
        if current_stage == "qa_resolution" and interrupt_payload:
            qa_resume = render_qa_panel(interrupt_payload, thread_id=active_tid)
            if qa_resume is not None:
                with st.spinner("Synthesizing 6-column Revision Brief and computing Do-Not-Change locks..."):
                    try:
                        resume_brief_run(graph, active_tid, qa_resume.model_dump())
                    except Exception as exc:
                        st.error(f"Failed to resume Q&A checkpoint: {exc}")
                        return
                st.rerun()

        elif current_stage == "brief_review" and interrupt_payload:
            review_resume = render_review_table(interrupt_payload, thread_id=active_tid)
            if review_resume is not None:
                spinner_msg = (
                    "Finalizing approved brief and generating PDF, CSV, and Markdown deliverables..."
                    if review_resume.finalize_now
                    else "Saving review decisions and syncing rejected elements to Do Not Change..."
                )
                with st.spinner(spinner_msg):
                    try:
                        resume_brief_run(graph, active_tid, review_resume.model_dump())
                    except Exception as exc:
                        st.error(f"Failed to resume review checkpoint: {exc}")
                        return
                st.rerun()

        elif current_stage == "finalized":
            _render_finalized_deliverables(state_values, thread_id=active_tid)

        else:
            st.warning(f"Thread `{active_tid}` is in phase `{current_stage}` with no active interrupt.")

    with tab_artwork:
        render_artwork_viewer(
            artwork_path=state_values.get("artwork_path"),
            inventory=state_values.get("inventory"),
            affected_element_ids=state_values.get("affected_element_ids"),
            key_prefix=f"art_{active_tid}",
        )

    with tab_locks:
        active_locks = (
            interrupt_payload.get("do_not_change")
            if interrupt_payload and "do_not_change" in interrupt_payload
            else state_values.get("do_not_change", [])
        )
        render_locked_panel(active_locks, key_prefix=f"locks_{active_tid}")

    with tab_audit:
        st.subheader("Extracted Atomic Email Intents")
        intents = state_values.get("email_intents") or []
        for idx, raw_i in enumerate(intents, start=1):
            i = raw_i.model_dump() if hasattr(raw_i, "model_dump") else dict(raw_i)
            st.markdown(
                f"**{idx}. `{i.get('change_type')}`** ({i.get('status')}) — {i.get('summary')}  \n"
                f"> Line {i.get('email_line_number') or '?'}: *\"{i.get('email_quote', '')}\"*"
            )

        st.divider()
        st.subheader("LangGraph Execution Audit Log")
        for entry in state_values.get("audit_log") or []:
            st.markdown(f"- {entry}")


if __name__ == "__main__":
    main()