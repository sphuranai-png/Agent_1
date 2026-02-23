# Celeste Loop v1 — System Design

## 1) System goals and constraints

### Goals

- Standardize the human-in-the-loop relay cycle: Planner → Human implementation → Tests → Auditor → Gates → Repeat.
- Produce deterministic artifacts (prompts, logs, diffs, bundles, reports) for each run.
- Remain repo-agnostic: works across Python and non-Python SUTs via configurable commands.
- Provide clear, auditable gate outcomes with optional human overrides.

### Hard constraints

- **Dumb orchestrator only**: no autonomous code edits, no auto-commit, no roadmap reordering.
- Uses local files and subprocess execution only in v1 (no mandatory network dependencies).
- Runtime data stored under `.celeste-loop/` and excluded from VCS tracking.

## 2) State machine / workflow

### States

- `UNINITIALIZED`: Workspace not initialized for Celeste Loop.
- `IDLE`: Initialized, no active task run.
- `TASK_ACTIVE`: Task started and sequence confirmed.
- `PLAN_READY`: Planner prompt rendered and ready for human/LLM use.
- `IMPLEMENTATION_WAIT`: Waiting for human edits in VS Code.
- `TEST_EXECUTED`: At least one test tier executed with stored result.
- `BUNDLE_READY`: Audit/triage bundle generated.
- `REVIEW_NOTED`: Human recorded auditor/triage review notes.
- `GATE_EVALUATED`: Gatekeeper produced status (pass/fail/blocked/override).
- `CLOSED`: Task iteration closed with report.

### Transition rules

- `UNINITIALIZED -> IDLE` via `init`.
- `IDLE -> TASK_ACTIVE` via `task start` with human sequence confirmation.
- `TASK_ACTIVE -> PLAN_READY` via `plan` / `plan sanity` / `plan triage`.
- `PLAN_READY -> IMPLEMENTATION_WAIT` implicit handoff to human.
- `IMPLEMENTATION_WAIT -> TEST_EXECUTED` via `test`.
- `TEST_EXECUTED -> BUNDLE_READY` via `bundle`.
- `BUNDLE_READY -> REVIEW_NOTED` via `note review`.
- `REVIEW_NOTED -> GATE_EVALUATED` via `gate status`.
- `GATE_EVALUATED -> IMPLEMENTATION_WAIT` when fail/blocked and iteration continues.
- `GATE_EVALUATED -> CLOSED` via `close` when pass or approved override.

```mermaid
stateDiagram-v2
    [*] --> UNINITIALIZED
    UNINITIALIZED --> IDLE: init
    IDLE --> TASK_ACTIVE: task start
    TASK_ACTIVE --> PLAN_READY: plan / plan sanity / plan triage
    PLAN_READY --> IMPLEMENTATION_WAIT: human implements
    IMPLEMENTATION_WAIT --> TEST_EXECUTED: test
    TEST_EXECUTED --> BUNDLE_READY: bundle
    BUNDLE_READY --> REVIEW_NOTED: note review
    REVIEW_NOTED --> GATE_EVALUATED: gate status
    GATE_EVALUATED --> IMPLEMENTATION_WAIT: fail/blocked
    GATE_EVALUATED --> CLOSED: close (pass/override)
    CLOSED --> IDLE: next task
```

## 3) Core data models

### 3.1 Config schema (YAML)

```yaml
version: 1
workspace:
  runtime_dir: .celeste-loop
  max_diff_chars: 120000
  max_log_chars: 120000
  redact_secrets: true
commands:
  baseline_test: "pytest -q"
  sanity_test: "pytest -q -k sanity"
  phase_gate_test: "pytest -q -m phase_gate"
  custom:
    lint: "ruff check ."
gates:
  require_baseline_pass: true
  require_sanity_pass: true
  require_phase_gate_when_configured: true
  many_failures_threshold: 25
timeouts:
  default_seconds: 900
  test_seconds: 1800
paths:
  roadmap_file: ROADMAP.md
  templates_dir: tools/celeste_loop/prompts
```

