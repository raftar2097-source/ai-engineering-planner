"""Test fixtures. PDF construction lives in scripts/pdf_builder.py, shared with
the evals fixture generator, so there's one dependency-free PDF writer, not two."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from scripts.pdf_builder import build_empty_pdf, build_pdf as build_minimal_pdf  # noqa: E402,F401
