from __future__ import annotations

from collections import defaultdict
from typing import Any

import streamlit as st

from src.graph.state import QAResumeInput
from src.schemas import UserResolution

_ISSUE_LABELS: dict[str, tuple[str, str]] = {
    "conflict": ("🔴 CONFLICT", "Email disagrees with current artwork or creates mislabeling risk"),
    "missing_data": ("🟠 MISSING REGULATED DATA", "Requires brand manager or lab input (never guessed)"),
    "confirm_derived": ("🔵 AUTO-DERIVED CHECK", "Deterministic CPG ripple calculation requiring sign-off"),
}

_TOPIC_TITLES: dict[str, str] = {
    "weight": "1. Net Weight & Servings Math",
    "recipe_nutrition": "2. Recipe, QUID & Nutrition Table",
    "claims": "3. Dietary Badges & Honey Claims",
    "barcode": "4. Barcode / GTIN Hold",
    "copy": "5. Marketing Copy & Fit",
    "packaging_dieline": "6. Packaging Structure & Dieline",
}

_CUSTOM_OPTION = "Custom answer (enter below)..."


def render_qa_panel(
    qa_payload: dict[str, Any],
    thread_id: str,
) -> QAResumeInput | None:
    """
    Render Interrupt 1 Q&A form.
    Returns a validated QAResumeInput when the user submits all answers, otherwise None.
    """
    questions: list[dict[str, Any]] = qa_payload.get("questions", [])
    st.subheader("Step 2 — Resolve Conflicts & Missing Specifications (Interrupt 1)")
    st.info(
        qa_payload.get(
            "summary_message",
            "Resolve the detected conflicts and CPG ripple gaps before drafting the agency brief.",
        )
    )

    if not questions:
        st.success("No open questions remain.")
        return QAResumeInput(resolutions=[])

    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for q in questions:
        grouped[q.get("topic", "other")].append(q)

    ordered_topics = [t for t in _TOPIC_TITLES if t in grouped] + [
        t for t in grouped if t not in _TOPIC_TITLES
    ]

    with st.form(key=f"qa_form_{thread_id}", clear_on_submit=False):
        collected_widgets: list[dict[str, Any]] = []

        for topic in ordered_topics:
            st.markdown(f"### {_TOPIC_TITLES.get(topic, topic.replace('_', ' ').title())}")
            for q in grouped[topic]:
                qid = q["question_id"]
                issue_type = q.get("issue_type", "missing_data")
                badge, _ = _ISSUE_LABELS.get(issue_type, ("⚪ CHECK", ""))
                blocking_tag = " · **Blocking**" if q.get("blocking", True) else " · *Optional*"

                with st.container(border=True):
                    st.markdown(f"**[{qid}] {badge}** `{q.get('rule_id', '')}`{blocking_tag}")
                    st.markdown(q.get("question_text", ""))

                    ev_art, ev_email = st.columns(2)
                    with ev_art:
                        st.caption("Current Artwork Evidence")
                        st.code(q.get("artwork_evidence", "—"), language=None)
                    with ev_email:
                        st.caption("Product Team Email Evidence")
                        st.code(q.get("email_evidence", "—"), language=None)

                    options = list(q.get("suggested_options") or [])
                    radio_choices = options + [_CUSTOM_OPTION]

                    selected_opt = st.radio(
                        "Choose decision",
                        options=radio_choices,
                        index=0,
                        key=f"qa_opt_{thread_id}_{qid}",
                    )
                    custom_text = st.text_input(
                        "Custom answer or exact agency values (used if 'Custom answer' is selected, or appended as extra detail)",
                        value="",
                        key=f"qa_custom_{thread_id}_{qid}",
                        placeholder="e.g., Energy 440 kcal | Fat 16.2 g | Sugars 13.5 g per 100 g",
                    )

                    default_apply = True
                    if (
                        not q.get("blocking", True)
                        and options
                        and ("keep existing" in options[0].lower() or "no structural resize" in options[0].lower())
                    ):
                        default_apply = False

                    apply_change = st.checkbox(
                        "Include this decision as an active change row in the brief (uncheck to lock unchanged in 'Do Not Change')",
                        value=default_apply,
                        key=f"qa_apply_{thread_id}_{qid}",
                    )

                    collected_widgets.append(
                        {
                            "question_id": qid,
                            "selected_opt": selected_opt,
                            "custom_text": custom_text,
                            "apply_change": apply_change,
                            "blocking": q.get("blocking", True),
                        }
                    )

        submitted = st.form_submit_button(
            "Submit Resolutions & Draft Revision Brief ->",
            type="primary",
            use_container_width=True,
        )

    if not submitted:
        return None

    resolutions: list[UserResolution] = []
    missing_custom: list[str] = []

    for item in collected_widgets:
        qid = item["question_id"]
        sel = item["selected_opt"]
        custom = item["custom_text"].strip()

        if sel == _CUSTOM_OPTION:
            if not custom:
                missing_custom.append(qid)
                continue
            final_answer = custom
            chosen_opt = None
        else:
            final_answer = f"{sel} — {custom}" if custom else sel
            chosen_opt = sel

        resolutions.append(
            UserResolution(
                question_id=qid,
                answer=final_answer,
                selected_option=chosen_opt,
                apply_change=bool(item["apply_change"]),
            )
        )

    if missing_custom:
        st.error(
            f"Please enter custom answer text for: {', '.join(missing_custom)} "
            "(or choose one of the suggested options)."
        )
        return None

    return QAResumeInput(resolutions=resolutions)