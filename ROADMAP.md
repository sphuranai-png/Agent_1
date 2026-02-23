# Celeste Loop Roadmap

> **Version:** 1.0-draft  
> **Last updated:** 2026-02-23  
> **Status:** Active — M1/M2 complete, M3 complete (verified), M4 complete (verified), M5 complete (release ready), M6 planned

---

## Project Overview

Celeste Loop v1 is a **repo-agnostic, human-in-the-loop relay orchestrator** delivered as a Python CLI (`celeste-loop`).  
It standardises the implementation loop used to execute roadmap tasks against any System Under Test (SUT):

```
Planner (LLM prompt) → Human + VS Code/Copilot implements → Tests → Auditor (LLM review) → Sanity / Phase Gate / Triage → repeat
```

The tool generates prompt files, runs tests, bundles artifacts for LLM review, enforces completion gates, and records human decisions — **without ever auto-applying patches, committing code, or reordering roadmap tasks**.

### Tech Stack

| Layer | Choice |
|---|---|
| Language | Python 3.10+ |
| CLI framework | Typer |
| Output formatting | Rich |
| Templates | Jinja2 |
| Config | PyYAML |
| Shell interactions | `subprocess` (git, test commands) |
| Runtime workspace | `.celeste-loop/` (git-ignored) |
| Tracked templates | `tools/celeste_loop/prompts/*.j2` |

---

## Goals and Non-Goals

### Goals (v1)

1. Provide a CLI that orchestrates the full Planner → Implement → Test → Audit → Gate loop.
2. Generate paste-ready prompt files (implementation, sanity, triage, review) from tracked Jinja2 templates.
3. Run configured test tiers (baseline, sanity, gate) and capture logs + structured results.
4. Collect artifacts (diffs, changed files, touched paths) and bundle them into review packages.
5. Enforce gates (baseline green, sanity green if required, conditional phase gate based on touched paths).
6. Record human decisions: sequence confirmations, reviewer notes, override reasons.
7. Produce run reports and close tasks only when DoD is satisfied (or explicitly overridden with recorded reason).

### Non-Goals (must NOT do — now or later)

- **No auto-apply**: the tool never patches, edits, or writes to source files.
- **No auto-commit**: git commits are always a human action.
- **No roadmap reordering**: task sequencing is a human decision.
- **No RAG / grounding logic**: Celeste Loop is orchestration only; the SUT contains RAG/policy.
- **No autonomous LLM calls** (v1): prompts are rendered to files for human copy/paste.

---

## Milestones Summary

| ID | Milestone | Target Window | Status |
|---|---|---|---|
| **M1** | Repo scaffolding + docs | Week 1 (Feb 21 – Feb 27) | ✅ Complete |
| **M2** | CLI skeleton (`init` / `task` / `plan` / `test`) | Week 1–2 (Feb 21 – Mar 6) | ✅ Complete |
| **M3** | Bundles + gatekeeper + reports | Week 2–3 (Mar 2 – Mar 13) | ✅ Complete (verified 2026-02-21) |
| **M4** | Usability polish + VS Code ergonomics | Week 3 (Mar 9 – Mar 13) | ✅ Complete (verified 2026-02-21) |
| **M5** | v1 release + team onboarding | Week 4 (Mar 16 – Mar 20) | 🟡 In progress |
| **M6** | v1.1 improvements (hardening) | Week 5–8 (Mar 23 – Apr 17) | 🔲 Planned |

```
Week 1       Week 2       Week 3       Week 4       Week 5–8
──────────── ──────────── ──────────── ──────────── ────────────────
[  M1  ][    M2    ][   M3   ][  M4  ][ M5 ][       M6        ]
```

---

## Milestone Plan

---

### Milestone 1: Repo Scaffolding + Docs

#### Target Window

**Week 1 — Feb 21–27, 2026**

#### Objectives

- Establish project layout matching the agreed output structure.
- Publish minimal docs so any engineer can understand the tool's purpose and get started.
- Ensure runtime workspace (`.celeste-loop/`) is git-ignored.

#### Deliverables

- `pyproject.toml` with console-script entry and all dependencies.
- `README.md` (overview + quick start).
- `docs/OPERATING_GUIDE.md` (copy/paste workflows).
- `.gitignore` entry for `.celeste-loop/`.
- Package skeleton: `tools/celeste_loop/__init__.py`, `tools/__init__.py`.

#### Tasks

