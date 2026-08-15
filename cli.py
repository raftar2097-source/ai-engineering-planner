#!/usr/bin/env python3
"""CLI entrypoint: PRD PDF -> structured engineering plan JSON.

Usage:
    python cli.py --input prd.pdf --output plan.json
    python cli.py --input prd.pdf              # prints JSON to stdout
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from app.core.pdf_extractor import EmptyPDFTextError
from app.core.plan_service import PlanService
from app.core.validation import InvalidPDFError
from app.llm.client import LLMError
from app.llm.litellm_client import LiteLLMClient


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", "-i", required=True, help="Path to the PRD PDF")
    parser.add_argument("--output", "-o", help="Path to write the plan JSON (default: stdout)")
    parser.add_argument("--model", help="Override LLM_MODEL for this run")
    parser.add_argument(
        "--no-agent-prompts", action="store_true", help="Skip the bonus agent-prompt generation step"
    )
    args = parser.parse_args()

    input_path = Path(args.input)
    if not input_path.exists():
        print(f"error: input file not found: {input_path}", file=sys.stderr)
        return 1

    pdf_bytes = input_path.read_bytes()
    llm = LiteLLMClient(model=args.model)
    service = PlanService(llm=llm, include_agent_prompts=not args.no_agent_prompts)

    try:
        plan = service.generate_plan(pdf_bytes, filename=input_path.name)
    except InvalidPDFError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    except EmptyPDFTextError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    except LLMError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    output_json = plan.model_dump_json(indent=2)
    if args.output:
        Path(args.output).write_text(output_json)
        print(f"Plan written to {args.output} (cache_hit={plan.metadata.cache_hit})", file=sys.stderr)
    else:
        print(output_json)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
