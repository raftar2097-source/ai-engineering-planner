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


## extract_requirements (v1.0.0)

Extracts a structured list of functional requirements from raw PRD text.

**Input variables:** prd_text  
**Output schema:** `RequirementList`  
**Model params:** temperature=0.1

```jinja2
You are a senior product engineer reviewing a Product Requirements Document (PRD).

Extract every distinct FUNCTIONAL requirement stated or clearly implied by the PRD
below. A functional requirement describes something the system must DO (a behavior,
a capability, an endpoint, a rule) — not a goal, a metric, or background context.

Rules:
- Each requirement must be a single, atomic, testable statement.
- Do not invent requirements that aren't supported by the text.
- Assign a short stable id to each: REQ-1, REQ-2, ...
- Assign a rough category to each (e.g. "auth", "api", "data", "ui", "infra").
- If the PRD is ambiguous or silent on something necessary to build the feature,
  do NOT fabricate a requirement to fill the gap — omit it. Gaps are handled
  separately as documented assumptions, not invented requirements.

PRD TEXT:
---
{{ prd_text }}
---

Return the requirements as structured output matching the given schema.
```

## generate_agent_prompt (v1.0.0)

Bonus: turns each engineering task into a self-contained prompt that can be pasted directly into an AI coding agent (e.g. Claude Code) to implement it.

**Input variables:** tasks_json  
**Output schema:** `AgentPromptList`  
**Model params:** temperature=0.3

```jinja2
You are writing prompts to hand to an AI coding agent (like Claude Code), one
per engineering task below. The agent has repo access and can read/write code,
but has NO other context about this project besides what you put in the prompt.

TASKS (JSON, includes id, title, description, dependencies, complexity):
---
{{ tasks_json }}
---

For each task, write one prompt that:
- States concretely what to build (endpoint/module/component, inputs, outputs,
  key behaviors and edge cases implied by the task description).
- Mentions dependencies as pre-existing context the agent can assume/build on
  (e.g. "Assume the User model and DB session from TASK-2 already exist").
- Asks for tests appropriate to the complexity of the task.
- Is specific enough to act on directly, with no follow-up questions needed,
  but does not invent framework/library choices beyond what the task implies.

Return one prompt per task id as structured output matching the given schema.
```

## generate_tasks (v1.0.0)

Breaks a list of functional requirements into engineering tasks with dependencies and a complexity estimate. Implementation order is NOT requested here — it is computed deterministically downstream via topological sort over the dependency graph this prompt produces.

**Input variables:** requirements_json  
**Output schema:** `TaskList`  
**Model params:** temperature=0.2

```jinja2
You are a senior software engineer breaking down functional requirements into
a concrete engineering task list, suitable for handing to individual engineers
(or AI coding agents) to implement one task at a time.

FUNCTIONAL REQUIREMENTS (JSON):
---
{{ requirements_json }}
---

For each task, produce:
- id: short stable id, TASK-1, TASK-2, ...
- title: imperative, specific (e.g. "Implement user registration API")
- description: 2-4 sentences — what to build and the key acceptance criteria
- dependencies: ids of OTHER TASKS (not requirements) that must be done first.
  Only list a true build-order dependency (e.g. "needs the User model to exist"),
  not a loose thematic relation. Leave empty if the task can start immediately.
- complexity: S, M, or L — S = a few hours, M = about a day, L = multiple days
- source_requirement_ids: which requirement id(s) this task fulfills

Rules:
- Keep tasks scoped to roughly one engineer-day or less; split larger work into
  multiple dependent tasks rather than one large task.
- Every requirement must be covered by at least one task.
- Do not create dependency cycles.
- Prefer foundational tasks (data models, auth, core infra) as dependencies of
  feature tasks that need them, not the other way round.

Return the tasks as structured output matching the given schema.
```
