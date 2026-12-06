from __future__ import annotations

import html
import streamlit as st

DARK_TOKENS = {
    "bg_primary": "#000000",
    "bg_secondary": "#111113",
    "bg_elevated": "#1C1C1E",
    "bg_card": "#1C1C1E",
    "bg_input": "#2C2C2E",
    "bg_glass": "rgba(28, 28, 30, 0.78)",
    "border": "rgba(255, 255, 255, 0.11)",
    "border_strong": "rgba(255, 255, 255, 0.22)",
    "shadow": "0 4px 20px rgba(0, 0, 0, 0.45)",
    "text_primary": "#F5F5F7",
    "text_secondary": "#A1A1A6",
    "text_muted": "#8E8E93",
    "accent": "#0A84FF",
    "accent_hover": "#409CFF",
    "accent_secondary": "#5E5CE6",
    "success": "#30D158",
    "warning": "#FF9F0A",
    "error": "#FF453A",
    "info": "#64D2FF",
}

LIGHT_TOKENS = {
    "bg_primary": "#F5F5F7",
    "bg_secondary": "#EBEBF0",
    "bg_elevated": "#FFFFFF",
    "bg_card": "#FFFFFF",
    "bg_input": "#FFFFFF",
    "bg_glass": "rgba(255, 255, 255, 0.82)",
    "border": "rgba(0, 0, 0, 0.09)",
    "border_strong": "rgba(0, 0, 0, 0.18)",
    "shadow": "0 2px 14px rgba(0, 0, 0, 0.05), 0 1px 2px rgba(0, 0, 0, 0.04)",
    "text_primary": "#1D1D1F",
    "text_secondary": "#515154",
    "text_muted": "#6E6E73",
    "accent": "#0071E3",
    "accent_hover": "#0077ED",
    "accent_secondary": "#5856D6",
    "success": "#248A3D",
    "warning": "#C97A00",
    "error": "#D70015",
    "info": "#0071E3",
}


def render_html(markup: str) -> None:
    """Strip leading indentation so CommonMark never renders HTML as a code block."""
    clean = "\n".join(line.lstrip() for line in markup.splitlines() if line.strip())
    st.markdown(clean, unsafe_allow_html=True)


def get_theme_mode() -> str:
    if "ui_theme" not in st.session_state:
        st.session_state["ui_theme"] = "light"
    return st.session_state["ui_theme"]


def toggle_theme() -> None:
    st.session_state["ui_theme"] = "light" if get_theme_mode() == "dark" else "dark"


def inject_design_system() -> dict[str, str]:
    mode = get_theme_mode()
    t = DARK_TOKENS if mode == "dark" else LIGHT_TOKENS

    css = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500;600&display=swap');

:root {{
    --bg-primary: {t['bg_primary']};
    --bg-secondary: {t['bg_secondary']};
    --bg-elevated: {t['bg_elevated']};
    --bg-card: {t['bg_card']};
    --bg-input: {t['bg_input']};
    --bg-glass: {t['bg_glass']};
    --border: {t['border']};
    --border-strong: {t['border_strong']};
    --shadow: {t['shadow']};
    --text-primary: {t['text_primary']};
    --text-secondary: {t['text_secondary']};
    --text-muted: {t['text_muted']};
    --accent: {t['accent']};
    --accent-hover: {t['accent_hover']};
    --accent-secondary: {t['accent_secondary']};
    --success: {t['success']};
    --warning: {t['warning']};
    --error: {t['error']};
    --info: {t['info']};
}}

/* App Shell & Apple Typography */
html, body, [data-testid="stAppViewContainer"], [data-testid="stMain"], .main {{
    background-color: var(--bg-primary) !important;
    color: var(--text-primary) !important;
    font-family: -apple-system, BlinkMacSystemFont, "SF Pro Display", "SF Pro Text", "Inter", sans-serif !important;
    -webkit-font-smoothing: antialiased;
    transition: background-color 220ms ease, color 220ms ease;
}}

[data-testid="stHeader"] {{
    background-color: transparent !important;
}}

[data-testid="stSidebar"], [data-testid="stSidebar"] > div:first-child {{
    background-color: var(--bg-secondary) !important;
    border-right: 1px solid var(--border) !important;
}}

