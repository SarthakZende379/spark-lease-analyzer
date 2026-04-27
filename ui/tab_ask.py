"""Tab 5 — Ask Anything: structured-data Q&A over the portfolio JSON.

Sends the full extracted portfolio as JSON plus the user's question to
Gemini 2.5 Pro. No embeddings, no retrieval — Gemini's 1M-token context is
big enough to fit a 15-lease portfolio many times over.
"""
from __future__ import annotations

import json

import streamlit as st

from extraction.gemini_client import GeminiClient, LeaseExtractionError

SUGGESTED_QUESTIONS = [
    "Which tenants have no personal guarantee?",
    "Which leases expire in the next 18 months?",
    "What is the total annual rent and average rent per square foot?",
    "Which leases allow assignment without landlord consent?",
]


def render(client: GeminiClient) -> None:
    leases = st.session_state.get("leases", [])

    if not leases:
        st.info(
            "📤 Upload and process leases on the **Upload** tab to populate "
            "this view."
        )
        return

    st.subheader("Ask Anything")
    st.caption(
        f"Ask natural-language questions across all {len(leases)} processed "
        "lease(s). Answers are computed from the structured extraction data."
    )

    st.write("**Try a suggested question:**")
    cols = st.columns(2)
    for i, q in enumerate(SUGGESTED_QUESTIONS):
        with cols[i % 2]:
            if st.button(q, key=f"sugg_{i}", use_container_width=True):
                st.session_state["pending_question"] = q

    pending = st.session_state.get("pending_question", "")
    question = st.text_area(
        "Or ask your own:",
        value=pending,
        height=80,
        placeholder="e.g., Which tenant has the highest monthly rent and when does its lease expire?",
        key="qa_input",
    )

    if pending:
        st.session_state["pending_question"] = ""

    ask_clicked = st.button(
        "Ask", type="primary", disabled=not question.strip()
    )

    if ask_clicked and question.strip():
        portfolio_json = json.dumps(
            [l.model_dump(mode="json") for l in leases],
            indent=2,
            default=str,
        )
        with st.spinner("Reasoning across the portfolio…"):
            try:
                answer = client.answer_portfolio_question(
                    portfolio_json, question
                )
            except LeaseExtractionError as e:
                _render_qa_error(e)
                return

        history = st.session_state.get("qa_history", [])
        history.insert(0, {"question": question.strip(), "answer": answer})
        st.session_state["qa_history"] = history[:10]
        st.rerun()

    history = st.session_state.get("qa_history", [])
    if history:
        st.divider()
        st.subheader("Recent Questions")
        for entry in history:
            with st.container(border=True):
                st.markdown(f"**Q:** {entry['question']}")
                st.markdown(entry["answer"] or "_(no answer)_")


def _render_qa_error(e: LeaseExtractionError) -> None:
    """Show a category-appropriate error message for Q&A failures."""
    if e.category == "rate_limit":
        st.error(
            "⏱️ **Q&A rate limit hit.** Gemini 2.5 Pro is capped at "
            "5 questions per minute on the free tier. Wait ~15 seconds "
            "and try the same question again."
        )
    elif e.category == "server_busy":
        st.warning(
            "⚙️ **Gemini is temporarily overloaded.** This is transient on "
            "Google's side. Wait a minute and click Ask again."
        )
    elif e.category == "auth":
        st.error(f"🔑 {e}")
    else:
        st.error(f"❌ Could not answer: {e}")
