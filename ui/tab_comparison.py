"""Tab 3 — Lease Comparison: full field-by-field table with CSV export."""
from __future__ import annotations

import streamlit as st

from analysis.aggregation import comparison_df


def render() -> None:
    leases = st.session_state.get("leases", [])

    if not leases:
        st.info(
            "📤 Upload and process leases on the **Upload** tab to populate "
            "this view."
        )
        return

    st.subheader("Lease Comparison")
    st.caption(
        "Every extracted field across every lease. Click column headers to "
        "sort. Booleans render as checkboxes. Empty cells indicate fields "
        "the extractor could not confirm from the lease text."
    )

    df = comparison_df(leases)

    csv = df.to_csv(index=False).encode("utf-8")
    col_dl, col_count = st.columns([1, 3])
    with col_dl:
        st.download_button(
            "📥 Download CSV",
            data=csv,
            file_name="lease_comparison.csv",
            mime="text/csv",
            use_container_width=True,
        )
    with col_count:
        st.caption(f"{len(df)} lease(s) • {len(df.columns)} fields")

    st.dataframe(
        df,
        use_container_width=True,
        hide_index=True,
        column_config={
            "Monthly Rent": st.column_config.NumberColumn(format="$%.0f"),
            "Security Deposit": st.column_config.NumberColumn(format="$%.0f"),
            "SqFt": st.column_config.NumberColumn(format="%.0f"),
            "Personal Guarantee": st.column_config.CheckboxColumn(),
            "Assign Needs Consent": st.column_config.CheckboxColumn(),
            "Consent Reasonable": st.column_config.CheckboxColumn(),
            "Renewal Options": st.column_config.NumberColumn(format="%d"),
        },
    )
