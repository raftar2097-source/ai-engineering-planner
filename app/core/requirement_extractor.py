"""PRD text -> structured functional requirements."""
from __future__ import annotations

from app.core.pdf_extractor import chunk_text
from app.core.schemas import LLMCallRecord, Requirement, RequirementList
from app.llm.client import LLMClient
from app.prompts.schema import PromptRegistry


def extract_requirements(
    prd_text: str, llm: LLMClient, registry: PromptRegistry, call_log: list[LLMCallRecord]
) -> list[Requirement]:
    prompt_template = registry.get("extract_requirements")
    chunks = chunk_text(prd_text)

    all_requirements: list[Requirement] = []
    for chunk in chunks:
        prompt = prompt_template.render(prd_text=chunk)
        response = llm.generate_structured(
            prompt, RequirementList, **prompt_template.model_params
        )
        call_log.append(
            LLMCallRecord(
                stage=prompt_template.id,
                prompt=prompt,
                input_tokens=response.usage.input_tokens,
                output_tokens=response.usage.output_tokens,
            )
        )
        all_requirements.extend(response.data.requirements)

    return _renumber(_dedupe(all_requirements))


def _dedupe(requirements: list[Requirement]) -> list[Requirement]:
    """Chunked PRDs can yield near-duplicate requirements at chunk boundaries;
    drop exact text duplicates (case-insensitive) while preserving order."""
    seen: set[str] = set()
    deduped: list[Requirement] = []
    for req in requirements:
        key = req.text.strip().lower()
        if key not in seen:
            seen.add(key)
            deduped.append(req)
    return deduped


def _renumber(requirements: list[Requirement]) -> list[Requirement]:
    """Re-assign REQ-N ids after merging multiple chunks, which may each have
    started their own id sequence at REQ-1."""
    return [
        req.model_copy(update={"id": f"REQ-{i}"}) for i, req in enumerate(requirements, start=1)
    ]