### 3.2 State schema (JSON)

```json
{
  "schema_version": 1,
  "current_task": {
    "task_id": "T-20260221-001",
    "status": "TASK_ACTIVE",
    "run_id": "20260221-102233-a1b2",
    "sequence_confirmed": true,
    "sequence_note": "Confirmed order with human",
    "created_at": "2026-02-21T10:22:33Z",
    "updated_at": "2026-02-21T10:30:12Z"
  },
  "latest": {
    "baseline_test_result": "runs/20260221-102233-a1b2/tests/baseline_latest.json",
    "sanity_test_result": "runs/20260221-102233-a1b2/tests/sanity_latest.json",
    "phase_gate_result": "runs/20260221-102233-a1b2/tests/phase_gate_latest.json",
    "gate_status": "runs/20260221-102233-a1b2/gates/gate_status.json"
  }
}
```

### 3.3 Test result schema (JSON)

```json
{
  "schema_version": 1,
  "tier": "baseline",
  "command": "pytest -q",
  "started_at": "2026-02-21T10:24:00Z",
  "ended_at": "2026-02-21T10:25:11Z",
  "duration_ms": 71000,
  "exit_code": 1,
  "passed": false,
  "summary": {
    "tests_collected": 312,
    "passed": 287,
    "failed": 20,
    "errors": 5,
    "skipped": 0
  },
  "stdout_path": "commands/test_baseline_01.stdout.log",
  "stderr_path": "commands/test_baseline_01.stderr.log",
  "truncated": false
}
```

### 3.4 Bundle schema (Markdown outline)

```text
# Celeste Loop Bundle: <type>
## Context
- task_id, run_id, timestamp
- command/tier summary

## Changed Files
- git status short summary

## Touched Paths
- grouped directories/files

## Test Summary
- baseline/sanity/phase-gate latest statuses

## Key Logs (excerpted)
- bounded stdout/stderr excerpts

## Diff Excerpt (bounded)
- prioritized hunks for review

## Human Notes
- sequence confirmations, review notes, overrides

## Questions for Agent 3/3b
- explicit asks for audit/triage
```

## 4) Key algorithms / logic

### 4.1 Touched paths detection

Inputs:
- `git diff --name-only <base>...HEAD`
- `git status --porcelain`
- optional staged-only or working-tree mode

Algorithm:
1. Collect candidate file paths from diff and status.
2. Normalize separators to POSIX-style internally.
3. Deduplicate and sort deterministically.
4. Derive parent directory buckets (depth-limited) for compact summary.
5. Persist both raw list and grouped summary in run artifacts.

### 4.2 Gate evaluation rules

Decision order:
1. Evaluate baseline requirement.
2. Evaluate sanity requirement.
3. Evaluate conditional phase gate (only if configured/enabled).
4. If required tier missing, status = `blocked`.
5. If any required tier fails, status = `fail`.
6. Else status = `pass`.
7. If human override recorded with rationale, effective status may be `override_pass` with audit flag.

### 4.3 Artifact excerpting (diff/log caps)

- Apply configurable caps by character count (`max_diff_chars`, `max_log_chars`).
- Prefer head+tail strategy with omission marker for large logs.
- Prioritize failing test sections and traceback blocks when available.
- Annotate each excerpt with source path and truncation metadata.

### 4.4 Selecting latest test result per tier

- Store each run as immutable timestamped file: `tests/<tier>_<ts>.json`.
- Update `tests/<tier>_latest.json` pointer-like copy for quick reads.
- When resolving latest globally, use state `latest` pointer; fallback to max timestamp by filename.

### 4.5 Failure heuristics for “many failures” triage trigger

Trigger triage suggestion when any condition holds:

- `failed + errors >= many_failures_threshold`
- failure count increased by >= configurable delta versus previous baseline
- repeated failure of same tier for `N` consecutive iterations
- command timeout on required tier

