"""Input validation for uploaded PRDs.

We deliberately check the file's magic bytes rather than trusting the filename
extension or the HTTP Content-Type header — both are trivially spoofable and a
".pdf" filename on a non-PDF payload should not reach the extraction step.
"""

PDF_MAGIC = b"%PDF-"


class InvalidPDFError(ValueError):
    """Raised when the uploaded content is not a valid PDF file."""


def is_pdf(content: bytes) -> bool:
    return content[:5] == PDF_MAGIC


def validate_pdf(content: bytes, filename: str = "") -> None:
    if not content:
        raise InvalidPDFError(f"Empty file uploaded: '{filename}'")
    if not is_pdf(content):
        raise InvalidPDFError(
            f"'{filename}' is not a valid PDF (missing %PDF- header). "
            "Only PDF input is supported."
        )
