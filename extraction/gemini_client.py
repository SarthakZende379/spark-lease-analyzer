"""Gemini API client for lease extraction and portfolio Q&A.

Uses the new google-genai SDK.

Models:
- Extraction: gemini-2.5-flash (10 RPM, 250 RPD on free tier — workhorse).
- Q&A: gemini-2.5-pro (5 RPM, 100 RPD — reserved for portfolio reasoning).

Errors are wrapped in LeaseExtractionError with a category attribute so the
UI can show appropriate messages. Final error messages are kept clean —
the raw API response JSON is logged but not surfaced to the user.
"""
from __future__ import annotations

import logging
import random
import time
from pathlib import Path
from typing import Callable

from google import genai
from google.genai import types
from pydantic import ValidationError

from extraction.schema import LeaseExtraction

logger = logging.getLogger(__name__)

PROMPTS_DIR = Path(__file__).resolve().parent.parent / "prompts"

EXTRACTION_MODEL = "gemini-2.5-flash"
QA_MODEL = "gemini-2.5-pro"

MAX_LEASE_CHARS = 250_000

# Retry tuning: 6 attempts with base 3s gives ~3+6+12+24+48+96 = ~3 min total
# of retry budget, enough to ride out most transient 503/UNAVAILABLE spikes.
MAX_RETRY_ATTEMPTS = 6
BASE_RETRY_DELAY_SECONDS = 3.0


class LeaseExtractionError(Exception):
    """Categorized error surface for the UI.

    category is one of:
        "rate_limit"     — 429 / quota exceeded
        "server_busy"    — 5xx / Gemini overloaded
        "auth"           — 401 / 403, API key invalid
        "invalid_input"  — bad PDF, empty text, missing prompt file
        "parse"          — model returned malformed JSON
        "api"            — other API errors
        "unknown"        — anything we did not classify
    """

    def __init__(self, message: str, category: str = "unknown"):
        super().__init__(message)
        self.category = category


def _load_prompt(name: str) -> str:
    path = PROMPTS_DIR / name
    if not path.exists():
        raise LeaseExtractionError(
            f"Prompt file missing: {path}", category="invalid_input"
        )
    return path.read_text(encoding="utf-8")


