from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from . import bundle, gatekeeper, git_ops, prompts, runner
from .config import ensure_default_config, load_config
from .state import add_test_result, current_run, ensure_default_state, load_state, recover_state, save_state, start_run
from .util import ensure_dir, now_iso, runtime_root, safe_task_id, ts_compact

app = typer.Typer(help="Celeste Loop v1: human-in-the-loop orchestration CLI")
task_app = typer.Typer(help="Task lifecycle commands")
plan_app = typer.Typer(help="Prompt rendering commands", invoke_without_command=True)
bundle_app = typer.Typer(help="Bundle generation commands")
note_app = typer.Typer(help="Note capture commands")
gate_app = typer.Typer(help="Gate evaluation commands")

app.add_typer(task_app, name="task")
app.add_typer(plan_app, name="plan")
app.add_typer(bundle_app, name="bundle")
app.add_typer(note_app, name="note")
app.add_typer(gate_app, name="gate")

console = Console()
VERBOSE = False


def _vprint(message: str) -> None:
    if VERBOSE:
        console.print(f"[dim]{message}[/dim]")


def _default_vscode_tasks() -> dict:
    return {
        "version": "2.0.0",
        "tasks": [
            {"label": "celeste: init", "type": "shell", "command": "celeste-loop init"},
            {
                "label": "celeste: task start",
                "type": "shell",
                "command": "celeste-loop task start <TASK_ID> --prev <PREV_TASK_ID>",
            },
            {"label": "celeste: plan", "type": "shell", "command": "celeste-loop plan"},
            {
                "label": "celeste: test baseline",
                "type": "shell",
                "command": "celeste-loop test baseline",
            },
            {
                "label": "celeste: test sanity",
                "type": "shell",
                "command": "celeste-loop test sanity",
            },
            {
                "label": "celeste: gate status",
                "type": "shell",
                "command": "celeste-loop gate status",
            },
            {
                "label": "celeste: bundle review",
                "type": "shell",
                "command": "celeste-loop bundle review",
            },
            {"label": "celeste: close", "type": "shell", "command": "celeste-loop close"},
        ],
    }


def _ensure_vscode_tasks(root: Path) -> tuple[Path, bool]:
    tasks_path = root / ".vscode" / "tasks.json"
    if tasks_path.exists():
        return tasks_path, False
    ensure_dir(tasks_path.parent)
    tasks_path.write_text(json.dumps(_default_vscode_tasks(), indent=2), encoding="utf-8")
    return tasks_path, True


@app.callback()
def app_main(
    verbose: bool = typer.Option(False, "--verbose", "-v", help="Enable verbose debug output"),
) -> None:
    """Celeste Loop main options."""
    global VERBOSE
    VERBOSE = verbose


def _assert_initialized(root: Path) -> None:
    rt = runtime_root(root)
    missing = []
    if not (rt / "config.yaml").exists():
        missing.append("config.yaml")
    if not (rt / "state.json").exists():
        missing.append("state.json")
    if not (rt / "prompts").exists():
        missing.append("prompts/")
    if missing:
        raise typer.BadParameter(
            f"Runtime workspace is not initialized ({', '.join(missing)} missing). Run: celeste-loop init"
        )


def _run_dir(root: Path, run_id: str) -> Path:
    return runtime_root(root) / "runs" / run_id


def _load_config_or_error(root: Path) -> dict:
    try:
        return load_config(root)
    except ValueError as exc:
        raise typer.BadParameter(f"{exc} Fix .celeste-loop/config.yaml and retry.") from exc


def _prompt_context(root: Path, run_id: str, run_data: dict) -> dict:
    return {
        "run_id": run_id,
        "task_id": run_data.get("task_id", ""),
        "prev_task_id": run_data.get("prev_task_id", ""),
        "branch": git_ops.current_branch(root),
        "head_commit": git_ops.head_commit(root),
        "changed_files": git_ops.changed_files(root),
        "timestamp": now_iso(),
    }


