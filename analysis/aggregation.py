"""Portfolio-level aggregation: KPIs, expiration calendar, rent roll, comparison.

Pure functions over list[LeaseExtraction]. No Streamlit dependencies — UI
layer formats and renders the output. Pure functions are easier to test in
isolation and let us swap rendering layers later without touching analysis.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Optional

import pandas as pd

from extraction.schema import LeaseExtraction


def compute_kpis(
    leases: list[LeaseExtraction], today: Optional[date] = None
) -> dict:
    """Compute portfolio-level KPIs.

    Returns a dict with:
        num_leases, total_monthly_rent_usd, total_annual_rent_usd,
        weighted_avg_remaining_term_months (rent-weighted, expired excluded),
        num_expiring_12mo, num_expired,
        num_with_personal_guarantee, num_without_personal_guarantee.
    """
    today = today or date.today()
    n = len(leases)
    monthly_rents = [l.base_monthly_rent_usd or 0.0 for l in leases]
    total_monthly = sum(monthly_rents)

    weighted_term_sum = 0.0
    weight_total = 0.0
    expired_count = 0
    expiring_12mo_count = 0
    pg_yes = 0
    pg_no = 0

    for l in leases:
        if l.has_personal_guarantee is True:
            pg_yes += 1
        elif l.has_personal_guarantee is False:
            pg_no += 1

        if l.expiration_date is not None:
            days_remaining = (l.expiration_date - today).days
            if days_remaining < 0:
                expired_count += 1
            elif days_remaining <= 365:
                expiring_12mo_count += 1

            # Weighted-average remaining term excludes expired leases —
            # negative remaining is not meaningful for forward planning.
            rent = l.base_monthly_rent_usd or 0.0
            if days_remaining > 0 and rent > 0:
                months_remaining = days_remaining / 30.4375
                weighted_term_sum += months_remaining * rent
                weight_total += rent

    weighted_avg = (weighted_term_sum / weight_total) if weight_total > 0 else None

    return {
        "num_leases": n,
        "total_monthly_rent_usd": total_monthly,
        "total_annual_rent_usd": total_monthly * 12,
        "weighted_avg_remaining_term_months": weighted_avg,
        "num_expiring_12mo": expiring_12mo_count,
        "num_expired": expired_count,
        "num_with_personal_guarantee": pg_yes,
        "num_without_personal_guarantee": pg_no,
    }


def expiration_calendar_df(
    leases: list[LeaseExtraction],
    today: Optional[date] = None,
    horizon_months: int = 24,
) -> pd.DataFrame:
    """Return a DataFrame of leases expiring within `horizon_months`.

    Columns: month (YYYY-MM), expiration_date, tenant, filename, monthly_rent.
    Sorted by expiration_date ascending. Empty if nothing expires in the window.
    """
    today = today or date.today()
    end = today + timedelta(days=int(horizon_months * 31))

    rows = []
    for l in leases:
        if l.expiration_date is None:
            continue
        if today <= l.expiration_date <= end:
            tenant = (l.tenant.name if l.tenant else None) or "Unknown"
            rows.append(
                {
                    "month": l.expiration_date.strftime("%Y-%m"),
                    "expiration_date": l.expiration_date,
                    "tenant": tenant,
                    "filename": l.source_filename,
                    "monthly_rent": l.base_monthly_rent_usd or 0.0,
                }
            )

    if not rows:
        return pd.DataFrame(
            columns=[
                "month",
                "expiration_date",
                "tenant",
                "filename",
                "monthly_rent",
            ]
        )

    df = pd.DataFrame(rows).sort_values("expiration_date").reset_index(drop=True)
    return df


def rent_roll_df(leases: list[LeaseExtraction]) -> pd.DataFrame:
    """Rent roll table sorted by monthly rent descending."""
    rows = []
    for l in leases:
        rent = l.base_monthly_rent_usd or 0.0
        rows.append(
            {
                "Tenant": (l.tenant.name if l.tenant else None) or "—",
                "Property": l.property_address or "—",
                "Suite": l.unit_or_suite or "—",
                "SqFt": l.square_footage,
                "Monthly Rent": rent if rent > 0 else None,
                "Annual Rent": (rent * 12) if rent > 0 else None,
                "Lease Type": l.lease_type or "Unknown",
                "Commencement": l.commencement_date,
                "Expiration": l.expiration_date,
                "Source": l.source_filename,
            }
        )
    df = pd.DataFrame(rows)
    if not df.empty:
        df = df.sort_values(
            "Monthly Rent", ascending=False, na_position="last"
        ).reset_index(drop=True)
    return df


def comparison_df(leases: list[LeaseExtraction]) -> pd.DataFrame:
    """Full field-by-field comparison table — one row per lease."""
    rows = []
    for l in leases:
        rent = l.base_monthly_rent_usd or 0.0
        rows.append(
            {
                "Filename": l.source_filename,
                "Tenant": (l.tenant.name if l.tenant else None) or "—",
                "Tenant Entity": (l.tenant.entity_type if l.tenant else None) or "—",
                "Landlord": (l.landlord.name if l.landlord else None) or "—",
                "Property": l.property_address or "—",
                "Suite": l.unit_or_suite or "—",
                "SqFt": l.square_footage,
                "Commencement": l.commencement_date,
                "Expiration": l.expiration_date,
                "Term (months)": l.term_months,
                "Monthly Rent": rent if rent > 0 else None,
                "Lease Type": l.lease_type or "Unknown",
                "Escalation": l.rent_escalation_type or "Unknown",
                "Escalation Detail": l.rent_escalation_detail or "—",
                "Security Deposit": l.security_deposit_usd,
                "Personal Guarantee": l.has_personal_guarantee,
                "Guarantor": l.guarantor_name or "—",
                "Assign Needs Consent": l.assignment_requires_consent,
                "Consent Reasonable": l.consent_not_unreasonably_withheld,
                "Permitted Use": l.permitted_use or "—",
                "Renewal Options": (
                    len(l.renewal_options) if l.renewal_options else 0
                ),
                "Confidence": l.extraction_confidence or "medium",
            }
        )
    return pd.DataFrame(rows)
