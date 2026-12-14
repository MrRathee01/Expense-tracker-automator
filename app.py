import base64
import hashlib
import html
import os
import uuid
from datetime import date
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from streamlit.errors import StreamlitSecretNotFoundError
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError

from anomalies import RULE_LABELS
from categorise import CATEGORIES
from chart_config import validate_chart_configuration
from clean import COLUMN_LABELS, infer_column_mapping
from custom_checks import OPERATOR_LABELS, validate_custom_rules
from review import ReviewService
from session_upload import (
    DEFAULT_UPLOAD_CHECKS,
    process_upload,
    profile_upload,
    read_uploaded_frame,
)


st.set_page_config(
    page_title="Expense Tracker — Track. Save. Grow.",
    page_icon="💳",
    layout="wide",
)


def _llm_settings_from_streamlit_secrets() -> dict[str, str]:
    try:
        secrets = st.secrets
    except StreamlitSecretNotFoundError:
        return {}
    settings = {
        "LLM_API_KEY": str(secrets.get("LLM_API_KEY", "") or "").strip(),
        "LLM_MODEL": str(secrets.get("LLM_MODEL", "") or "").strip(),
        "LLM_BASE_URL": str(secrets.get("LLM_BASE_URL", "") or "").strip(),
    }
    os.environ.update(settings)
    return {key: os.environ[key] for key in settings}


def _load_hero_image_data_uri() -> str:
    image_path = Path(__file__).parent / "assets" / "hero_illustration.jpg"
    if not image_path.exists():
        return ""
    encoded = base64.b64encode(image_path.read_bytes()).decode("ascii")
    return f"data:image/jpeg;base64,{encoded}"


