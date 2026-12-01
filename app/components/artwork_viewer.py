from __future__ import annotations

import base64
from pathlib import Path
from typing import Any

import streamlit as st

from src.ingestion.cropper import load_artwork_pages


def _to_dict(obj: Any) -> dict[str, Any]:
    if obj is None:
        return {}
    if isinstance(obj, dict):
        return obj
    if hasattr(obj, "model_dump"):
        return obj.model_dump()
    return dict(obj)


@st.cache_data(show_spinner=False)
def _load_cached_pages(artwork_path: str, mtime: float):
    return load_artwork_pages(artwork_path)


def _render_thumbnail(crop_b64: str | None, crop_path: str | None, width: int = 180) -> None:
    if crop_b64:
        try:
            st.image(base64.b64decode(crop_b64), width=width)
            return
        except Exception:
            pass
    if crop_path and Path(crop_path).exists():
        st.image(crop_path, width=width)


def render_artwork_viewer(
    artwork_path: str | None,
    inventory: Any | None,
    affected_element_ids: list[str] | None = None,
    key_prefix: str = "art",
) -> None:
    """Render the original packaging artwork alongside its structured ArtworkInventory."""
    inv = _to_dict(inventory)
    affected_set = set(affected_element_ids or [])

    col_preview, col_meta = st.columns([1.15, 1.0], gap="large")

    with col_preview:
        st.subheader("Current Packaging Artwork")
        path_obj = Path(artwork_path) if artwork_path else None
        if path_obj and path_obj.exists() and path_obj.is_file():
            try:
                pages = _load_cached_pages(str(path_obj), path_obj.stat().st_mtime)
                if len(pages) == 1:
                    st.image(pages[0], caption=f"{path_obj.name} — Page 1")
                else:
                    page_idx = st.selectbox(
                        "Artwork Page",
                        options=list(range(len(pages))),
                        format_func=lambda idx: f"Page {idx + 1} of {len(pages)}",
                        key=f"{key_prefix}_page_select",
                    )
                    st.image(pages[page_idx], caption=f"{path_obj.name} — Page {page_idx + 1}")
            except Exception as exc:
                st.warning(f"Could not render artwork preview ({exc}).")
        else:
            st.info(
                "Preview unavailable for virtual/mock artwork path. "
                "Upload a PDF/PNG/JPG in the sidebar or use Offline Demo Mode to generate a preview."
            )

    with col_meta:
        st.subheader("Extracted Pack Ground Truth")
        if not inv:
            st.info("Run the pipeline to inspect extracted text blocks, weights, and visual crops.")
            return

        elements: list[dict[str, Any]] = [_to_dict(el) for el in inv.get("elements", [])]
        st.markdown(f"**Product:** {inv.get('product_name', 'Unknown')}")

        m1, m2, m3 = st.columns(3)
        net_g = inv.get("net_weight_g")
        serv_g = inv.get("serving_size_g")
        serv_cnt = inv.get("declared_servings_per_pack")
        m1.metric("Net Weight", f"{net_g:g} g" if net_g else "—")
        m2.metric("Serving Size", f"{serv_g:g} g" if serv_g else "—")
        m3.metric("Servings / Pack", f"{serv_cnt:g}" if serv_cnt else "—")

        if inv.get("ingredients_raw"):
            with st.expander("Extracted Verbatim Ingredients", expanded=False):
                st.code(inv["ingredients_raw"], language=None)

        st.caption(
            f"Detected **{len(elements)}** pack elements "
            f"(**{len(affected_set)}** impacted by email/ripples, "
            f"**{max(0, len(elements) - len(affected_set))}** untouched)."
        )

        # Filters for fast element scanning
        f1, f2 = st.columns(2)
        all_panels = sorted({el.get("panel", "unknown") for el in elements})
        panel_filter = f1.selectbox(
            "Filter by panel",
            options=["All Panels"] + all_panels,
            key=f"{key_prefix}_panel_filter",
        )
        scope_filter = f2.selectbox(
            "Filter by status",
            options=["All Elements", "Impacted Only", "Untouched Only"],
            key=f"{key_prefix}_scope_filter",
        )

        filtered: list[dict[str, Any]] = []
        for el in elements:
            if panel_filter != "All Panels" and el.get("panel") != panel_filter:
                continue
            is_hit = el.get("element_id") in affected_set
            if scope_filter == "Impacted Only" and not is_hit:
                continue
            if scope_filter == "Untouched Only" and is_hit:
                continue
            filtered.append(el)

        for el in filtered:
            el_id = el.get("element_id", "")
            is_hit = el_id in affected_set
            badge = "🟠 IMPACTED" if is_hit else "🟢 UNTOUCHED"
            cat = str(el.get("category", "other")).replace("_", " ").title()
            panel = str(el.get("panel", "unknown")).upper()

            with st.container(border=True):
                c_txt, c_img = st.columns([2.2, 1.0])
                with c_txt:
                    st.markdown(f"**{cat}** `{el_id}` — {badge}")
                    st.caption(f"{panel} · {el.get('location_label', '')}")
                    if el.get("exact_text"):
                        st.markdown(f"`{el['exact_text']}`")
                    if el.get("visual_description"):
                        st.caption(f"Visual: {el['visual_description']}")
                with c_img:
                    _render_thumbnail(el.get("crop_b64"), el.get("crop_path"), width=150)