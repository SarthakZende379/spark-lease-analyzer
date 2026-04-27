"""Tab 1 — Upload & Process leases."""
from __future__ import annotations

import logging
from pathlib import Path

import streamlit as st

from extraction.gemini_client import GeminiClient
from extraction.pipeline import process_portfolio

logger = logging.getLogger(__name__)

SAMPLES_DIR = Path(__file__).resolve().parent.parent / "samples"


def render(client: GeminiClient) -> None:
    st.subheader("Upload Lease PDFs")
    st.write(
        "Upload one or more commercial lease PDFs. The analyzer extracts "
        "structured data, builds a portfolio dashboard, flags risks, and "
        "answers questions across the full portfolio."
    )

    col_upload, col_sample = st.columns([2, 1])

    with col_upload:
        uploaded = st.file_uploader(
            "Drop lease PDFs here",
            type="pdf",
            accept_multiple_files=True,
            label_visibility="collapsed",
        )

    with col_sample:
        sample_files = sorted(SAMPLES_DIR.glob("*.pdf"))
        if sample_files:
            st.write("")
            if st.button(
                f"Use sample portfolio ({len(sample_files)})",
                use_container_width=True,
                help="Pre-bundled commercial leases for quick demo.",
            ):
                sources = [(f.name, f.read_bytes()) for f in sample_files]
                _process_sources(sources, client)
                st.rerun()
        else:
            st.write("")
            st.caption("Sample portfolio not bundled in this build.")

    if uploaded:
        st.write(
            f"**{len(uploaded)} file(s) selected:** "
            + ", ".join(f.name for f in uploaded)
        )
        if st.button(
            "Process Portfolio", type="primary", use_container_width=True
        ):
            sources = [(f.name, f.getvalue()) for f in uploaded]
            _process_sources(sources, client)
            st.rerun()

    leases = st.session_state.get("leases", [])
    failures = st.session_state.get("failures", [])
    failed_sources = st.session_state.get("failed_sources", [])

    if leases or failures:
        st.divider()
        st.subheader("Portfolio Status")
        col1, col2, col3 = st.columns(3)
        col1.metric("Successfully Processed", len(leases))
        col2.metric("Failed", len(failures))
        col3.metric("Total Attempted", len(leases) + len(failures))

        if failures:
            with st.expander(
                f"⚠️ {len(failures)} failure(s)", expanded=True
            ):
                for f in failures:
                    st.write(
                        f"**{f['filename']}** — {f['message']} "
                        f"_(category: {f['category']})_"
                    )

                # Retry button — only show if we have the source bytes saved
                retryable = [
                    fn for fn, _ in failed_sources
                ]
                if retryable:
                    st.write("")
                    if st.button(
                        f"🔁 Retry {len(retryable)} failed lease(s)",
                        type="primary",
                        help=(
                            "Re-runs the failures only. Successfully "
                            "processed leases are preserved."
                        ),
                    ):
                        sources_to_retry = list(failed_sources)
                        _process_sources(sources_to_retry, client)
                        st.rerun()

        if leases:
            st.divider()
            if st.button("🗑️ Clear portfolio and start over"):
                for k in (
                    "leases",
                    "failures",
                    "failed_sources",
                    "qa_history",
                ):
                    st.session_state[k] = []
                st.session_state["pending_question"] = ""
                st.rerun()


def _process_sources(
    sources: list[tuple[str, bytes]], client: GeminiClient
) -> None:
    """Process sources through Gemini and merge results into session state.

    For retries, this removes existing failure records for the filenames
    being processed so the UI doesn't double-count them.
    """
    retrying_filenames = {fn for fn, _ in sources}

    # Remove any existing failure records / saved bytes for these filenames
    st.session_state["failures"] = [
        f
        for f in st.session_state.get("failures", [])
        if f["filename"] not in retrying_filenames
    ]
    st.session_state["failed_sources"] = [
        (fn, src)
        for fn, src in st.session_state.get("failed_sources", [])
        if fn not in retrying_filenames
    ]

    progress_bar = st.progress(0.0, text="Starting…")

    def callback(idx, total, filename, status, error_msg):
        if status == "processing":
            progress_bar.progress(
                (idx - 1) / total,
                text=f"Extracting lease {idx} of {total}: {filename}",
            )
        elif status == "success":
            progress_bar.progress(
                idx / total, text=f"Completed {idx} of {total}: {filename}"
            )
        elif status == "failed":
            progress_bar.progress(
                idx / total, text=f"Failed {idx} of {total}: {filename}"
            )

    successes, failures = process_portfolio(
        sources, client, progress_callback=callback
    )
    progress_bar.empty()

    # Merge successes — dedupe by filename
    existing = st.session_state.get("leases", [])
    existing_filenames = {l.source_filename for l in existing}
    new_successes = [
        l for l in successes if l.source_filename not in existing_filenames
    ]
    st.session_state["leases"] = existing + new_successes

    # Append new failures and their source bytes (for future retry)
    sources_map = dict(sources)
    new_failed_sources = [
        (f["filename"], sources_map[f["filename"]])
        for f in failures
        if f["filename"] in sources_map
    ]
    st.session_state["failures"] = (
        st.session_state.get("failures", []) + failures
    )
    st.session_state["failed_sources"] = (
        st.session_state.get("failed_sources", []) + new_failed_sources
    )

    if successes:
        st.success(
            f"✅ Processed {len(successes)} lease(s) successfully. "
            "Move to the **Overview** tab to see the portfolio."
        )
    if failures:
        st.warning(
            f"⚠️ {len(failures)} lease(s) failed — see details above. "
            "Use the Retry button to re-run only the failures."
        )
