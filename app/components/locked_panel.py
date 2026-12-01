from __future__ import annotations

from typing import Any

import pandas as pd
import streamlit as st


def _to_dict(obj: Any) -> dict[str, Any]:
    if isinstance(obj, dict):
        return obj
    if hasattr(obj, "model_dump"):
        return obj.model_dump()
    return dict(obj)


def _is_explicit_exclusion(lock_reason: str) -> bool:
    lowered = (lock_reason or "").lower()
    return "rejected" in lowered or "explicitly kept unchanged" in lowered


def render_locked_panel(
    do_not_change: list[Any],
    key_prefix: str = "locked",
) -> None:
    """Display the grounded Do-Not-Change manifest with explicit exclusions highlighted."""
    items = [_to_dict(item) for item in (do_not_change or [])]

    st.subheader("Elements the Designer Must NOT Change")
    if not items:
        st.info("No locked elements yet. Complete Q&A and brief drafting to compute the Do-Not-Change manifest.")
        return

    explicit = [it for it in items if _is_explicit_exclusion(it.get("lock_reason", ""))]
    untouched = [it for it in items if not _is_explicit_exclusion(it.get("lock_reason", ""))]

    m1, m2, m3 = st.columns(3)
    m1.metric("Total Locked Elements", len(items))
    m2.metric("Explicit Reviewer Exclusions", len(explicit))
    m3.metric("Untouched Pack Elements", len(untouched))

    if explicit:
        st.markdown("#### ⚠️ Explicitly Excluded by Brand Manager")
        for it in explicit:
            st.warning(
                f"**[{str(it.get('panel', '')).upper()}] {str(it.get('category', '')).replace('_', ' ').title()}** "
                f"(`{it.get('element_id', '')}`) — Keep `{it.get('current_value', '')}`  \n"
                f"*{it.get('lock_reason', '')}*"
            )

    st.markdown("#### 🔒 Untouched Pack Elements (Computed From Artwork Inventory)")
    panels = sorted({str(it.get("panel", "unknown")) for it in untouched})
    selected_panel = st.selectbox(
        "Filter untouched elements by panel",
        options=["All Panels"] + panels,
        key=f"{key_prefix}_panel_filter",
    )

    rows_for_table = []
    for it in untouched:
        if selected_panel != "All Panels" and str(it.get("panel", "unknown")) != selected_panel:
            continue
        rows_for_table.append(
            {
                "Panel": str(it.get("panel", "")).upper(),
                "Category": str(it.get("category", "")).replace("_", " ").title(),
                "Element ID": it.get("element_id", ""),
                "Current Value to Preserve": it.get("current_value", ""),
                "Lock Reason": it.get("lock_reason", ""),
            }
        )

    if rows_for_table:
        st.dataframe(pd.DataFrame(rows_for_table), use_container_width=True, hide_index=True)
    else:
        st.caption("No untouched elements match the selected panel filter.")