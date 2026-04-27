"""Tab 2 — Portfolio Overview: KPI cards, expiration calendar, rent roll."""
from __future__ import annotations

import plotly.express as px
import streamlit as st

from analysis.aggregation import (
    compute_kpis,
    expiration_calendar_df,
    rent_roll_df,
)


def render() -> None:
    leases = st.session_state.get("leases", [])

    if not leases:
        st.info(
            "📤 Upload and process leases on the **Upload** tab to populate "
            "this view."
        )
        return

    st.subheader("Portfolio Overview")

    kpis = compute_kpis(leases)

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Total Leases", kpis["num_leases"])
    col2.metric(
        "Monthly Rent Roll",
        f"${kpis['total_monthly_rent_usd']:,.0f}",
        help=f"Annualized: ${kpis['total_annual_rent_usd']:,.0f}",
    )

    avg_term = kpis["weighted_avg_remaining_term_months"]
    if avg_term is None:
        col3.metric(
            "Avg Term Remaining",
            "—",
            help=(
                "Rent-weighted, expired leases excluded. Shows '—' when no "
                "active future-dated leases exist."
            ),
        )
    else:
        col3.metric(
            "Avg Term Remaining",
            f"{avg_term / 12:.1f} yrs",
            help="Rent-weighted, expired leases excluded.",
        )

    # Use delta to show "X already expired" without truncation
    delta_text = None
    if kpis["num_expired"]:
        delta_text = (
            f"{kpis['num_expired']} expired"
            if kpis["num_expired"] != 1
            else "1 expired"
        )
    col4.metric(
        "Expiring < 12mo",
        f"{kpis['num_expiring_12mo']}",
        delta=delta_text,
        delta_color="inverse",  # red because expired is bad
        help="Leases expiring within 365 days.",
    )

    st.divider()

    st.subheader("Expiration Calendar")
    st.caption("Leases expiring in the next 24 months.")

    cal_df = expiration_calendar_df(leases, horizon_months=24)
    if cal_df.empty:
        st.info("No leases expiring in the next 24 months.")
    else:
        chart_df = (
            cal_df.groupby("month").size().reset_index(name="Leases Expiring")
        )
        fig = px.bar(
            chart_df,
            x="month",
            y="Leases Expiring",
            labels={"month": "Month"},
            color_discrete_sequence=["#2563eb"],
        )
        fig.update_layout(
            showlegend=False,
            height=320,
            margin=dict(l=0, r=0, t=10, b=0),
            xaxis_title=None,
        )
        st.plotly_chart(fig, use_container_width=True)

        with st.expander(
            f"Detail: {len(cal_df)} lease(s) expiring within 24 months"
        ):
            st.dataframe(
                cal_df[
                    ["expiration_date", "tenant", "monthly_rent", "filename"]
                ].rename(
                    columns={
                        "expiration_date": "Expiration",
                        "tenant": "Tenant",
                        "monthly_rent": "Monthly Rent",
                        "filename": "Source",
                    }
                ),
                use_container_width=True,
                hide_index=True,
                column_config={
                    "Monthly Rent": st.column_config.NumberColumn(format="$%.0f"),
                },
            )

    st.divider()

    st.subheader("Rent Roll")
    st.caption("All leases sorted by monthly rent.")

    rr = rent_roll_df(leases)
    st.dataframe(
        rr,
        use_container_width=True,
        hide_index=True,
        column_config={
            "Monthly Rent": st.column_config.NumberColumn(format="$%.0f"),
            "Annual Rent": st.column_config.NumberColumn(format="$%.0f"),
            "SqFt": st.column_config.NumberColumn(format="%.0f"),
        },
    )
