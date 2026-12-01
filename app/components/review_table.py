from __future__ import annotations

import base64
from pathlib import Path
from typing import Any

import pandas as pd
import streamlit as st

from src.graph.state import ReviewResumeInput
from src.schemas import RowReviewDecision

_RISK_BADGES: dict[str, str] = {
    "regulatory_high": "🔴 Regulatory High",
    "brand_medium": "🟠 Brand Medium",
    "copy_low": "🔵 Copy Low",
}

_STATUS_BADGES: dict[str, str] = {
    "pending": "⏳ Pending",
    "accepted": "✅ Accepted",
    "edited": "✏️ Edited",
    "rejected": "🚫 Rejected",
}

_DERIVATION_BADGES: dict[str, str] = {
    "direct_email": "Direct Email",
    "auto_derived": "Auto-Derived CPG Rule",
    "user_resolved": "User Q&A Resolved",
}


def _to_dict(obj: Any) -> dict[str, Any]:
    if isinstance(obj, dict):
        return obj
    if hasattr(obj, "model_dump"):
        return obj.model_dump()
    return dict(obj)


def _render_crop(crop_b64: str | None, crop_path: str | None, width: int = 190) -> None:
    if crop_b64:
        try:
            st.image(base64.b64decode(crop_b64), width=width)
            return
        except Exception:
            pass
    if crop_path and Path(crop_path).exists():
        st.image(crop_path, width=width)
        return
    st.caption("No visual crop")


def build_six_column_dataframe(rows: list[Any]) -> pd.DataFrame:
    """Convert RevisionBriefRow list/dicts into the exact 6-column agency DataFrame."""
    records = []
    for raw in rows:
        r = _to_dict(raw)
        records.append(
            {
                "Element": r.get("element", ""),
                "Current value on artwork": r.get("current_value", ""),
                "New value": r.get("new_value", ""),
                "Location on artwork": r.get("location_on_artwork", ""),
                "Reason for change": r.get("reason_for_change", ""),
                "Source": r.get("source", ""),
            }
        )
    return pd.DataFrame(
        records,
        columns=[
            "Element",
            "Current value on artwork",
            "New value",
            "Location on artwork",
            "Reason for change",
            "Source",
        ],
    )


