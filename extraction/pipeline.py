"""Lease processing pipeline.

Single-lease (process_lease) and multi-lease (process_portfolio) entry points.
The multi-lease path is sequential — at 10 RPM on Gemini 2.5 Flash, parallel
calls would risk hitting rate limits with no real wall-clock benefit on the
typical 5-15 lease portfolio.
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Callable, Optional, Union

from extraction.gemini_client import GeminiClient, LeaseExtractionError
from extraction.pdf_parser import PdfParseError, extract_text
from extraction.schema import LeaseExtraction

logger = logging.getLogger(__name__)

PdfSource = Union[str, Path, bytes]

# Callback signature: (idx, total, filename, status, error_message)
# status is one of: "processing" | "success" | "failed"
ProgressCallback = Callable[[int, int, str, str, Optional[str]], None]


def process_lease(
    pdf_source: PdfSource,
    filename: str,
    client: GeminiClient,
) -> LeaseExtraction:
    """Run the full extraction pipeline for one lease.

    Raises:
        LeaseExtractionError: any failure category, with .category attribute.
    """
    logger.info("Processing lease: %s", filename)

    try:
        text = extract_text(pdf_source)
    except PdfParseError as e:
        raise LeaseExtractionError(str(e), category="invalid_input") from e

    logger.info("Extracted %d chars from %s", len(text), filename)

    lease = client.extract_lease(text, filename=filename)
    logger.info(
        "Extracted lease %s (confidence=%s)",
        filename,
        lease.extraction_confidence,
    )
    return lease


def process_portfolio(
    sources: list[tuple[str, PdfSource]],
    client: GeminiClient,
    progress_callback: Optional[ProgressCallback] = None,
) -> tuple[list[LeaseExtraction], list[dict]]:
    """Process a batch of leases sequentially. Per-lease failures do not
    abort the batch — they're collected into the failures list.

    Returns:
        (successes, failures) where successes is list[LeaseExtraction] and
        failures is list of dicts with keys: filename, category, message.
    """
    successes: list[LeaseExtraction] = []
    failures: list[dict] = []
    total = len(sources)

    for idx, (filename, source) in enumerate(sources, start=1):
        if progress_callback:
            progress_callback(idx, total, filename, "processing", None)
        try:
            lease = process_lease(source, filename=filename, client=client)
            successes.append(lease)
            if progress_callback:
                progress_callback(idx, total, filename, "success", None)
        except LeaseExtractionError as e:
            logger.warning("Failed to process %s: %s", filename, e)
            failures.append(
                {"filename": filename, "category": e.category, "message": str(e)}
            )
            if progress_callback:
                progress_callback(idx, total, filename, "failed", str(e))
        except Exception as e:
            # Defense in depth — never let one bad PDF kill the batch.
            logger.exception("Unexpected error processing %s", filename)
            failures.append(
                {
                    "filename": filename,
                    "category": "unknown",
                    "message": f"Unexpected error: {e}",
                }
            )
            if progress_callback:
                progress_callback(idx, total, filename, "failed", str(e))

    return successes, failures
