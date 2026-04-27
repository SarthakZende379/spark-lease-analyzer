"""Deterministic risk flags computed from validated lease data.

Pure functions, no AI calls. Each flag has a stable code, a severity, a
short label for chips, a one-sentence detail, and (where available) the
verbatim clause quote from the lease so reviewers can verify any flag
against the source language. The UI groups and colors flags by severity.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Optional

from extraction.schema import LeaseExtraction

SEVERITY_RANK = {"high": 0, "medium": 1, "low": 2, "info": 3, "none": 99}

SEVERITY_COLORS = {
    "high": "#dc2626",    # red-600
    "medium": "#d97706",  # amber-600
    "low": "#2563eb",     # blue-600
    "info": "#64748b",    # slate-500
    "none": "#16a34a",    # green-600
}


@dataclass(frozen=True)
class RiskFlag:
    code: str
    severity: str
    label: str
    detail: str
    clause_quote: Optional[str] = None


def evaluate_lease(
    lease: LeaseExtraction, today: Optional[date] = None
) -> list[RiskFlag]:
    """Apply all deterministic risk rules to a single lease."""
    today = today or date.today()
    flags: list[RiskFlag] = []
    kc = lease.key_clauses

    # -- Term risks -----------------------------------------------------
    if lease.expiration_date is not None:
        days_remaining = (lease.expiration_date - today).days
        if days_remaining < 0:
            flags.append(
                RiskFlag(
                    code="expired",
                    severity="high",
                    label="EXPIRED",
                    detail=(
                        f"Lease expired on {lease.expiration_date.isoformat()}. "
                        "Holdover or renewal status should be verified."
                    ),
                )
            )
        elif days_remaining <= 365:
            flags.append(
                RiskFlag(
                    code="expiring_12mo",
                    severity="high",
                    label="Expiring < 12mo",
                    detail=(
                        f"Lease expires {lease.expiration_date.isoformat()} "
                        f"({days_remaining} days remaining)."
                    ),
                )
            )
        elif days_remaining <= 730:
            flags.append(
                RiskFlag(
                    code="expiring_24mo",
                    severity="medium",
                    label="Expiring < 24mo",
                    detail=(
                        f"Lease expires {lease.expiration_date.isoformat()} "
                        f"({days_remaining} days remaining)."
                    ),
                )
            )

    # -- Personal guarantee --------------------------------------------
    if lease.has_personal_guarantee is False or (
        lease.has_personal_guarantee is None
        and (kc is None or kc.personal_guarantee_quote is None)
    ):
        flags.append(
            RiskFlag(
                code="no_personal_guarantee",
                severity="medium",
                label="No PG",
                detail=(
                    "No personal guarantee from a principal of the tenant. "
                    "Tenant entity is the only counterparty."
                ),
                clause_quote=kc.personal_guarantee_quote if kc else None,
            )
        )

    # -- Assignment / sublet -------------------------------------------
    if lease.assignment_requires_consent is False:
        flags.append(
            RiskFlag(
                code="free_assignment",
                severity="medium",
                label="Free Assignment",
                detail=(
                    "Tenant can assign or sublet without landlord consent. "
                    "Counterparty risk is uncontrolled."
                ),
                clause_quote=kc.assignment_quote if kc else None,
            )
        )

    # -- Security deposit ----------------------------------------------
    if (
        lease.security_deposit_usd is not None
        and lease.base_monthly_rent_usd is not None
        and lease.base_monthly_rent_usd > 0
        and lease.security_deposit_usd < lease.base_monthly_rent_usd
    ):
        ratio = lease.security_deposit_usd / lease.base_monthly_rent_usd
        flags.append(
            RiskFlag(
                code="low_security_deposit",
                severity="medium",
                label=f"Security {ratio:.2f}× rent",
                detail=(
                    f"Security deposit (${lease.security_deposit_usd:,.0f}) "
                    f"is {ratio:.2f}× monthly rent — below typical 1× minimum."
                ),
            )
        )

    # -- Missing critical data -----------------------------------------
    if lease.base_monthly_rent_usd is None:
        flags.append(
            RiskFlag(
                code="missing_rent",
                severity="high",
                label="Rent missing",
                detail="Monthly base rent could not be extracted from this lease.",
            )
        )
    if lease.expiration_date is None:
        flags.append(
            RiskFlag(
                code="missing_expiration",
                severity="medium",
                label="Expiration missing",
                detail="Lease expiration date could not be extracted.",
            )
        )

    # -- Confidence ----------------------------------------------------
    if lease.extraction_confidence == "low":
        flags.append(
            RiskFlag(
                code="low_confidence",
                severity="medium",
                label="Low confidence",
                detail="Extractor flagged this lease as low-confidence — manual review recommended.",
            )
        )

    # -- Extractor surfaced something noteworthy -----------------------
    if lease.extractor_notes:
        flags.append(
            RiskFlag(
                code="extractor_notes",
                severity="info",
                label="Extractor note",
                detail=lease.extractor_notes,
            )
        )

    return flags


def overall_severity(flags: list[RiskFlag]) -> str:
    """Return the worst severity in a list of flags ('none' if empty)."""
    if not flags:
        return "none"
    return min(
        (f.severity for f in flags), key=lambda s: SEVERITY_RANK.get(s, 99)
    )