def render_review_table(
    review_payload: dict[str, Any],
    thread_id: str,
) -> ReviewResumeInput | None:
    """
    Render Interrupt 2 HITL review interface.
    Returns a ReviewResumeInput when the user saves progress or finalizes the brief.
    """
    rows: list[dict[str, Any]] = [_to_dict(r) for r in review_payload.get("rows", [])]
    locks: list[dict[str, Any]] = [_to_dict(d) for d in review_payload.get("do_not_change", [])]

    st.subheader("Step 3 — Brand Manager Brief Review & Governance (Interrupt 2)")
    st.caption(
        "Review every proposed edit row-by-row. **Accept** approves as-is, **Edit** lets you refine wording/location inline, "
        "and **Reject** removes the row and automatically locks that element into the **Do Not Change** manifest."
    )

    total = len(rows)
    pending_cnt = sum(1 for r in rows if r.get("review_status") == "pending")
    accepted_cnt = sum(1 for r in rows if r.get("review_status") == "accepted")
    edited_cnt = sum(1 for r in rows if r.get("review_status") == "edited")
    high_risk_cnt = sum(1 for r in rows if r.get("risk_level") == "regulatory_high")

    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric("Draft Changes", total)
    k2.metric("Pending Review", pending_cnt)
    k3.metric("Accepted / Edited", f"{accepted_cnt} / {edited_cnt}")
    k4.metric("High-Risk Regulatory", high_risk_cnt)
    k5.metric("Do-Not-Change Locks", len(locks))

    with st.expander("Preview Exact 6-Column Agency Table", expanded=False):
        st.dataframe(build_six_column_dataframe(rows), use_container_width=True, hide_index=True)

    # Interactive row cards (outside st.form so Edit/Reject fields expand immediately on click)
    row_controls: list[dict[str, Any]] = []

    for idx, row in enumerate(rows, start=1):
        row_id = row["row_id"]
        status = row.get("review_status", "pending")
        risk_badge = _RISK_BADGES.get(row.get("risk_level", ""), "⚪ Standard")
        status_badge = _STATUS_BADGES.get(status, status)
        deriv_badge = _DERIVATION_BADGES.get(row.get("derivation_type", ""), "")

        with st.container(border=True):
            hdr_left, hdr_right = st.columns([2.5, 1.5])
            with hdr_left:
                rule_tag = f" · `{row['rule_id']}`" if row.get("rule_id") else ""
                st.markdown(f"#### {idx}. {row.get('element', 'Element')} `{row_id}`")
                st.caption(f"{risk_badge}  |  {deriv_badge}{rule_tag}  |  Current Status: **{status_badge}**")
            with hdr_right:
                action_options = (
                    ["Accept", "Edit", "Reject (Move to Do Not Change)", "Keep Pending"]
                    if status == "pending"
                    else ["Keep Current Status", "Accept", "Edit", "Reject (Move to Do Not Change)"]
                )
                chosen_action = st.selectbox(
                    "Decision",
                    options=action_options,
                    index=0,
                    key=f"rev_action_{thread_id}_{row_id}_{status}",
                )

            c_curr, c_new, c_loc = st.columns([1.2, 1.35, 1.15], gap="medium")
            with c_curr:
                st.caption("Current value on artwork")
                st.code(row.get("current_value", "—"), language=None)
                st.caption("Reason for change")
                st.markdown(row.get("reason_for_change", "—"))

            with c_new:
                st.caption("Proposed new value")
                st.success(row.get("new_value", "—"))
                st.caption("Source provenance")
                st.markdown(f"*{row.get('source', '—')}*")
                if row.get("reviewer_note"):
                    st.caption(f"Previous note: {row['reviewer_note']}")

            with c_loc:
                st.caption("Location on artwork")
                st.markdown(f"**{row.get('location_on_artwork', '—')}**")
                _render_crop(row.get("crop_b64"), row.get("crop_path"), width=190)

            edited_new = None
            edited_loc = None
            edited_reason = None
            note = None

            if chosen_action == "Edit":
                st.markdown("---")
                e1, e2 = st.columns(2)
                edited_new = e1.text_area(
                    "Edited New Value",
                    value=row.get("new_value", ""),
                    height=85,
                    key=f"rev_edit_new_{thread_id}_{row_id}",
                )
                edited_loc = e2.text_input(
                    "Edited Location on Artwork",
                    value=row.get("location_on_artwork", ""),
                    key=f"rev_edit_loc_{thread_id}_{row_id}",
                )
                edited_reason = e2.text_input(
                    "Edited Reason for Change",
                    value=row.get("reason_for_change", ""),
                    key=f"rev_edit_reason_{thread_id}_{row_id}",
                )
                note = st.text_input(
                    "Reviewer Note (optional)",
                    value=row.get("reviewer_note") or "",
                    key=f"rev_edit_note_{thread_id}_{row_id}",
                    placeholder="e.g., Match 14pt bold Helvetica weight on front panel",
                )
            elif chosen_action == "Reject (Move to Do Not Change)":
                note = st.text_input(
                    "Rejection Rationale (recorded in Do-Not-Change manifest)",
                    value="Excluded by brand manager during review",
                    key=f"rev_rej_note_{thread_id}_{row_id}",
                )

            row_controls.append(
                {
                    "row_id": row_id,
                    "current_status": status,
                    "chosen_action": chosen_action,
                    "edited_new": edited_new,
                    "edited_loc": edited_loc,
                    "edited_reason": edited_reason,
                    "note": note,
                }
            )

    st.markdown("---")
    b1, b2 = st.columns([1.0, 1.3])
    save_clicked = b1.button(
        "Save Review Progress (Sync Rejects to Do-Not-Change)",
        key=f"btn_save_rev_{thread_id}",
        use_container_width=True,
    )
    finalize_clicked = b2.button(
        "Approve & Finalize Agency Brief (Export PDF / CSV / MD)",
        type="primary",
        key=f"btn_finalize_rev_{thread_id}",
        use_container_width=True,
    )

    if not save_clicked and not finalize_clicked:
        return None

    decisions: list[RowReviewDecision] = []
    still_pending_ids: list[str] = []

    for ctrl in row_controls:
        rid = ctrl["row_id"]
        act = ctrl["chosen_action"]

        if act == "Accept":
            decisions.append(RowReviewDecision(row_id=rid, action="accept"))
        elif act == "Edit":
            new_val = (ctrl["edited_new"] or "").strip()
            loc_val = (ctrl["edited_loc"] or "").strip()
            reason_val = (ctrl["edited_reason"] or "").strip()
            if not any([new_val, loc_val, reason_val]):
                st.error(f"Row `{rid}` is set to Edit but all edited fields are empty.")
                return None
            decisions.append(
                RowReviewDecision(
                    row_id=rid,
                    action="edit",
                    edited_new_value=new_val or None,
                    edited_location=loc_val or None,
                    edited_reason=reason_val or None,
                    note=(ctrl["note"] or "").strip() or None,
                )
            )
        elif act == "Reject (Move to Do Not Change)":
            decisions.append(
                RowReviewDecision(
                    row_id=rid,
                    action="reject",
                    note=(ctrl["note"] or "").strip() or "Excluded by brand manager",
                )
            )
        elif act == "Keep Pending":
            still_pending_ids.append(rid)
        # "Keep Current Status" omits row from decisions -> nodes.py preserves accepted/edited state

    if finalize_clicked and still_pending_ids:
        st.warning(
            f"Cannot finalize yet — {len(still_pending_ids)} row(s) are still set to 'Keep Pending' "
            f"({', '.join(still_pending_ids)}). Choose Accept, Edit, or Reject for every row first."
        )
        return None

    return ReviewResumeInput(
        decisions=decisions,
        finalize_now=bool(finalize_clicked),
    )