/* Force crisp high-contrast text across ALL Streamlit native widgets in Light & Dark mode */
[data-testid="stAppViewContainer"] p,
[data-testid="stAppViewContainer"] li,
[data-testid="stAppViewContainer"] label,
[data-testid="stAppViewContainer"] [data-testid="stMarkdownContainer"],
[data-testid="stAppViewContainer"] [data-testid="stWidgetLabel"] p,
[data-testid="stAppViewContainer"] [data-testid="stRadio"] label span,
[data-testid="stAppViewContainer"] [data-testid="stCheckbox"] label span,
[data-testid="stAppViewContainer"] [data-testid="stMetricValue"],
[data-testid="stSidebar"] p,
[data-testid="stSidebar"] span,
[data-testid="stSidebar"] label,
[data-testid="stSidebar"] h1,
[data-testid="stSidebar"] h2,
[data-testid="stSidebar"] h3,
[data-testid="stSidebar"] h4 {{
    color: var(--text-primary) !important;
}}

[data-testid="stCaptionContainer"],
[data-testid="stCaptionContainer"] p,
[data-testid="stMetricLabel"] p {{
    color: var(--text-secondary) !important;
}}

h1, h2, h3, h4 {{
    font-family: -apple-system, BlinkMacSystemFont, "SF Pro Display", "Inter", sans-serif !important;
    letter-spacing: -0.025em !important;
    font-weight: 600 !important;
    color: var(--text-primary) !important;
}}

code, pre, .mono {{
    font-family: "SF Mono", "JetBrains Mono", ui-monospace, monospace !important;
}}

[data-testid="stAppViewContainer"] code {{
    background-color: var(--bg-secondary) !important;
    color: var(--text-primary) !important;
    border: 1px solid var(--border);
    border-radius: 6px;
    padding: 1px 6px;
}}

/* Inputs, Text Areas & Selectboxes (Apple Rounded Controls) */
textarea, input[type="text"],
[data-baseweb="input"] input,
[data-baseweb="textarea"] textarea {{
    background-color: var(--bg-input) !important;
    color: var(--text-primary) !important;
    border: 1px solid var(--border) !important;
    border-radius: 10px !important;
    caret-color: var(--accent) !important;
}}

textarea::placeholder, input::placeholder {{
    color: var(--text-muted) !important;
}}

[data-baseweb="select"] > div {{
    background-color: var(--bg-input) !important;
    color: var(--text-primary) !important;
    border: 1px solid var(--border) !important;
    border-radius: 10px !important;
}}

[data-baseweb="select"] span,
[data-baseweb="select"] svg {{
    color: var(--text-primary) !important;
    fill: var(--text-primary) !important;
}}

/* Dropdown Popover Menu */
[data-baseweb="popover"] ul,
[data-baseweb="menu"] {{
    background-color: var(--bg-elevated) !important;
    border: 1px solid var(--border) !important;
    border-radius: 12px !important;
    box-shadow: var(--shadow) !important;
}}

[data-baseweb="menu"] li,
[data-baseweb="menu"] li span {{
    color: var(--text-primary) !important;
}}

/* File Uploader Dropzone */
[data-testid="stFileUploaderDropzone"] {{
    background-color: var(--bg-card) !important;
    border: 1.5px dashed var(--border-strong) !important;
    border-radius: 14px !important;
    color: var(--text-primary) !important;
}}

[data-testid="stFileUploaderDropzone"] span,
[data-testid="stFileUploaderDropzone"] small,
[data-testid="stFileUploaderDropzone"] p {{
    color: var(--text-secondary) !important;
}}

/* Tabs & Expanders */
[data-testid="stTabs"] button[role="tab"] {{
    color: var(--text-secondary) !important;
    font-weight: 500 !important;
}}

[data-testid="stTabs"] button[role="tab"][aria-selected="true"] {{
    color: var(--accent) !important;
    border-bottom-color: var(--accent) !important;
}}

[data-testid="stExpander"] {{
    background-color: var(--bg-card) !important;
    border: 1px solid var(--border) !important;
    border-radius: 14px !important;
    box-shadow: var(--shadow);
}}