@app.command("init")
def init_cmd() -> None:
    """Initialize local runtime workspace under .celeste-loop/."""
    root = Path.cwd()
    rt = runtime_root(root)
    ensure_dir(rt)
    ensure_dir(rt / "runs")
    ensure_default_config(root)
    ensure_default_state(root)
    prompts.copy_default_prompts(root)
    tasks_path, created = _ensure_vscode_tasks(root)

    if VERBOSE:
        config_path = rt / "config.yaml"
        prompt_count = len(list((rt / "prompts").glob("*.j2")))
        branch = git_ops.current_branch(root)
        _vprint(f"config path: {config_path}")
        _vprint(f"runtime prompt templates: {prompt_count}")
        _vprint(f"git branch: {branch}")
        _vprint(f"vscode tasks: {tasks_path} ({'created' if created else 'existing'})")

    console.print(f"Initialized runtime workspace at: {rt}")


@task_app.command("start")
def task_start(task_id: str, prev: str = typer.Option(..., "--prev", help="Previous task id")) -> None:
    """Start a new run for a task id."""
    root = Path.cwd()
    _assert_initialized(root)

    run_id = f"{ts_compact()}_task-{safe_task_id(task_id)}"
    state = load_state(root)
    start_run(state, run_id=run_id, task_id=task_id, prev_task_id=prev)
    save_state(state, root)

    run_dir = _run_dir(root, run_id)
    for rel in ("logs", "results", "bundles", "notes"):
        ensure_dir(run_dir / rel)

    console.print(f"Started run: {run_id}")
    console.print(f"Run directory: {run_dir}")


@plan_app.callback()
def plan_default(ctx: typer.Context) -> None:
    if ctx.invoked_subcommand is not None:
        return
    root = Path.cwd()
    _assert_initialized(root)
    state = load_state(root)
    run_id, run_data = current_run(state)
    run_dir = _run_dir(root, run_id)
    out_path = run_dir / "PROMPT_IMPL.md"
    prompts.render_prompt(
        root,
        template_name="planner_impl.md.j2",
        output_path=out_path,
        context=_prompt_context(root, run_id, run_data),
    )
    console.print(f"Rendered: {out_path}")


@plan_app.command("sanity")
def plan_sanity() -> None:
    root = Path.cwd()
    _assert_initialized(root)
    state = load_state(root)
    run_id, run_data = current_run(state)
    run_dir = _run_dir(root, run_id)
    out_path = run_dir / "PROMPT_SANITY.md"
    prompts.render_prompt(
        root,
        template_name="sanity_tests.md.j2",
        output_path=out_path,
        context=_prompt_context(root, run_id, run_data),
    )
    console.print(f"Rendered: {out_path}")


@plan_app.command("triage")
def plan_triage() -> None:
    root = Path.cwd()
    _assert_initialized(root)
    state = load_state(root)
    run_id, run_data = current_run(state)
    run_dir = _run_dir(root, run_id)
    out_path = run_dir / "PROMPT_TRIAGE.md"
    prompts.render_prompt(
        root,
        template_name="triage_plan.md.j2",
        output_path=out_path,
        context=_prompt_context(root, run_id, run_data),
    )
    console.print(f"Rendered: {out_path}")


@app.command("test")
def test_cmd(tier: str = typer.Argument(..., help="One of: baseline, sanity, gate")) -> None:
    root = Path.cwd()
    _assert_initialized(root)
    tier = tier.lower().strip()
    if tier not in {"baseline", "sanity", "gate"}:
        raise typer.BadParameter("tier must be one of: baseline, sanity, gate. Example: celeste-loop test baseline")

    config = _load_config_or_error(root)
    commands = list(config.get("tests", {}).get(tier, []))
    if not commands:
        raise typer.BadParameter(
            f"No commands configured for tier '{tier}' in .celeste-loop/config.yaml. Add tests.{tier} command(s) and retry."
        )

    state = load_state(root)
    run_id, run_data = current_run(state)
    run_dir = _run_dir(root, run_id)
    stamp = ts_compact()

    log_path = run_dir / "logs" / f"{tier}_{stamp}.log"
    result_path = run_dir / "results" / f"{tier}_{stamp}.json"

    exit_code, duration = runner.run_commands(commands=commands, log_path=log_path, cwd=root)
    result = {
        "tier": tier,
        "timestamp": now_iso(),
        "exit_code": exit_code,
        "duration_sec": round(duration, 3),
        "commands": commands,
        "log_path": str(log_path),
    }
    ensure_dir(result_path.parent)
    result_path.write_text(json.dumps(result, indent=2), encoding="utf-8")

    add_test_result(
        run_data,
        tier=tier,
        result_path=str(result_path),
        log_path=str(log_path),
        exit_code=exit_code,
        duration_sec=duration,
        commands=commands,
        timestamp=now_iso(),
    )
    save_state(state, root)

    console.print(f"Completed tier '{tier}' with exit_code={exit_code}")
    console.print(f"Log: {log_path}")
    console.print(f"Result: {result_path}")


