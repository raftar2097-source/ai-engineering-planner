import pytest

from app.core.validation import InvalidPDFError, is_pdf, validate_pdf


def test_is_pdf_true_for_valid_header():
    assert is_pdf(b"%PDF-1.4\n...")


def test_is_pdf_false_for_other_content():
    assert not is_pdf(b"PK\x03\x04 this is a zip/docx")
    assert not is_pdf(b"<html>not a pdf</html>")


def test_validate_pdf_rejects_spoofed_extension():
    # A .pdf filename doesn't make non-PDF bytes valid — content is what's checked.
    with pytest.raises(InvalidPDFError):
        validate_pdf(b"this is actually plain text", filename="totally_a.pdf")


def test_validate_pdf_rejects_empty_file():
    with pytest.raises(InvalidPDFError):
        validate_pdf(b"", filename="empty.pdf")


def test_validate_pdf_accepts_valid_header():
    validate_pdf(b"%PDF-1.7\n%rest of file", filename="real.pdf")  # should not raise