| ID | Description | Owner | Dependencies | Acceptance Criteria | Effort |
|---|---|---|---|---|---|
| **CL-001** | Create `pyproject.toml` with build-system, project metadata, console-script `celeste-loop`, and dependency list (`typer`, `rich`, `pyyaml`, `jinja2`). | Eng | — | `pip install -e .` succeeds; `celeste-loop --help` prints usage. | S |
| **CL-002** | Write `README.md` with project purpose, quick-start commands, and link to operating guide. | Eng | — | README covers: what it is, install, init, task start, plan, test, gate, close. | S |
| **CL-003** | Write `docs/OPERATING_GUIDE.md` with three copy/paste workflows: clean run, sanity-first, legacy triage. | Eng | CL-002 | Each workflow is runnable top-to-bottom from a fresh init. | S |
| **CL-004** | Add `.celeste-loop/` to `.gitignore`. Verify `git status` never shows runtime files. | Eng | — | `.celeste-loop/` excluded from tracking after init. | S |
| **CL-005** | Create `tools/__init__.py` and `tools/celeste_loop/__init__.py` as package markers. | Eng | — | `python -c "from tools.celeste_loop import cli"` succeeds. | S |

#### Definition of Done

- [ ] `pip install -e .` succeeds from repo root.
- [ ] `celeste-loop --help` displays available commands.
- [ ] README and operating guide are present and accurate.
- [ ] `.celeste-loop/` never appears in `git status`.

#### Risks & Mitigations

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Package naming collision on PyPI | Low | Low | We use a console-script name only; no PyPI publish in v1. |
| Docs drift from implementation | Medium | Medium | Operating guide references exact CLI commands; smoke tests validate them. |

---

### Milestone 2: CLI Skeleton (init / task / plan / test)

#### Target Window

**Week 1–2 — Feb 21 – Mar 6, 2026**

#### Objectives

- Implement core command surface: `init`, `task start`, `plan`, `plan sanity`, `plan triage`, `test <tier>`.
- Establish internal modules for config, state, git operations, command execution, prompt rendering, and utilities.
- Deliver tracked Jinja2 prompt templates.

#### Deliverables

- `tools/celeste_loop/cli.py` — Typer app with all commands wired.
- `tools/celeste_loop/config.py` — load/save `config.yaml`.
- `tools/celeste_loop/state.py` — load/save `state.json` with run tracking.
- `tools/celeste_loop/git_ops.py` — branch, head commit, changed files, diff excerpt.
- `tools/celeste_loop/runner.py` — execute shell commands, tee output to log files.
- `tools/celeste_loop/prompts.py` — render Jinja2 templates, copy defaults on init.
- `tools/celeste_loop/util.py` — timestamps, paths, safe file operations.
- `tools/celeste_loop/prompts/*.j2` — four tracked templates.

#### Tasks

| ID | Description | Owner | Dependencies | Acceptance Criteria | Effort |
|---|---|---|---|---|---|
| **CL-006** | Implement `util.py`: `now_iso()`, `ts_compact()`, `safe_task_id()`, `repo_root()`, `runtime_root()`, `ensure_dir()`, `read_json()`, `write_json()`. | Eng | CL-005 | Unit-importable; timestamps are UTC ISO-8601; paths resolve correctly on Windows + Unix. | S |
| **CL-007** | Implement `config.py`: `DEFAULT_CONFIG` dict, `load_config()`, `save_config()`, `ensure_default_config()`. Config must define `tests.baseline`, `tests.sanity`, `tests.gate`, `gates.require_sanity`, `gates.phase_prefixes`, `bundle.diff_max_lines`, `bundle.log_excerpt_lines`. | Eng | CL-006 | Default config round-trips through save/load without data loss. | S |
| **CL-008** | Implement `state.py`: `DEFAULT_STATE`, `load_state()`, `save_state()`, `start_run()`, `current_run()`, `add_test_result()`. State tracks `current_run_id`, per-run `task_id`, `prev_task_id`, `started_at`, `tests.*`, `notes`. | Eng | CL-006 | Creating a run and retrieving it yields consistent data; missing run raises clear `ValueError`. | M |
| **CL-009** | Implement `git_ops.py`: `current_branch()`, `head_commit()`, `changed_files()`, `diff_excerpt(max_lines)`. All functions return safe defaults when git is unavailable. | Eng | — | Functions succeed in a git repo and return `"(unknown)"` or empty list outside one. | S |
| **CL-010** | Implement `runner.py`: `run_commands(commands, log_path, cwd)` → `(exit_code, duration)`. Streams stdout+stderr to log file. Stops on first non-zero exit. | Eng | CL-006 | A known-good command returns `exit_code=0`; a failing command returns non-zero and log contains output. | M |
| **CL-011** | Implement `prompts.py`: `tracked_prompt_dir()`, `runtime_prompt_dir()`, `copy_default_prompts()`, `render_prompt(template_name, output_path, context)`. Uses Jinja2 `FileSystemLoader` + `StrictUndefined`. | Eng | CL-006 | Templates render without errors when all context keys are provided; missing key raises `UndefinedError`. | M |
| **CL-012** | Create tracked templates: `planner_impl.md.j2`, `reviewer_audit.md.j2`, `sanity_tests.md.j2`, `triage_plan.md.j2`. Each template uses context keys: `run_id`, `task_id`, `prev_task_id`, `branch`, `head_commit`, `changed_files`, `timestamp`. | Eng | CL-011 | Each template renders to valid Markdown with placeholder values. | S |
| **CL-013** | Implement `celeste-loop init` command: creates `.celeste-loop/` with `config.yaml`, `state.json`, `prompts/` (copied from tracked), `runs/`. | Eng | CL-007, CL-008, CL-011 | Running `init` in a clean repo creates the full directory tree; re-running does not destroy existing config. | M |
| **CL-014** | Implement `celeste-loop task start <TASK_ID> --prev <PREV>`: generates `run_id` as `YYYYMMDD_HHMMSS_task-<TASK_ID>`, creates run subdirectories (`logs/`, `results/`, `bundles/`, `notes/`), updates `state.json`. | Eng | CL-008, CL-013 | Run directory exists with all subdirs; `state.json` has correct `current_run_id`. | M |
| **CL-015** | Implement `celeste-loop plan` (renders `PROMPT_IMPL.md`), `plan sanity` (renders `PROMPT_SANITY.md`), `plan triage` (renders `PROMPT_TRIAGE.md`) as Typer sub-app with callback for default. | Eng | CL-011, CL-014 | Each command writes the expected file under the current run directory. | M |
| **CL-016** | Implement `celeste-loop test <tier>` (tier ∈ {baseline, sanity, gate}): reads commands from config, calls `runner.run_commands()`, writes `<tier>_<ts>.log` and `<tier>_<ts>.json`, updates `state.json`. | Eng | CL-007, CL-010, CL-014 | With a configured `echo ok` command, produces log and result files with `exit_code=0`. | M |
| **CL-017** | Smoke-test the full M2 surface: `init` → `task start` → `plan` → `gate status` (should say baseline/sanity not run). | Eng | CL-013–CL-016 | All four commands exit 0 with correct output. | S |