Triage trigger does not auto-run external LLM calls; it prepares triage prompt/bundle and requires human action.

## 5) Command behaviors

### `init`
- **Input**: optional config path/defaults.
- **Output**: `.celeste-loop/` structure and resolved config.
- **Errors**: invalid YAML, permission denied, already initialized conflicts.

### `task start`
- **Input**: task id/description, optional roadmap reference.
- **Output**: new run directory + sequence confirmation record.
- **Errors**: active task exists, missing human confirmation.

### `plan`
- **Input**: current task context.
- **Output**: rendered planner prompt file.
- **Errors**: missing template/context fields.

### `plan sanity`
- **Input**: latest failing/critical artifacts.
- **Output**: sanity-focused prompt for targeted test stabilization.
- **Errors**: no relevant test artifacts present.

### `plan triage`
- **Input**: failure-heavy context and prior attempts.
- **Output**: triage prompt/bundle seed.
- **Errors**: insufficient evidence artifacts.

### `test`
- **Input**: tier (`baseline|sanity|phase_gate|custom`).
- **Output**: test result JSON + logs.
- **Errors**: command missing, timeout, subprocess spawn failure.

### `bundle`
- **Input**: bundle type (`audit|triage|sanity`) and include options.
- **Output**: markdown bundle under run directory.
- **Errors**: missing required artifacts, serialization failure.

### `note review`
- **Input**: human note text + optional reviewer type (`agent3|agent3b`).
- **Output**: append to `human_notes.jsonl`.
- **Errors**: empty note, no active task.

### `gate status`
- **Input**: optional override flag/rationale.
- **Output**: `gate_status.json` plus terminal summary.
- **Errors**: required test tier missing; override without rationale.

### `close`
- **Input**: close reason + optional final note.
- **Output**: run report markdown and state transition to closed.
- **Errors**: gate not pass/override_pass, active blockers unresolved.

## 6) Security and safety

- Redact potential secrets before writing bundles:
  - environment variable values (if referenced in logs),
  - token/key/password patterns,
  - common credential formats (AWS keys, GitHub tokens, bearer tokens).
- Implement redaction pipeline as deterministic regex + allowlist exceptions.
- Mark redacted sections with `[REDACTED:<type>]` and keep counts for auditability.
- Use safe subprocess patterns:
  - prefer argument arrays over shell interpolation,
  - explicit working directory,
  - bounded environment exposure,
  - enforced timeouts and return-code handling.

## 7) Performance + reliability

- Timeout defaults in config; tier-specific overrides for long-running tests.
- Streaming logs to disk to avoid memory spikes.
- Enforce max artifact sizes with deterministic truncation.
- Graceful recovery: partial artifact writes should be atomic where possible (`tmp` + rename).
- Cross-platform notes:
  - use `pathlib` for paths,
  - avoid shell-specific syntax in defaults,
  - support macOS/Linux by avoiding PowerShell assumptions.

## 8) Operational considerations

- Team adoption:
  - start with one repo profile/config,
  - codify baseline/sanity/phase commands,
  - train human operators on mandatory checkpoints.
- Keep `.celeste-loop/` untracked:
  - add explicit entry in `.gitignore`,
  - optionally include bootstrap check in `init` that warns if not ignored.
- Template maintenance/versioning:
  - keep templates in `tools/celeste_loop/prompts/*.j2`,
  - include template version header in rendered prompts,
  - version prompt context keys and document migrations.

## Open Questions

1. Should direct LLM API integration be provider-agnostic via adapter interfaces or start with one provider first?
2. In CI mode, should overrides be disallowed entirely or allowed only with signed metadata?
3. What minimal telemetry (local-only vs remote) is acceptable for run analytics without leaking repository data?
4. Should phase-gate definitions stay command-based or evolve to declarative policy files per team?
5. How should multi-repo or monorepo task scoping be represented in state and bundles?