class GeminiClient:
    """Thin Gemini wrapper for the two operations this app needs."""

    def __init__(self, api_key: str):
        if not api_key or not api_key.strip():
            raise LeaseExtractionError(
                "Gemini API key is required. Set GEMINI_API_KEY in "
                ".streamlit/secrets.toml.",
                category="auth",
            )
        self._client = genai.Client(api_key=api_key)
        self._extraction_prompt = _load_prompt("extraction_system.txt")
        self._qa_prompt = _load_prompt("qa_system.txt")

    # ------------------------------------------------------------------
    # Extraction
    # ------------------------------------------------------------------
    def extract_lease(self, lease_text: str, filename: str) -> LeaseExtraction:
        if not lease_text or len(lease_text.strip()) < 200:
            raise LeaseExtractionError(
                f"Lease text too short to extract from {filename} "
                f"(got {len(lease_text or '')} characters). PDF may be "
                "scanned, encrypted, or empty.",
                category="invalid_input",
            )

        send_text = lease_text[:MAX_LEASE_CHARS]
        truncation_note = ""
        if len(lease_text) > MAX_LEASE_CHARS:
            truncation_note = (
                f"\n\n[Note: lease truncated from {len(lease_text):,} to "
                f"{MAX_LEASE_CHARS:,} characters for processing.]"
            )

        user_content = (
            f"Filename: {filename}\n"
            f"---LEASE TEXT BEGIN---\n"
            f"{send_text}\n"
            f"---LEASE TEXT END---{truncation_note}"
        )

        def _call():
            return self._client.models.generate_content(
                model=EXTRACTION_MODEL,
                contents=user_content,
                config=types.GenerateContentConfig(
                    system_instruction=self._extraction_prompt,
                    response_mime_type="application/json",
                    response_schema=LeaseExtraction,
                    temperature=0.0,
                ),
            )

        response = self._with_retry(_call)

        try:
            parsed = getattr(response, "parsed", None)
            if isinstance(parsed, LeaseExtraction):
                lease = parsed
            else:
                raw = getattr(response, "text", None) or ""
                if not raw:
                    raise ValueError("Empty response from extraction model.")
                lease = LeaseExtraction.model_validate_json(raw)
        except (ValidationError, ValueError) as e:
            logger.exception("Failed to parse extraction response for %s", filename)
            raise LeaseExtractionError(
                f"Extraction returned malformed data for {filename}. "
                "Usually resolves on retry.",
                category="parse",
            ) from e

        lease.source_filename = filename
        return lease

    # ------------------------------------------------------------------
    # Portfolio Q&A
    # ------------------------------------------------------------------
    def answer_portfolio_question(self, portfolio_json: str, question: str) -> str:
        if not question or not question.strip():
            raise LeaseExtractionError(
                "Question cannot be empty.", category="invalid_input"
            )
        if not portfolio_json or not portfolio_json.strip():
            raise LeaseExtractionError(
                "No portfolio data available. Process at least one lease first.",
                category="invalid_input",
            )

        user_content = (
            f"PORTFOLIO DATA (JSON array of leases):\n"
            f"{portfolio_json}\n\n"
            f"QUESTION: {question.strip()}"
        )

        def _call():
            return self._client.models.generate_content(
                model=QA_MODEL,
                contents=user_content,
                config=types.GenerateContentConfig(
                    system_instruction=self._qa_prompt,
                    temperature=0.2,
                ),
            )

        response = self._with_retry(_call)
        return (getattr(response, "text", None) or "").strip()

    # ------------------------------------------------------------------
    # Retry with clean error categorization
    # ------------------------------------------------------------------
    @staticmethod
    def _with_retry(fn: Callable):
        """Call `fn` with exponential backoff. Final errors carry a clean
        category-specific message — the raw API JSON is logged, not surfaced.
        """
        last_err: Exception | None = None
        last_was_rate_limit = False
        last_was_server_busy = False

        for attempt in range(MAX_RETRY_ATTEMPTS):
            try:
                return fn()
            except LeaseExtractionError:
                raise
            except Exception as e:
                last_err = e
                err_text = str(e).lower()
                is_last = attempt == MAX_RETRY_ATTEMPTS - 1

                # Auth — surface immediately, no retry
                if any(
                    s in err_text
                    for s in (
                        "api_key",
                        "api key",
                        "permission_denied",
                        "unauthenticated",
                        "401",
                        "403",
                    )
                ):
                    raise LeaseExtractionError(
                        "Gemini API authentication failed. Verify the API "
                        "key in .streamlit/secrets.toml.",
                        category="auth",
                    ) from e

                last_was_rate_limit = any(
                    s in err_text
                    for s in (
                        "429",
                        "resource_exhausted",
                        "rate limit",
                        "quota",
                    )
                )
                last_was_server_busy = any(
                    s in err_text
                    for s in (
                        "500",
                        "502",
                        "503",
                        "504",
                        "unavailable",
                        "deadline",
                        "timeout",
                        "internal",
                        "overloaded",
                    )
                )

                if (last_was_rate_limit or last_was_server_busy) and not is_last:
                    delay = (
                        BASE_RETRY_DELAY_SECONDS * (2**attempt)
                        + random.uniform(0, 1)
                    )
                    logger.warning(
                        "Transient Gemini error (%s), sleeping %.1fs (attempt %d/%d): %s",
                        "rate_limit" if last_was_rate_limit else "server_busy",
                        delay,
                        attempt + 1,
                        MAX_RETRY_ATTEMPTS,
                        e,
                    )
                    time.sleep(delay)
                    continue

                # Non-retryable, or last attempt — break out for clean message
                break

        # Surface a clean message based on the last classified error type
        if last_was_rate_limit:
            raise LeaseExtractionError(
                "Gemini rate limit hit and retries exhausted. Free tier allows "
                "10 extractions per minute and 5 questions per minute. Wait a "
                "minute and click Retry.",
                category="rate_limit",
            ) from last_err
        if last_was_server_busy:
            raise LeaseExtractionError(
                "Gemini service is temporarily overloaded (502/503). This is "
                "transient on Google's side. Click Retry in a minute.",
                category="server_busy",
            ) from last_err
        raise LeaseExtractionError(
            "Gemini API error. See logs for details.",
            category="api",
        ) from last_err