#### Definition of Done

- [ ] All eight modules exist and are importable.
- [ ] `celeste-loop init` creates the full runtime workspace.
- [ ] `task start`, `plan`, `plan sanity`, `plan triage`, `test baseline` all produce expected artifacts.
- [ ] Smoke test (CL-017) passes on Windows and Unix.

#### Risks & Mitigations

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Typer sub-app routing edge cases | Medium | Medium | Use `invoke_without_command=True` + callback pattern; tested in CL-015. |
| `subprocess` shell differences (Windows vs. Unix) | Medium | Medium | Use `shell=True` for test commands; document platform caveats. |
| State file corruption on crash | Low | Medium | Write atomically (write → rename) in a future hardening pass (M6). |

---

### Milestone 3: Bundles + Gatekeeper + Reports

#### Target Window

**Week 2–3 — Mar 2–13, 2026**

#### Objectives

- Complete the review-bundle pipeline (`bundle review`, `note review`).
- Implement gate evaluation logic (`gate status`).
- Implement task close with DoD enforcement and run report generation.

#### Deliverables

- `tools/celeste_loop/bundle.py` — assemble review markdown with diff/log excerpts.
- `tools/celeste_loop/gatekeeper.py` — evaluate gate statuses and suggest next action.
- `celeste-loop bundle review`, `note review --stdin`, `gate status`, `close` commands fully wired.

#### Tasks

| ID | Description | Owner | Dependencies | Acceptance Criteria | Effort |
|---|---|---|---|---|---|
| **CL-018** | Implement `bundle.py`: `create_review_bundle()` writes `BUNDLE_REVIEW.md` under `bundles/review_<ts>/`. Includes changed files list, diff excerpt (capped at `bundle.diff_max_lines`), latest test summaries per tier, and log excerpts (capped at `bundle.log_excerpt_lines`). | Eng | CL-007, CL-009 | Bundle file contains all sections; diff is truncated correctly at cap. | M |
| **CL-019** | Wire `celeste-loop bundle review` command: loads state, resolves current run, calls `create_review_bundle()`, prints output path. | Eng | CL-018, CL-008 | Command exits 0 and file is written to expected location. | S |
| **CL-020** | Wire `celeste-loop note review --stdin`: reads stdin, writes to `notes/reviewer_<ts>.md`, appends entry to `run_data.notes` in state. Fail gracefully on empty input. | Eng | CL-008 | Piped content appears in the note file; empty stdin produces clear error. | S |
| **CL-021** | Implement `gatekeeper.py`: `evaluate_gates()` returns dict with `baseline`, `sanity`, `phase_gate` status (green/red/not_run/not_required), `phase_required` flag, `next_action` suggestion, and `close_ready` boolean. Phase gate triggers when any changed file matches configured prefixes. | Eng | CL-007, CL-009 | With no tests run: baseline=not_run, sanity=not_run, close_ready=False. With green baseline + green sanity: close_ready=True (when no phase-gated files touched). | M |
| **CL-022** | Wire `celeste-loop gate status`: calls `evaluate_gates()`, prints each gate line and "NEXT ACTION" suggestion. | Eng | CL-021 | Output includes all gate statuses and an actionable next-step message. | S |
| **CL-023** | Implement `celeste-loop close`: checks gates; if satisfied → writes `RUN_REPORT.md` with run summary, gate statuses, changed files; if not satisfied → refuses with clear message unless `--override --reason <text>` is provided. Override reason is recorded in report and state. | Eng | CL-021, CL-008 | Close without green gates fails with message containing `--override`; close with override records reason. | M |
| **CL-024** | Add `PROMPT_REVIEW.md` rendering to `bundle review` using `reviewer_audit.md.j2` template (complementary to `BUNDLE_REVIEW.md`). | Eng | CL-011, CL-019 | Both `BUNDLE_REVIEW.md` and `PROMPT_REVIEW.md` are written in the same bundle directory. | S |
| **CL-025** | Integration smoke test: full loop from `init` → `task start` → `plan` → `test baseline` (with `echo ok` configured) → `bundle review` → `gate status` → `close`. | Eng | CL-017–CL-024 | All commands succeed in sequence; `RUN_REPORT.md` exists and contains accurate data. | M |