@bundle_app.command("review")
def bundle_review() -> None:
    root = Path.cwd()
    _assert_initialized(root)
    state = load_state(root)
    run_id, run_data = current_run(state)
    config = _load_config_or_error(root)
    run_dir = _run_dir(root, run_id)
    out_path = bundle.create_review_bundle(
        root=root,
        run_id=run_id,
        run_dir=run_dir,
        run_data=run_data,
        config=config,
    )
    prompt_review_path = out_path.parent / "PROMPT_REVIEW.md"
    prompts.render_prompt(
        root,
        template_name="reviewer_audit.md.j2",
        output_path=prompt_review_path,
        context=_prompt_context(root, run_id, run_data),
    )
    console.print(f"Wrote review bundle: {out_path}")
    console.print(f"Rendered review prompt: {prompt_review_path}")


@note_app.command("review")
def note_review(stdin: bool = typer.Option(False, "--stdin", help="Read reviewer note from stdin")) -> None:
    root = Path.cwd()
    _assert_initialized(root)
    if not stdin:
        raise typer.BadParameter("Use --stdin to provide reviewer note content. Example: echo \"text\" | celeste-loop note review --stdin")

    content = sys.stdin.read()
    if not content.strip():
        raise typer.BadParameter("No content received on stdin. Pipe non-empty text and retry.")

    state = load_state(root)
    run_id, run_data = current_run(state)
    run_dir = _run_dir(root, run_id)
    stamp = ts_compact()
    note_path = run_dir / "notes" / f"reviewer_{stamp}.md"
    ensure_dir(note_path.parent)
    note_path.write_text(content, encoding="utf-8")

    run_data.setdefault("notes", []).append(
        {
            "timestamp": now_iso(),
            "path": str(note_path),
        }
    )
    save_state(state, root)
    console.print(f"Stored reviewer note: {note_path}")


@gate_app.command("status")
def gate_status(json_output: bool = typer.Option(False, "--json", help="Print machine-readable gate status JSON")) -> None:
    root = Path.cwd()
    _assert_initialized(root)
    state = load_state(root)
    _, run_data = current_run(state)
    config = _load_config_or_error(root)

    result = gatekeeper.evaluate_gates(root, run_data, config)
    if json_output:
        typer.echo(json.dumps(result, indent=2))
        raise typer.Exit(code=0 if result.get("close_ready") else 1)

    def _color_status(value: str) -> str:
        if value == "green":
            return "[green]green[/green]"
        if value == "red":
            return "[red]red[/red]"
        if value == "not_run":
            return "[yellow]not_run[/yellow]"
        return "[dim]not_required[/dim]"

    require_sanity = bool(config.get("gates", {}).get("require_sanity", True))
    table = Table(title="Gate Status")
    table.add_column("Gate", style="cyan")
    table.add_column("Status")
    table.add_column("Required", justify="center")
    table.add_row("baseline", _color_status(result["baseline"]), "yes")
    table.add_row("sanity", _color_status(result["sanity"]), "yes" if require_sanity else "no")
    table.add_row("phase_gate", _color_status(result["phase_gate"]), "yes" if result["phase_required"] else "no")

    console.print(table)
    console.print(Panel.fit(f"NEXT ACTION: {result['next_action']}", title="Suggestion"))


