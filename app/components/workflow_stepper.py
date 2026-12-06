from __future__ import annotations

import html
from typing import Any

from app.theme import render_html


def compute_stage_statuses(
    current_stage: str,
    state_values: dict[str, Any],
    error_message: str | None = None,
) -> list[dict[str, str]]:
    """Map actual LangGraph state into 6 deterministic workflow stage statuses."""
    has_inv = bool(state_values.get("inventory"))
    has_intents = bool(state_values.get("email_intents"))
    has_ripples = bool(
        state_values.get("ripple_findings") or state_values.get("open_questions") is not None
    )
    has_draft = bool(state_values.get("draft_rows"))
    is_final = bool(state_values.get("finalized"))
    open_qs = state_values.get("open_questions") or []

    def _qa_status() -> str:
        if current_stage == "qa_resolution":
            return "awaiting"
        if has_draft or is_final:
            return "skipped" if len(open_qs) == 0 else "completed"
        return "pending"

    def _review_status() -> str:
        if is_final:
            return "completed"
        if current_stage == "brief_review":
            return "awaiting"
        return "pending"

    return [
        {
            "id": "1A",
            "title": "Artwork Ingestion",
            "meta": "Parallel",
            "status": "completed" if has_inv else ("failed" if error_message else "pending"),
        },
        {
            "id": "1B",
            "title": "Email Extraction",
            "meta": "Parallel",
            "status": "completed" if has_intents else ("failed" if error_message else "pending"),
        },
        {
            "id": "3",
            "title": "Cross-Modal Align",
            "meta": "Panel Diff",
            "status": "completed" if (has_inv and has_intents and has_ripples) else "pending",
        },
        {
            "id": "4",
            "title": "CPG Ripple Rules",
            "meta": "CPG 01–08",
            "status": "completed" if (has_inv and has_ripples) else "pending",
        },
        {
            "id": "5",
            "title": "Human Clarification",
            "meta": "Interrupt 1",
            "status": _qa_status(),
        },
        {
            "id": "6",
            "title": "Review & Export",
            "meta": "Interrupt 2",
            "status": _review_status(),
        },
    ]


def render_workflow_stepper(
    current_stage: str,
    state_values: dict[str, Any],
    error_message: str | None = None,
) -> None:
    stages = compute_stage_statuses(current_stage, state_values, error_message)

    icon_map = {
        "completed": ("✓", "var(--success)", "Completed"),
        "awaiting": ("●", "var(--warning)", "Action Required"),
        "running": ("●", "var(--accent)", "Running"),
        "failed": ("✕", "var(--error)", "Failed"),
        "skipped": ("–", "var(--text-muted)", "Bypassed"),
        "pending": ("○", "var(--text-muted)", "Pending"),
    }

    cards_html: list[str] = []
    for s in stages:
        icon, color, label = icon_map.get(s["status"], ("○", "var(--text-muted)", "Pending"))
        border_style = (
            f"border-color:{color};" if s["status"] in {"awaiting", "running", "failed"} else ""
        )
        pulse = (
            "animation:pulseDot 1.6s ease-in-out infinite;"
            if s["status"] in {"awaiting", "running"}
            else ""
        )
        cards_html.append(
            f'<div class="saas-card" style="padding:13px 15px;{border_style}" role="listitem" '
            f'aria-label="{html.escape(s["title"])}: {label}">'
            f'<div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:6px;">'
            f'<span class="mono" style="font-size:11px;color:var(--text-muted);">{html.escape(s["id"])} · {html.escape(s["meta"])}</span>'
            f'<span style="color:{color};font-weight:700;font-size:13px;{pulse}">{icon}</span>'
            f"</div>"
            f'<div style="font-size:13.5px;font-weight:600;color:var(--text-primary);letter-spacing:-0.01em;">{html.escape(s["title"])}</div>'
            f'<div style="font-size:11.5px;font-weight:500;color:{color};margin-top:4px;">{label}</div>'
            f"</div>"
        )

    grid_html = (
        '<div role="list" aria-label="6-stage LangGraph workflow" '
        'style="display:grid;grid-template-columns:repeat(auto-fit,minmax(165px,1fr));gap:12px;margin:8px 0 20px 0;">'
        + "".join(cards_html)
        + "</div>"
    )
    render_html(grid_html)