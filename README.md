# Celeste Loop â€” 4-Loop Human-in-the-Loop Relay Orchestrator (CLI)

This repo contains **Celeste Loop**, a **repo-agnostic CLI** that orchestrates roadmap task execution through a structured **4-loop relay pipeline** with human-in-the-loop discipline.

It is intentionally **not autonomous**: humans remain in control of implementation, sequencing, and all commit decisions.

## v2 Architecture (4-Loop Relay)

### Loop 1 â€” Scoper / Chunker
- Picks the next task from the backlog pointer
- Reads task + roadmap/backlog snippet
- Sanity-checks scope and prerequisites
- Breaks task into independently implementable chunks
- Generates planning report + handoff notes for Loop 2

### Loop 2 â€” Prompt Builder
- Reads chunks + planning report
- Sanity-checks chunk order and completeness
- Writes one ordered implementation prompt per chunk
- Includes tests to add/run per chunk
- Generates `PROMPT_QUEUE.md` with sequenced links

### Loop 3 â€” Executioner (human implements in VS Code/Copilot)
- Human reads next prompt and implements in VS Code/Copilot
- CLI tracks which prompts are pending, in-progress, or implemented
- Runs baseline/sanity/gate tests; results attached to prompt-run
- Generates run bundle for Loop 4 review

### Loop 4 â€” Auditor / Verifier / Router
- Reviews execution evidence (diffs, logs, test summaries)
- Identifies gaps and routes:
  - `loop1` â€” planning gaps
  - `loop2` â€” prompt/test gaps
  - `loop3` â€” implementation incomplete
  - `human` â€” needs human decision
  - `green` â€” all criteria satisfied; task can be closed

**The CLI is an orchestrator and router only. It never auto-applies patches or auto-commits. Humans implement in VS Code/Copilot.**

---

## Roles (canonical glossary)

### Agent 1 â€” Loop Orchestrator CLI
State machine, artifact plumbing, gates, routing, and reports.

### Loop 1 â€” Scoper/Chunker (LLM role)
Produces planning reports and chunk breakdowns.

### Loop 2 â€” Prompt Builder (LLM role)
Produces ordered, testable implementation prompts from the planning report.

### Loop 3 â€” Executioner (Human + VS Code/Copilot)
Applies code changes. Human is the sole authority.

### Loop 4 â€” Auditor/Verifier/Router (LLM role)
Reviews evidence, identifies gaps, routes to the appropriate loop.

### SUT â€” System Under Test
The repo being worked on. Not part of Agent 1.

---

## Installation

Requires Python 3.10+, Typer, Rich, PyYAML, Jinja2.

```bash
pip install -e .
```

---

## Smoke Flow (full pipeline)

```bash
# 1. Initialize
celeste-loop init

# 2. (Optional) Set backlog pointer
celeste-loop backlog set --file ROADMAP.md

# 3. Start a task
celeste-loop task start 2.4.b --prev 2.4.a

# 4. Loop 1: Scope the task
celeste-loop loop1 scope
# â†’ Writes LOOP1_SCOPING_PROMPT.md  (paste into Scoper LLM)
# â†’ Writes LOOP1_PLANNING_REPORT.md (skeleton to fill)
# Human: paste LLM output into LOOP1_PLANNING_REPORT.md

# 5. Loop 2: Build prompts
celeste-loop loop2 build-prompts
# â†’ Writes LOOP2_PROMPTBUILDER_PROMPT.md
# â†’ Writes prompts/CHUNK_01_<id>.md ... per chunk
# â†’ Writes PROMPT_QUEUE.md

# 6. Loop 3: Execute (per chunk)
celeste-loop loop3 next-prompt        # print next pending prompt path
# Human: implement in VS Code/Copilot
celeste-loop loop3 mark-implemented --prompt-id <id>
celeste-loop test baseline
celeste-loop test sanity
celeste-loop bundle run               # bundle diff+logs for Loop 4

# 7. Loop 4: Review and route
celeste-loop loop4 review
# â†’ Writes LOOP4_REVIEW_BUNDLE.md + PROMPT_LOOP4_REVIEW.md
# Human: paste PROMPT_LOOP4_REVIEW.md into Auditor LLM
echo "ROUTING: green\nREASONS: all gates pass\nREQUIRED_ACTIONS: none" | celeste-loop note loop4 --stdin

# 8. Check routing
celeste-loop route status

# 9. Close (requires loop4 green + gates satisfied)
celeste-loop close
```

---

## CLI Reference

### Top-level

| Command | Description |
|---|---|
| `celeste-loop init` | Initialize `.celeste-loop/` runtime workspace |
| `celeste-loop status` | Show active run + loop status |
| `celeste-loop recover` | Repair state.json from artifacts |
| `celeste-loop test <tier>` | Run baseline/sanity/gate tests |
| `celeste-loop close` | Close run (requires loop4 green + gates) |

