#!/usr/bin/env python3
"""Regenerate PROMPTS.md from the validated prompt templates in app/prompts/*.yaml.

This is the "AI prompts used" deliverable: the runtime prompts that drive the
application's LLM calls. Generating it from the YAML source of truth (rather
than hand-copying) means it cannot silently drift from what's actually running.

Run after adding/editing any prompt:
    python scripts/generate_prompts_doc.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from app.prompts.schema import registry

OUTPUT_PATH = Path(__file__).parent.parent / "PROMPTS.md"

HEADER = """\
# AI Prompts Used

These are the runtime prompts the application sends to the LLM, one per pipeline
stage. They are stored as versioned, schema-validated YAML files in
`app/prompts/*.yaml` (see `app/prompts/schema.py` for the `PromptTemplate`
schema) — this file is generated from those files directly
(`python scripts/generate_prompts_doc.py`), not maintained by hand, so it can't
drift from what's actually running.

The prompt's `version` is folded into the plan cache key (see
`app/core/caching.py`), so editing a prompt here automatically invalidates any
previously cached plans rather than silently serving stale output.

"""


def main() -> None:
    sections = [HEADER]
    for prompt in registry.all():
        sections.append(f"## {prompt.id} (v{prompt.version})\n")
        sections.append(f"{prompt.description.strip()}\n")
        sections.append(f"**Input variables:** {', '.join(prompt.input_variables)}  ")
        sections.append(f"**Output schema:** `{prompt.output_schema}`  ")
        if prompt.model_params:
            params = ", ".join(f"{k}={v}" for k, v in prompt.model_params.items())
            sections.append(f"**Model params:** {params}")
        sections.append("\n```jinja2\n" + prompt.template.strip() + "\n```\n")

    OUTPUT_PATH.write_text("\n".join(sections))
    print(f"wrote {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
