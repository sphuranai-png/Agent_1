# Celeste Loop v1 — Human-in-the-loop Relay Orchestrator (CLI)

This repo includes **Celeste Loop v1**, a **repo-agnostic CLI** that standardizes and repeats the execution loop used to implement roadmap tasks with strong verification discipline.

It is intentionally **not autonomous**: humans remain in control of implementation and sequencing decisions.

## v1 Ready Note (2026-02-23)

**What shipped in v1**

- End-to-end CLI loop: `init`, `task start`, `plan` (`plan sanity`, `plan triage`), `test <tier>`, `bundle review`, `note review --stdin`, `gate status` (`--json`), `status`, `close`.
- Deterministic run artifacts under `.celeste-loop/runs/<run_id>/` including prompts, logs, test results, bundles, notes, and `RUN_REPORT.md`.
- Gatekeeper enforcement for baseline, sanity, and conditional phase gate with explicit next-action guidance.

**Known limits (v1 scope)**

- No auto-apply of code changes, no auto-commit, and no roadmap reordering.
- No direct LLM API integration; prompts/bundles are copy/paste by design.
- Single-repo/local runtime focus (`.celeste-loop/`), no multi-repo orchestration in v1.

**Override policy**

- Use `celeste-loop close --override --reason "..."` only when required gates are not fully satisfied but risk is understood and accepted by a human owner.
- Every override must include a concrete rationale and be preserved in run artifacts (`RUN_REPORT.md` and notes).
- Overrides are exception paths, not the default release path.

## What this is

Celeste Loop is a **dumb orchestrator**:

- generates prompt files from templates
- runs tests and captures logs
- bundles diffs/logs/context into paste-ready review packages
- enforces completion gates (baseline + sanity + conditional phase gate)
- tracks state across iterations

It helps run the loop: **Planner → VS Code/Copilot + Human → Tests → Auditor → (Sanity/Gate/Triage) → repeat**

## What this is not

- Not the RAG/grounding/policy platform
- Not a code-writing bot
- Not a roadmap decision-maker
- Not an autonomous agent that applies patches or commits

**The RAG/grounding/policy stack lives in the repo as the SUT (System Under Test).** Celeste Loop orchestrates changes and validation on whatever SUT it runs against.

## Roles (canonical glossary)

### Agent 1 — Loop Orchestrator (CLI)

State machine, artifact plumbing, gates, and reports.

### Agent 2 — Planner (LLM role)

Produces VS Code/Copilot-ready implementation prompts.

### Execution Surface — Human + VS Code/Copilot

Applies code changes and runs commands (human is the authority).

### Agent 3 — Auditor (LLM role)

Audits diffs/logs for correctness, risks, acceptance completeness, and produces the next prompt.

### Agent 3b — Triage/QA (LLM role)

Used when phase gate reveals many failures. Categorizes failures and produces Phase 1/Phase 2 realignment prompts.

### SUT — System Under Test

The repo being worked in (for example: Celeste RAG + grounding/policy enforcement + tests).

## Installation (v1)

Recommended stack:

- Python 3.10+
- Typer, Rich, PyYAML, Jinja2

Install:

```bash
pip install -e .
```

If `celeste-loop` is not on `PATH`, run commands via:

```bash
python -m tools.celeste_loop.cli <command>
```

## Quick start

### 1) Initialize scaffold

```bash
celeste-loop init
```

Creates `.celeste-loop/` with:

- `config.yaml` (test commands, gates)
- `prompts/` (Jinja templates)
- `state.json` (current run state)

### 2) Start a task

```bash
celeste-loop task start 2.4.b --prev 2.4.a
```

### 3) Generate implementation prompt (Agent 2: Planner)

```bash
celeste-loop plan
```

Output:

- `.celeste-loop/runs/<run_id>/PROMPT_IMPL.md`

Human checkpoint: paste `PROMPT_IMPL.md` into Planner role or directly into VS Code/Copilot, then implement changes manually.

### 4) Run baseline tests

```bash
celeste-loop test baseline
```

Stores logs and structured results under the current run.

### 5) Bundle for audit (Agent 3: Auditor)

