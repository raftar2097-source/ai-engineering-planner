#!/usr/bin/env python3
"""Run the golden-fixture eval suite against one or more models and report scores.

Separate from `pytest tests/` on purpose: this hits real LLM APIs (costs money,
takes time, is non-deterministic), so it's not part of the default fast test
suite — run it explicitly, on demand.

Usage:
    python evals/run_evals.py --model anthropic/claude-sonnet-4-5-20250929
    python evals/run_evals.py --model anthropic/claude-sonnet-4-5-20250929,openai/gpt-4o
    python evals/run_evals.py --model openai/gpt-4o --fixtures todo_app
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from app.core.caching import FileSystemPlanCache
from app.core.plan_service import PlanService
from app.llm.litellm_client import LiteLLMClient
from app.settings import settings
from evals.metrics.judge import judge_plan
from evals.metrics.structural import evaluate_structural

FIXTURES_DIR = Path(__file__).parent / "fixtures"
RESULTS_DIR = Path(__file__).parent / "results"


def discover_fixtures() -> list[str]:
    return sorted(p.stem for p in FIXTURES_DIR.glob("*.pdf"))


def run_one(model: str, fixture_name: str, judge_model: str) -> dict:
    pdf_path = FIXTURES_DIR / f"{fixture_name}.pdf"
    reference_path = FIXTURES_DIR / f"{fixture_name}.reference.yaml"
    reference_yaml_text = reference_path.read_text()

    llm = LiteLLMClient(model=model)
    # Fresh throwaway cache dir per run: evals must always measure a live
    # generation for the model under test, never a cached hit.
    with tempfile.TemporaryDirectory() as tmp_cache:
        service = PlanService(llm=llm, cache=FileSystemPlanCache(tmp_cache))
        start = time.monotonic()
        plan = service.generate_plan(pdf_path.read_bytes(), filename=pdf_path.name)
        latency_s = round(time.monotonic() - start, 2)

    structural = evaluate_structural(plan)

    judge_llm = LiteLLMClient(model=judge_model)
    judge_score = judge_plan(plan, reference_yaml_text, judge_llm)

    return {
        "fixture": fixture_name,
        "model": model,
        "judge_model": judge_model,
        "latency_s": latency_s,
        "num_requirements": len(plan.requirements),
        "num_tasks": len(plan.tasks),
        "structural": structural.model_dump(),
        "structural_pass": structural.pass_,
        "judge": judge_score.model_dump(),
        "judge_average": judge_score.average,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--model", required=True, help="Comma-separated litellm model string(s) to evaluate")
    parser.add_argument("--judge-model", default=settings.eval_judge_model, help="Model used to grade output (kept fixed across comparisons)")
    parser.add_argument("--fixtures", help="Comma-separated fixture names (default: all in evals/fixtures/)")
    parser.add_argument("--output", help="Path to write JSON results (default: evals/results/<timestamp>.json)")
    args = parser.parse_args()

    models = [m.strip() for m in args.model.split(",")]
    fixtures = [f.strip() for f in args.fixtures.split(",")] if args.fixtures else discover_fixtures()

    results = []
    for model in models:
        for fixture in fixtures:
            print(f"Running {fixture} on {model}...", file=sys.stderr)
            results.append(run_one(model, fixture, args.judge_model))

    print_report(results)

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    output_path = Path(args.output) if args.output else RESULTS_DIR / f"eval_{int(time.time())}.json"
    output_path.write_text(json.dumps(results, indent=2))
    print(f"\nFull results written to {output_path}", file=sys.stderr)

    any_structural_fail = any(not r["structural_pass"] for r in results)
    return 1 if any_structural_fail else 0


def print_report(results: list[dict]) -> None:
    header = f"{'model':35} {'fixture':22} {'struct':7} {'judge_avg':10} {'latency_s':10}"
    print(header)
    print("-" * len(header))
    for r in results:
        struct_flag = "PASS" if r["structural_pass"] else "FAIL"
        print(f"{r['model']:35} {r['fixture']:22} {struct_flag:7} {r['judge_average']:<10} {r['latency_s']:<10}")

    by_model: dict[str, list[dict]] = {}
    for r in results:
        by_model.setdefault(r["model"], []).append(r)
    if len(by_model) > 1:
        print("\nModel averages:")
        for model, rows in by_model.items():
            avg_judge = round(sum(r["judge_average"] for r in rows) / len(rows), 2)
            avg_latency = round(sum(r["latency_s"] for r in rows) / len(rows), 2)
            pass_rate = sum(r["structural_pass"] for r in rows) / len(rows)
            print(f"  {model:35} judge_avg={avg_judge}  structural_pass_rate={pass_rate:.0%}  avg_latency_s={avg_latency}")


if __name__ == "__main__":
    raise SystemExit(main())
