"""Spark Equity Lease Analyzer — Streamlit app.

Five-tab workflow: Upload → Overview → Comparison → Risk Flags → Ask Anything.

State lives in st.session_state under fixed keys and persists across reruns.
The Gemini client is cached as a resource so we don't reinstantiate per tab.

Run locally:
    streamlit run app.py

Deploy: Streamlit Community Cloud, Python 3.11+, GEMINI_API_KEY in Secrets.
"""
from __future__ import annotations

import logging

import streamlit as st

from extraction.gemini_client import GeminiClient, LeaseExtractionError
from ui import tab_ask, tab_comparison, tab_overview, tab_risks, tab_upload

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)

st.set_page_config(
    page_title="Lease Portfolio Analyzer",
    page_icon="🏢",
    layout="wide",
)


@st.cache_resource(show_spinner=False)
def get_client() -> GeminiClient | None:
    """Initialize the Gemini client once per session."""
    api_key = st.secrets.get("GEMINI_API_KEY", "")
    if not api_key:
        return None
    try:
        return GeminiClient(api_key=api_key)
    except LeaseExtractionError as e:
        logging.error("Failed to initialize Gemini client: %s", e)
        return None


def init_state() -> None:
    """Establish session-state defaults so tabs can read freely."""
    defaults = {
        "leases": [],
        "failures": [],
        "failed_sources": [],  # list of (filename, bytes) for retry
        "qa_history": [],
        "pending_question": "",
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


# --- Header ---
st.title("🏢 Lease Portfolio Analyzer")
st.caption(
    "Upload commercial lease PDFs. Get structured extractions, a portfolio "
    "dashboard, deterministic risk flags, and natural-language Q&A — in one pass."
)

init_state()

client = get_client()
if client is None:
    st.error(
        "🔑 **GEMINI_API_KEY not configured.**\n\n"
        "- **Locally:** copy `.streamlit/secrets.toml.example` to "
        "`.streamlit/secrets.toml` and paste your key.\n"
        "- **On Streamlit Cloud:** open the app's settings, find the "
        "Secrets section, and paste `GEMINI_API_KEY = \"...\"` there."
    )
    st.stop()

# --- Sidebar ---
with st.sidebar:
    st.markdown("### About")
    st.caption(
        "Schema-locked extraction across a real-estate-specific field set, "
        "with portfolio aggregation and deterministic risk rules computed "
        "over the validated data."
    )
    st.metric("Leases Loaded", len(st.session_state.get("leases", [])))
    failures = st.session_state.get("failures", [])
    if failures:
        st.metric("Failures", len(failures))
    st.divider()
    st.caption(
        "Built by **Sarthak Zende** as a targeted demo for "
        "Spark Equity Group."
    )

# --- Tabs ---
tab_labels = [
    "📤 Upload",
    "📊 Overview",
    "📋 Comparison",
    "🚩 Risk Flags",
    "💬 Ask Anything",
]
upload_tab, overview_tab, comparison_tab, risk_tab, ask_tab = st.tabs(
    tab_labels
)

with upload_tab:
    tab_upload.render(client)
with overview_tab:
    tab_overview.render()
with comparison_tab:
    tab_comparison.render()
with risk_tab:
    tab_risks.render()
with ask_tab:
    tab_ask.render(client)
