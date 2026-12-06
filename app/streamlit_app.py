from __future__ import annotations
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.theme import get_theme_mode, inject_design_system, render_html, status_badge, toggle_theme


import html
import logging
import os
import re
import sys
import uuid
from io import BytesIO
from pathlib import Path
from typing import Any

# Ensure project root is importable when running `streamlit run app/streamlit_app.py`
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import streamlit as st
from PIL import Image, ImageDraw, UnidentifiedImageError

# ---------------------------------------------------------------------------
# Sync Streamlit Cloud Secrets into os.environ BEFORE importing src.config
# ---------------------------------------------------------------------------


def _sync_streamlit_secrets() -> list[str]:
    """Flatten root and nested TOML secrets into os.environ, overwriting empty vars."""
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

from app.components.artwork_viewer import render_artwork_viewer
from app.components.interactive_canvas import render_interactive_artwork_canvas
from app.components.locked_panel import render_locked_panel
from app.components.qa_panel import render_qa_panel
from app.components.review_table import build_six_column_dataframe, render_review_table
from app.components.workflow_stepper import render_workflow_stepper
from app.theme import get_theme_mode, inject_design_system, status_badge, toggle_theme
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

logger = logging.getLogger("packaging_brief_app")

st.set_page_config(
    page_title="Packaging Artwork Revision Brief Assistant",
    page_icon="📦",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ---------------------------------------------------------------------------
# Constants & Upload Validation
# ---------------------------------------------------------------------------

MAX_UPLOAD_MB = 20
MAX_UPLOAD_BYTES = MAX_UPLOAD_MB * 1024 * 1024
ALLOWED_UPLOAD_EXTS = {".pdf", ".png", ".jpg", ".jpeg", ".webp"}


def _sanitize_filename(filename: str) -> str:
    base = Path(filename).name
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", base).strip("._")
    return cleaned or "artwork_upload"


def _validate_uploaded_artwork(uploaded_file) -> tuple[bool, str]:
    """Validate extension, size limit, and actual PDF/image magic bytes."""
    if uploaded_file is None:
        return False, "Please upload a packaging artwork file (PDF, PNG, JPG, or WEBP)."

    ext = Path(uploaded_file.name).suffix.lower()
    if ext not in ALLOWED_UPLOAD_EXTS:
        return False, f"Unsupported file type `{ext}`. Allowed formats: PDF, PNG, JPG, WEBP."

    raw = uploaded_file.getvalue()
    if not raw:
        return False, "The uploaded file is empty. Please upload a valid artwork file."

    if len(raw) > MAX_UPLOAD_BYTES:
        size_mb = len(raw) / (1024 * 1024)
        return (
            False,
            f"File is too large ({size_mb:.1f} MB). Maximum allowed size is {MAX_UPLOAD_MB} MB.",
        )

    if ext == ".pdf":
        if not raw[:1024].lstrip().startswith(b"%PDF-"):
            return False, "Invalid PDF header. Please upload a valid print or digital PDF file."
    else:
        try:
            with Image.open(BytesIO(raw)) as img:
                img.verify()
        except (UnidentifiedImageError, OSError):
            return False, "Corrupted or unreadable image file. Please export as PNG or JPG and retry."

    return True, ""


def _save_uploaded_artwork(uploaded_file, thread_id: str) -> Path:
    upload_dir = settings.storage_dir / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    safe_name = _sanitize_filename(uploaded_file.name)
    target = upload_dir / f"{thread_id}_{safe_name}"
    target.write_bytes(uploaded_file.getvalue())
    return target


# ---------------------------------------------------------------------------
# Sanitized User-Facing Error Mapping (Never Leak Raw Tracebacks to UI)
# ---------------------------------------------------------------------------


def _format_user_error(exc: Exception, context: str = "Workflow execution") -> str:
    """Log full traceback server-side and return an actionable message for the UI."""
    logger.exception("%s failed", context)
    msg = str(exc)
    lower = msg.lower()

    if "missing valid google_api_key" in lower or "api_key_invalid" in lower or "403" in lower:
        return (
            f"{context} could not authenticate with the AI provider. "
            "Verify `GOOGLE_API_KEY` in Streamlit Secrets (root level, no `[section]` header) "
            "or switch to **Offline Berry Crunch Demo** mode."
        )
    if "429" in lower or "resource_exhausted" in lower or "quota" in lower:
        return (
            f"{context} hit an AI provider quota or rate limit (HTTP 429). "
            "Confirm `VISION_MODEL` and `FAST_MODEL` are set to a free-tier model like "
            "`gemini-2.5-flash-lite`, wait 60 seconds, or use **Offline Berry Crunch Demo** mode."
        )
    if "404" in lower and "model" in lower:
        return (
            f"{context} could not find the configured model (`{settings.vision_model}`). "
            "Update `VISION_MODEL` and `FAST_MODEL` to `gemini-2.5-flash-lite` in Secrets and reboot."
        )
    if "database is locked" in lower or "sqlite" in lower:
        return (
            f"{context} encountered a temporary checkpoint lock. "
            "Please wait a moment and click retry."
        )
    if "timeout" in lower or "timed out" in lower or "connection" in lower:
        return (
            f"{context} timed out while contacting the AI provider. "
            "Check network connectivity and retry."
        )

    return (
        f"{context} encountered an unexpected error. "
        "Please retry, verify your input file, or test with **Offline Berry Crunch Demo** mode."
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
                "Standard brief: 480 g -> 600 g (12 -> 15 servings), sunflower oil only, "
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
# Cached Graph & Memory-Bounded Page Renderer
# ---------------------------------------------------------------------------


@st.cache_resource(show_spinner=False)
def load_compiled_graph():
    """Keep a single SqliteSaver-backed LangGraph instance across Streamlit reruns."""
    return get_brief_graph()


@st.cache_data(show_spinner=False, max_entries=3, ttl=1800)
def _render_artwork_pages_for_canvas(artwork_path: str, mtime: float) -> list[Image.Image]:
    """Render PDF or image pages to PIL Images with bounded RAM cache."""
    path = Path(artwork_path)
    if not path.exists():
        return []

    if path.suffix.lower() == ".pdf":
        try:
            import fitz  # PyMuPDF

            pages: list[Image.Image] = []
            with fitz.open(str(path)) as doc:
                for page in doc:
                    pix = page.get_pixmap(dpi=150, alpha=False)
                    pages.append(Image.frombytes("RGB", [pix.width, pix.height], pix.samples))
            return pages
        except Exception:
            logger.exception("Failed to render PDF pages for interactive canvas")
            return []

    try:
        with Image.open(path) as img:
            return [img.convert("RGB")]
    except Exception:
        logger.exception("Failed to load raster artwork for interactive canvas")
        return []


def _discover_sample_artwork() -> Path | None:
    if not settings.sample_inputs_dir.exists():
        return None
    for f in sorted(settings.sample_inputs_dir.iterdir()):
        if f.is_file() and f.suffix.lower() in ALLOWED_UPLOAD_EXTS:
            return f
    return None


# ---------------------------------------------------------------------------
# Offline Berry Crunch Fixture Builders (Zero External API Calls)
# ---------------------------------------------------------------------------


def _create_offline_demo_pack_image(target_path: Path) -> Path:
    """Generate a 2-panel Berry Crunch 480 g mockup PNG for Offline Demo Mode."""
    target_path.parent.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGB", (1400, 900), color=(250, 247, 240))
    draw = ImageDraw.Draw(img)

    draw.rectangle([30, 30, 680, 870], fill=(242, 234, 218), outline=(16, 42, 67), width=4)
    draw.rectangle([720, 30, 1370, 870], fill=(255, 255, 255), outline=(16, 42, 67), width=4)

    draw.rectangle([50, 50, 660, 130], fill=(16, 42, 67))
    draw.text((80, 80), "DANCING FISH GRANOLA CO. — BERRY CRUNCH (FRONT PANEL)", fill=(255, 255, 255))
    draw.rectangle([740, 50, 1350, 110], fill=(36, 59, 83))
    draw.text((770, 72), "BERRY CRUNCH — BACK OF PACK (NUTRITION & INGREDIENTS)", fill=(255, 255, 255))

    draw.rectangle([470, 150, 650, 220], fill=(220, 252, 231), outline=(21, 128, 61), width=2)
    draw.text((488, 178), "Suitable for Vegetarians", fill=(21, 128, 61))

    draw.rectangle([70, 280, 640, 370], fill=(254, 243, 199), outline=(180, 83, 9), width=2)
    draw.text((90, 315), "Start tapping, swishing & shaking your tail fins!", fill=(120, 53, 15))

    draw.rectangle([360, 410, 650, 495], fill=(254, 249, 195), outline=(202, 138, 4), width=2)
    draw.text((380, 442), "Sweetened with Wildflower Honey", fill=(133, 77, 14))

    draw.rectangle([65, 740, 260, 835], fill=(219, 234, 254), outline=(29, 78, 216), width=3)
    draw.text((115, 778), "480 g e", fill=(30, 58, 138))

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


# ---------------------------------------------------------------------------
# Workspace Header, Interactive Canvas Adapter & Finalized Deliverables
# ---------------------------------------------------------------------------


def _render_top_bar(active_tid: str | None, current_stage: str, state_values: dict[str, Any]) -> None:
    stage_labels = {
        "idle": "Workspace / New Revision",
        "qa_resolution": "Workspace / Interrupt 1 · Conflict Resolution",
        "brief_review": "Workspace / Interrupt 2 · Brief Review",
        "finalized": "Workspace / Export Center",
    }
    breadcrumb = stage_labels.get(current_stage, f"Workspace / {current_stage}")

    api_loaded = bool(os.environ.get("GOOGLE_API_KEY", "").strip())
    provider_badge = (
        status_badge(f"AI: {settings.vision_model}", "approved")
        if api_loaded
        else status_badge("AI: Offline Demo Ready", "regulatory")
    )
    checkpoint_badge = (
        status_badge(f"Checkpoint: {active_tid}", "proposed")
        if active_tid
        else status_badge("No Active Session", "protected")
    )

    st.markdown(
        f"""
        <div class="workspace-topbar" role="banner">
            <div>
                <strong style="color:var(--text-primary);">{html.escape(breadcrumb)}</strong>
            </div>
            <div style="display:flex; gap:8px; align-items:center; flex-wrap:wrap;">
                {checkpoint_badge}
                {provider_badge}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _render_canvas_tab(state_values: dict[str, Any], active_tid: str) -> None:
    """Render the interactive zoom/pan bbox canvas plus fallback cropped element inspector."""
    artwork_path = state_values.get("artwork_path")
    inventory = state_values.get("inventory")
    affected_ids = set(state_values.get("affected_element_ids") or [])
    open_qs = state_values.get("open_questions") or []
    draft_rows = state_values.get("draft_rows") or []

    # Map element IDs to visual status: conflict | regulatory | proposed | approved | protected
    conflict_ids: set[str] = set()
    regulatory_ids: set[str] = set()
    for q in open_qs:
        qd = q.model_dump() if hasattr(q, "model_dump") else dict(q)
        target_ids = qd.get("affected_element_ids") or ([qd["element_id"]] if qd.get("element_id") else [])
        q_type = str(qd.get("question_type") or qd.get("severity") or "").lower()
        for eid in target_ids:
            if "conflict" in q_type or "high" in q_type:
                conflict_ids.add(eid)
            else:
                regulatory_ids.add(eid)

    approved_ids: set[str] = set()
    for r in draft_rows:
        rd = r.model_dump() if hasattr(r, "model_dump") else dict(r)
        eid = rd.get("element_id")
        decision = str(rd.get("review_status") or rd.get("decision") or "").lower()
        if eid and decision in {"accepted", "approved", "edited"}:
            approved_ids.add(eid)

    if artwork_path and Path(artwork_path).exists() and inventory is not None:
        mtime = Path(artwork_path).stat().st_mtime
        pages = _render_artwork_pages_for_canvas(str(artwork_path), mtime)
        if pages:
            page_idx = 0
            if len(pages) > 1:
                page_idx = st.selectbox(
                    "Artwork Page",
                    options=list(range(len(pages))),
                    format_func=lambda i: f"Page {i + 1} of {len(pages)}",
                    key=f"canvas_page_{active_tid}",
                )

            raw_elements = inventory.elements if hasattr(inventory, "elements") else inventory.get("elements", [])
            canvas_elements: list[dict[str, Any]] = []
            for raw_el in raw_elements:
                el = raw_el.model_dump() if hasattr(raw_el, "model_dump") else dict(raw_el)
                bbox = el.get("bbox") or {}
                el_page = int(bbox.get("page", 1))
                if el_page != page_idx + 1:
                    continue

                eid = str(el.get("element_id", ""))
                if eid in conflict_ids:
                    el_status = "conflict"
                elif eid in approved_ids:
                    el_status = "approved"
                elif eid in regulatory_ids:
                    el_status = "regulatory"
                elif eid in affected_ids:
                    el_status = "proposed"
                else:
                    el_status = "protected"

                canvas_elements.append(
                    {
                        "id": eid,
                        "category": str(el.get("category", "")),
                        "panel": str(el.get("panel", "")),
                        "location_label": str(el.get("location_label", "")),
                        "exact_text": str(el.get("exact_text", "")),
                        "status": el_status,
                        "bbox": {
                            "x0": float(bbox.get("x0", 0.0)),
                            "y0": float(bbox.get("y0", 0.0)),
                            "x1": float(bbox.get("x1", 0.0)),
                            "y1": float(bbox.get("y1", 0.0)),
                        },
                    }
                )

            render_interactive_artwork_canvas(pages[page_idx], canvas_elements, height=580)

    with st.expander("Detailed Cropped Element Inventory", expanded=False):
        render_artwork_viewer(
            artwork_path=artwork_path,
            inventory=inventory,
            affected_element_ids=state_values.get("affected_element_ids"),
            key_prefix=f"art_{active_tid}",
        )


def _render_finalized_deliverables(state_values: dict[str, Any], thread_id: str) -> None:
    st.subheader("Export Center — Finalized Agency Revision Brief")
    rows = state_values.get("draft_rows") or []
    locks = state_values.get("do_not_change") or []
    bundle = state_values.get("export_bundle")

    m1, m2, m3 = st.columns(3)
    m1.metric("Approved Revisions", len(rows))
    m2.metric("Protected Elements (Do Not Change)", len(locks))
    m3.metric("Checkpoint Thread", thread_id)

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
    else:
        st.warning("Export artifacts were not found in this checkpoint state.")

    st.markdown("### Approved 6-Column Revision Brief")
    st.dataframe(build_six_column_dataframe(rows), use_container_width=True, hide_index=True)

    st.markdown("---")
    render_locked_panel(locks, key_prefix=f"final_locks_{thread_id}")


# ---------------------------------------------------------------------------
# Main Application Flow
# ---------------------------------------------------------------------------


def main() -> None:
    inject_design_system()
    graph = load_compiled_graph()

    if "active_thread_id" not in st.session_state:
        st.session_state["active_thread_id"] = None
    if "recent_threads" not in st.session_state:
        st.session_state["recent_threads"] = []
    if "last_error" not in st.session_state:
        st.session_state["last_error"] = None

    # -----------------------------------------------------------------------
    # Sidebar: Workspace Controls, Theme Toggle & SQLite Thread Recovery
    # -----------------------------------------------------------------------
    with st.sidebar:
        st.markdown("### 📦 Brief Studio")
        st.caption("Packaging Artwork Revision Assistant")

        theme_label = "☀️ Switch to Light Mode" if get_theme_mode() == "dark" else "🌙 Switch to Dark Mode"
        if st.button(theme_label, use_container_width=True):
            toggle_theme()
            st.rerun()

        st.divider()
        active_tid: str | None = st.session_state.get("active_thread_id")

        if active_tid:
            st.markdown(f"Active session: `{active_tid}`")
            if st.button("➕ Start New Revision", type="primary", use_container_width=True):
                st.session_state["active_thread_id"] = None
                st.session_state["last_error"] = None
                st.rerun()
        else:
            st.caption("No active session. Launch a revision in the workspace.")

        st.divider()
        st.markdown("#### Resume SQLite Checkpoint")
        resume_tid = st.text_input(
            "Thread ID",
            value="",
            placeholder="e.g., ui_a1b2c3d4",
            label_visibility="collapsed",
        ).strip()
        if st.button("Load Checkpoint Thread", use_container_width=True) and resume_tid:
            try:
                snap = graph.get_state(thread_config(resume_tid))
                if snap and snap.values:
                    st.session_state["active_thread_id"] = resume_tid
                    st.session_state["last_error"] = None
                    if resume_tid not in st.session_state["recent_threads"]:
                        st.session_state["recent_threads"].insert(0, resume_tid)
                    st.rerun()
                else:
                    st.error(f"No saved checkpoint found for thread `{resume_tid}`.")
            except Exception as exc:
                st.error(_format_user_error(exc, "Checkpoint recovery"))

        if st.session_state["recent_threads"]:
            st.caption("Recent sessions:")
            for tid in st.session_state["recent_threads"][:5]:
                if st.button(f"↩ {tid}", key=f"switch_{tid}", use_container_width=True):
                    st.session_state["active_thread_id"] = tid
                    st.session_state["last_error"] = None
                    st.rerun()

        st.divider()
        _k = os.environ.get("GOOGLE_API_KEY", "")
        st.caption(f"SQLite Store: `{settings.sqlite_db_path.name}`")
        st.caption(f"Vision Model: `{settings.vision_model}`")
        st.caption(
            f"API Key: `{'LOADED (' + _k[:4] + '..., len=' + str(len(_k)) + ')' if _k else 'EMPTY'}`"
        )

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

    _render_top_bar(active_tid, current_stage, state_values)
    render_workflow_stepper(
        current_stage=current_stage,
        state_values=state_values,
        error_message=st.session_state.get("last_error"),
    )

    if st.session_state.get("last_error"):
        st.error(st.session_state["last_error"])

    # -----------------------------------------------------------------------
    # Stage 0 (Idle): Dashboard Hero + Upload Artwork & Product Email Editor
    # -----------------------------------------------------------------------
    if current_stage == "idle":
        st.markdown("## From artwork changes to agency-ready briefs.")
        st.caption(
            "Convert product-team change emails and packaging artwork into verified, regulatory-aware "
            "6-column revision briefs with deterministic CPG ripple checks and human-in-the-loop sign-off."
        )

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
            st.markdown("#### 1. Packaging Artwork")
            mode_options = ["Upload Artwork File (PDF / PNG / JPG)"]
            if sample_art:
                mode_options.append(f"Use Sample Artwork ({sample_art.name})")
            mode_options.append("Offline Berry Crunch Demo (Mockup + Zero API Calls)")

            input_mode = st.radio("Artwork Source", options=mode_options, index=0)
            uploaded = None
            if input_mode.startswith("Upload"):
                uploaded = st.file_uploader(
                    f"Drop current packaging artwork (Max {MAX_UPLOAD_MB} MB)",
                    type=["pdf", "png", "jpg", "jpeg", "webp"],
                )
                if uploaded is not None:
                    ok, err = _validate_uploaded_artwork(uploaded)
                    if ok:
                        size_kb = len(uploaded.getvalue()) / 1024
                        st.success(f"Validated `{_sanitize_filename(uploaded.name)}` ({size_kb:.0f} KB)")
                    else:
                        st.error(err)
            elif input_mode.startswith("Use Sample") and sample_art:
                st.success(f"Ready to parse: `{sample_art.name}`")
            else:
                st.info(
                    "Generates a 2-panel Berry Crunch 480 g visual pack with real cropped thumbnails "
                    "and executes all 8 deterministic CPG ripple rules + dual interrupts offline."
                )

        with col_right:
            st.markdown("#### 2. Product Team Change Email")
            selected_preset_label = st.selectbox(
                "One-Click Email Preset",
                options=preset_labels,
                key="email_preset_selector",
                on_change=_on_email_preset_change,
            )
            active_preset = presets[selected_preset_label]
            st.caption(active_preset["caption"])

            email_text = st.text_area(
                "Change Request Email",
                key="email_text_input",
                height=190,
                placeholder="Paste the product team change-request email here...",
            )
            word_count = len(email_text.split()) if email_text.strip() else 0
            st.caption(f"{word_count} words · {len(email_text)} characters")

        run_disabled = not bool(email_text.strip())
        if st.button(
            "🚀 Analyze Artwork & Email",
            type="primary",
            use_container_width=True,
            disabled=run_disabled,
        ):
            st.session_state["last_error"] = None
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
                ok, err = _validate_uploaded_artwork(uploaded)
                if not ok:
                    st.error(err)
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
                    st.session_state["last_error"] = _format_user_error(exc, "Pipeline execution")
                    st.rerun()
                    return

            st.session_state["active_thread_id"] = new_tid
            st.session_state["recent_threads"].insert(0, new_tid)
            st.rerun()
        return

    # -----------------------------------------------------------------------
    # Active Run View: Tabbed Enterprise Workspace
    # -----------------------------------------------------------------------
    assert active_tid is not None
    tab_action, tab_artwork, tab_locks, tab_audit = st.tabs(
        [
            "🎯 Active Workflow Step",
            "🖼️ Interactive Artwork Canvas",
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
                        st.session_state["last_error"] = None
                    except Exception as exc:
                        st.session_state["last_error"] = _format_user_error(exc, "Q&A checkpoint resume")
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
                        st.session_state["last_error"] = None
                    except Exception as exc:
                        st.session_state["last_error"] = _format_user_error(exc, "Review checkpoint resume")
                st.rerun()

        elif current_stage == "finalized":
            _render_finalized_deliverables(state_values, thread_id=active_tid)

        else:
            st.warning(f"Thread `{active_tid}` is in phase `{current_stage}` with no active interrupt.")

    with tab_artwork:
        _render_canvas_tab(state_values, active_tid)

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
