"""Pydantic schema for commercial lease extraction.

This is the foundation of the extraction layer. The schema is deliberately
real-estate-specific (lease type, escalation type as enums) so the comparison
table is actually comparable across leases — not a generic LLM dump.

Design notes:
- Optional[T] with None default everywhere except source_filename, so partial
  extractions don't fail validation.
- Enums for fields that have a fixed vocabulary in commercial real estate.
- KeyClauses model holds verbatim quotes for traceability — the UI renders
  these so reviewers can verify every flag against the actual lease language.
- model_config use_enum_values=True so Gemini's JSON output uses string values
  ("Triple Net (NNN)") rather than enum members.
"""
from __future__ import annotations

from datetime import date
from enum import Enum
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field


class LeaseType(str, Enum):
    NNN = "Triple Net (NNN)"
    MODIFIED_GROSS = "Modified Gross"
    FULL_SERVICE_GROSS = "Full Service Gross"
    GROSS = "Gross"
    UNKNOWN = "Unknown"


class EscalationType(str, Enum):
    FIXED_PERCENT = "Fixed Percentage"
    FIXED_DOLLAR = "Fixed Dollar"
    CPI = "CPI-Indexed"
    STEPPED = "Stepped Schedule"
    NONE = "No Escalation"
    UNKNOWN = "Unknown"


class ConfidenceLevel(str, Enum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class Party(BaseModel):
    """Landlord or tenant entity."""

    name: Optional[str] = None
    entity_type: Optional[str] = Field(
        None,
        description="Entity type such as LLC, Inc, Corp, LP, or individual.",
    )


class RenewalOption(BaseModel):
    """A single tenant renewal option."""

    term_years: Optional[float] = Field(
        None, description="Length of renewal option in years."
    )
    notice_days_required: Optional[int] = Field(
        None,
        description="Days of advance written notice required to exercise.",
    )
    rent_basis: Optional[str] = Field(
        None,
        description=(
            "How renewal rent is determined: 'fair market', 'fixed', "
            "'CPI-adjusted', '5% over prior year', etc."
        ),
    )


class KeyClauses(BaseModel):
    """Verbatim quotes of risk-relevant clauses for traceability.

    Each field is the actual sentence(s) from the lease, truncated to ~500
    chars if needed. The UI surfaces these so a reviewer can verify every
    flag against the source language.
    """

    personal_guarantee_quote: Optional[str] = Field(
        None,
        description="Verbatim quote of the personal guarantee clause if present.",
    )
    assignment_quote: Optional[str] = Field(
        None,
        description="Verbatim quote of the assignment / sublet clause.",
    )
    renewal_quote: Optional[str] = Field(
        None,
        description="Verbatim quote of the renewal options clause.",
    )
    escalation_quote: Optional[str] = Field(
        None,
        description="Verbatim quote of the rent escalation clause.",
    )


class LeaseExtraction(BaseModel):
    """Schema-locked extraction target for a single commercial lease."""

    model_config = ConfigDict(use_enum_values=True)

    # Identification — source_filename is set by our code, not the model
    source_filename: str = ""
    property_address: Optional[str] = None
    unit_or_suite: Optional[str] = None
    square_footage: Optional[int] = None

    # Parties
    landlord: Optional[Party] = None
    tenant: Optional[Party] = None

    # Term
    commencement_date: Optional[date] = None
    expiration_date: Optional[date] = None
    term_months: Optional[int] = Field(
        None, description="Total initial lease term in months."
    )

    # Economics
    base_monthly_rent_usd: Optional[float] = Field(
        None,
        description="Initial base monthly rent in USD as a number with no symbols.",
    )
    lease_type: LeaseType = LeaseType.UNKNOWN
    rent_escalation_type: EscalationType = EscalationType.UNKNOWN
    rent_escalation_detail: Optional[str] = Field(
        None,
        description=(
            "Plain-English description of escalation, e.g. '3% annual' "
            "or 'CPI capped at 5%' or '$0.50/sf increase per year'."
        ),
    )
    security_deposit_usd: Optional[float] = None

    # Risk-relevant boolean clauses
    has_personal_guarantee: Optional[bool] = None
    guarantor_name: Optional[str] = None
    assignment_requires_consent: Optional[bool] = None
    consent_not_unreasonably_withheld: Optional[bool] = Field(
        None,
        description=(
            "True if the lease qualifies the consent requirement with language "
            "like 'consent shall not be unreasonably withheld'."
        ),
    )
    permitted_use: Optional[str] = None

    # Options
    renewal_options: Optional[List[RenewalOption]] = None

    # Provenance and signals
    key_clauses: Optional[KeyClauses] = None
    extractor_notes: Optional[str] = Field(
        None,
        description=(
            "Free-text observations about anything unusual, ambiguous, or "
            "noteworthy. Max 300 characters."
        ),
    )
    extraction_confidence: ConfidenceLevel = ConfidenceLevel.MEDIUM