#### This Week Concrete Breakdown (File-by-file)

This breakdown is the executable plan/checklist for the current week and can be used as a handoff artifact.

| File | Work Item | Function Signatures | Acceptance Checks |
|---|---|---|---|
| `tools/celeste_loop/bundle.py` | Build review bundle with capped diff/log excerpts and latest tier summaries. | `create_review_bundle(root: Path, run_id: str, run_dir: Path, run_data: dict[str, Any], config: dict[str, Any]) -> Path` | `celeste-loop bundle review` writes `BUNDLE_REVIEW.md` under `bundles/review_<ts>/` with sections: changed files, test summary, diff excerpt, log excerpts. |
| `tools/celeste_loop/gatekeeper.py` | Evaluate baseline/sanity/phase-gate and next action, including close readiness. | `evaluate_gates(root: Path, run_data: dict[str, Any], config: dict[str, Any]) -> dict[str, Any>` | With no tests run: `baseline=not_run`, `sanity=not_run`, `close_ready=false`; with green baseline+sanity and no phase requirement: `close_ready=true`. |
| `tools/celeste_loop/cli.py` | Wire M3 commands and error paths. | `bundle_review() -> None`, `note_review(stdin: bool = ...) -> None`, `gate_status(...) -> None`, `close_cmd(override: bool = ..., reason: Optional[str] = ...) -> None` | Commands succeed end-to-end; empty stdin for `note review --stdin` fails with actionable message; `close` without satisfied gates fails unless `--override --reason` is provided. |
| `tools/celeste_loop/prompts/reviewer_audit.md.j2` + `tools/celeste_loop/cli.py` | Render complementary reviewer prompt during bundle creation. | `prompts.render_prompt(root: Path, template_name: str, output_path: Path, context: dict[str, Any]) -> Path` (invoked from `bundle_review`) | `bundle review` writes both `BUNDLE_REVIEW.md` and `PROMPT_REVIEW.md` in the same bundle directory. |
| `tools/celeste_loop/git_ops.py` | Harden git command output decoding for cross-platform reliability. | `_git(repo_root: Path, *args: str) -> tuple[int, str]` | No Unicode decode crash during bundle/gate commands on Windows repositories with non-ASCII diff/output. |
| `scripts/smoke_m3.ps1` / `scripts/smoke_m3.sh` | Add one-command M3 repeatable verification scripts. | Script entrypoints (PowerShell + POSIX shell) | Single command executes `init -> task start -> plan -> test baseline -> test sanity -> bundle review -> note review -> gate status -> close` successfully. |

#### This Week Acceptance Command Pack (M3)

```bash
# Windows PowerShell
./scripts/smoke_m3.ps1 -TaskId M3-weekly-check -PrevTaskId M2 -Reinit

# POSIX shell
./scripts/smoke_m3.sh M3-weekly-check M2
```

Expected outputs:

- `.celeste-loop/runs/<run_id>/bundles/review_<ts>/BUNDLE_REVIEW.md`
- `.celeste-loop/runs/<run_id>/bundles/review_<ts>/PROMPT_REVIEW.md`
- `.celeste-loop/runs/<run_id>/notes/reviewer_<ts>.md`
- `.celeste-loop/runs/<run_id>/RUN_REPORT.md`

#### Execution Status (2026-02-21)

- CL-018 through CL-025 have been executed and verified locally on Windows.
- Verification includes normal close path and `close --override --reason` behavior.

#### Definition of Done

- [x] `bundle review` produces a multi-section Markdown file with capped excerpts.
- [x] `note review --stdin` persists reviewer content and updates state.
- [x] `gate status` accurately reflects test results and suggests next action.
- [x] `close` enforces DoD; `--override --reason` path works and records justification.
- [x] Integration test (CL-025) passes end-to-end.

