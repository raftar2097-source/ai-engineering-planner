#!/usr/bin/env python3
"""Regenerate evals/fixtures/*.pdf from the corresponding *.txt source.

Run this after editing any fixture .txt file:
    python evals/fixtures/generate_fixtures.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from scripts.pdf_builder import build_pdf_from_text

FIXTURES_DIR = Path(__file__).parent


def main() -> None:
    for txt_path in sorted(FIXTURES_DIR.glob("*.txt")):
        pdf_path = txt_path.with_suffix(".pdf")
        pdf_path.write_bytes(build_pdf_from_text(txt_path.read_text()))
        print(f"wrote {pdf_path.relative_to(FIXTURES_DIR.parent.parent)}")


if __name__ == "__main__":
    main()
