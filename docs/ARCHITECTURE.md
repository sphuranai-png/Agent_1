# Celeste Loop — 4-Loop Relay Architecture

## 1) Purpose

Celeste Loop is a **human-in-the-loop orchestrator CLI** for implementing roadmap tasks through a repeatable 4-loop relay process.

- It manages state, routing, artifact generation, and gate checks.
- It does **not** auto-apply patches.
- It does **not** auto-commit.
- It does **not** implement SUT business logic.

The **SUT (System Under Test)** is the repository being changed. Agent 1 is only the orchestration control plane.

## 2) Canonical Roles

- **Agent 1 (CLI Orchestrator / Router)**
  - owns command surface, state transitions, artifact plumbing, gate checks
- **Loop 1 (Scoper / Chunker)**
  - validates scope and prerequisites, creates chunk plan + planning report
- **Loop 2 (Prompt Builder)**
  - converts chunk plan into ordered implementation prompts + per-chunk tests
- **Loop 3 (Executioner: Human + VS Code/Copilot)**
  - executes prompt sequence, runs tests, bundles evidence
- **Loop 4 (Auditor / Verifier / Router)**
  - audits evidence, emits routing decision (`loop1|loop2|loop3|human|green`)

## 3) End-to-End Relay Flow

```mermaid
flowchart LR
  H[Human selects next task] --> L1[Loop 1: scope + chunk]
  L1 --> L2[Loop 2: ordered prompts + tests]
  L2 --> L3[Loop 3: implement + run tests + bundle]
  L3 --> L4[Loop 4: audit + routing]
  L4 -->|loop1| L1
  L4 -->|loop2| L2
  L4 -->|loop3| L3
  L4 -->|human| H
  L4 -->|green| N[Human closes + next task]
```

## 4) Command Surface by Loop

### Backlog / Task Selection
- `celeste-loop backlog set --file <path>`
- `celeste-loop task next`
- `celeste-loop task start <TASK_ID> --prev <PREV_TASK_ID>`

### Loop 1
- `celeste-loop loop1 scope`

### Loop 2
- `celeste-loop loop2 build-prompts`

### Loop 3
- `celeste-loop loop3 next-prompt`
- `celeste-loop loop3 mark-implemented --prompt-id <id>`
- `celeste-loop test baseline|sanity|gate`
- `celeste-loop bundle run`

### Loop 4
- `celeste-loop loop4 review`
- `celeste-loop note loop4 --stdin`
- `celeste-loop route status`

### Lifecycle
- `celeste-loop status`
- `celeste-loop recover`
- `celeste-loop close [--override --reason ...]`

## 5) Runtime Artifacts

Runtime root: `.celeste-loop/` (must remain untracked in git)

Per run: `.celeste-loop/runs/<run_id>/`

- Loop 1
  - `LOOP1_SCOPING_PROMPT.md`
  - `LOOP1_PLANNING_REPORT.md`
- Loop 2
  - `LOOP2_PROMPTBUILDER_PROMPT.md`
  - `PROMPT_QUEUE.md`
  - `prompts/CHUNK_<n>_<chunk_id>.md`
- Loop 3
  - `logs/*.log`
  - `results/*.json`
  - `bundles/run_<prompt_id>_<ts>/BUNDLE_RUN.md`
- Loop 4
  - `bundles/loop4_review_<ts>/LOOP4_REVIEW_BUNDLE.md`
  - `PROMPT_LOOP4_REVIEW.md`
  - `notes/loop4_<ts>.md`
- Close
  - `RUN_REPORT.md`

## 6) State Model (Control Plane)

Primary state file: `.celeste-loop/state.json`

Expected sections:

- `backlog` (`path`, `cursor`, `tasks`)
- `active_task` (`id`, `prev_id`, `status`)
- `chunks[]` (`chunk_id`, `title`, `scope`, `dependencies`, `status`)
- `loop1` (`planning_report_path`, `scoping_prompt_path`, ...)
- `loop2` (`prompt_queue[]`, `prompt_queue_path`, ...)
- `loop3` (`current_prompt_id`, `runs[]`)
- `loop4` (`decisions[]` with routing/reasons/required_actions)
- `runs` (task-level run history and tiered tests)

## 7) Gate Evaluation

Gatekeeper evaluates:

- baseline test status
- sanity requirement + latest sanity status
- phase gate requirement based on changed paths matching configured prefixes
  - default prefixes include `policy/`, `grounding/`, `retrieval/`
- loop4 greenlight status (`routing == green`)

Close readiness is derived from required gates (and loop4 decision in CLI close flow).

## 8) Safety Boundaries

- CLI may read git state/diff; it must not mutate git history.
- CLI may generate prompts and reports; it must not edit product code automatically.
- Humans remain approval authority for implementation and closure overrides.
- Bundles redact common secret shapes (auth headers/tokens/api keys/password/secret patterns).

## 9) Extension Strategy

Future additions should preserve these contracts:

- state schema compatibility/versioning
- prompt queue and routing decision semantics
- bundle section structure expected by Loop 4 reviewers
- gate result semantics consumed by `status`, `gate status`, and `close`

Non-goal for Agent 1: embedding SUT-specific business logic (RAG/policy/grounding behavior). That remains in the SUT codebase.