```bash
celeste-loop bundle review
```

Output:

- `.celeste-loop/runs/<run_id>/bundles/review_<ts>/BUNDLE_REVIEW.md` (diff excerpt + logs excerpt + questions)
- `.celeste-loop/runs/<run_id>/bundles/review_<ts>/PROMPT_REVIEW.md` (paste-ready)

Human checkpoint: paste the review bundle into Auditor role. Save response:

```bash
celeste-loop note review --stdin
# paste reviewer output, then Ctrl-D
```

### 6) Enforce gates (sanity + phase gate)

Check what is missing:

```bash
celeste-loop gate status
```

Machine-readable gate output (CI-friendly):

```bash
celeste-loop gate status --json
```

If sanity is required/missing:

```bash
celeste-loop plan sanity
celeste-loop test sanity
celeste-loop bundle review
```

If phase gate is required (touched policy/infra/retrieval, or reviewer asks):

```bash
celeste-loop test gate
```

If gate fails heavily (legacy failures), generate triage prompt:

```bash
celeste-loop plan triage
```

Human checkpoint: apply fixes in VS Code/Copilot iteratively, rerun gate, rebundle for audit.

### 7) Close the task (only if DoD is satisfied)

```bash
celeste-loop close
```

Outputs:

- `RUN_REPORT.md` for the run

### 8) One-glance run status

```bash
celeste-loop status
```

### 9) Verbose diagnostics (for troubleshooting)

```bash
celeste-loop -v init
```

### 10) Recover inconsistent state

```bash
celeste-loop recover
```

Options:

- `celeste-loop recover --run-id <run_id>` to force a specific active run.
- `celeste-loop recover --clear-active` to clear the active run pointer.

## Folder layout

```text
.celeste-loop/
  config.yaml
  state.json
  prompts/
    planner_impl.md.j2
    reviewer_audit.md.j2
    sanity_tests.md.j2
    triage_plan.md.j2
  runs/
    <run_id>/
      logs/
      results/
      bundles/
      notes/
      PROMPT_IMPL.md
      PROMPT_SANITY.md
      PROMPT_TRIAGE.md
      RUN_REPORT.md
```

## Gates and Definition of Done (DoD)

A task is done when:

- baseline tests are green
- sanity tests required by config are green
- phase gate is green **if triggered** (for example touched `policy/`, `grounding/`, `retrieval/`)
- reviewer risks are addressed or explicitly accepted (recorded)

### Special edge-case sanity requirement (recommended)

If retrieval can return **0 chunks**, sanity should include a test asserting:

- no hallucination
- explicit “not found in file”
- next-step guidance (upload more files / rephrase)
- closed/internal data caveat

## Human checkpoints (hard stops)

Celeste Loop requires human intervention for:

- applying code changes (never automated)
- roadmap sequencing changes (never automated)
- semantic judgment on ambiguous behavior (record decisions)
- closing a task (DoD + human acknowledgment)

## Config essentials (`.celeste-loop/config.yaml`)

Configure:

- test commands for baseline/sanity/gate
- touched paths that trigger phase gate
- sanity registry (logical test names to commands)
- artifact excerpt limits for bundles

## Common usage patterns

### Fast iterate

- baseline test
- review bundle
- sanity plan
- sanity test
- review bundle
- close

### Hardened system / legacy failures

- gate test
- triage plan
- Phase 1 mechanical fixes
- gate test
- Phase 2 semantic fixes
- gate test
- close

## Why this design

- Keeps intelligence in specialized relay roles (Planner/Auditor/Triage)
- Keeps the orchestrator simple and reliable (no code edits)
- Preserves safety/grounding hardening: update tests to match correct behavior, not weaken enforcement

## Contributing (v1)

- Keep Agent 1 repo-agnostic
- Add new gates as config + status checks, not autonomous behavior
- Prefer improving templates and bundles over adding auto-editing

See [docs/OPERATING_GUIDE.md](docs/OPERATING_GUIDE.md), [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), and [docs/SYSTEM_DESIGN.md](docs/SYSTEM_DESIGN.md) for operational and design details.