[data-testid="stExpander"] summary,
[data-testid="stExpander"] summary p {{
    color: var(--text-primary) !important;
}}

/* Apple-Style Buttons */
.stButton > button, .stDownloadButton > button {{
    border-radius: 999px !important;
    border: 1px solid var(--border) !important;
    background-color: var(--bg-elevated) !important;
    color: var(--text-primary) !important;
    font-weight: 500 !important;
    padding: 0.48rem 1.15rem !important;
    box-shadow: 0 1px 2px rgba(0,0,0,0.04);
    transition: all 160ms cubic-bezier(0.25, 0.1, 0.25, 1) !important;
}}

.stButton > button:hover, .stDownloadButton > button:hover {{
    border-color: var(--border-strong) !important;
    transform: translateY(-1px);
}}

.stButton > button[kind="primary"], .stDownloadButton > button[kind="primary"] {{
    background-color: var(--accent) !important;
    border-color: var(--accent) !important;
    color: #FFFFFF !important;
    box-shadow: 0 2px 10px rgba(0, 113, 227, 0.28) !important;
}}

.stButton > button[kind="primary"]:hover, .stDownloadButton > button[kind="primary"]:hover {{
    background-color: var(--accent-hover) !important;
    border-color: var(--accent-hover) !important;
}}

.stButton > button[kind="primary"] p,
.stDownloadButton > button[kind="primary"] p {{
    color: #FFFFFF !important;
}}

/* Apple Frosted Surface Cards & Top Bar */
.saas-card {{
    background: var(--bg-card);
    border: 1px solid var(--border);
    border-radius: 14px;
    padding: 14px 16px;
    box-shadow: var(--shadow);
    transition: border-color 180ms ease, transform 180ms cubic-bezier(0.25, 0.1, 0.25, 1), box-shadow 180ms ease;
    animation: fadeSlideUp 240ms ease-out both;
}}

.saas-card:hover {{
    border-color: var(--border-strong);
    transform: translateY(-2px);
}}

.workspace-topbar {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 12px 18px;
    margin-bottom: 18px;
    background: var(--bg-glass);
    backdrop-filter: blur(18px);
    -webkit-backdrop-filter: blur(18px);
    border: 1px solid var(--border);
    border-radius: 14px;
    box-shadow: var(--shadow);
    font-size: 13px;
    color: var(--text-secondary);
}}

/* Apple Pill Badges */
.badge {{
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 3px 10px;
    border-radius: 999px;
    font-size: 11.5px;
    font-weight: 600;
    letter-spacing: -0.01em;
    border: 1px solid transparent;
}}
.badge-conflict {{ background: rgba(255, 59, 48, 0.12); color: var(--error); border-color: rgba(255, 59, 48, 0.28); }}
.badge-regulatory {{ background: rgba(255, 159, 10, 0.14); color: var(--warning); border-color: rgba(255, 159, 10, 0.32); }}
.badge-proposed {{ background: rgba(88, 86, 214, 0.12); color: var(--accent-secondary); border-color: rgba(88, 86, 214, 0.28); }}
.badge-approved {{ background: rgba(48, 209, 88, 0.13); color: var(--success); border-color: rgba(48, 209, 88, 0.30); }}
.badge-protected {{ background: rgba(142, 142, 147, 0.14); color: var(--text-secondary); border-color: var(--border); }}

@keyframes fadeSlideUp {{
    from {{ opacity: 0; transform: translateY(6px); }}
    to {{ opacity: 1; transform: translateY(0); }}
}}

@keyframes pulseDot {{
    0%, 100% {{ opacity: 1; transform: scale(1); }}
    50% {{ opacity: 0.45; transform: scale(0.82); }}
}}

@media (prefers-reduced-motion: reduce) {{
    *, *::before, *::after {{
        animation-duration: 0.01ms !important;
        transition-duration: 0.01ms !important;
    }}
}}
</style>
"""
    render_html(css)
    return t


def status_badge(label: str, variant: str = "protected") -> str:
    safe_label = html.escape(label)
    safe_variant = variant if variant in {"conflict", "regulatory", "proposed", "approved", "protected"} else "protected"
    return f'<span class="badge badge-{safe_variant}">{safe_label}</span>'