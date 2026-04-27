"""Tab 4 — Risk Flags: per-lease cards with traceable clause quotes."""
from __future__ import annotations

import streamlit as st

from analysis.risk_flags import (
    SEVERITY_COLORS,
    SEVERITY_RANK,
    evaluate_lease,
    overall_severity,
)


def render() -> None:
    leases = st.session_state.get("leases", [])

    if not leases:
        st.info(
            "📤 Upload and process leases on the **Upload** tab to populate "
            "this view."
        )
        return

    st.subheader("Risk Flags")
    st.caption(
        "Deterministic checks computed against the structured extraction. "
        "Expand any flag to see the verbatim lease language behind it."
    )

    lease_flags = [(l, evaluate_lease(l)) for l in leases]

    # Summary
    n_high = sum(
        1
        for _, flags in lease_flags
        if any(f.severity == "high" for f in flags)
    )
    n_clean = sum(1 for _, flags in lease_flags if not flags)
    total_flags = sum(len(flags) for _, flags in lease_flags)

    col1, col2, col3 = st.columns(3)
    col1.metric("High-Severity Leases", n_high)
    col2.metric("Total Flags", total_flags)
    col3.metric("Clean Leases", n_clean)

    show_severities = st.multiselect(
        "Show severities:",
        options=["high", "medium", "low", "info"],
        default=["high", "medium", "low", "info"],
    )

    st.divider()

    # Sort by worst severity first
    lease_flags.sort(
        key=lambda x: SEVERITY_RANK.get(overall_severity(x[1]), 99)
    )

    for lease, flags in lease_flags:
        filtered = [f for f in flags if f.severity in show_severities]
        # If user filtered to specific severities and this lease has nothing
        # matching, hide the card entirely
        if flags and not filtered:
            continue

        worst = overall_severity(flags)
        color = SEVERITY_COLORS.get(worst, "#94a3b8")

        tenant = (lease.tenant.name if lease.tenant else None) or "Unknown Tenant"

        with st.container(border=True):
            head_left, head_right = st.columns([4, 1])
            with head_left:
                st.markdown(f"**{tenant}**")
                st.caption(lease.source_filename)
            with head_right:
                badge = "CLEAN" if worst == "none" else worst.upper()
                st.markdown(
                    f"<div style='text-align:right; color:{color}; "
                    f"font-weight:700; font-size:14px;'>{badge}</div>",
                    unsafe_allow_html=True,
                )

            if not flags:
                st.success("No risk flags raised.", icon="✅")
                continue

            for flag in filtered:
                flag_color = SEVERITY_COLORS.get(flag.severity, "#94a3b8")
                with st.expander(
                    f"{flag.label} — {flag.detail[:80]}"
                    + ("…" if len(flag.detail) > 80 else ""),
                    expanded=False,
                ):
                    st.markdown(
                        f"<span style='color:{flag_color}; font-weight:600;'>"
                        f"Severity: {flag.severity}</span>  •  "
                        f"<code>{flag.code}</code>",
                        unsafe_allow_html=True,
                    )
                    st.write(flag.detail)
                    if flag.clause_quote:
                        st.markdown("**Clause from lease:**")
                        st.markdown(f"> {flag.clause_quote}")
