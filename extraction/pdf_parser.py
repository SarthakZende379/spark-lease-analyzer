"""PDF text extraction.

Strategy: pdfplumber first (better layout preservation for tables and
multi-column leases), pypdf fallback if pdfplumber returns empty or
near-empty text. Raises PdfParseError if neither produces meaningful text —
typically means scanned/image-only PDF (OCR not supported in v1) or a
corrupted file.
"""
from __future__ import annotations

import io
import logging
import re
from pathlib import Path
from typing import Union

import pdfplumber
from pypdf import PdfReader
from pypdf.errors import PdfReadError

logger = logging.getLogger(__name__)

PdfSource = Union[str, Path, bytes]

# Below this much extracted text, we treat the result as empty / unusable.
# Real commercial leases are tens of thousands of characters at minimum.
MIN_USEFUL_CHARS = 200


class PdfParseError(Exception):
    """PDF could not be read or contained no usable text."""


def extract_text(pdf_source: PdfSource) -> str:
    """Extract text from a PDF.

    Args:
        pdf_source: A file path (str or Path) or raw PDF bytes.

    Returns:
        Normalized text with collapsed whitespace.

    Raises:
        PdfParseError: PDF cannot be read or has no extractable text.
    """
    text = _try_pdfplumber(pdf_source)
    if _has_meaningful_text(text):
        return _normalize(text)

    logger.info(
        "pdfplumber returned %d chars (below threshold), trying pypdf fallback",
        len(text or ""),
    )
    text = _try_pypdf(pdf_source)
    if _has_meaningful_text(text):
        return _normalize(text)

    raise PdfParseError(
        "Could not extract text from this PDF. The document may be "
        "scanned/image-only, encrypted, or corrupted. OCR is not supported "
        "in this version."
    )


def _open_for(source: PdfSource):
    """Return an object pdfplumber/pypdf can open: a path or a BytesIO."""
    if isinstance(source, bytes):
        return io.BytesIO(source)
    return source


def _try_pdfplumber(source: PdfSource) -> str:
    try:
        opener = _open_for(source)
        with pdfplumber.open(opener) as pdf:
            return "\n\n".join((page.extract_text() or "") for page in pdf.pages)
    except Exception as e:  # pdfplumber raises a variety of types
        logger.warning("pdfplumber failed: %s", e)
        return ""


def _try_pypdf(source: PdfSource) -> str:
    try:
        opener = _open_for(source)
        reader = PdfReader(opener)
        if reader.is_encrypted:
            # Try empty password (some PDFs are encrypted with no password)
            try:
                if reader.decrypt("") == 0:
                    raise PdfParseError("PDF is encrypted and password-protected.")
            except PdfParseError:
                raise
            except Exception:
                raise PdfParseError("PDF is encrypted and could not be opened.")
        return "\n\n".join((page.extract_text() or "") for page in reader.pages)
    except PdfParseError:
        raise
    except (PdfReadError, Exception) as e:
        logger.warning("pypdf failed: %s", e)
        return ""


def _has_meaningful_text(text: str) -> bool:
    return bool(text) and len(text.strip()) >= MIN_USEFUL_CHARS


def _normalize(text: str) -> str:
    """Collapse whitespace while preserving paragraph structure."""
    # Multiple spaces / tabs -> single space
    text = re.sub(r"[ \t]+", " ", text)
    # Strip trailing whitespace per line
    text = "\n".join(line.rstrip() for line in text.split("\n"))
    # 3+ blank lines -> single blank line
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()