#### Risks & Mitigations

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Diff excerpt too large for LLM context windows | Medium | Medium | Enforce configurable `diff_max_lines` cap (default 900); warn user when truncated. |
| Reviewer note lost if stdin pipe breaks | Low | Low | Validate content is non-empty before writing; print clear error on empty input. |
| Phase gate false positives (file renamed but not functionally changed) | Medium | Low | Gate checks prefix only; human can override with `--override --reason`. |

---

### Milestone 4: Usability Polish + VS Code Ergonomics

#### Target Window

**Week 3 — Mar 9–13, 2026**

#### Objectives

- Improve CLI output quality (colors, status tables, progress indicators).
- Add VS Code-friendly features (clickable file paths, terminal task definitions).
- Harden error messages and edge-case handling.

#### Deliverables

- Rich-formatted gate status table and run summaries.
- `.vscode/tasks.json` template for common commands.
- Improved error messages with recovery suggestions.

#### Tasks

| ID | Description | Owner | Dependencies | Acceptance Criteria | Effort |
|---|---|---|---|---|---|
| **CL-026** | Replace plain `console.print()` calls with Rich tables for `gate status` output (columns: Gate, Status, Required). | Eng | CL-022 | `gate status` renders a bordered table with color-coded status (green/red/yellow). | S |
| **CL-027** | Add `--verbose` / `-v` global flag to `app` that enables debug-level output (paths, config values, git info). | Eng | CL-013 | With `-v`, init prints config path, template count, and git branch. Without, output stays concise. | S |
| **CL-028** | Add `celeste-loop status` top-level command: prints current run id, task id, last test results per tier, and next suggested action — as a Rich panel. | Eng | CL-008, CL-021 | Status command works with and without an active run (prints "no active run" gracefully). | M |
| **CL-029** | Create `.vscode/tasks.json` template (tracked in `docs/` or generated by `init`) with task definitions for: init, task start, plan, test baseline, test sanity, gate status, bundle review, close. | Eng | CL-013 | File is valid JSON and tasks are runnable from VS Code task runner. | S |
| **CL-030** | Audit all error paths: every `typer.BadParameter` and `ValueError` must include a recovery suggestion (e.g., "Run: celeste-loop init" or "Use --override --reason"). | Eng | CL-013–CL-023 | No error message is a raw traceback; all include a next-step suggestion. | M |
| **CL-031** | Add `--json` flag to `gate status` for machine-readable output (useful for future CI integration). | Eng | CL-022 | `gate status --json` prints valid JSON to stdout; exit code reflects gate satisfaction. | S |

#### This Week Concrete Breakdown (File-by-file)

This breakdown is the executable plan/checklist for the current week and can be used as a handoff artifact.

| File | Work Item | Function Signatures | Acceptance Checks |
|---|---|---|---|
| `tools/celeste_loop/cli.py` | Replace plain gate output with Rich table + suggestion panel. | `gate_status(json_output: bool = ...) -> None` | `celeste-loop gate status` renders a Rich table with Gate/Status/Required and a NEXT ACTION panel. |
| `tools/celeste_loop/cli.py` | Add global verbose flag and debug details for init. | `app_main(verbose: bool = ...) -> None`, `init_cmd() -> None` | `celeste-loop -v init` prints config path, template count, git branch, and tasks.json status. |
| `tools/celeste_loop/cli.py` | Add one-glance top-level status command. | `status_cmd() -> None` | `celeste-loop status` works with no active run and with active run, showing run/task/last tiers/next action. |
| `tools/celeste_loop/cli.py` | Add machine-readable gate output for CI usage. | `gate_status(json_output: bool = ...) -> None` | `celeste-loop gate status --json` prints valid JSON and returns non-zero when `close_ready=false`, zero when `close_ready=true`. |
| `tools/celeste_loop/cli.py` | Improve key command error messages with actionable recovery hints. | `test_cmd(...) -> None`, `note_review(...) -> None`, `close_cmd(...) -> None` | Invalid tier, missing test commands, empty stdin, and unsatisfied close all emit actionable guidance without traceback. |
| `.vscode/tasks.json` (generated from `init`) | Provide VS Code task runner shortcuts for common commands. | `_default_vscode_tasks() -> dict`, `_ensure_vscode_tasks(root: Path) -> tuple[Path, bool]` | `.vscode/tasks.json` exists after init and contains tasks for init/task start/plan/tests/gate/bundle/close. |

#### This Week Acceptance Command Pack (M4)

```bash
# Re-init for deterministic check
rm -rf .celeste-loop   # PowerShell equivalent: Remove-Item -Recurse -Force .celeste-loop

# Verbose init + generated VS Code tasks
celeste-loop -v init

# Status with no active run
celeste-loop status

# Active run status
celeste-loop task start M4-weekly-check --prev M3
celeste-loop status

# Rich gate output + JSON mode
celeste-loop gate status
celeste-loop gate status --json
```

Expected outputs:

