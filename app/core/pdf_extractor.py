"""Raw text extraction from a PRD PDF."""
from __future__ import annotations

import io

import pdfplumber

from app.core.validation import validate_pdf

# PRDs beyond this are chunked by the caller (requirement_extractor) rather than
# sent to the model in one shot.
CHUNK_CHAR_LIMIT = 12_000


class EmptyPDFTextError(ValueError):
    """Raised when a PDF is valid but contains no extractable text (e.g. scanned images)."""


def extract_text(pdf_bytes: bytes, filename: str = "") -> str:
    validate_pdf(pdf_bytes, filename)

    pages: list[str] = []
    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        for page in pdf.pages:
            text = page.extract_text() or ""
            if text.strip():
                pages.append(text)

    full_text = "\n\n".join(pages).strip()
    if not full_text:
        raise EmptyPDFTextError(
            f"No extractable text found in '{filename}'. "
            "Scanned/image-only PDFs are not supported (see ASSUMPTIONS.md)."
        )
    return full_text


def chunk_text(text: str, limit: int = CHUNK_CHAR_LIMIT) -> list[str]:
    """Split on paragraph boundaries, keeping chunks under `limit` chars."""
    if len(text) <= limit:
        return [text]

    paragraphs = text.split("\n\n")
    chunks: list[str] = []
    current: list[str] = []
    current_len = 0

    for para in paragraphs:
        para_len = len(para) + 2
        if current_len + para_len > limit and current:
            chunks.append("\n\n".join(current))
            current, current_len = [], 0
        current.append(para)
        current_len += para_len

    if current:
        chunks.append("\n\n".join(current))
    return chunks
