# Assumptions

## Input handling
- **Text-based PDFs only.** Scanned/image-only PDFs (no extractable text layer)
  are rejected with a clear error (`EmptyPDFTextError`) rather than silently
  producing an empty plan. OCR is out of scope; see "Not built" below.
- **A PDF's content, not its filename or `Content-Type` header, determines
  validity.** We check the `%PDF-` magic-byte header. A `.pdf`-named file that
  isn't actually a PDF is rejected with a 415, at both the API and CLI layers.
- **One PRD per request.** No batching, no multi-document merging.

## Requirement extraction
- A "functional requirement" is something the system must *do* — a behavior,
  endpoint, or rule — not a business goal, KPI, or background context. The
  extraction prompt filters on this distinction explicitly.
- **No fabrication on ambiguous PRDs.** If the PRD is silent on something a
  real implementation would need (e.g. it doesn't say *how* auth works), the
  model is instructed to omit rather than invent a requirement to fill the
  gap. This is deliberately tested by `evals/fixtures/notes_app_ambiguous.*`.
- Long PRDs are chunked (paragraph-boundary, ~12k chars/chunk) before
  extraction, then deduped/renumbered. Task breakdown itself is **not**
  chunked — it needs the full requirement list at once to produce sensible
  cross-cutting dependencies (e.g. one auth task feeding several feature
  tasks), so extremely large requirement sets could hit context limits; not
  handled, flagged as a known limitation.

## Task planning & ordering
- **Implementation order is computed, not requested from the model.** The LLM
  only states each task's `dependencies`; a deterministic topological sort
  (`app/core/ordering.py`, Kahn's algorithm) computes the actual order. Models
  are unreliable at self-consistently ordering their own stated dependencies —
  this makes ordering a correctness property we can guarantee instead of one
  we hope the model gets right.
- **Dependency cycles and dangling/self references are never silently
  dropped.** A hallucinated dependency ID or a cycle is detected, reported as
  a `PlanWarning` on the output, and worked around (dangling refs stripped,
  cycles broken via declared order) rather than causing a failed request.
- Complexity (S/M/L) is a rough heuristic estimate from the model
  (S ≈ hours, M ≈ a day, L ≈ multiple days), not a committed estimate — no
  historical velocity data exists to calibrate against.

## Caching
- Cache key = `sha256(pdf_bytes || model_id || sorted prompt versions)`.
  Re-uploading the same PDF against the same model and prompt versions
  short-circuits the whole pipeline (no LLM calls). Changing the model *or*
  bumping any prompt template's `version` invalidates the cache automatically
  — this is intentional so "same PDF, different model" is never confused with
  a real cache hit.
- Two `PlanCache` implementations exist, selected automatically by whether
  `DATABASE_URL` is set (`app/core/caching.py: get_default_cache()`), never by
  a manual flag: `FileSystemPlanCache` (`.cache/plans/`, gitignored) for plain
  local dev, `PostgresPlanCache` (`app/core/db_cache.py`) when running under
  `docker compose up` (see README's Docker section). Neither PlanService nor
  the API/CLI know which one is active — that's the point of the protocol.
- The Postgres schema is one key-value table (`cache_key`, `plan_json JSONB`,
  `created_at`), created on first connect (`CREATE TABLE IF NOT EXISTS`) —
  no migration tool, since there's exactly one table and no versioned schema
  changes yet.

## Model/provider
- Model selection is entirely env-driven (`LLM_MODEL`, a `litellm`
  `provider/model` string) — no code changes needed to switch providers.
  Verified against `groq/llama-3.3-70b-versatile` for this submission (see
  `tests/sample_output.json`); should work against any `litellm`-supported
  chat model with reasonable instruction-following, since structured output
  falls back to a JSON-prompt-and-repair loop for providers without native
  schema support.
- No conversation memory/session state between requests — each `/plan` call
  is independent (aside from the content-addressed cache).
- **Token usage is best-effort, not guaranteed.** `LLMCallRecord.input_tokens` /
  `output_tokens` come from the provider's `usage` field on the completion
  response (via `litellm`). If a provider doesn't report usage for a given
  call, those fields are simply `null` rather than the request failing.

## Not built (explicitly out of scope for this exercise)
- OCR for scanned PDFs.
- Auth/multi-tenancy on the API (single-user local tool assumption).
- A frontend UI — FastAPI's auto-generated `/docs` (Swagger) is the
  interactive surface; CLI is the scripted one.
- Persisted history of past plans beyond the content cache (no "list my past
  runs" endpoint).
