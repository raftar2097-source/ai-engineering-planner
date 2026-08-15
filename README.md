# AI Engineering Planner

Converts a Product Requirements Document (PDF) into a structured engineering
implementation plan: functional requirements, tasks with dependencies and
complexity estimates, a deterministic implementation order, and — per the
bonus — a ready-to-paste prompt for an AI coding agent per task.

**Live demo**: https://app-production-424c.up.railway.app/ (no auth — a free
API key backs it, so please be reasonable with usage).

## Architecture

```
PDF → text extraction → requirement extraction (LLM) → task breakdown (LLM)
    → dependency graph → topological sort (deterministic, no LLM)
    → per-task agent prompt (LLM, bonus) → Plan (JSON)
```

- **Model-agnostic.** All LLM calls go through one narrow interface
  (`app/llm/client.py: LLMClient.generate_structured`), implemented via
  [`litellm`](https://github.com/BerriAI/litellm) (`app/llm/litellm_client.py`),
  which routes to ~100 providers. Switching models is a one-line env var
  change (`LLM_MODEL=anthropic/claude-sonnet-4-5-20250929`,
  `LLM_MODEL=groq/llama-3.3-70b-versatile`, `LLM_MODEL=openai/gpt-4o`, ...) —
  no code changes. Structured output is enforced either natively or via a
  JSON-prompt-and-repair fallback for providers without native schema support.
- **Implementation order is computed, not requested from the model.** The LLM
  only states dependencies; `app/core/ordering.py` runs a deterministic
  topological sort (Kahn's algorithm) to produce the actual order, and detects
  cycles/dangling references instead of trusting the model's output.
- **Prompts are versioned, schema-validated artifacts**
  (`app/prompts/*.yaml`, validated by `app/prompts/schema.py`), not inline
  strings — see [`PROMPTS.md`](PROMPTS.md), which is generated directly from
  them.
- **Content-addressed caching.** Re-submitting the same PDF against the same
  model and prompt versions returns the cached plan instantly, with zero LLM
  calls (`app/core/caching.py`).
- **PDF validation checks file content** (`%PDF-` magic bytes), not filename
  or `Content-Type` — a `.pdf`-named non-PDF is rejected with a 415.
- **Full observability into every LLM call.** Each pipeline stage records the
  *fully rendered* prompt actually sent (real PRD/task content, not just the
  template) plus input/output token usage into `Plan.llm_calls`
  (`app/core/schemas.py: LLMCallRecord`). Shown in the UI under "LLM Calls",
  and preserved across cache hits so token history isn't lost.

See [`ASSUMPTIONS.md`](ASSUMPTIONS.md) for scope decisions and edge-case handling.

## Setup & running (Docker — recommended)

Requires Docker Desktop (or Docker Engine + the Compose plugin) installed and
running. One command builds the app image, starts a `postgres:16-alpine`
container, waits for it to report healthy, then starts the app:

```bash
cp .env.example .env   # fill in LLM_MODEL + the matching provider API key
docker compose up --build
```

- **UI**: http://127.0.0.1:8000/ — upload a PDF, view the rendered plan
  (dependency/complexity badges, expandable+copyable agent prompts, per-call
  token usage).
- **API docs**: http://127.0.0.1:8000/docs — POST a PDF to `/plan` directly.

Plans are cached in Postgres (`app/core/db_cache.py: PostgresPlanCache`),
auto-selected because `DATABASE_URL` is set in the container's environment
(`app/core/caching.py: get_default_cache()`). Data persists in the
`planner_db_data` volume across `docker compose down`/`up`; add `-v` to `down`
to wipe it.

**CLI, inside the running container:**
```bash
docker compose exec app python cli.py --input tests/sample_prd.pdf --output /tmp/plan.json
docker compose exec app python cli.py --input tests/sample_prd.pdf   # prints JSON to stdout
```
(To plan your own PDF, `docker compose cp your_prd.pdf app:/app/your_prd.pdf` first.)

## Without Docker

Requires Python 3.10+ (or 3.9 with the `eval-type-backport` shim, already in
`requirements.txt`).

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # fill in LLM_MODEL + the matching provider API key
```
Then `python cli.py --input path/to/prd.pdf` or `uvicorn app.main:app --reload`
(same UI/API as above, at the same URLs) — this path uses the local filesystem
cache (`.cache/plans/`) instead of Postgres, since `DATABASE_URL` is never set.

## Deployed on Railway

Railway runs our `Dockerfile` as a persistent container (unlike serverless
platforms, e.g. Vercel — no function-timeout risk for the multi-LLM-call
pipeline) and has a native Postgres plugin that mirrors the `docker-compose.yml`
`db` service, so `get_default_cache()` picks Postgres with zero code changes.

```bash
railway login                                       # browser OAuth, one-time
railway init --name your-project-name
railway add -d postgres                              # managed Postgres service
railway add -s app                                   # empty service for the app
railway variable set 'DATABASE_URL=${{Postgres.DATABASE_URL}}' --service app --skip-deploys
railway variable set 'LLM_MODEL=groq/llama-3.3-70b-versatile' --service app --skip-deploys
railway variable set GROQ_API_KEY --service app --stdin --skip-deploys <<< "your-key"
railway up --service app --ci                        # builds & deploys the Dockerfile
railway domain --service app                         # generates a public URL
railway domain update <the-generated-domain> --service app --port 8000  # see note below
```
**The target-port step is not optional** — Railway's generated domain doesn't
auto-detect the port from a Dockerfile's `EXPOSE`; without explicitly setting
`--port 8000` to match our `uvicorn --port 8000`, requests 502 even though the
container is running fine (confirmed via `railway logs --service app`).

## Testing

Two tiers, deliberately separated. Run either inside the container or locally
if you set up the venv above:

**Unit/integration tests** — fast, free, deterministic, run on every change.
LLM calls are mocked (`app/llm/fake_client.py`), so no API key or network is
needed:
```bash
docker compose exec app pytest tests/ -v   # or: pytest tests/ -v (with local venv)
```

**Evals** — hit a real model, cost money/time, are inherently non-deterministic.
Run on demand, not part of the default test suite:
```bash
docker compose exec app python evals/run_evals.py --model anthropic/claude-sonnet-4-5-20250929
docker compose exec app python evals/run_evals.py --model groq/llama-3.3-70b-versatile,openai/gpt-4o   # compare models
docker compose exec app python evals/run_evals.py --model groq/llama-3.3-70b-versatile --fixtures todo_app  # one fixture only
```
Results are written to `evals/results/<name>.json` (gitignored) and printed as
a table. **Free-tier API keys can rate-limit mid-run** (we hit Groq's 12k
tokens/minute limit running all 3 fixtures back-to-back against one key) — if
that happens, use `--fixtures <name>` to run them one at a time instead of
retrying the whole batch.

Each golden fixture (`evals/fixtures/*.pdf` + `*.reference.yaml`) is scored on:
- **Structural metrics** (deterministic, no judge): schema validity, DAG
  acyclicity, dependency resolution, requirement coverage, valid topological
  order (`evals/metrics/structural.py`).
- **LLM-as-judge** (`evals/metrics/judge.py`): requirement completeness,
  no-fabrication, task granularity, dependency plausibility, agent-prompt
  actionability — each 1-5, with rationale. The judge model
  (`EVAL_JUDGE_MODEL`, default a fixed strong model) is kept independent of
  the model under test so a model is never graded by itself when comparing
  candidates.

Fixtures include a deliberately underspecified PRD
(`notes_app_ambiguous`) specifically to check the pipeline doesn't fabricate
requirements the source PRD never stated.

## Deliverables map

| Deliverable | Where |
|---|---|
| Working application | `app/main.py` (FastAPI + UI), `app/static/index.html` (UI), `cli.py` (CLI) |
| Test input and output | `tests/sample_prd.pdf` → `tests/sample_output.json` (real run against `groq/llama-3.3-70b-versatile`, reproducible via `python cli.py --input tests/sample_prd.pdf`) |
| README | this file |
| AI prompts used | [`PROMPTS.md`](PROMPTS.md) (generated from `app/prompts/*.yaml` via `python scripts/generate_prompts_doc.py`) |
| Assumptions made | [`ASSUMPTIONS.md`](ASSUMPTIONS.md) |

## Repo layout

```
app/
  main.py                  FastAPI: POST /plan, GET /health, serves the UI
  settings.py               env-driven config (LLM_MODEL, cache dir, ...)
  static/
    index.html               UI: upload PDF, view rendered plan (no build step)
  core/
    pdf_extractor.py        PDF -> text (+ chunking)
    validation.py            magic-byte PDF check
    caching.py                content-addressed plan cache (picks backend below)
    db_cache.py                Postgres PlanCache (used under docker-compose)
    requirement_extractor.py  text -> Requirement[]
    task_planner.py            Requirement[] -> Task[]
    ordering.py                 deterministic topo sort, cycle detection
    prompt_generator.py          bonus: Task[] -> agent prompts
    plan_service.py               orchestrates the full pipeline
    schemas.py                     Pydantic domain models
  llm/
    client.py                LLMClient protocol
    litellm_client.py         real implementation (any model)
    fake_client.py             canned responses for tests
  prompts/
    schema.py                PromptTemplate + PromptRegistry (validates at startup)
    *.yaml                    the actual prompt templates
cli.py
tests/                      fast, mocked, no API key needed
evals/                       slow, real models, run on demand
  fixtures/                  golden PRDs + reference checklists
  metrics/                    structural.py, judge.py
  run_evals.py
scripts/
  pdf_builder.py             dependency-free PDF writer (test/eval fixtures)
  generate_prompts_doc.py     regenerates PROMPTS.md from app/prompts/*.yaml
Dockerfile                  app image
docker-compose.yml           app + postgres, one-command local stack
```