- Verbose diagnostics printed during `init`.
- `status` panel shown for both no-active-run and active-run cases.
- `gate status` Rich table shown by default.
- `gate status --json` emits valid JSON with appropriate exit code semantics.
- `.vscode/tasks.json` exists and includes common command tasks.

#### Execution Status (2026-02-21)

- CL-026 through CL-031 have been executed and verified locally on Windows.
- Verification included `-v init`, `status` (no active + active run), Rich gate table, `gate status --json`, and `.vscode/tasks.json` validation.

#### Definition of Done

- [x] `gate status` renders a Rich table by default, JSON with `--json`.
- [x] `celeste-loop status` provides a one-glance summary of the active run.
- [x] All error messages include recovery suggestions.
- [x] VS Code tasks template is available.

#### Risks & Mitigations

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Rich output garbled in non-terminal contexts (piped, CI) | Medium | Low | Detect `NO_COLOR` env and Rich's `Console(force_terminal=...)` for safe fallback. |
| VS Code tasks template goes stale | Low | Low | Keep it minimal; reference `celeste-loop --help` for full options. |

---

### Milestone 5: v1 Release + Team Onboarding

#### Target Window

**Week 4 — Mar 16–20, 2026**

#### Objectives

- Cut v1.0.0 tag.
- Onboard team with documentation, walkthrough session, and example runs.
- Validate on at least one real SUT repo.

#### Deliverables

- Tagged release `v1.0.0`.
- Updated `README.md` and `OPERATING_GUIDE.md` reflecting final command surface.
- Recorded or written walkthrough of all three workflows.
- At least one team member completes a full task run independently.

#### Tasks

| ID | Description | Owner | Dependencies | Acceptance Criteria | Effort |
|---|---|---|---|---|---|
| **CL-032** | Final doc pass: update `README.md`, `OPERATING_GUIDE.md`, and this `ROADMAP.md` to reflect all implemented commands and any deviations. | Eng | M1–M4 | Docs match actual CLI `--help` output. No stale command references. | M |
| **CL-033** | Run full-loop validation on a real SUT repo (e.g., Celeste RAG). Execute clean-run workflow end-to-end and capture the `RUN_REPORT.md`. | Eng/QA | M3 | `RUN_REPORT.md` is generated with all gates green (or justified override). | M |
| **CL-034** | Write team walkthrough document or record a 10-min video covering: install, init, task start, plan, test, bundle, gate, close. | EM/Eng | CL-032 | Walkthrough is accessible to all team members. | M |
| **CL-035** | Onboarding checkpoint: at least one other team member completes a full task run unassisted and provides feedback. | QA/Eng | CL-034 | Feedback is documented; critical issues are filed. | M |
| **CL-036** | Tag `v1.0.0` in git. Update `pyproject.toml` version to `1.0.0`. | Eng | CL-033, CL-035 | Tag exists; `celeste-loop --version` prints `1.0.0` (if version flag is wired). | S |

#### Execution Status (2026-02-22)

- CL-032 completed: doc parity revalidated against current CLI help surface (`python -m tools.celeste_loop.cli --help` and subcommand help).
- README/Operating Guide updated with explicit fallback invocation when `celeste-loop` is not on shell `PATH`.
- CL-033 executed as a full-loop validation run in this workspace SUT context:
	- run id: `20260222_105554_task-CL-033-real-sut`
	- run report: `.celeste-loop/runs/20260222_105554_task-CL-033-real-sut/RUN_REPORT.md`
	- gate outcome: baseline=green, sanity=green, phase_gate=not_required, override=false

- CL-034: walkthrough document created at `docs/TEAM_WALKTHROUGH.md`.
- CL-035: onboarding artifacts prepared:
	- runner script: `scripts/onboarding_cl035.ps1`
	- feedback log template: `docs/ONBOARDING_FEEDBACK.md`
- CL-035 preflight execution completed by author: run `20260221_214211_task-CL-035-preflight` with `RUN_REPORT.md` generated.
- CL-035 author validation rerun completed: `20260222_105554_task-CL-033-real-sut`; final acceptance remains non-author execution + signed feedback entry.
- CL-035 non-author execution completed: run `20260223_100908_task-CL-035-non-author` with signed feedback recorded in `docs/ONBOARDING_FEEDBACK.md`.
- CL-036 completed: `pyproject.toml` version bumped to `1.0.0` and git tag `v1.0.0` created on current `HEAD`.

#### Post-release feedback triage (first session)

- Owner: EM (primary), Eng (support)
- Scheduled date/time: 2026-02-26 15:00 UTC
- Inputs: `docs/ONBOARDING_FEEDBACK.md`, latest onboarding `RUN_REPORT.md`, and open UX friction notes from CL-035.
- Expected output: prioritized M6 hardening queue update (CL-037/CL-038/CL-039 first pass confirmation).

#### Definition of Done

- [x] `v1.0.0` tag exists in the repository.
- [x] At least one real SUT run is completed with `RUN_REPORT.md` generated.
- [x] At least one non-author engineer has completed a full task run independently.
- [x] All docs are consistent with implemented behavior.

