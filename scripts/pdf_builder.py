"""Minimal, dependency-free PDF writer used to generate test/eval fixture PDFs
(and PDF-extraction unit tests) without relying on an external PDF-authoring
library. Supports multi-page output by paginating lines client-side.
"""
from __future__ import annotations

LINES_PER_PAGE = 45


def _escape(line: str) -> str:
    return line.replace("\\", r"\\").replace("(", r"\(").replace(")", r"\)")


def _content_stream(lines: list[str]) -> bytes:
    ops = ["BT", "/F1 11 Tf", "72 740 Td"]
    for i, line in enumerate(lines):
        if i > 0:
            ops.append("0 -14 Td")
        ops.append(f"({_escape(line)}) Tj")
    ops.append("ET")
    # cp1252 (WinAnsiEncoding) rather than strict latin-1: covers common
    # "smart" punctuation (em dash, curly quotes) that plain latin-1 rejects.
    return "\n".join(ops).encode("cp1252", errors="replace")


def build_pdf(lines: list[str]) -> bytes:
    """Build a valid multi-page PDF, one line of text per Tj, `LINES_PER_PAGE`
    lines per page. Byte offsets for the xref table are computed programmatically
    so the output is always structurally correct."""
    pages = [lines[i : i + LINES_PER_PAGE] for i in range(0, len(lines), LINES_PER_PAGE)] or [[]]
    num_pages = len(pages)

    # Object numbering: 1=Catalog, 2=Pages, 3=Font,
    # then per page: (4 + 2*i)=Page, (5 + 2*i)=Contents
    page_obj_ids = [4 + 2 * i for i in range(num_pages)]
    contents_obj_ids = [5 + 2 * i for i in range(num_pages)]

    objects: dict[int, bytes] = {}
    kids = " ".join(f"{pid} 0 R" for pid in page_obj_ids)
    objects[1] = b"<< /Type /Catalog /Pages 2 0 R >>"
    objects[2] = f"<< /Type /Pages /Kids [{kids}] /Count {num_pages} >>".encode()
    objects[3] = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"

    for i, page_lines in enumerate(pages):
        page_id = page_obj_ids[i]
        contents_id = contents_obj_ids[i]
        objects[page_id] = (
            f"<< /Type /Page /Parent 2 0 R /Resources << /Font << /F1 3 0 R >> >> "
            f"/MediaBox [0 0 612 792] /Contents {contents_id} 0 R >>"
        ).encode()
        stream = _content_stream(page_lines)
        objects[contents_id] = b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream"

    max_id = max(objects)
    buf = bytearray(b"%PDF-1.4\n")
    offsets: dict[int, int] = {}
    for obj_id in range(1, max_id + 1):
        offsets[obj_id] = len(buf)
        buf += f"{obj_id} 0 obj\n".encode()
        buf += objects[obj_id]
        buf += b"\nendobj\n"

    xref_offset = len(buf)
    n = max_id + 1
    buf += f"xref\n0 {n}\n".encode()
    buf += b"0000000000 65535 f \n"
    for obj_id in range(1, max_id + 1):
        buf += f"{offsets[obj_id]:010d} 00000 n \n".encode()
    buf += f"trailer\n<< /Size {n} /Root 1 0 R >>\nstartxref\n{xref_offset}\n%%EOF".encode()
    return bytes(buf)


def build_empty_pdf() -> bytes:
    """A structurally valid PDF with a blank page — no extractable text."""
    return build_pdf([])


def build_pdf_from_text(text: str) -> bytes:
    return build_pdf(text.splitlines())