HERO_IMAGE_URI = _load_hero_image_data_uri()
st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@500;600&family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap');

    :root {
        --ink: #0f172a;
        --ink-soft: #334155;
        --muted: #64748b;
        --line: #e2e8f0;
        --line-strong: #cbd5e1;
        --paper: #f2f6ff;
        --surface: #ffffff;
        --blue: #2563eb;
        --blue-bright: #3b82f6;
        --emerald: #2563eb;
        --indigo: #6366f1;
        --amber: #f59e0b;
        --rose: #f43f5e;
        --violet: #8b5cf6;
        --mint: #10b981;
        --font-sans: 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
        --font-mono: 'JetBrains Mono', ui-monospace, SFMono-Regular, monospace;
    }

    html, body, [class*="css"], .stApp {
        font-family: var(--font-sans);
    }

    .stApp {
        background:
            radial-gradient(58rem 30rem at 6% -2%, rgba(59, 130, 246, 0.14), transparent 58%),
            radial-gradient(48rem 26rem at 94% 4%, rgba(6, 182, 212, 0.11), transparent 55%),
            linear-gradient(180deg, #eef4ff 0%, #f6f9ff 45%, #f8fafc 100%);
        color: var(--ink);
    }

    [data-testid="stHeader"] { background: transparent; }
    [data-testid="stAppViewContainer"] .main .block-container {
        max-width: 1440px;
        padding: 1.4rem 2.25rem 4rem;
    }

    /* --- Bright Airy Fintech Hero --- */
    .brand-hero {
        position: relative;
        isolation: isolate;
        overflow: hidden;
        padding: 1.5rem 1.85rem;
        margin: 0 0 1.35rem;
        border: 1px solid rgba(255, 255, 255, 0.9);
        border-radius: 26px;
        color: var(--ink);
        background:
            radial-gradient(circle at 88% 20%, rgba(59, 130, 246, 0.14), transparent 44%),
            radial-gradient(circle at 12% 85%, rgba(16, 185, 129, 0.09), transparent 42%),
            linear-gradient(135deg, #ffffff 0%, #f5f9ff 62%, #ebf3ff 100%);
        box-shadow:
            0 18px 46px -14px rgba(37, 99, 235, 0.14),
            0 4px 14px rgba(15, 23, 42, 0.04);
    }
    .hero-topline, .brand-lockup, .hero-chip {
        display: flex;
        align-items: center;
    }
    .hero-topline { justify-content: space-between; margin-bottom: 1.1rem; }
    .brand-lockup { gap: 0.75rem; }
    .brand-glyph {
        display: grid;
        width: 2.5rem;
        height: 2.5rem;
        place-items: center;
        border-radius: 13px;
        background: linear-gradient(145deg, #3b82f6 0%, #2563eb 100%);
        box-shadow: 0 8px 18px rgba(37, 99, 235, 0.28);
    }
    .brand-glyph svg { width: 1.35rem; height: 1.35rem; }
    .brand-name { font-size: 0.88rem; font-weight: 800; letter-spacing: 0.08em; color: var(--ink); }
    .brand-subtitle {
        display: block;
        margin-top: 0.08rem;
        font-size: 0.68rem;
        font-weight: 600;
        letter-spacing: 0.06em;
        color: var(--muted);
    }
    .hero-chip {
        gap: 0.48rem;
        padding: 0.42rem 0.85rem;
        border: 1px solid #bfdbfe;
        border-radius: 999px;
        color: #1d4ed8;
        background: #eff6ff;
        font-size: 0.66rem;
        font-weight: 700;
        letter-spacing: 0.07em;
    }
    .pulse-dot {
        width: 0.46rem;
        height: 0.46rem;
        border-radius: 50%;
        background: #10b981;
        box-shadow: 0 0 0 4px rgba(16, 185, 129, 0.18);
    }
    .hero-main {
        display: grid;
        grid-template-columns: minmax(0, 1fr) minmax(20rem, 1.05fr);
        gap: 1.8rem;
        align-items: center;
    }
    .hero-kicker {
        margin: 0 0 0.5rem;
        color: #2563eb;
        font-size: 0.72rem;
        font-weight: 800;
        letter-spacing: 0.14em;
        text-transform: uppercase;
    }
    .hero-title {
        margin: 0;
        color: var(--ink);
        font-size: clamp(2rem, 3.6vw, 3rem);
        font-weight: 800;
        line-height: 1.06;
        letter-spacing: -0.04em;
    }
    .hero-title span {
        background: linear-gradient(95deg, #2563eb 0%, #06b6d4 100%);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
    }
    .hero-description {
        max-width: 34rem;
        margin: 0.7rem 0 0;
        color: var(--ink-soft);
        font-size: 0.96rem;
        line-height: 1.6;
    }
    .hero-checks {
        display: flex;
        flex-wrap: wrap;
        gap: 0.55rem;
        margin-top: 1.15rem;
    }
    .hero-check-pill {
        display: inline-flex;
        align-items: center;
        gap: 0.4rem;
        padding: 0.42rem 0.78rem;
        border: 1px solid #dbeafe;
        border-radius: 999px;
        background: #ffffff;
        color: var(--ink-soft);
        font-size: 0.74rem;
        font-weight: 650;
        box-shadow: 0 2px 8px rgba(37, 99, 235, 0.06);
    }
    .hero-check-icon {
        display: inline-grid;
        place-items: center;
        width: 1.1rem;
        height: 1.1rem;
        border-radius: 50%;
        background: #d1fae5;
        color: #059669;
        font-size: 0.68rem;
        font-weight: 800;
    }
    .hero-visual {
        position: relative;
        border-radius: 20px;
        overflow: hidden;
        border: 1px solid rgba(191, 219, 254, 0.85);
        background: #e8f1ff;
        box-shadow: 0 16px 36px -10px rgba(37, 99, 235, 0.22);
    }
    .hero-visual img {
        display: block;
        width: 100%;
        height: auto;
        object-fit: contain;
    }

    /* --- Workspace Intro --- */
    .workspace-intro {
        display: flex;
        justify-content: space-between;
        gap: 1rem;
        align-items: center;
        margin: 0.25rem 0 0.9rem;
        padding: 0.95rem 1.25rem;
        border: 1px solid var(--line);
        border-radius: 16px;
        background: rgba(255, 255, 255, 0.92);
        box-shadow: 0 2px 10px rgba(15, 36, 32, 0.03);
    }
    .workspace-intro h2 { margin: 0; color: var(--ink); font-size: 1.06rem; font-weight: 700; letter-spacing: -0.02em; }
    .workspace-intro p { margin: 0.18rem 0 0; color: var(--muted); font-size: 0.82rem; }
    .workspace-mode {
        flex: 0 0 auto;
        padding: 0.4rem 0.78rem;
        border: 1px solid #bfdbfe;
        border-radius: 999px;
        color: #1d4ed8;
        background: #eff6ff;
        font-family: var(--font-mono);
        font-size: 0.64rem;
        font-weight: 600;
        letter-spacing: 0.06em;
    }

    /* --- Automation Status Strip --- */
    .automation-strip {
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        justify-content: space-between;
        gap: 1rem;
        margin: 0 0 1.2rem;
        padding: 0.82rem 1.25rem;
        border: 1px solid #dbeafe;
        border-radius: 18px;
        background: linear-gradient(90deg, #ffffff 0%, #f8fbff 100%);
        box-shadow: 0 4px 16px rgba(37, 99, 235, 0.045);
    }
    .automation-title {
        display: flex;
        align-items: center;
        gap: 0.6rem;
        font-size: 0.86rem;
        font-weight: 750;
        color: var(--ink);
    }
    .automation-gear {
        display: inline-grid;
        place-items: center;
        width: 1.9rem;
        height: 1.9rem;
        border-radius: 10px;
        background: #eff6ff;
        color: var(--blue);
        font-size: 0.95rem;
    }
    .automation-items {
        display: flex;
        flex-wrap: wrap;
        gap: 1.15rem;
        align-items: center;
    }
    .automation-item {
        display: inline-flex;
        align-items: center;
        gap: 0.4rem;
        font-size: 0.78rem;
        font-weight: 600;
        color: var(--ink-soft);
    }
    .automation-toggle {
        padding: 0.25rem 0.65rem;
        border-radius: 999px;
        background: #d1fae5;
        color: #065f46;
        font-family: var(--font-mono);
        font-size: 0.65rem;
        font-weight: 700;
    }

    /* --- Section Headings --- */
    .section-heading { margin: 0.4rem 0 1.05rem; }
    .section-heading span {
        color: var(--emerald);
        font-size: 0.66rem;
        font-weight: 800;
        letter-spacing: 0.14em;
        text-transform: uppercase;
    }
    .section-heading h2 { margin: 0.18rem 0 0; color: var(--ink); font-size: 1.45rem; font-weight: 750; letter-spacing: -0.035em; }
    .section-heading p { margin: 0.2rem 0 0; color: var(--muted); font-size: 0.84rem; }

    .sub-section-title {
        display: flex;
        align-items: center;
        justify-content: space-between;
        margin: 0.5rem 0 0.65rem;
        padding-bottom: 0.45rem;
        border-bottom: 1px solid var(--line);
    }
    .sub-section-title h3 {
        margin: 0;
        font-size: 0.96rem;
        font-weight: 700;
        color: var(--ink);
        letter-spacing: -0.015em;
    }
    .sub-section-title span {
        font-family: var(--font-mono);
        font-size: 0.68rem;
        color: var(--muted);
    }

    /* --- Custom Bento KPI Grid --- */
    .kpi-grid {
        display: grid;
        grid-template-columns: repeat(4, minmax(0, 1fr));
        gap: 1rem;
        margin: 0.25rem 0 1.35rem;
    }
    .kpi-card {
        position: relative;
        overflow: hidden;
        padding: 1.15rem 1.25rem 1.05rem;
        border: 1px solid var(--line);
        border-radius: 18px;
        background: var(--surface);
        box-shadow: 0 4px 18px rgba(15, 36, 32, 0.035);
        transition: transform 0.18s ease, box-shadow 0.18s ease, border-color 0.18s ease;
    }
    .kpi-card:hover {
        transform: translateY(-2px);
        box-shadow: 0 12px 26px rgba(15, 36, 32, 0.07);
        border-color: var(--line-strong);
    }
    .kpi-card::before {
        content: "";
        position: absolute;
        top: 0;
        left: 0;
        right: 0;
        height: 3px;
        background: var(--kpi-accent, var(--emerald));
    }
    .kpi-top {
        display: flex;
        align-items: center;
        justify-content: space-between;
        margin-bottom: 0.55rem;
    }
    .kpi-label {
        color: var(--muted);
        font-size: 0.74rem;
        font-weight: 700;
        letter-spacing: 0.04em;
        text-transform: uppercase;
    }
    .kpi-badge {
        padding: 0.18rem 0.5rem;
        border-radius: 999px;
        font-family: var(--font-mono);
        font-size: 0.65rem;
        font-weight: 600;
        color: var(--kpi-accent, var(--emerald));
        background: var(--kpi-tint, rgba(15, 118, 110, 0.1));
    }
    .kpi-value {
        color: var(--ink);
        font-size: 1.85rem;
        font-weight: 800;
        letter-spacing: -0.04em;
        line-height: 1.12;
        font-variant-numeric: tabular-nums;
    }
    .kpi-sub {
        margin-top: 0.42rem;
        color: var(--muted);
        font-size: 0.74rem;
        font-weight: 500;
    }

    /* --- Streamlit Native Metrics (inside expanders) --- */
    [data-testid="stMetric"] {
        position: relative;
        min-height: 6.2rem;
        overflow: hidden;
        padding: 1rem 1.15rem;
        border: 1px solid var(--line);
        border-radius: 16px;
        background: var(--surface);
        box-shadow: 0 4px 14px rgba(15, 36, 32, 0.03);
    }
    [data-testid="stMetricLabel"] { color: var(--muted); font-size: 0.76rem; font-weight: 650; }
    [data-testid="stMetricValue"] {
        color: var(--ink);
        font-size: 1.65rem;
        font-weight: 800;
        letter-spacing: -0.03em;
        font-variant-numeric: tabular-nums;
    }

    /* --- Tabs --- */
    .stTabs [data-baseweb="tab-list"] {
        gap: 0.4rem;
        border-bottom: 1px solid var(--line);
        margin-bottom: 0.6rem;
    }
    .stTabs [data-baseweb="tab"] {
        height: 2.75rem;
        padding: 0 1.15rem;
        border-radius: 10px 10px 0 0;
        color: var(--muted);
        font-weight: 650;
        font-size: 0.88rem;
    }
    .stTabs [data-baseweb="tab"][aria-selected="true"] {
        color: var(--emerald);
        font-weight: 750;
    }

    /* --- Cards, Charts, Tables, Expanders --- */
    [data-testid="stExpander"] {
        overflow: hidden;
        border: 1px solid var(--line);
        border-radius: 15px;
        background: var(--surface);
        box-shadow: 0 2px 10px rgba(15, 36, 32, 0.025);
    }
    [data-testid="stExpander"] summary { color: var(--ink); font-weight: 650; }
    [data-testid="stDataFrame"], [data-testid="stPlotlyChart"] {
        overflow: hidden;
        border: 1px solid var(--line);
        border-radius: 18px;
        background: var(--surface);
        box-shadow: 0 4px 20px rgba(15, 36, 32, 0.035);
        padding: 0.25rem;
    }

    /* --- Review Dossier Card --- */
    .dossier-card {
        padding: 1.25rem 1.4rem;
        margin: 0.65rem 0 1rem;
        border: 1px solid var(--line);
        border-radius: 18px;
        background: var(--surface);
        box-shadow: 0 6px 22px rgba(15, 36, 32, 0.04);
    }
    .dossier-head {
        display: flex;
        flex-wrap: wrap;
        justify-content: space-between;
        align-items: flex-start;
        gap: 1rem;
        padding-bottom: 0.95rem;
        border-bottom: 1px solid var(--line);
    }
    .dossier-vendor {
        font-size: 1.25rem;
        font-weight: 800;
        color: var(--ink);
        letter-spacing: -0.025em;
    }
    .dossier-meta {
        margin-top: 0.22rem;
        color: var(--muted);
        font-size: 0.78rem;
        font-family: var(--font-mono);
    }
    .dossier-amount {
        font-size: 1.5rem;
        font-weight: 800;
        color: var(--emerald);
        font-variant-numeric: tabular-nums;
        letter-spacing: -0.03em;
    }
    .dossier-grid {
        display: grid;
        grid-template-columns: repeat(3, minmax(0, 1fr));
        gap: 1rem;
        margin-top: 0.95rem;
    }
    .dossier-field-label {
        font-size: 0.67rem;
        font-weight: 700;
        letter-spacing: 0.08em;
        text-transform: uppercase;
        color: var(--muted);
        margin-bottom: 0.25rem;
    }
    .dossier-field-value {
        font-size: 0.88rem;
        font-weight: 650;
        color: var(--ink);
    }
    .confidence-track {
        width: 100%;
        height: 7px;
        border-radius: 999px;
        background: #e2e8f0;
        overflow: hidden;
        margin-top: 0.35rem;
    }
    .confidence-fill {
        height: 100%;
        border-radius: 999px;
    }
    .flag-pills {
        display: flex;
        flex-wrap: wrap;
        gap: 0.35rem;
        margin-top: 0.2rem;
    }
    .flag-pill {
        padding: 0.2rem 0.55rem;
        border-radius: 999px;
        font-family: var(--font-mono);
        font-size: 0.68rem;
        font-weight: 600;
        color: #be123c;
        background: #ffe4e6;
        border: 1px solid #fecdd3;
    }
    .flag-pill-ok {
        color: #0f766e;
        background: #ccfbf1;
        border: 1px solid #99f6e4;
    }

    /* --- Inputs & Controls --- */
    [data-baseweb="select"] > div, [data-testid="stTextInput"] input,
    [data-testid="stNumberInput"] input, [data-testid="stTextArea"] textarea {
        border-color: var(--line-strong);
        border-radius: 11px;
        background: var(--surface);
    }
    [data-testid="stRadio"] > div {
        gap: 0.4rem;
        padding: 0.45rem 0.7rem;
        border: 1px solid var(--line);
        border-radius: 14px;
        background: var(--surface);
        box-shadow: 0 2px 8px rgba(15, 36, 32, 0.025);
    }
    [data-testid="stFileUploaderDropzone"] {
        border: 1.5px dashed #60a5fa;
        border-radius: 18px;
        background: linear-gradient(180deg, #ffffff 0%, #eff6ff 100%);
    }
    div[data-testid="stButton"] > button, [data-testid="stDownloadButton"] > button {
        min-height: 2.55rem;
        border: 1px solid var(--line-strong);
        border-radius: 12px;
        color: var(--ink);
        background: var(--surface);
        font-weight: 650;
        transition: transform 0.15s ease, box-shadow 0.15s ease, border-color 0.15s ease;
    }
    div[data-testid="stButton"] > button:hover, [data-testid="stDownloadButton"] > button:hover {
        transform: translateY(-1px);
        border-color: var(--blue);
        box-shadow: 0 8px 18px rgba(37, 99, 235, 0.12);
        color: var(--blue);
    }
    div[data-testid="stButton"] > button[kind="primary"] {
        border-color: var(--blue);
        color: #ffffff;
        background: linear-gradient(135deg, #2563eb 0%, #3b82f6 100%);
        box-shadow: 0 8px 20px rgba(37, 99, 235, 0.25);
    }
    [data-testid="stAlert"] { border-radius: 14px; }

    @media (max-width: 980px) {
        .kpi-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
        .dossier-grid { grid-template-columns: 1fr; }
    }
    @media (max-width: 850px) {
        [data-testid="stAppViewContainer"] .main .block-container { padding: 1rem 1rem 2.5rem; }
        .brand-hero { padding: 1.2rem; border-radius: 20px; }
        .hero-main { grid-template-columns: 1fr; gap: 1.2rem; padding: 1.3rem 0 1.1rem; }
        .signal-card { max-width: none; margin: 0; }
        .hero-chip { font-size: 0.58rem; }
        .hero-footer { flex-wrap: wrap; }
        .workspace-intro { align-items: flex-start; flex-direction: column; }
    }
    @media (max-width: 520px) {
        .kpi-grid { grid-template-columns: 1fr; }
    }
    </style>
    """,
    unsafe_allow_html=True,
)
hero_visual_html = (
    f'<div class="hero-visual"><img src="{HERO_IMAGE_URI}" alt="Expense Tracker Illustration" /></div>'
    if HERO_IMAGE_URI
    else ""
)
st.markdown(
    f"""
    <section class="brand-hero">
      <div class="hero-topline">
        <div class="brand-lockup">
          <span class="brand-glyph">
            <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
              <rect x="3" y="6" width="18" height="13" rx="3" stroke="#ffffff" stroke-width="2"/>
              <path d="M16 12.5h5" stroke="#93C5FD" stroke-width="2" stroke-linecap="round"/>
              <circle cx="16.5" cy="12.5" r="1" fill="#ffffff"/>
            </svg>
          </span>
          <span>
            <span class="brand-name">EXPENSE TRACKER</span>
            <span class="brand-subtitle">Track · Save · Grow</span>
          </span>
        </div>
        <span class="hero-chip"><span class="pulse-dot"></span> PRIVATE BY SESSION</span>
      </div>
      <div class="hero-main">
        <div>
          <p class="hero-kicker">FINANCE OPERATIONS · MADE INTELLIGIBLE</p>
          <h1 class="hero-title">Every expense.<br><span>Clear by design.</span></h1>
          <p class="hero-description">Turn unfamiliar expense files into an explainable review workspace — with automated anomaly checks, custom charts, and human-in-the-loop review.</p>
          <div class="hero-checks">
            <span class="hero-check-pill"><span class="hero-check-icon">✓</span> Flexible Data Mapping</span>
            <span class="hero-check-pill"><span class="hero-check-icon">✓</span> Explainable Checks</span>
            <span class="hero-check-pill"><span class="hero-check-icon">✓</span> Human Review Queue</span>
          </div>
        </div>
        {hero_visual_html}
      </div>
    </section>
    """,
    unsafe_allow_html=True,
)

engine = create_engine("sqlite:///expense_tracker.sqlite")
CHART_PALETTE = [
    "#3B82F6",  # Cobalt Blue
    "#F59E0B",  # Warm Amber
    "#06B6D4",  # Sky Cyan
    "#8B5CF6",  # Soft Violet
    "#10B981",  # Mint Green
    "#F43F5E",  # Coral Rose
    "#6366F1",  # Indigo
    "#14B8A6",  # Teal
    "#EC4899",  # Pink
    "#EA580C",  # Orange
]
px.defaults.template = "plotly_white"
px.defaults.color_discrete_sequence = CHART_PALETTE


def style_plotly_figure(figure, show_legend: bool = True, height: int = 385):
    """Apply a bright, airy cobalt-blue fintech theme to Plotly figures."""
    figure.update_layout(
        font=dict(
            family="Plus Jakarta Sans, -apple-system, BlinkMacSystemFont, sans-serif",
            size=12,
            color="#334155",
        ),
        title=dict(
            font=dict(size=15, color="#0F172A", weight=700),
            x=0.02,
            xanchor="left",
            y=0.95,
        ),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        height=height,
        margin=dict(l=18, r=18, t=54, b=22),
        showlegend=show_legend,
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="right",
            x=1.0,
            title_text="",
            font=dict(size=11, color="#475569"),
        ),
        hoverlabel=dict(
            bgcolor="#0F172A",
            bordercolor="#3B82F6",
            font=dict(color="#F8FAFC", size=12, family="Plus Jakarta Sans, sans-serif"),
        ),
    )
    figure.update_xaxes(
        showgrid=False,
        linecolor="#E2E8F0",
        tickfont=dict(size=11, color="#64748B"),
        title_font=dict(size=11, color="#64748B"),
    )
    figure.update_yaxes(
        gridcolor="#EEF2F6",
        gridwidth=1,
        griddash="dot",
        zeroline=False,
        tickfont=dict(size=11, color="#64748B"),
        title_font=dict(size=11, color="#64748B"),
    )
    return figure


@st.cache_data(ttl=30)
def load_sample_expenses() -> pd.DataFrame:
    with engine.connect() as connection:
        return pd.read_sql(
            text(
                "SELECT e.expense_id, e.txn_id, e.txn_date, e.employee_id, "
                "emp.department, e.description, e.amount, e.currency, e.payment_mode, "
                "e.receipt_no, e.status, v.canonical_name AS vendor, "
                "c.name AS category, p.confidence, p.reason, p.model, "
                "GROUP_CONCAT(DISTINCT CASE WHEN a.resolved = 0 THEN a.rule_code END) AS flags "
                "FROM expense e "
                "JOIN raw_expense re ON re.raw_id = e.raw_id "
                "LEFT JOIN employee emp ON emp.employee_id = e.employee_id "
                "LEFT JOIN vendor v ON v.vendor_id = e.vendor_id "
                "LEFT JOIN prediction p ON p.expense_id = e.expense_id "
                "LEFT JOIN category c ON c.category_id = p.category_id "
                "LEFT JOIN anomaly a ON a.expense_id = e.expense_id "
                "WHERE re.batch_id = (SELECT MAX(batch_id) FROM batch) "
                "GROUP BY e.expense_id "
            ),
            connection,
        )


def save_session_review(
    row_no: int,
    decision: str,
    reviewer: str,
    comment: str,
    category: str | None = None,
) -> None:
    result = st.session_state["upload_results"]
    expenses = result["expenses"].copy()
    row_mask = expenses["row_no"] == row_no
    if category:
        expenses.loc[row_mask, "category"] = category
    expenses.loc[row_mask, "status"] = "rejected" if decision == "rejected" else "approved"
    expenses.loc[row_mask, "flag_resolved"] = True
    expenses.loc[row_mask, "reviewer"] = reviewer.strip() or "Unknown reviewer"
    expenses.loc[row_mask, "reviewed_at"] = pd.Timestamp.now().isoformat(timespec="seconds")
    expenses.loc[row_mask, "comment"] = comment
    expenses.loc[row_mask, "decision"] = decision
    result["expenses"] = expenses
    st.session_state["upload_results"] = result


def format_amount(amount: float, currency: str) -> str:
    symbols = {"INR": "₹", "USD": "$", "GBP": "£", "EUR": "€"}
    symbol = symbols.get(currency, f"{currency} ")
    return f"{symbol}{amount:,.2f}"


def render_custom_check_builder(profile: dict, state_key: str) -> list[dict]:
    rules = st.session_state.setdefault(state_key, [])
    field_keys = list(profile["fields"])
    field_labels = profile["field_labels"]

    with st.expander("Add a custom check"):
        if not field_keys:
            st.info("No usable fields are available for custom checks.")
        else:
            editing_state_key = f"{state_key}_editing"
            editing_id = st.session_state.get(editing_state_key)
            editing = next((rule for rule in rules if rule["id"] == editing_id), None)
            widget_suffix = editing_id or "new"
            rule_name = st.text_input(
                "Check name",
                value=editing.get("name", "") if editing else "",
                key=f"{state_key}_name_{widget_suffix}",
            )
            condition_counts = [1, 2, 3]
            condition_count = st.selectbox(
                "Conditions (all must match)",
                condition_counts,
                index=(
                    condition_counts.index(len(editing["conditions"]))
                    if editing and len(editing["conditions"]) in condition_counts
                    else 0
                ),
                key=f"{state_key}_condition_count_{widget_suffix}",
            )
            conditions = []
            for index in range(condition_count):
                old_condition = (
                    editing["conditions"][index]
                    if editing and index < len(editing["conditions"])
                    else {}
                )
                field = st.selectbox(
                    f"Field {index + 1}",
                    field_keys,
                    index=(
                        field_keys.index(old_condition["field"])
                        if old_condition.get("field") in field_keys
                        else 0
                    ),
                    format_func=lambda value: field_labels[value],
                    key=f"{state_key}_field_{widget_suffix}_{index}",
                )
                field_type = profile["field_types"][field]
                operators = OPERATOR_LABELS[field_type]
                operator = st.selectbox(
                    f"Condition {index + 1}",
                    list(operators),
                    index=(
                        list(operators).index(old_condition["operator"])
                        if old_condition.get("operator") in operators
                        else 0
                    ),
                    format_func=lambda value: operators[value],
                    key=f"{state_key}_operator_{widget_suffix}_{index}_{field_type}",
                )
                condition = {"field": field, "operator": operator}
                if operator not in {"is_missing", "is_not_missing"}:
                    first, second = st.columns(2)
                    field_key = field.replace(" ", "_")
                    if field_type == "numeric":
                        condition["value"] = first.number_input(
                            f"Value {index + 1}",
                            value=float(old_condition.get("value", 0.0)),
                            key=f"{state_key}_value_{widget_suffix}_{index}_{field_type}_{field_key}",
                        )
                        if operator == "between":
                            condition["value2"] = second.number_input(
                                f"Upper value {index + 1}",
                                value=float(old_condition.get("value2", 0.0)),
                                key=f"{state_key}_value2_{widget_suffix}_{index}_{field_type}_{field_key}",
                            )
                    elif field_type == "date":
                        condition["value"] = first.date_input(
                            f"Date {index + 1}",
                            value=pd.Timestamp(old_condition.get("value", date.today())).date(),
                            key=f"{state_key}_value_{widget_suffix}_{index}_{field_type}_{field_key}",
                        ).isoformat()
                        if operator == "between":
                            condition["value2"] = second.date_input(
                                f"End date {index + 1}",
                                value=pd.Timestamp(old_condition.get("value2", date.today())).date(),
                                key=f"{state_key}_value2_{widget_suffix}_{index}_{field_type}_{field_key}",
                            ).isoformat()
                    else:
                        condition["value"] = first.text_input(
                            f"Text value {index + 1}",
                            value=str(old_condition.get("value", "")),
                            key=f"{state_key}_value_{widget_suffix}_{index}_{field_type}_{field_key}",
                        )
                conditions.append(condition)

            button_label = "Save custom check" if editing else "Add custom check"
            if st.button(button_label, key=f"{state_key}_save_{widget_suffix}"):
                new_rule = {
                    "id": editing_id or uuid.uuid4().hex[:8],
                    "name": rule_name,
                    "conditions": conditions,
                    "enabled": editing.get("enabled", True) if editing else True,
                }
                try:
                    st.session_state[state_key] = validate_custom_rules(
                        [rule for rule in rules if rule["id"] != new_rule["id"]]
                        + [new_rule],
                        profile["field_types"],
                    )
                except ValueError as exc:
                    st.error(str(exc))
                else:
                    st.session_state.pop(editing_state_key, None)
                    st.success(f"Saved custom check: {rule_name.strip()}")
            rules = st.session_state[state_key]

        if rules:
            st.markdown("**Your custom checks**")
            for rule in list(rules):
                condition_summary = " AND ".join(
                    f"{field_labels.get(condition['field'], condition['field'])} "
                    f"{OPERATOR_LABELS[condition['field_type']][condition['operator']]}"
                    + (
                        (
                            f" {condition['value']} and {condition['value2']}"
                            if condition["operator"] == "between"
                            else f" {condition['value']}"
                        )
                        if "value" in condition
                        else ""
                    )
                    for condition in rule["conditions"]
                )
                rule_columns = st.columns([4, 1, 1, 1])
                state = "enabled" if rule.get("enabled", True) else "disabled"
                rule_columns[0].write(f"**{rule['name']}** ({state}) — {condition_summary}")
                enabled = rule_columns[1].toggle(
                    "Enabled",
                    value=rule.get("enabled", True),
                    key=f"{state_key}_enabled_{rule['id']}",
                )
                if enabled != rule.get("enabled", True):
                    st.session_state[state_key] = [
                        {**item, "enabled": enabled} if item["id"] == rule["id"] else item
                        for item in rules
                    ]
                    rules = st.session_state[state_key]
                if rule_columns[2].button(
                    "Edit",
                    key=f"{state_key}_edit_{rule['id']}",
                ):
                    st.session_state[f"{state_key}_editing"] = rule["id"]
                    st.rerun()
                if rule_columns[3].button(
                    "Remove",
                    key=f"{state_key}_remove_{rule['id']}",
                ):
                    st.session_state[state_key] = [
                        item for item in rules if item["id"] != rule["id"]
                    ]
                    st.rerun()
    return st.session_state[state_key]


def chart_label(field: str, profile: dict) -> str:
    return profile["fields"].get(field, {}).get("label", field)


def make_chart_recommendations(frame: pd.DataFrame, profile: dict) -> list[dict]:
    recommendations = []
    numeric_fields = [
        field for field, info in profile["fields"].items()
        if info["type"] == "numeric" and field in frame
    ]
    value_field = "amount" if "amount" in numeric_fields else (
        numeric_fields[0] if numeric_fields else None
    )
    if value_field is None:
        return recommendations

    categorical = []
    for field, info in profile["fields"].items():
        if field not in frame or info["type"] != "text":
            continue
        distinct = frame[field].nunique(dropna=True)
        if 2 <= distinct <= 20 and field not in {"txn_id", "description", "receipt_no"}:
            categorical.append(field)
    if categorical:
        group_field = "category" if "category" in categorical else categorical[0]
        recommendations.append(
            {
                "title": f"{chart_label(value_field, profile)} by {chart_label(group_field, profile)}",
                "chart_type": "Bar",
                "x": group_field,
                "value": value_field,
                "aggregation": "Sum",
                "series": None,
            }
        )

    date_fields = [
        field for field, info in profile["fields"].items()
        if info["type"] == "date" and field in frame
    ]
    if date_fields:
        date_field = "txn_date" if "txn_date" in date_fields else date_fields[0]
        dates = pd.to_datetime(frame[date_field], errors="coerce", format="mixed")
        if dates.dt.to_period("M").nunique() > 1:
            recommendations.append(
                {
                    "title": f"{chart_label(value_field, profile)} by month",
                    "chart_type": "Line",
                    "x": date_field,
                    "value": value_field,
                    "aggregation": "Sum",
                    "series": None,
                    "date_group": "Month",
                }
            )

    if "status" in frame and frame["status"].nunique(dropna=True) > 1:
        recommendations.append(
            {
                "title": "Transactions by review status",
                "chart_type": "Bar",
                "x": "status",
                "value": value_field,
                "aggregation": "Count",
                "series": None,
            }
        )
    return recommendations


def draw_configured_chart(frame: pd.DataFrame, config: dict, profile: dict) -> None:
    chart_frame = frame.copy()
    x_field = config["x"]
    value_field = config.get("value")
    series_field = config.get("series")
    chart_type = config["chart_type"]
    title = config.get("title") or config.get("name") or "Custom chart"

    if frame.empty:
        st.info("No rows match the selected chart filters.")
        return
    configuration_error = validate_chart_configuration(
        config,
        profile["field_types"],
        set(chart_frame.columns),
    )
    if configuration_error:
        st.info(configuration_error)
        return
    currency_facet = (
        "currency"
        if value_field == "amount"
        and "currency" in chart_frame
        and chart_frame["currency"].nunique(dropna=True) > 1
        and x_field != "currency"
        else None
    )
    if chart_type == "Scatter":
        chart_frame[x_field] = (
            pd.to_datetime(chart_frame[x_field], errors="coerce", format="mixed")
            if profile["fields"][x_field]["type"] == "date"
            else pd.to_numeric(chart_frame[x_field], errors="coerce")
            if profile["fields"][x_field]["type"] == "numeric"
            else chart_frame[x_field]
        )
        chart_frame[value_field] = pd.to_numeric(chart_frame[value_field], errors="coerce")
        chart_frame = chart_frame.dropna(subset=[x_field, value_field])
        if len(chart_frame) > 10000:
            chart_frame = chart_frame.sample(10000, random_state=0)
        figure = px.scatter(
            chart_frame,
            x=x_field,
            y=value_field,
            color=series_field if series_field in chart_frame else None,
            facet_col=currency_facet,
            title=title,
            color_discrete_sequence=CHART_PALETTE,
            labels={
                x_field: chart_label(x_field, profile),
                value_field: chart_label(value_field, profile),
            },
        )
        figure.update_traces(marker=dict(size=8, opacity=0.82, line=dict(width=1, color="#ffffff")))
        style_plotly_figure(figure, show_legend=bool(series_field and series_field in chart_frame))
    else:
        if profile["fields"][x_field]["type"] == "date":
            dates = pd.to_datetime(chart_frame[x_field], errors="coerce", format="mixed")
            chart_frame[x_field] = (
                dates.dt.to_period("M").astype(str)
                if config.get("date_group") == "Month"
                else dates.dt.strftime("%Y-%m-%d")
            )
        group_fields = [x_field]
        if series_field and series_field in chart_frame and series_field != x_field:
            group_fields.append(series_field)
        if currency_facet:
            group_fields.append(currency_facet)
        if config["aggregation"] == "Count":
            grouped = chart_frame.groupby(group_fields, dropna=False).size().reset_index(name="Count")
            y_field = "Count"
        else:
            chart_frame[value_field] = pd.to_numeric(chart_frame[value_field], errors="coerce")
            operation = "mean" if config["aggregation"] == "Average" else "sum"
            grouped = (
                chart_frame.groupby(group_fields, dropna=False)[value_field]
                .agg(operation)
                .reset_index()
            )
            y_field = value_field
        has_series = bool(series_field and series_field in grouped)
        if chart_type == "Line":
            grouped = grouped.sort_values(x_field)
            figure = px.line(
                grouped,
                x=x_field,
                y=y_field,
                color=series_field if has_series else None,
                facet_col=currency_facet,
                title=title,
                markers=True,
                color_discrete_sequence=CHART_PALETTE,
                labels={
                    x_field: chart_label(x_field, profile),
                    y_field: chart_label(y_field, profile) if y_field in profile["fields"] else y_field,
                },
            )
            if not has_series and not currency_facet:
                figure.update_traces(
                    line=dict(color="#4F46E5", width=2.8, shape="spline"),
                    marker=dict(size=7, color="#4F46E5", line=dict(width=1.5, color="#ffffff")),
                    fill="tozeroy",
                    fillcolor="rgba(79, 70, 229, 0.08)",
                )
            else:
                figure.update_traces(line=dict(width=2.5), marker=dict(size=6))
            style_plotly_figure(figure, show_legend=has_series)
        else:
            distinct_x = grouped[x_field].nunique(dropna=True)
            color_col = series_field if has_series else (x_field if distinct_x <= 12 else None)
            figure = px.bar(
                grouped,
                x=x_field,
                y=y_field,
                color=color_col,
                facet_col=currency_facet,
                title=title,
                color_discrete_sequence=CHART_PALETTE,
                labels={
                    x_field: chart_label(x_field, profile),
                    y_field: chart_label(y_field, profile) if y_field in profile["fields"] else y_field,
                },
            )
            figure.update_traces(marker_cornerradius=6, marker_line_width=0)
            style_plotly_figure(figure, show_legend=has_series)
    st.plotly_chart(figure, width="stretch", config={"displayModeBar": False})


def render_upload_charts(
    filtered: pd.DataFrame,
    upload_result: dict,
    fingerprint: str,
) -> None:
    profile = upload_result["profile"]
    field_options = [
        field for field in profile["fields"]
        if field in filtered.columns and profile["fields"][field]["type"] in {"text", "numeric", "date"}
    ]
    numeric_options = [
        field for field in field_options if profile["fields"][field]["type"] == "numeric"
    ]
    if not field_options:
        st.info("No compatible fields are available for charts.")
        return

    chart_state_key = f"upload_charts_{fingerprint[:10]}"
    charts = st.session_state.setdefault(chart_state_key, [])
    recommendations = make_chart_recommendations(filtered, profile)
    suggested = recommendations[0] if recommendations else {}
    with st.expander("Build or change charts"):
        editing_id = st.session_state.get(f"{chart_state_key}_editing")
        editing = next((chart for chart in charts if chart["id"] == editing_id), None)
        widget_suffix = editing_id or "new"
        chart_type = st.selectbox(
            "Chart type",
            ["Bar", "Line", "Scatter"],
            index=(
                ["Bar", "Line", "Scatter"].index(editing["chart_type"])
                if editing and editing["chart_type"] in ["Bar", "Line", "Scatter"]
                else ["Bar", "Line", "Scatter"].index(suggested["chart_type"])
                if suggested and suggested["chart_type"] in ["Bar", "Line", "Scatter"]
                else 0
            ),
            key=f"{chart_state_key}_type_{widget_suffix}",
        )
        axis_columns = st.columns(2)
        x_field = axis_columns[0].selectbox(
            "Group or horizontal axis",
            field_options,
            index=(
                field_options.index(editing["x"])
                if editing and editing["x"] in field_options
                else field_options.index(suggested["x"])
                if suggested and suggested.get("x") in field_options
                else 0
            ),
            format_func=lambda value: chart_label(value, profile),
            key=f"{chart_state_key}_x_{widget_suffix}",
        )
        series_options = [None] + [
            field for field in field_options
            if profile["fields"][field]["type"] == "text"
        ]
        series_field = axis_columns[1].selectbox(
            "Optional group / series",
            series_options,
            index=(
                series_options.index(editing["series"])
                if editing and editing.get("series") in series_options
                else series_options.index(suggested["series"])
                if suggested and suggested.get("series") in series_options
                else 0
            ),
            format_func=lambda value: "No grouping" if value is None else chart_label(value, profile),
            key=f"{chart_state_key}_series_{widget_suffix}",
        )
        value_field = None
        aggregation = "Count"
        if chart_type == "Scatter":
            value_field = st.selectbox(
                "Vertical axis (numeric)",
                numeric_options,
                index=(
                    numeric_options.index(editing["value"])
                    if editing and editing.get("value") in numeric_options
                    else numeric_options.index(suggested["value"])
                    if suggested and suggested.get("value") in numeric_options
                    else 0
                ),
                format_func=lambda value: chart_label(value, profile),
                key=f"{chart_state_key}_value_{widget_suffix}",
            )
        else:
            aggregation = st.selectbox(
                "Aggregation",
                ["Sum", "Average", "Count"],
                index=(
                    ["Sum", "Average", "Count"].index(editing["aggregation"])
                    if editing and editing["aggregation"] in ["Sum", "Average", "Count"]
                    else ["Sum", "Average", "Count"].index(suggested["aggregation"])
                    if suggested and suggested.get("aggregation") in ["Sum", "Average", "Count"]
                    else 0
                ),
                key=f"{chart_state_key}_aggregation_{widget_suffix}",
            )
            if aggregation != "Count":
                value_field = st.selectbox(
                    "Numeric value",
                    numeric_options,
                    index=(
                        numeric_options.index(editing["value"])
                        if editing and editing.get("value") in numeric_options
                        else numeric_options.index(suggested["value"])
                        if suggested and suggested.get("value") in numeric_options
                        else 0
                    ),
                    format_func=lambda value: chart_label(value, profile),
                    key=f"{chart_state_key}_value_{widget_suffix}",
                )
        title = st.text_input(
            "Chart title",
            value=(
                editing.get("title", "")
                if editing
                else suggested.get("title", "")
            ),
            key=f"{chart_state_key}_title_{widget_suffix}",
        )
        button_label = "Save chart" if editing else "Add chart"
        if st.button(button_label, key=f"{chart_state_key}_save_{widget_suffix}"):
            updated_chart = {
                "id": editing_id or uuid.uuid4().hex[:8],
                "title": title.strip() or "Custom chart",
                "chart_type": chart_type,
                "x": x_field,
                "value": value_field,
                "aggregation": aggregation,
                "series": series_field,
            }
            if editing:
                charts[charts.index(editing)] = updated_chart
                st.session_state.pop(f"{chart_state_key}_editing", None)
            else:
                charts.append(updated_chart)

    status_choices = {
        "All review statuses": None,
        "Needs review": "needs_review",
        "Auto-approved": "auto_approved",
        "Approved": "approved",
        "Rejected": "rejected",
    }
    anomaly_choices = {"All anomaly results": None, "Any anomaly flag": "__ANY__", "No anomaly flags": "__NONE__"}
    rule_labels = dict(RULE_LABELS)
    for custom_rule in upload_result["settings"]["custom_rules"]:
        rule_labels[f"CUSTOM_{custom_rule['id']}"] = custom_rule["name"]
    used_codes = {
        code
        for values in filtered["flags"].fillna("")
        for code in values.split(", ")
        if code
    }
    for code in sorted(used_codes):
        anomaly_choices[rule_labels.get(code, code)] = code

    filter_columns = st.columns(2)
    status_filter = filter_columns[0].selectbox(
        "Chart review-status filter",
        list(status_choices),
        key=f"{chart_state_key}_status_filter",
    )
    anomaly_filter = filter_columns[1].selectbox(
        "Chart anomaly-check filter",
        list(anomaly_choices),
        key=f"{chart_state_key}_anomaly_filter",
    )
    chart_data = filtered.copy()
    selected_status = status_choices[status_filter]
    if selected_status is not None:
        chart_data = chart_data[chart_data["status"] == selected_status]
    selected_anomaly = anomaly_choices[anomaly_filter]
    if selected_anomaly == "__ANY__":
        chart_data = chart_data[chart_data["flags"].fillna("").ne("")]
    elif selected_anomaly == "__NONE__":
        chart_data = chart_data[chart_data["flags"].fillna("").eq("")]
    elif selected_anomaly is not None:
        chart_data = chart_data[
            chart_data["flags"].fillna("").apply(
                lambda value: selected_anomaly in value.split(", ")
            )
        ]

    if charts:
        with st.expander("Your charts"):
            for index, chart in enumerate(list(charts)):
                chart_columns = st.columns([4, 1, 1, 1, 1])
                chart_columns[0].write(chart["title"])
                if chart_columns[1].button(
                    "Edit",
                    key=f"{chart_state_key}_edit_{chart['id']}",
                ):
                    st.session_state[f"{chart_state_key}_editing"] = chart["id"]
                    st.rerun()
                if chart_columns[2].button(
                    "Up",
                    disabled=index == 0,
                    key=f"{chart_state_key}_up_{chart['id']}",
                ):
                    charts[index - 1], charts[index] = charts[index], charts[index - 1]
                    st.rerun()
                if chart_columns[3].button(
                    "Down",
                    disabled=index == len(charts) - 1,
                    key=f"{chart_state_key}_down_{chart['id']}",
                ):
                    charts[index], charts[index + 1] = charts[index + 1], charts[index]
                    st.rerun()
                if chart_columns[4].button(
                    "Remove",
                    key=f"{chart_state_key}_remove_{chart['id']}",
                ):
                    st.session_state[chart_state_key] = [
                        item for item in charts if item["id"] != chart["id"]
                    ]
                    st.rerun()
        for chart in charts:
            draw_configured_chart(chart_data, chart, profile)
    else:
        st.caption("Suggested charts are based on fields and review results found in this upload.")
        if not recommendations:
            st.info("Add a chart above; this upload has no recommended chart with enough useful data.")
        for recommendation in recommendations:
            draw_configured_chart(chart_data, recommendation, profile)


def show_dashboard(
    expenses: pd.DataFrame,
    upload_mode: bool,
    upload_result: dict | None = None,
    upload_fingerprint: str = "upload",
) -> None:
    expenses = expenses.copy()
    expenses["txn_date"] = pd.to_datetime(expenses["txn_date"], errors="coerce")
    expenses["month"] = expenses["txn_date"].dt.strftime("%Y-%m")
    if "flag_resolved" not in expenses.columns:
        expenses["flag_resolved"] = False
    months = ["All"] + sorted(expenses["month"].dropna().unique().tolist(), reverse=True)
    departments = ["All"] + sorted(expenses["department"].dropna().unique().tolist())

    month_filter, department_filter, refresh_column = st.columns(
        [2, 2, 1],
        vertical_alignment="bottom",
    )
    month = month_filter.selectbox("Month", months, key=f"month_{upload_mode}")
    department = department_filter.selectbox(
        "Department", departments, key=f"department_{upload_mode}"
    )
    if not upload_mode and refresh_column.button("Refresh data"):
        load_sample_expenses.clear()
        st.rerun()

    filtered = expenses.copy()
    if month != "All":
        filtered = filtered[filtered["month"] == month]
    if department != "All":
        filtered = filtered[filtered["department"] == department]

    tab_dashboard, tab_review = st.tabs(["Dashboard", "Review queue"])

    with tab_dashboard:
        st.markdown(
            """
            <div class="section-heading">
              <span>THE OVERVIEW</span>
              <h2>At a glance</h2>
              <p>A clear snapshot of spend, review workload, and open signals.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        filtered_currencies = sorted(filtered["currency"].fillna("UNKNOWN").astype(str).unique())
        total_txns = len(filtered)
        needs_review_count = int((filtered["status"] == "needs_review").sum())
        auto_approved_count = int((filtered["status"] == "auto_approved").sum())
        open_flags = filtered[
            filtered["flags"].fillna("").ne("") & ~filtered["flag_resolved"]
        ]
        open_flags_count = len(open_flags)

        if len(filtered_currencies) == 1:
            currency = filtered_currencies[0]
            total_spend_val = float(filtered["amount"].sum())
            spend_display = format_amount(total_spend_val, currency)
            avg_spend = total_spend_val / total_txns if total_txns else 0.0
            spend_sub = f"Avg {format_amount(avg_spend, currency)} / txn"
            spend_badge = currency
        elif len(filtered_currencies) > 1:
            spend_display = "Multi-currency"
            spend_sub = f"{len(filtered_currencies)} active currencies"
            spend_badge = "MIXED"
        else:
            spend_display = "—"
            spend_sub = "No matching rows"
            spend_badge = "NONE"

        auto_rate = (auto_approved_count / total_txns * 100) if total_txns else 0.0
        review_rate = (needs_review_count / total_txns * 100) if total_txns else 0.0
        flag_rate = (open_flags_count / total_txns * 100) if total_txns else 0.0

        st.markdown(
            f"""
            <div class="kpi-grid">
              <div class="kpi-card" style="--kpi-accent: #2563eb; --kpi-tint: rgba(37, 99, 235, 0.1);">
                <div class="kpi-top"><span class="kpi-label">Total expenses</span><span class="kpi-badge">{html.escape(spend_badge)}</span></div>
                <div class="kpi-value">{html.escape(spend_display)}</div>
                <div class="kpi-sub">{html.escape(spend_sub)}</div>
              </div>
              <div class="kpi-card" style="--kpi-accent: #06b6d4; --kpi-tint: rgba(6, 182, 212, 0.12);">
                <div class="kpi-top"><span class="kpi-label">Transactions</span><span class="kpi-badge">{auto_rate:.0f}% AUTO</span></div>
                <div class="kpi-value">{total_txns:,}</div>
                <div class="kpi-sub">{auto_approved_count:,} auto-approved</div>
              </div>
              <div class="kpi-card" style="--kpi-accent: #f59e0b; --kpi-tint: rgba(245, 158, 11, 0.14);">
                <div class="kpi-top"><span class="kpi-label">Needs review</span><span class="kpi-badge">{review_rate:.1f}% QUEUE</span></div>
                <div class="kpi-value">{needs_review_count:,}</div>
                <div class="kpi-sub">Awaiting human decision</div>
              </div>
              <div class="kpi-card" style="--kpi-accent: #f43f5e; --kpi-tint: rgba(244, 63, 94, 0.12);">
                <div class="kpi-top"><span class="kpi-label">Open flags</span><span class="kpi-badge">{flag_rate:.1f}% FLAGGED</span></div>
                <div class="kpi-value">{open_flags_count:,}</div>
                <div class="kpi-sub">Unresolved anomaly signals</div>
              </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        if upload_mode and upload_result is not None:
            threshold = upload_result["settings"]["confidence_threshold"]
            queue = filtered[filtered["status"] == "needs_review"]
            low_confidence = queue["confidence"].astype(float).lt(threshold)
            has_flags = queue["flags"].fillna("").ne("")
            with st.expander("Why transactions need review"):
                st.caption(
                    f"A row enters review when its category confidence is below "
                    f"{threshold:.2f} or at least one selected anomaly check matches. "
                    "Rows with multiple reasons are counted only once in the review queue."
                )
                reason1, reason2, reason3 = st.columns(3)
                reason1.metric("Confidence only", int((low_confidence & ~has_flags).sum()))
                reason2.metric("Anomaly checks only", int((has_flags & ~low_confidence).sum()))
                reason3.metric("Both", int((has_flags & low_confidence).sum()))
                rule_labels = dict(RULE_LABELS)
                for custom_rule in upload_result["settings"]["custom_rules"]:
                    rule_labels[f"CUSTOM_{custom_rule['id']}"] = custom_rule["name"]
                rule_counts = {
                    rule: 0
                    for rule in (
                        upload_result["settings"]["enabled_rules"]
                        + [
                            f"CUSTOM_{rule['id']}"
                            for rule in upload_result["settings"]["custom_rules"]
                            if rule.get("enabled", True)
                        ]
                    )
                }
                for flag_text in queue["flags"].fillna(""):
                    for rule in set(filter(None, flag_text.split(", "))):
                        if rule in rule_counts:
                            rule_counts[rule] += 1
                if rule_counts:
                    st.dataframe(
                        pd.DataFrame(
                            [
                                {
                                    "Check": rule_labels.get(rule, rule),
                                    "Matching review rows": count,
                                }
                                for rule, count in rule_counts.items()
                            ]
                        ),
                        width="stretch",
                        hide_index=True,
                    )
        if len(filtered_currencies) > 1:
            st.caption("Amounts are not converted between currencies. Spend totals are shown separately below.")
            st.dataframe(
                filtered.groupby("currency", as_index=False)["amount"].sum(),
                width="stretch",
                hide_index=True,
            )

        if upload_mode and upload_result is not None:
            render_upload_charts(filtered, upload_result, upload_fingerprint)
        else:
            left, right = st.columns(2)
            multi_currency = len(filtered_currencies) > 1
            category_groups = ["category"] if not multi_currency else ["currency", "category"]
            category_spend = (
                filtered.groupby(category_groups, as_index=False)["amount"]
                .sum()
                .sort_values("amount", ascending=False)
            )
            if not multi_currency:
                cat_fig = px.pie(
                    category_spend,
                    names="category",
                    values="amount",
                    hole=0.58,
                    title="Spend by category",
                    color_discrete_sequence=CHART_PALETTE,
                )
                cat_fig.update_traces(
                    textposition="inside",
                    textinfo="percent",
                    textfont=dict(size=12, color="#ffffff"),
                    marker=dict(line=dict(color="#ffffff", width=2.5)),
                    hovertemplate="<b>%{label}</b><br>Spend: %{value:,.0f} (%{percent})<extra></extra>",
                )
                style_plotly_figure(cat_fig, show_legend=True)
                cat_fig.update_layout(
                    legend=dict(
                        orientation="v",
                        yanchor="middle",
                        y=0.5,
                        xanchor="left",
                        x=1.02,
                        font=dict(size=12, color="#334155"),
                    ),
                    margin=dict(l=16, r=120, t=54, b=20),
                )
            else:
                cat_fig = px.bar(
                    category_spend,
                    x="category",
                    y="amount",
                    color="currency",
                    barmode="group",
                    title="Spend by category",
                    color_discrete_sequence=CHART_PALETTE,
                    labels={"category": "Category", "amount": "Spend"},
                )
                cat_fig.update_traces(marker_cornerradius=7, marker_line_width=0)
                style_plotly_figure(cat_fig, show_legend=True)
            left.plotly_chart(cat_fig, width="stretch", config={"displayModeBar": False})

            monthly_groups = ["month"] if not multi_currency else ["month", "currency"]
            monthly = (
                filtered.groupby(monthly_groups, as_index=False)["amount"]
                .sum()
                .sort_values("month")
            )
            if not multi_currency:
                month_fig = go.Figure()
                month_fig.add_trace(
                    go.Bar(
                        x=monthly["month"],
                        y=monthly["amount"],
                        name="Monthly spend",
                        marker=dict(color="#93C5FD", cornerradius=7),
                        hovertemplate="<b>%{x}</b><br>Spend: %{y:,.0f}<extra></extra>",
                    )
                )
                month_fig.add_trace(
                    go.Scatter(
                        x=monthly["month"],
                        y=monthly["amount"],
                        name="Trend",
                        mode="lines+markers",
                        line=dict(color="#2563EB", width=3, shape="spline"),
                        marker=dict(size=8, color="#2563EB", line=dict(width=2, color="#ffffff")),
                        hoverinfo="skip",
                    )
                )
                month_fig.update_layout(title="Spending trend")
                style_plotly_figure(month_fig, show_legend=False)
            else:
                month_fig = px.line(
                    monthly,
                    x="month",
                    y="amount",
                    color="currency",
                    markers=True,
                    title="Spending trend",
                    color_discrete_sequence=CHART_PALETTE,
                    labels={"month": "Month", "amount": "Spend"},
                )
                month_fig.update_traces(line=dict(width=2.6), marker=dict(size=7))
                style_plotly_figure(month_fig, show_legend=True)
            right.plotly_chart(month_fig, width="stretch", config={"displayModeBar": False})

            left, right = st.columns(2)
            vendor_groups = ["vendor"] if not multi_currency else ["vendor", "currency"]
            vendor_spend = (
                filtered.groupby(vendor_groups, as_index=False)["amount"]
                .sum()
                .sort_values("amount", ascending=False)
                .head(10)
                .sort_values("amount", ascending=True)
            )
            vendor_fig = px.bar(
                vendor_spend,
                x="amount",
                y="vendor",
                color="currency" if multi_currency else "amount",
                orientation="h",
                title="Top 10 vendors by spend",
                color_discrete_sequence=CHART_PALETTE,
                color_continuous_scale=["#93C5FD", "#3B82F6", "#6366F1"],
                labels={"vendor": "Vendor", "amount": "Spend"},
            )
            vendor_fig.update_traces(marker_cornerradius=6, marker_line_width=0)
            if not multi_currency:
                vendor_fig.update_layout(coloraxis_showscale=False)
            style_plotly_figure(vendor_fig, show_legend=multi_currency)
            vendor_fig.update_xaxes(showgrid=True, gridcolor="#EEF2F6", griddash="dot")
            vendor_fig.update_yaxes(showgrid=False)
            left.plotly_chart(vendor_fig, width="stretch", config={"displayModeBar": False})
        flag_columns = ["txn_id", "vendor", "amount", "status", "flags"]
        if "flag_details" in open_flags.columns:
            flag_columns.append("flag_details")
        if upload_mode and upload_result is not None:
            st.markdown(
                f"""
                <div class="sub-section-title">
                  <h3>Open flagged transactions</h3>
                  <span>{len(open_flags):,} rows</span>
                </div>
                """,
                unsafe_allow_html=True,
            )
            st.dataframe(
                open_flags[flag_columns].sort_values("amount", ascending=False),
                width="stretch",
                hide_index=True,
            )
        else:
            right.markdown(
                f"""
                <div class="sub-section-title">
                  <h3>Open flagged transactions</h3>
                  <span>{len(open_flags):,} rows</span>
                </div>
                """,
                unsafe_allow_html=True,
            )
            right.dataframe(
                open_flags[flag_columns].sort_values("amount", ascending=False),
                width="stretch",
                hide_index=True,
                height=340,
            )

        export = filtered.copy()
        export["txn_date"] = export["txn_date"].dt.strftime("%Y-%m-%d")
        st.download_button(
            "Export final report",
            export.to_csv(index=False).encode("utf-8"),
            file_name="expense_report.csv",
            mime="text/csv",
            key=f"export_{upload_mode}",
        )

    with tab_review:
        review_rows = filtered[filtered["status"] == "needs_review"].copy()
        st.markdown(
            f"""
            <div class="section-heading">
              <span>HUMAN IN THE LOOP</span>
              <h2>Review queue ({len(review_rows):,})</h2>
              <p>Inspect flagged anomalies and low-confidence predictions with full context before approving.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        if review_rows.empty:
            st.success("No expenses currently need review.")
            return

        options = {
            f"{row['txn_id']} | row {int(row['row_no']) if 'row_no' in row else int(row['expense_id'])} "
            f"| {row['vendor']} | {format_amount(float(row['amount']), str(row['currency']))}": int(
                row["row_no"] if upload_mode else row["expense_id"]
            )
            for _, row in review_rows.iterrows()
        }
        selected_label = st.selectbox("Expense", list(options), key=f"review_{upload_mode}")
        selected_id = options[selected_label]
        id_column = "row_no" if upload_mode else "expense_id"
        selected = review_rows[review_rows[id_column] == selected_id].iloc[0]

        date_display = (
            selected["txn_date"].strftime("%Y-%m-%d")
            if pd.notna(selected["txn_date"])
            else "Not provided"
        )
        conf_val = float(selected["confidence"])
        conf_pct = min(max(conf_val * 100.0, 0.0), 100.0)
        conf_color = "#10b981" if conf_val >= 0.80 else ("#d97706" if conf_val >= 0.55 else "#e11d48")
        amount_display = format_amount(float(selected["amount"]), str(selected["currency"]))
        suggestion_source = (
            "AI model" if selected.get("source") == "llm" else "Rule-based"
        )
        raw_flags = [f.strip() for f in str(selected["flags"] or "").split(",") if f.strip()]
        if raw_flags:
            flags_html = "".join(
                f'<span class="flag-pill">{html.escape(flag)}</span>' for flag in raw_flags
            )
        else:
            flags_html = '<span class="flag-pill flag-pill-ok">No anomaly flags</span>'

        st.markdown(
            f"""
            <div class="dossier-card">
              <div class="dossier-head">
                <div>
                  <div class="dossier-vendor">{html.escape(str(selected['vendor']))}</div>
                  <div class="dossier-meta">TXN {html.escape(str(selected['txn_id']))} · {html.escape(date_display)} · {html.escape(str(selected['reason']))}</div>
                </div>
                <div class="dossier-amount">{html.escape(amount_display)}</div>
              </div>
              <div class="dossier-grid">
                <div>
                  <div class="dossier-field-label">Suggested category</div>
                  <div class="dossier-field-value">{html.escape(str(selected['category']))}</div>
                </div>
                <div>
                  <div class="dossier-field-label">Suggestion confidence</div>
                  <div class="dossier-field-value">{conf_val:.2f} ({conf_pct:.0f}%)</div>
                  <div class="confidence-track"><div class="confidence-fill" style="width: {conf_pct:.1f}%; background: {conf_color};"></div></div>
                </div>
                <div>
                  <div class="dossier-field-label">Suggestion source</div>
                  <div class="dossier-field-value">{html.escape(suggestion_source)}</div>
                </div>
                <div>
                  <div class="dossier-field-label">Signal flags</div>
                  <div class="flag-pills">{flags_html}</div>
                </div>
              </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        if selected.get("source") == "llm" and pd.notna(selected.get("rule_category")):
            st.caption(
                f"Before AI: rules suggested {selected['rule_category']} "
                f"(confidence {float(selected['rule_confidence']):.2f})."
            )
        st.write("**Why this row is in review:**")
        review_details = str(selected.get("review_details", "") or "").strip()
        if review_details:
            for explanation in review_details.splitlines():
                st.write(f"- {explanation}")
        elif selected["flags"]:
            st.write(f"- Anomaly check(s) matched: {selected['flags']}.")
        else:
            threshold = (
                upload_result["settings"]["confidence_threshold"]
                if upload_mode and upload_result is not None
                else 0.80
            )
            st.write(
                f"- Category confidence {float(selected['confidence']):.2f} is below "
                f"the review threshold of {threshold:.2f}."
            )

        reviewer = st.text_input("Reviewer name", key=f"reviewer_{upload_mode}")
        comment = st.text_area("Comment", key=f"comment_{upload_mode}")
        category_index = CATEGORIES.index(selected["category"]) if selected["category"] in CATEGORIES else 0
        category = st.selectbox(
            "Final category",
            CATEGORIES,
            index=category_index,
            key=f"category_{upload_mode}",
        )

        action1, action2, action3 = st.columns(3)
        if action1.button("Approve", key=f"approve_{upload_mode}"):
            if upload_mode:
                save_session_review(selected_id, "approved", reviewer, comment)
            else:
                ReviewService().approve(selected_id, reviewer, comment)
                load_sample_expenses.clear()
            st.rerun()
        if action2.button("Save change", key=f"change_{upload_mode}"):
            if upload_mode:
                save_session_review(selected_id, "approved", reviewer, comment, category)
            else:
                with engine.connect() as connection:
                    category_id = connection.execute(
                        text("SELECT category_id FROM category WHERE name = :name"),
                        {"name": category},
                    ).scalar_one()
                ReviewService().change(selected_id, reviewer, int(category_id), comment)
                load_sample_expenses.clear()
            st.rerun()
        if action3.button("Reject", key=f"reject_{upload_mode}"):
            if upload_mode:
                save_session_review(selected_id, "rejected", reviewer, comment)
            else:
                ReviewService().reject(selected_id, reviewer, comment)
                load_sample_expenses.clear()
            st.rerun()


dataset_choice = st.radio(
    "Choose your workspace",
    ["Sample dashboard", "Upload a file"],
    horizontal=True,
)
if dataset_choice == "Upload a file":
    workspace_title = "Bring your own data into focus."
    workspace_description = "Preview the file, match its fields, then shape checks and charts around what matters."
    workspace_mode = "YOUR DATA · SESSION ONLY"
else:
    workspace_title = "Explore the spend intelligence workspace."
    workspace_description = "Start with the included synthetic dataset to explore the dashboard and review flow."
    workspace_mode = "SYNTHETIC SAMPLE"
st.markdown(
    f"""
    <div class="workspace-intro">
      <div><h2>{workspace_title}</h2><p>{workspace_description}</p></div>
      <span class="workspace-mode">{workspace_mode}</span>
    </div>
    """,
    unsafe_allow_html=True,
)

if dataset_choice == "Upload a file":
    uploaded_file = st.file_uploader(
        "Choose an expense file",
        type=["csv", "xlsx"],
        help=(
            "Common expense headers are detected automatically. "
            "You can adjust the matches after selecting a file."
        ),
    )
    if uploaded_file is None:
        st.session_state.pop("upload_results", None)
        st.session_state.pop("upload_fingerprint", None)
        st.info("Upload a CSV or Excel file to preview and process it.")
        st.stop()

    file_content = uploaded_file.getvalue()
    fingerprint = hashlib.sha256(uploaded_file.name.encode("utf-8") + file_content).hexdigest()
    if st.session_state.get("upload_fingerprint") != fingerprint:
        st.session_state.pop("upload_results", None)
        st.session_state["upload_fingerprint"] = fingerprint

    try:
        preview = read_uploaded_frame(uploaded_file.name, file_content)
    except ValueError as exc:
        st.error(str(exc))
        st.stop()

    st.write(f"**Selected file:** {uploaded_file.name} ({len(preview):,} rows)")
    st.dataframe(preview.head(10), width="stretch")
    suggested_mapping = infer_column_mapping(preview)
    column_mapping = suggested_mapping.copy()
    assumed_currency = "INR"
    with st.expander(
        "Check or adjust column matching",
        expanded=suggested_mapping["amount"] is None,
    ):
        st.caption(
            "Most columns are optional. Amount is needed to calculate spending; "
            "missing details such as date or vendor are filled with neutral defaults."
        )
        mapping_fields = list(COLUMN_LABELS)
        mapping_columns = st.columns(2)
        for index, field in enumerate(mapping_fields):
            options = [None] + [str(column) for column in preview.columns]
            suggested = suggested_mapping[field]
            default_index = options.index(suggested) if suggested in options else 0
            column_mapping[field] = mapping_columns[index % 2].selectbox(
                COLUMN_LABELS[field],
                options,
                index=default_index,
                format_func=lambda value: "(Not present)" if value is None else value,
                key=f"column_{fingerprint[:10]}_{field}",
            )
        if column_mapping["currency"] is None:
            assumed_currency = st.text_input(
                "Currency to assume when no currency column is available",
                value="INR",
                max_chars=8,
                help="Use a currency code such as INR, USD, EUR, or GBP.",
                key=f"assumed_currency_{fingerprint[:10]}",
            ).strip().upper() or "UNKNOWN"
            st.caption(f"Amounts will be labelled as {assumed_currency}.")

    profile = profile_upload(preview, column_mapping)
    with st.expander("Dataset profile and check availability"):
        st.caption(
            "Built-in checks are enabled by default only when their required columns are mapped. "
            "Extra source columns can also be used in custom checks and charts."
        )
        field_summary = pd.DataFrame(
            [
                {
                    "Field": details["label"],
                    "Type": details["type"],
                    "Missing values": details["missing"],
                    "Distinct values": details["distinct"],
                }
                for details in profile["fields"].values()
            ]
        )
        st.dataframe(field_summary, width="stretch", hide_index=True)

    custom_state_key = f"custom_checks_{fingerprint[:10]}"
    custom_rules = render_custom_check_builder(profile, custom_state_key)
    checks = DEFAULT_UPLOAD_CHECKS.copy()
    checks["enabled_rules"] = []
    checks["custom_rules"] = custom_rules
    with st.expander("Choose review and anomaly checks"):
        st.caption(
            "Checks are selected for the columns in this dataset. Turn off any available check you do not need."
        )
        checks["confidence_threshold"] = st.slider(
            "Send category suggestions below this confidence to review",
            min_value=0.0,
            max_value=1.0,
            value=float(DEFAULT_UPLOAD_CHECKS["confidence_threshold"]),
            step=0.05,
            key=f"confidence_threshold_{fingerprint[:10]}",
        )
        st.caption(
            "When AI is enabled, suggestions below this threshold are sent for AI review; "
            "rows still below it remain in the human review queue."
        )
        checks["enabled_rules"] = []
        check_columns = st.columns(2)
        rule_help = {
            "DUPLICATE": "Same date, vendor, amount, and employee as an earlier row.",
            "AMOUNT_Z_SCORE": "Amount unusually high compared with its category average.",
            "JUST_BELOW_APPROVAL_LIMIT": "Amount falls within 2% below the approval limit.",
            "WEEKEND_CLAIM": "Transaction date is Saturday or Sunday.",
            "MISSING_RECEIPT_HIGH_AMOUNT": "Receipt number is blank above the selected amount.",
        }
        for index, (rule, label) in enumerate(RULE_LABELS.items()):
            available = profile["checks"][rule]["available"]
            enabled = check_columns[index % 2].checkbox(
                label,
                value=available,
                disabled=not available,
                help=f"{rule_help[rule]} {profile['checks'][rule]['reason']}",
                key=f"rule_{fingerprint[:10]}_{rule}",
            )
            if enabled:
                checks["enabled_rules"].append(rule)
            elif not available:
                check_columns[index % 2].caption(profile["checks"][rule]["reason"])
        threshold1, threshold2 = st.columns(2)
        checks["approval_limit"] = threshold1.number_input(
            "Approval limit",
            min_value=0.01,
            value=float(DEFAULT_UPLOAD_CHECKS["approval_limit"]),
            step=100.0,
            key=f"approval_limit_{fingerprint[:10]}",
            help="The near-limit check looks for amounts from 98% up to this value.",
        )
        checks["z_score_threshold"] = threshold2.number_input(
            "High-amount standard-deviation limit",
            min_value=0.01,
            value=float(DEFAULT_UPLOAD_CHECKS["z_score_threshold"]),
            step=0.25,
            key=f"z_score_{fingerprint[:10]}",
            help="Lower values make the unusual-amount check more sensitive.",
        )
        checks["missing_receipt_limit"] = st.number_input(
            "Missing-receipt amount threshold",
            min_value=0.0,
            value=float(DEFAULT_UPLOAD_CHECKS["missing_receipt_limit"]),
            step=100.0,
            key=f"receipt_limit_{fingerprint[:10]}",
            help="Rows above this amount are checked when a receipt column is mapped.",
        )
        st.caption(
            "Thresholds use the numeric amounts as provided; mixed currencies are not converted."
        )
    st.warning(
        "Optional AI categorisation sends low-confidence vendor names and descriptions "
        "to the configured third-party provider. Do not use it with confidential or "
        "personally identifying data unless you have approval."
    )
    use_ai = st.checkbox(
        "I understand and want AI suggestions for this upload",
        value=False,
        key=f"use_ai_{fingerprint[:10]}",
    )
    checks["use_ai"] = use_ai
    llm_settings = _llm_settings_from_streamlit_secrets() if use_ai else {}
    missing_llm_settings = use_ai and not (
        str(llm_settings.get("LLM_API_KEY", "")).strip()
        and str(llm_settings.get("LLM_MODEL", "")).strip()
    )
    if missing_llm_settings:
        st.error(
            "AI is enabled, but LLM_API_KEY or LLM_MODEL is missing from Streamlit secrets. "
            "Add both settings or turn AI off."
        )
    duplicate_mapping = len(
        [source for source in column_mapping.values() if source is not None]
    ) != len(set(source for source in column_mapping.values() if source is not None))
    if duplicate_mapping:
        st.warning("Use a different source column for each mapped field.")
    if column_mapping["amount"] is None:
        st.warning(
            "Choose the column containing expense amounts. Other column names can differ, and other fields can be missing."
        )
    if st.button(
        "Process dataset",
        type="primary",
        disabled=(
            column_mapping["amount"] is None
            or duplicate_mapping
            or missing_llm_settings
            or st.session_state.get("upload_processing", False)
        ),
    ):
        progress_display = st.empty()
        progress_state = {"fraction": 0.0}

        def update_progress(fraction: float, message: str) -> None:
            progress_state["fraction"] = max(
                progress_state["fraction"],
                min(max(float(fraction), 0.0), 1.0),
            )
            if progress_state["fraction"] <= 0.01:
                progress_display.info(message)
            else:
                progress_display.progress(progress_state["fraction"], text=message)

        st.session_state["upload_processing"] = True
        try:
            result = process_upload(
                uploaded_file.name,
                file_content,
                column_mapping,
                assumed_currency,
                checks=checks,
                progress_callback=update_progress,
                llm_settings=llm_settings,
            )
            result["fingerprint"] = fingerprint
            st.session_state["upload_results"] = result
            progress_display.progress(1.0, text="Processing complete.")
        except ValueError as exc:
            progress_display.error("Processing did not complete.")
            st.error(str(exc))
        finally:
            st.session_state["upload_processing"] = False

    result = st.session_state.get("upload_results")
    if result is not None and (
        result.get("fingerprint") != fingerprint
        or result.get("settings") != checks
        or result.get("column_mapping") != column_mapping
        or result.get("default_currency") != assumed_currency
    ):
        st.session_state.pop("upload_results", None)
        result = None
    if result is None:
        st.info("Select **Process dataset** to apply the selected columns and checks.")
        st.stop()

    st.success(
        f"Processed {result['rows_processed']:,} of {result['rows_received']:,} rows; "
        f"{result['rows_rejected']:,} row(s) were rejected."
    )
    if result.get("llm_stats") is not None:
        llm_stats = result["llm_stats"]
        st.info(
            f"AI model {llm_settings['LLM_MODEL']} updated "
            f"{llm_stats['rows_updated']:,} row(s) from "
            f"{llm_stats['pairs_sent']:,} unique low-confidence pairs. "
            f"{llm_stats['rows_still_low_confidence']:,} row(s) remain below the "
            "selected threshold. "
            "Model-reported confidence is not a calibrated probability."
        )
        if (
            llm_stats["pairs_capped"]
            or llm_stats["unresolved_pairs"]
            or llm_stats["failed_batches"]
            or llm_stats["malformed_items"]
            or llm_stats["missing_answers"]
        ):
            st.warning(
                f"{llm_stats['pairs_capped']:,} pair(s) were over the upload limit, "
                f"{llm_stats['unresolved_pairs']:,} sent pair(s) received no usable "
                f"answer ({llm_stats['malformed_items']:,} malformed item(s), "
                f"{llm_stats['missing_answers']:,} missing answer(s)), and "
                f"{len(llm_stats['failed_batches']):,} batch(es) failed. "
                "Unresolved rows retain their rule-based suggestions and remain eligible "
                "for review."
            )
            if llm_stats["failed_batches"]:
                st.caption("AI request details: " + "; ".join(llm_stats["failed_batches"]))
    if result["rows_rejected"]:
        rejection_counts = (
            result["rejected"]["error"]
            .value_counts()
            .rename_axis("Processing error")
            .reset_index(name="Rows")
        )
        st.dataframe(rejection_counts, width="stretch", hide_index=True)
        with st.expander("See rows that could not be processed"):
            st.dataframe(result["rejected"], width="stretch")
    show_dashboard(
        result["expenses"],
        upload_mode=True,
        upload_result=result,
        upload_fingerprint=fingerprint,
    )
else:
    st.session_state.pop("upload_results", None)
    st.session_state.pop("upload_fingerprint", None)
    try:
        sample_expenses = load_sample_expenses()
    except SQLAlchemyError as exc:
        st.error("Sample data is not ready. Run `python pipeline.py` from the project folder.")
        st.caption(str(exc))
        st.stop()
    if sample_expenses.empty:
        st.warning("No sample data found. Run `python pipeline.py` first.")
        st.stop()
    show_dashboard(sample_expenses, upload_mode=False)