@app.command("status")
def status_cmd() -> None:
    root = Path.cwd()
    _assert_initialized(root)
    state = load_state(root)

    current_run_id = state.get("current_run_id")
    if not current_run_id:
        console.print(
            Panel.fit(
                "No active run. Start one with: celeste-loop task start <TASK_ID> --prev <PREV_TASK_ID>",
                title="Celeste Loop Status",
            )
        )
        return

    run_id, run_data = current_run(state)
    config = _load_config_or_error(root)
    gate = gatekeeper.evaluate_gates(root, run_data, config)

    def _latest_tier(tier: str) -> str:
        entries = run_data.get("tests", {}).get(tier, [])
        if not entries:
            return "not_run"
        latest = entries[-1]
        code = latest.get("exit_code")
        return f"exit_code={code} ({latest.get('timestamp', 'unknown')})"

    lines = [
        f"run_id: {run_id}",
        f"task_id: {run_data.get('task_id')}",
        f"prev_task_id: {run_data.get('prev_task_id')}",
        f"baseline: {_latest_tier('baseline')}",
        f"sanity: {_latest_tier('sanity')}",
        f"gate: {_latest_tier('gate')}",
        f"next_action: {gate.get('next_action')}",
    ]
    console.print(Panel("\n".join(lines), title="Celeste Loop Status"))


@app.command("recover")
def recover_cmd(
    run_id: Optional[str] = typer.Option(None, "--run-id", help="Set this run id as active after recovery"),
    clear_active: bool = typer.Option(False, "--clear-active", help="Clear active run id after recovery"),
) -> None:
    root = Path.cwd()
    _assert_initialized(root)
    if run_id and clear_active:
        raise typer.BadParameter("Use either --run-id or --clear-active, not both.")

    try:
        repaired = recover_state(root=root, run_id=run_id, clear_active=clear_active)
    except ValueError as exc:
        raise typer.BadParameter(f"{exc} Run: celeste-loop status or inspect .celeste-loop/runs") from exc

    save_state(repaired, root)
    active = repaired.get("current_run_id")
    run_count = len((repaired.get("runs") or {}))
    if active:
        console.print(f"Recovered state.json. Active run set to: {active} (runs indexed: {run_count})")
    else:
        console.print(f"Recovered state.json. Active run cleared (runs indexed: {run_count})")


@app.command("close")
def close_cmd(
    override: bool = typer.Option(False, "--override", help="Bypass unsatisfied gates"),
    reason: Optional[str] = typer.Option(None, "--reason", help="Reason for override"),
) -> None:
    root = Path.cwd()
    _assert_initialized(root)
    state = load_state(root)
    run_id, run_data = current_run(state)
    config = _load_config_or_error(root)
    run_dir = _run_dir(root, run_id)

    status = gatekeeper.evaluate_gates(root, run_data, config)
    if not status["close_ready"]:
        if not override:
            raise typer.BadParameter(
                "Required gates are not satisfied. Use --override --reason <text> to force close."
            )
        if not reason or not reason.strip():
            raise typer.BadParameter("Override requires --reason.")

    report_path = run_dir / "RUN_REPORT.md"
    report_lines = [
        "# Run Report",
        "",
        f"- run_id: {run_id}",
        f"- task_id: {run_data.get('task_id')}",
        f"- prev_task_id: {run_data.get('prev_task_id')}",
        f"- started_at: {run_data.get('started_at')}",
        f"- closed_at: {now_iso()}",
        f"- baseline: {status['baseline']}",
        f"- sanity: {status['sanity']}",
        f"- phase_gate: {status['phase_gate']}",
        f"- phase_required: {status['phase_required']}",
    ]
    if override:
        report_lines.append(f"- override: true")
        report_lines.append(f"- override_reason: {reason}")
    else:
        report_lines.append("- override: false")

    report_lines.extend(
        [
            "",
            "## Changed Files",
            "",
        ]
    )
    changed = status.get("changed_files", [])
    if changed:
        report_lines.extend([f"- {item}" for item in changed])
    else:
        report_lines.append("- (none)")

    report_path.write_text("\n".join(report_lines) + "\n", encoding="utf-8")

    run_data["closed_at"] = now_iso()
    run_data["closed"] = True
    run_data["override"] = bool(override)
    if override:
        run_data["override_reason"] = reason
    state["current_run_id"] = run_id
    save_state(state, root)

    console.print(f"Wrote run report: {report_path}")


if __name__ == "__main__":
    app()
