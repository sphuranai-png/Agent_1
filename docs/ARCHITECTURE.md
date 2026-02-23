# Celeste Loop v1 — Architecture

## 1) Glossary

- **Agent 1 (CLI)**: The Celeste Loop orchestrator CLI. It coordinates workflow steps, prepares prompts, runs commands/tests, captures artifacts, enforces gates, and records decisions.
- **Agent 2 (Planner)**: LLM prompt target for planning and implementation guidance. Produces plan output consumed by human.
- **Agent 3 (Auditor)**: LLM prompt target for review/audit of implemented work and evidence.
- **Agent 3b (Triage)**: LLM prompt target used conditionally when failures are broad/complex and a structured recovery plan is needed.
- **Human**: Decision-maker and implementer. Confirms sequence, executes edits in VS Code/Copilot, can override gates with rationale.
- **VS Code surface**: Human work environment where code changes and test fixes are performed.
- **SUT (System Under Test)**: Target repository/project being worked on. Celeste Loop remains repo-agnostic and does not embed SUT logic.

## 2) High-level architecture

### 2.1 Dumb orchestrator principle

Celeste Loop v1 is a **workflow orchestrator**, not an autonomous coding agent.

- It **must not** auto-apply patches.
- It **must not** auto-commit.
- It **must not** reorder roadmap tasks.
- It **must** stop at explicit human checkpoints for implementation and decisions.

### 2.2 Component breakdown and boundaries

- **CLI Layer (`cli.py`)**: Command routing, argument parsing, user prompts, exit codes.
- **Config Layer (`config.py`)**: Loads/validates YAML configuration and defaults.
- **State Layer (`state.py`)**: Persists run/task state in JSON, enforces state transitions.
- **Execution Layer (`runner.py`)**: Runs subprocess commands/tests, captures stdout/stderr and metadata.
- **Git Layer (`git_ops.py`)**: Collects changed files, diffs, touched path summaries.
- **Prompt Layer (`prompts.py`)**: Renders Jinja2 templates into prompt artifacts for planner/auditor/triage/sanity.
- **Bundle Layer (`bundle.py`)**: Assembles paste-ready markdown bundles from artifacts.
- **Gate Layer (`gatekeeper.py`)**: Evaluates baseline/sanity/phase gates and override rules.
- **Shared Utilities (`util.py`)**: Path helpers, timestamping, truncation helpers, redaction primitives.

### 2.3 End-to-end data flow

1. Human starts task and confirms sequence.
2. CLI renders Agent 2 planner prompt.
3. Human implements in VS Code/Copilot.
4. CLI runs tests and captures logs/results.
5. CLI gathers git artifacts (diffs, changed files, touched paths).
6. CLI builds Agent 3 audit (and optionally Agent 3b triage) bundle.
7. Human submits bundle to LLM(s), records review note(s).
8. Gatekeeper evaluates completion gates.
9. If blocked/failing: triage loop repeats. If passing: close task/run with report.

```mermaid
flowchart LR
    A[Human: task start] --> B[Agent 1 CLI: render planner prompt]
    B --> C[Agent 2 Planner output]
    C --> D[Human + VS Code/Copilot implementation]
    D --> E[Agent 1: test execution + logs]
    E --> F[Agent 1: collect git artifacts]
    F --> G[Agent 1: build audit bundle]
    G --> H[Agent 3 Auditor review]
    H --> I{Gatekeeper}
    I -->|pass| J[close + run report]
    I -->|fail/uncertain| K[Agent 3b triage bundle]
    K --> L[Human decision + next iteration]
    L --> D
```

## 3) Module decomposition

### `cli.py`
**Owns**
- Typer commands and options.
- Rich terminal UX and command lifecycle.
- Mapping command errors to user-facing exit codes.

**Must not own**
- Core gate logic, git parsing, or prompt template internals.
- Direct schema business rules beyond argument validation.

### `config.py`
**Owns**
- Loading YAML config from repo root and optional overrides.
- Defaults resolution and validation.

**Must not own**
- Runtime mutable state.
- Command orchestration or subprocess execution.

### `state.py`
**Owns**
- Persistent JSON state for run/task lifecycle.
- Atomic read/write helpers and transition checks.