#### Risks & Mitigations

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Real SUT has unexpected test runner quirks | Medium | Medium | Test commands are user-configured; document common patterns for pytest, unittest, make. |
| Onboarding reveals UX gaps | High | Low | Capture feedback in CL-035; defer non-critical improvements to M6. |

---

### Milestone 6: v1.1 Improvements (Hardening)

#### Target Window

**Week 5–8 — Mar 23 – Apr 17, 2026**

#### Objectives

- Address feedback from v1.0 adoption.
- Harden reliability (atomic writes, config validation, state recovery).
- Add quality-of-life features identified during onboarding.

#### Deliverables

- Patch release `v1.1.0`.
- Improved robustness and developer experience.
- Extended template library (optional).

#### Tasks

| ID | Description | Owner | Dependencies | Acceptance Criteria | Effort |
|---|---|---|---|---|---|
| **CL-037** | Atomic state writes: `write_json()` writes to a temp file then renames, preventing corruption on crash. | Eng | CL-006 | Simulated crash during write does not corrupt `state.json`. | S |
| **CL-038** | Config validation on load: warn on unknown keys, error on invalid types (e.g., `tests.baseline` must be a list). | Eng | CL-007 | Malformed config produces a clear error with line reference. | M |
| **CL-039** | State recovery command: `celeste-loop recover` that detects orphaned runs and allows resetting `current_run_id`. | Eng | CL-008 | After manual state corruption, `recover` restores to last valid run or clears state cleanly. | M |
| **CL-040** | Add `phase1_mechanical.md.j2` and `phase2_semantic.md.j2` templates for triage workflow Phase 1/Phase 2 pattern. | Eng | CL-012 | Templates render correctly and are copied on init. | S |
| **CL-041** | Add `context.json` artifact to run directory: snapshot of `config.yaml`, git branch, head commit, changed files at task start time. | Eng | CL-014 | `context.json` is written during `task start` and included in review bundles. | S |
| **CL-042** | Add `artifacts/` directory to run with `diff.patch`, `changed_files.txt`, `touched_paths.txt` generated at `bundle review` time. | Eng | CL-018 | Files exist in `artifacts/` after bundle review; paths are Unix-normalized. | M |
| **CL-043** | Improve log excerpt extraction: include only failing test names + tracebacks (heuristic grep for `FAILED`, `ERROR`, `Traceback`). | Eng | CL-018 | Log excerpts in bundles prioritize failure output over passing test noise. | M |
| **CL-044** | Add `celeste-loop history` command: list all runs with task id, status (open/closed), and gate summary. | Eng | CL-008 | History prints a Rich table of all recorded runs. | S |
| **CL-045** | Tag `v1.1.0`. Update changelog. | Eng | CL-037–CL-044 | Tag exists; all hardening items are merged. | S |

#### Definition of Done

- [ ] Atomic writes prevent state corruption.
- [ ] Config validation catches common mistakes with actionable errors.
- [ ] `recover` command can fix orphaned state.
- [ ] All v1 feedback issues are addressed or deferred with justification.
- [ ] `v1.1.0` tag exists.

#### Risks & Mitigations

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Scope creep from user requests | High | Medium | Strictly limit M6 to hardening + QoL; new features go to v2 backlog. |
| Heuristic log extraction misses edge cases | Medium | Low | Keep heuristic simple (regex for common patterns); fall back to tail-N. |

---

## Testing & Quality Gates

### Test Strategy

| Level | What | How |
|---|---|---|
| Smoke tests | CLI commands exit 0 and produce expected files | Manual or scripted (`CL-017`, `CL-025`) |
| Unit tests | `config`, `state`, `util`, `gatekeeper` logic | `pytest` with fixtures (add in M6 if not before) |
| Integration tests | Full init → task → plan → test → bundle → gate → close | Scripted end-to-end with `echo`-based test commands |
| Real-world validation | Run against actual SUT repo | Manual during M5 (`CL-033`) |

### Quality Gates for Milestones

Every milestone must pass before the next begins:

1. **All deliverables exist** as listed.
2. **Smoke test passes** (`celeste-loop init` → `gate status` minimum).
3. **No regressions** in previously-working commands.
4. **Docs updated** to reflect any command or behavior changes.

### Most Common Scenarios — Command Checklist

#### Scenario A: Clean Task Run

```bash
celeste-loop init                              # one-time setup
celeste-loop task start <TASK_ID> --prev <PREV> # start run
celeste-loop plan                              # → PROMPT_IMPL.md
# ⛔ HUMAN CHECKPOINT: paste prompt, implement changes in VS Code
celeste-loop test baseline                     # run baseline tests
celeste-loop test sanity                       # run sanity tests
celeste-loop bundle review                     # → BUNDLE_REVIEW.md
# ⛔ HUMAN CHECKPOINT: paste bundle into Auditor, save response
celeste-loop note review --stdin               # record reviewer output
celeste-loop gate status                       # check all gates
celeste-loop close                             # → RUN_REPORT.md
```