### Backlog

| Command | Description |
|---|---|
| `celeste-loop backlog set --file <path>` | Set backlog/roadmap file pointer |

### Task

| Command | Description |
|---|---|
| `celeste-loop task next` | Show next task from backlog |
| `celeste-loop task start <ID> --prev <PREV>` | Start a new task run |

### Loop 1

| Command | Description |
|---|---|
| `celeste-loop loop1 scope` | Generate scoping prompt + planning report skeleton |

### Loop 2

| Command | Description |
|---|---|
| `celeste-loop loop2 build-prompts` | Build ordered prompt queue from planning report |

### Loop 3

| Command | Description |
|---|---|
| `celeste-loop loop3 next-prompt` | Print path of next pending prompt |
| `celeste-loop loop3 mark-implemented --prompt-id <id>` | Mark prompt as implemented |

### Loop 4

| Command | Description |
|---|---|
| `celeste-loop loop4 review` | Generate Loop4 review bundle + auditor prompt |

### Notes / Routing

| Command | Description |
|---|---|
| `celeste-loop note loop4 --stdin` | Store Loop4 auditor output, extract routing |
| `celeste-loop note review --stdin` | Store reviewer note (legacy) |
| `celeste-loop route status` | Show latest Loop4 routing decision |

### Bundle

| Command | Description |
|---|---|
| `celeste-loop bundle run` | Bundle diff+logs at the prompt-run level |
| `celeste-loop bundle review` | Bundle legacy task-level review package |

### Gate

| Command | Description |
|---|---|
| `celeste-loop gate status` | Show baseline/sanity/phase-gate + loop4 status |
| `celeste-loop gate status --json` | Machine-readable gate status |

---

## Runtime Folder Layout

```text
.celeste-loop/                  (untracked; added to .gitignore automatically)
  config.yaml
  state.json
  prompts/
    loop1_scoping.md.j2
    loop2_promptbuilder.md.j2
    loop3_execution_handoff.md.j2
    loop4_auditor_router.md.j2
    loop4_audit_plan.md.j2
    loop2_tests_only.md.j2
    planner_impl.md.j2          (legacy)
    reviewer_audit.md.j2        (legacy)
    sanity_tests.md.j2          (legacy)
    triage_plan.md.j2           (legacy)
  runs/
    <run_id>/
      LOOP1_SCOPING_PROMPT.md
      LOOP1_PLANNING_REPORT.md
      LOOP2_PROMPTBUILDER_PROMPT.md
      PROMPT_QUEUE.md
      prompts/
        CHUNK_01_<chunk_id>.md
        ...
      logs/
      results/
      PROMPT_LOOP4_REVIEW.md
      bundles/
        run_<prompt_id>_<ts>/BUNDLE_RUN.md
        loop4_review_<ts>/LOOP4_REVIEW_BUNDLE.md
      notes/
        loop4_<ts>.md
      RUN_REPORT.md
```

## State Model (`.celeste-loop/state.json`)

Key fields:

```json
{
  "backlog": { "path": "ROADMAP.md", "cursor": null, "tasks": [] },
  "active_task": { "id": "2.4.b", "prev_id": "2.4.a", "status": "loop4_green" },
  "chunks": [{ "chunk_id": "chunk-1", "title": "...", "status": "pending" }],
  "loop1": { "planning_report_path": "...", "scoping_prompt_path": "..." },
  "loop2": { "prompt_queue": [...], "prompt_queue_path": "..." },
  "loop3": { "current_prompt_id": "p01-...", "runs": [...] },
  "loop4": { "decisions": [{ "routing": "green", "reasons": "...", ... }] }
}
```

## Gates and Definition of Done

A task may only be closed when:

1. **Baseline tests** pass (always required)
2. **Sanity tests** pass (if `gates.require_sanity: true` in config)
3. **Phase gate** passes (if changed files match `gates.phase_prefixes`)
4. **Loop 4 greenlights** the task (routing = `green`)

Use `celeste-loop close --override --reason "..."` only when all four cannot be met and risk is understood and accepted by a human owner.

## Safety

- `.celeste-loop/` is automatically added to `.gitignore` on `init`
- Bundle/log content is redacted for common secret patterns (API keys, tokens, bearer headers)
- The CLI never edits or commits code

## What this is NOT

- Not a code-writing bot
- Not a roadmap decision-maker
- Not an autonomous agent that applies patches or commits
- Not the RAG/grounding/policy platform (that lives in the SUT repo)

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) and [docs/OPERATING_GUIDE.md](docs/OPERATING_GUIDE.md) for further detail.