**Must not own**
- Rendering prompts or evaluating test gates.

### `git_ops.py`
**Owns**
- `git` subprocess calls for changed files, diffs, status, merge-base comparisons.
- Touched path derivation and normalization.

**Must not own**
- Decisions on passing/failing gates.
- Template rendering or markdown bundle formatting policy.

### `runner.py`
**Owns**
- Safe subprocess invocation with timeout, return-code capture, log materialization.
- Command result records with timing/exit metadata.

**Must not own**
- Git-specific parsing semantics.
- Workflow decisions (when to run which tier).

### `bundle.py`
**Owns**
- Markdown bundle construction for planner/auditor/triage consumption.
- Excerpting and truncation policy application for logs/diffs.

**Must not own**
- Running tests or invoking git directly.
- Gate outcome decisions.

### `gatekeeper.py`
**Owns**
- Baseline/sanity/phase gate rule evaluation.
- Conditional triage triggers and override recording requirements.

**Must not own**
- Executing tests or collecting artifacts.
- Prompt text/template content.

### `prompts.py`
**Owns**
- Jinja2 environment setup and template rendering.
- Prompt context shaping from state/config/artifacts.

**Must not own**
- LLM API calls in v1.
- Filesystem layout policy outside prompt outputs.

### `util.py`
**Owns**
- Cross-cutting helpers (timestamps, file I/O wrappers, truncation, redaction, hashing).

**Must not own**
- Domain-specific workflow transitions.

## 4) Runtime workspace design

### 4.1 Workspace root

Generated runtime workspace is `.celeste-loop/` at repo root and must be gitignored.

Suggested layout:

- `.celeste-loop/config.resolved.yaml`
- `.celeste-loop/state/current_task.json`
- `.celeste-loop/runs/<run_id>/`
  - `meta.json`
  - `sequence_confirmations.jsonl`
  - `human_notes.jsonl`
  - `commands/` (per-command result JSON + raw logs)
  - `tests/` (tiered result JSON)
  - `git/` (`changed_files.txt`, `diff.patch`, `touched_paths.json`)
  - `prompts/` (rendered prompt files)
  - `bundles/` (`audit_bundle.md`, `triage_bundle.md`, `sanity_bundle.md`)
  - `gates/` (`gate_status.json`, `overrides.jsonl`)
  - `reports/` (`run_report.md`)

### 4.2 Run directory structure and IDs

- `run_id`: timestamp + short random suffix (`YYYYMMDD-HHMMSS-xxxx`).
- One run directory per workflow iteration context; subsequent loops append new artifacts under same run or create child iteration folders by config policy.

### 4.3 State transitions and immutability

- State files are versioned with schema version fields.
- `*.jsonl` logs are append-only (sequence confirmations, notes, overrides).
- Raw logs (`stdout.log`, `stderr.log`) are append-only per command execution record.
- Derived summaries can be rewritten (`latest` pointers), but raw evidence artifacts are immutable after write.

## 5) Human checkpoints

Mandatory stop points:

1. **Task start confirmation**: Human confirms roadmap sequence and task target.
2. **Post-planner implementation**: Human performs code changes in VS Code/Copilot.
3. **Post-test review**: Human inspects failures and decides next action.
4. **Post-auditor review note**: Human records auditor conclusions.
5. **Gate override decision** (if needed): Human must provide explicit rationale.
6. **Task close confirmation**: Human confirms completion/report closure.

## 6) Extensibility plan

### 6.1 Future capabilities

- **LLM API integration**: Optional direct prompt submission while preserving current file-based prompts.
- **CI mode**: Non-interactive execution profile with strict no-override or audited-override policies.
- **VS Code extension**: Visual surface for run state, prompts, and gate status.

### 6.2 Stable interfaces to preserve now

Keep these contracts stable in v1:

- Prompt context schema in `prompts.py` (keys and meaning).
- Bundle markdown section contract (headings used by humans/LLMs).
- Gate result JSON schema (for CLI/CI/extension compatibility).
- Command result schema from `runner.py`.
- State schema versioning strategy in `state.py`.

This ensures internal refactors do not break downstream integrations when advanced modes are added later.