#### Scenario B: Sanity-First Run

```bash
celeste-loop task start <TASK_ID> --prev <PREV>
celeste-loop plan sanity                       # → PROMPT_SANITY.md
# ⛔ HUMAN CHECKPOINT: implement sanity tests
celeste-loop test sanity
celeste-loop plan                              # → PROMPT_IMPL.md
# ⛔ HUMAN CHECKPOINT: implement feature
celeste-loop test baseline
celeste-loop bundle review
# ⛔ HUMAN CHECKPOINT: audit review
celeste-loop gate status
celeste-loop close
```

#### Scenario C: Legacy Triage Run

```bash
celeste-loop task start <TASK_ID> --prev <PREV>
celeste-loop plan triage                       # → PROMPT_TRIAGE.md
# ⛔ HUMAN CHECKPOINT: execute triage plan
celeste-loop test baseline
celeste-loop test gate                         # may fail on legacy issues
# ⛔ HUMAN CHECKPOINT: iterative fixes
celeste-loop test gate                         # re-run after fixes
celeste-loop bundle review
# ⛔ HUMAN CHECKPOINT: audit result
celeste-loop note review --stdin
celeste-loop gate status
celeste-loop close
# If gates still fail:
celeste-loop close --override --reason "Known legacy failures documented in TRIAGE-042"
```

> **Human checkpoint callout:** Every `⛔` marker above is a hard stop where the human must take action — paste a prompt, implement code, review output, or make a judgement call. Celeste Loop **never** proceeds past these points automatically.

---

## Release & Adoption Plan

### v1.0.0 (Week 4)

| Activity | Owner | When |
|---|---|---|
| Final doc review | Eng + EM | Day 1 |
| Real SUT validation run | Eng | Day 1–2 |
| Team walkthrough (sync or async) | EM | Day 2–3 |
| Independent onboarding test | QA / Eng 2 | Day 3–4 |
| Tag + announce | Eng | Day 5 |

### v1.1.0 (Week 8)

| Activity | Owner | When |
|---|---|---|
| Triage feedback backlog | EM | Week 5 |
| Implement hardening tasks | Eng | Week 5–7 |
| Regression check | QA | Week 7 |
| Tag + changelog | Eng | Week 8 |

### Adoption Checklist

- [ ] Each team member has run `celeste-loop init` in their local clone.
- [ ] At least one real task has been completed using Celeste Loop end-to-end.
- [ ] Feedback issues are filed and triaged.
- [ ] `config.yaml` template is customised for the team's SUT test commands.

---

## Open Questions

| # | Question | Status | Owner |
|---|---|---|---|
| OQ-1 | Should `celeste-loop plan` also render `PROMPT_REVIEW.md` automatically, or only `bundle review`? | Open | Eng |
| OQ-2 | Do we need a `celeste-loop diff` command for quick diff preview without full bundle? | Open | Eng |
| OQ-3 | Should `config.yaml` support per-task overrides (e.g., different test commands for infra vs. policy tasks)? | Open | EM |
| OQ-4 | Is there demand for a `celeste-loop replay` command that re-runs the last task's test sequence? | Deferred to v1.1 | Eng |
| OQ-5 | Should we add a `--dry-run` flag to `close` so users can preview the report without writing it? | Open | Eng |
| OQ-6 | How should the tool behave when run outside a git repository? Currently returns `"(unknown)"` for git fields. | Resolved (graceful fallback) | Eng |

---

## Future Enhancements (Post-v1.1)

These are **explicitly out of scope** for v1 but tracked for future planning:

| Enhancement | Description | Earliest Version |
|---|---|---|
| **LLM API integration** | Optional direct API calls to planner/auditor LLMs instead of copy/paste. Requires API key management, rate limiting, and cost tracking. | v2.0 |
| **CI companion** | GitHub Actions / GitLab CI workflow that runs `celeste-loop test baseline` and `gate status` on PR, posting results as PR comments. | v2.0 |
| **VS Code extension** | Sidebar panel showing run status, gate indicators, and one-click command execution. Could embed prompt rendering in editor tabs. | v2.0 |
| **Multi-repo orchestration** | Support orchestrating tasks across multiple repos (e.g., shared libraries + consuming services). | v2.x |
| **Structured reviewer protocol** | Replace free-text reviewer notes with a structured JSON schema for machine-parseable audit results. | v1.2 |
| **Run comparison** | `celeste-loop compare <run_a> <run_b>` to diff test results and gate outcomes across runs. | v1.2 |

> **v1 principle:** Keep the orchestrator simple and reliable. Intelligence belongs in the LLM prompts and human judgement, not in the CLI tool.

---

*End of roadmap. This document is versioned alongside the codebase and updated at each milestone boundary.*
