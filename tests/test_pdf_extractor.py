import pytest

from app.core.pdf_extractor import EmptyPDFTextError, chunk_text, extract_text
from app.core.validation import InvalidPDFError
from tests.conftest import build_empty_pdf, build_minimal_pdf


def test_extract_text_returns_page_content():
    pdf_bytes = build_minimal_pdf(["The system must allow user registration.", "It must send a welcome email."])
    text = extract_text(pdf_bytes, "prd.pdf")
    assert "user registration" in text
    assert "welcome email" in text


def test_extract_text_rejects_non_pdf():
    with pytest.raises(InvalidPDFError):
        extract_text(b"not a pdf at all", "fake.pdf")


def test_extract_text_raises_on_scanned_blank_pdf():
    with pytest.raises(EmptyPDFTextError):
        extract_text(build_empty_pdf(), "scanned.pdf")


def test_chunk_text_below_limit_is_single_chunk():
    text = "short text"
    assert chunk_text(text, limit=1000) == [text]


def test_chunk_text_splits_long_text_on_paragraphs():
    paragraphs = [f"Paragraph {i} " + "word " * 50 for i in range(20)]
    text = "\n\n".join(paragraphs)
    chunks = chunk_text(text, limit=500)
    assert len(chunks) > 1
    # No content lost across the split.
    assert "".join(chunks).replace("\n\n", "") == text.replace("\n\n", "")
    for chunk in chunks:
        assert len(chunk) <= 500 or "\n\n" not in chunk  # single oversized paragraph is allowed through
