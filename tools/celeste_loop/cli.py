from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from . import bundle, gatekeeper, git_ops, prompts, runner
from .config import ensure_default_config, load_config
from .state import (
    add_loop3_run,
    add_loop4_decision,
    add_test_result,
    attach_test_result_to_current_prompt_run,
    current_run,
    ensure_default_state,
    enqueue_prompt,
    get_backlog_tasks,
    latest_loop4_decision,
    load_state,
    mark_prompt_implemented,
    next_pending_prompt,
    recover_state,
    save_state,
    set_backlog_path,
    start_run,
    upsert_chunk,
)
from .util import ensure_dir, now_iso, runtime_root, safe_task_id, ts_compact

# â”€â”€ App + sub-typers â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

app = typer.Typer(help="Celeste Loop: 4-loop human-in-the-loop relay orchestrator")

backlog_app = typer.Typer(help="Backlog / task selection commands")
task_app = typer.Typer(help="Task lifecycle commands")
loop1_app = typer.Typer(help="Loop 1: Scoper/Chunker commands")
loop2_app = typer.Typer(help="Loop 2: Prompt Builder commands")
loop3_app = typer.Typer(help="Loop 3: Execution tracking commands")
loop4_app = typer.Typer(help="Loop 4: Auditor/Verifier/Router commands")
note_app = typer.Typer(help="Note capture commands")
route_app = typer.Typer(help="Routing status commands")
bundle_app = typer.Typer(help="Bundle generation commands")
gate_app = typer.Typer(help="Gate evaluation commands")
plan_app = typer.Typer(help="Prompt rendering commands (legacy)", invoke_without_command=True)

app.add_typer(backlog_app, name="backlog")
app.add_typer(task_app, name="task")
app.add_typer(loop1_app, name="loop1")
app.add_typer(loop2_app, name="loop2")
app.add_typer(loop3_app, name="loop3")
app.add_typer(loop4_app, name="loop4")
app.add_typer(note_app, name="note")
app.add_typer(route_app, name="route")
app.add_typer(bundle_app, name="bundle")
app.add_typer(gate_app, name="gate")
app.add_typer(plan_app, name="plan")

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
            {"label": "celeste: loop1 scope", "type": "shell", "command": "celeste-loop loop1 scope"},
            {"label": "celeste: loop2 build-prompts", "type": "shell", "command": "celeste-loop loop2 build-prompts"},
            {"label": "celeste: loop3 next-prompt", "type": "shell", "command": "celeste-loop loop3 next-prompt"},
            {"label": "celeste: loop4 review", "type": "shell", "command": "celeste-loop loop4 review"},
            {"label": "celeste: plan", "type": "shell", "command": "celeste-loop plan"},
            {"label": "celeste: test baseline", "type": "shell", "command": "celeste-loop test baseline"},
            {"label": "celeste: test sanity", "type": "shell", "command": "celeste-loop test sanity"},
            {"label": "celeste: gate status", "type": "shell", "command": "celeste-loop gate status"},
            {"label": "celeste: bundle run", "type": "shell", "command": "celeste-loop bundle run"},
            {"label": "celeste: bundle review", "type": "shell", "command": "celeste-loop bundle review"},
            {"label": "celeste: route status", "type": "shell", "command": "celeste-loop route status"},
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


def _prompt_context(root: Path, run_id: str, run_data: dict, state: dict | None = None) -> dict:
    ctx: dict = {
        "run_id": run_id,
        "task_id": run_data.get("task_id", ""),
        "prev_task_id": run_data.get("prev_task_id", ""),
        "branch": git_ops.current_branch(root),
        "head_commit": git_ops.head_commit(root),
        "changed_files": git_ops.changed_files(root),
        "timestamp": now_iso(),
    }
    if state:
        ctx["chunks"] = state.get("chunks", [])
        ctx["active_task_status"] = state.get("active_task", {}).get("status", "")
        ctx["loop1_planning_report_path"] = state.get("loop1", {}).get("planning_report_path", "")
        ctx["prompt_queue"] = state.get("loop2", {}).get("prompt_queue", [])
        ctx["backlog_path"] = state.get("backlog", {}).get("path", "")
    return ctx


# â”€â”€ Init â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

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

    # Ensure .gitignore contains .celeste-loop/
    gitignore_path = root / ".gitignore"
    entry = ".celeste-loop/"
    if gitignore_path.exists():
        content = gitignore_path.read_text(encoding="utf-8")
        if entry not in content:
            gitignore_path.write_text(content.rstrip() + f"\n{entry}\n", encoding="utf-8")
            _vprint(f"Appended '{entry}' to .gitignore")
    else:
        gitignore_path.write_text(f"{entry}\n", encoding="utf-8")
        _vprint(f"Created .gitignore with '{entry}'")

    if VERBOSE:
        config_path = rt / "config.yaml"
        prompt_count = len(list((rt / "prompts").glob("*.j2")))
        branch = git_ops.current_branch(root)
        _vprint(f"config path: {config_path}")
        _vprint(f"runtime prompt templates: {prompt_count}")
        _vprint(f"git branch: {branch}")
        _vprint(f"vscode tasks: {tasks_path} ({'created' if created else 'existing'})")

    console.print(f"Initialized runtime workspace at: [cyan]{rt}[/cyan]")
    console.print("Next: [bold]celeste-loop task start <TASK_ID> --prev <PREV_TASK_ID>[/bold]")


# â”€â”€ Backlog commands â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

@backlog_app.command("set")
def backlog_set(
    file: str = typer.Option(..., "--file", help="Path to backlog/roadmap file (e.g. ROADMAP.md)"),
) -> None:
    """Set the backlog pointer to a file (e.g. ROADMAP.md or TODO.md)."""
    root = Path.cwd()
    _assert_initialized(root)
    backlog_path = Path(file)
    if not backlog_path.exists():
        raise typer.BadParameter(f"File not found: {file}. Provide a valid path relative to cwd.")
    state = load_state(root)
    set_backlog_path(state, str(backlog_path))
    save_state(state, root)
    console.print(f"Backlog pointer set to: [cyan]{backlog_path}[/cyan]")


# â”€â”€ Task commands â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

@task_app.command("next")
def task_next() -> None:
    """Show the next task from the backlog pointer or manual task list."""
    root = Path.cwd()
    _assert_initialized(root)
    state = load_state(root)
    backlog = state.get("backlog", {})
    backlog_file = backlog.get("path")
    manual_tasks = get_backlog_tasks(state)

    if backlog_file:
        p = Path(backlog_file)
        if p.exists():
            console.print(Panel(p.read_text(encoding="utf-8")[:2000], title=f"Backlog: {backlog_file}"))
        else:
            console.print(f"[yellow]Backlog file not found: {backlog_file}[/yellow]")
    elif manual_tasks:
        for idx, task in enumerate(manual_tasks, 1):
            console.print(f"  {idx}. {task}")
    else:
        console.print("[yellow]No backlog configured. Use: celeste-loop backlog set --file <path>[/yellow]")
        console.print("Or start a task directly: celeste-loop task start <TASK_ID> --prev <PREV_TASK_ID>")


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
    for rel in ("logs", "results", "bundles", "notes", "prompts"):
        ensure_dir(run_dir / rel)

    console.print(f"Started run: [bold]{run_id}[/bold]")
    console.print(f"Run directory: [cyan]{run_dir}[/cyan]")
    console.print("Next: [bold]celeste-loop loop1 scope[/bold]")


# â”€â”€ Loop 1: Scoper / Chunker â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

@loop1_app.command("scope")
def loop1_scope() -> None:
    """
    Loop 1 â€” Scoper/Chunker: generate planning report and chunk breakdown.

    Writes:
      LOOP1_SCOPING_PROMPT.md   â€“ prompt to paste into the planning LLM
      LOOP1_PLANNING_REPORT.md  â€“ skeleton report (fill in after LLM response)
    """
    root = Path.cwd()
    _assert_initialized(root)
    state = load_state(root)
    run_id, run_data = current_run(state)
    run_dir = _run_dir(root, run_id)

    task_id = run_data.get("task_id", "")

    # Read backlog content if available
    backlog_content = ""
    backlog_path = state.get("backlog", {}).get("path")
    if backlog_path:
        bp = Path(backlog_path)
        if bp.exists():
            backlog_content = bp.read_text(encoding="utf-8")

    ctx = _prompt_context(root, run_id, run_data, state)
    ctx["backlog_content"] = backlog_content[:3000] if backlog_content else "(no backlog content)"

    scoping_prompt_path = run_dir / "LOOP1_SCOPING_PROMPT.md"
    prompts.render_prompt(
        root,
        template_name="loop1_scoping.md.j2",
        output_path=scoping_prompt_path,
        context=ctx,
    )

    # Create a skeleton planning report as the target artifact
    planning_report_path = run_dir / "LOOP1_PLANNING_REPORT.md"
    if not planning_report_path.exists():
        skeleton = (
            f"# Loop 1 Planning Report\n\n"
            f"- task_id: {task_id}\n"
            f"- run_id: {run_id}\n"
            f"- generated_at: {now_iso()}\n\n"
            f"## Summary\n\n"
            f"> TODO: Paste LLM response here from LOOP1_SCOPING_PROMPT.md\n\n"
            f"## Chunks\n\n"
            f"> TODO: List chunks from LLM output, e.g.:\n"
            f"> - chunk-1: Description\n"
            f"> - chunk-2: Description\n\n"
            f"## Sanity Checks\n\n"
            f"> TODO: List prerequisites and risks.\n\n"
            f"## Handoff Notes for Loop 2\n\n"
            f"> TODO: Notes on chunk order, dependencies, constraints.\n"
        )
        planning_report_path.write_text(skeleton, encoding="utf-8")

    # Initialize a placeholder chunk if none exist
    if not state.get("chunks"):
        upsert_chunk(
            state,
            chunk_id=f"chunk-1-{safe_task_id(task_id)}",
            title=f"Implement {task_id}",
            scope="Full task scope â€” refine after completing LOOP1_PLANNING_REPORT.md",
            dependencies=[],
        )

    state["loop1"]["scoping_prompt_path"] = str(scoping_prompt_path)
    state["loop1"]["planning_report_path"] = str(planning_report_path)
    state["active_task"]["status"] = "loop1_scoping"
    save_state(state, root)

    console.print(f"[bold]Loop 1 scoping prompt:[/bold] [cyan]{scoping_prompt_path}[/cyan]")
    console.print(f"[bold]Planning report skeleton:[/bold] [cyan]{planning_report_path}[/cyan]")
    console.print("\n[yellow]Instructions:[/yellow]")
    console.print("  1. Paste LOOP1_SCOPING_PROMPT.md into your planning LLM.")
    console.print("  2. Copy the LLM output into LOOP1_PLANNING_REPORT.md.")
    console.print("  3. Run: [bold]celeste-loop loop2 build-prompts[/bold]")


# â”€â”€ Loop 2: Prompt Builder â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

@loop2_app.command("build-prompts")
def loop2_build_prompts() -> None:
    """
    Loop 2 â€” Prompt Builder: create ordered prompt files from planning report.

    Writes:
      LOOP2_PROMPTBUILDER_PROMPT.md      â€“ prompt for the prompt-builder LLM
      prompts/CHUNK_<n>_<id>.md          â€“ one prompt file per chunk
      PROMPT_QUEUE.md                    â€“ ordered queue index
    """
    root = Path.cwd()
    _assert_initialized(root)
    state = load_state(root)
    run_id, run_data = current_run(state)
    run_dir = _run_dir(root, run_id)

    planning_report_path_str = state.get("loop1", {}).get("planning_report_path")
    if not planning_report_path_str:
        raise typer.BadParameter(
            "Loop 1 planning report not found. Run: celeste-loop loop1 scope first."
        )

    planning_report_path = Path(planning_report_path_str)
    planning_report_content = ""
    if planning_report_path.exists():
        planning_report_content = planning_report_path.read_text(encoding="utf-8")

    chunks = state.get("chunks", [])
    if not chunks:
        raise typer.BadParameter(
            "No chunks defined in state. Run: celeste-loop loop1 scope to initialize chunks."
        )

    ctx = _prompt_context(root, run_id, run_data, state)
    ctx["planning_report_content"] = planning_report_content[:4000] if planning_report_content else "(empty)"

    # Render the prompt-builder planning prompt
    promptbuilder_path = run_dir / "LOOP2_PROMPTBUILDER_PROMPT.md"
    prompts.render_prompt(
        root,
        template_name="loop2_promptbuilder.md.j2",
        output_path=promptbuilder_path,
        context=ctx,
    )

    # Create prompt files for each chunk and build queue
    prompts_dir = ensure_dir(run_dir / "prompts")
    queue_entries: list[str] = []

    # Clear existing queue for this run
    state["loop2"]["prompt_queue"] = []

    for idx, chunk in enumerate(chunks, 1):
        chunk_id = chunk.get("chunk_id", f"chunk-{idx}")
        safe_cid = safe_task_id(chunk_id)
        prompt_filename = f"CHUNK_{idx:02d}_{safe_cid}.md"
        prompt_path = prompts_dir / prompt_filename
        prompt_id = f"p{idx:02d}-{safe_cid}"

        chunk_ctx = dict(ctx)
        chunk_ctx["chunk"] = chunk
        chunk_ctx["chunk_index"] = idx
        chunk_ctx["chunk_total"] = len(chunks)

        prompts.render_prompt(
            root,
            template_name="loop3_execution_handoff.md.j2",
            output_path=prompt_path,
            context=chunk_ctx,
        )

        enqueue_prompt(
            state,
            prompt_id=prompt_id,
            chunk_id=chunk_id,
            sequence=idx,
            path=str(prompt_path),
        )
        queue_entries.append(f"{idx}. [{prompt_id}]({prompt_path.name}) â€” {chunk.get('title', chunk_id)}")

    # Write PROMPT_QUEUE.md index
    queue_index_path = run_dir / "PROMPT_QUEUE.md"
    queue_body = (
        f"# Prompt Queue\n\n"
        f"- run_id: {run_id}\n"
        f"- task_id: {run_data.get('task_id')}\n"
        f"- generated_at: {now_iso()}\n\n"
        f"## Ordered Prompts\n\n"
        + "\n".join(queue_entries)
        + "\n\n---\n\nRun `celeste-loop loop3 next-prompt` to get the next pending prompt.\n"
    )
    queue_index_path.write_text(queue_body, encoding="utf-8")

    state["loop2"]["prompt_queue_path"] = str(queue_index_path)
    state["loop2"]["promptbuilder_prompt_path"] = str(promptbuilder_path)
    state["loop2"]["completed_at"] = now_iso()
    state["active_task"]["status"] = "loop2_done"
    save_state(state, root)

    console.print(f"[bold]Prompt builder prompt:[/bold] [cyan]{promptbuilder_path}[/cyan]")
    console.print(f"[bold]Prompt queue index:[/bold] [cyan]{queue_index_path}[/cyan]")
    console.print(f"Created [bold]{len(chunks)}[/bold] prompt file(s) in: [cyan]{prompts_dir}[/cyan]")
    console.print("\nNext: [bold]celeste-loop loop3 next-prompt[/bold]")


# â”€â”€ Loop 3: Execution Tracking â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

@loop3_app.command("next-prompt")
def loop3_next_prompt() -> None:
    """Loop 3 â€” print the path of the next pending prompt in the queue."""
    root = Path.cwd()
    _assert_initialized(root)
    state = load_state(root)
    _, _ = current_run(state)

    item = next_pending_prompt(state)
    if not item:
        console.print("[green]All prompts are implemented.[/green] Run: celeste-loop loop4 review")
        return

    prompt_path = item.get("path", "")
    console.print(f"[bold]Next prompt:[/bold] ({item.get('id')}, seq={item.get('sequence')})")
    console.print(f"  [cyan]{prompt_path}[/cyan]")
    console.print(
        f"\nAfter implementing, run: "
        f"[bold]celeste-loop loop3 mark-implemented --prompt-id {item.get('id')}[/bold]"
    )


@loop3_app.command("mark-implemented")
def loop3_mark_implemented(
    prompt_id: str = typer.Option(..., "--prompt-id", help="Prompt id to mark as implemented"),
) -> None:
    """Loop 3 â€” confirm human has applied the code changes for a prompt."""
    root = Path.cwd()
    _assert_initialized(root)
    state = load_state(root)
    run_id, _ = current_run(state)

    ok = mark_prompt_implemented(state, prompt_id)
    if not ok:
        raise typer.BadParameter(
            f"Prompt id '{prompt_id}' not found in queue. "
            "Check: celeste-loop loop3 next-prompt"
        )

    add_loop3_run(state, prompt_id=prompt_id, run_id=run_id)
    state["active_task"]["status"] = "loop3_executing"
    save_state(state, root)

    console.print(f"Marked prompt [bold]{prompt_id}[/bold] as implemented.")
    next_item = next_pending_prompt(state)
    if next_item:
        console.print(f"Next pending prompt: [bold]{next_item.get('id')}[/bold]")
        console.print(f"  [cyan]{next_item.get('path')}[/cyan]")
    else:
        console.print("[green]All prompts implemented.[/green] Next: [bold]celeste-loop loop4 review[/bold]")


# â”€â”€ Loop 4: Auditor / Verifier / Router â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

@loop4_app.command("review")
def loop4_review() -> None:
    """
    Loop 4 â€” Auditor/Verifier/Router: generate review bundle + auditor prompt.

    Writes:
      LOOP4_REVIEW_BUNDLE.md    â€“ evidence package for auditor LLM
      PROMPT_LOOP4_REVIEW.md    â€“ prompt to paste into auditor LLM
    """
    root = Path.cwd()
    _assert_initialized(root)
    state = load_state(root)
    run_id, run_data = current_run(state)
    config = _load_config_or_error(root)
    run_dir = _run_dir(root, run_id)

    bundle_path, prompt_path = bundle.create_loop4_review_bundle(
        root=root,
        run_id=run_id,
        run_dir=run_dir,
        run_data=run_data,
        state=state,
        config=config,
    )

    state["active_task"]["status"] = "loop4_reviewing"
    save_state(state, root)

    console.print(f"[bold]Loop 4 review bundle:[/bold] [cyan]{bundle_path}[/cyan]")
    console.print(f"[bold]Auditor prompt:[/bold] [cyan]{prompt_path}[/cyan]")
    console.print("\n[yellow]Instructions:[/yellow]")
    console.print("  1. Paste PROMPT_LOOP4_REVIEW.md into your auditor LLM.")
    console.print("  2. Paste the response back with: [bold]celeste-loop note loop4 --stdin[/bold]")


# â”€â”€ Note commands â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

@note_app.command("review")
def note_review(stdin: bool = typer.Option(False, "--stdin", help="Read reviewer note from stdin")) -> None:
    """Store a reviewer note (legacy command)."""
    root = Path.cwd()
    _assert_initialized(root)
    if not stdin:
        raise typer.BadParameter(
            "Use --stdin to provide reviewer note content. "
            "Example: echo \"text\" | celeste-loop note review --stdin"
        )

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
        {"timestamp": now_iso(), "path": str(note_path)}
    )
    save_state(state, root)
    console.print(f"Stored reviewer note: [cyan]{note_path}[/cyan]")


@note_app.command("loop4")
def note_loop4(stdin: bool = typer.Option(False, "--stdin", help="Read loop4 output from stdin")) -> None:
    """
    Store loop4 auditor output and extract routing decision.

    The input should contain lines like:
      ROUTING: <loop1|loop2|loop3|human|green>
      REASONS: <text>
      REQUIRED_ACTIONS: <text>
    """
    root = Path.cwd()
    _assert_initialized(root)
    if not stdin:
        raise typer.BadParameter(
            "Use --stdin to provide loop4 content. "
            "Example: echo \"ROUTING: green\\nREASONS: all good\" | celeste-loop note loop4 --stdin"
        )

    content = sys.stdin.read()
    if not content.strip():
        raise typer.BadParameter("No content received on stdin.")

    state = load_state(root)
    run_id, run_data = current_run(state)
    run_dir = _run_dir(root, run_id)
    stamp = ts_compact()
    note_path = run_dir / "notes" / f"loop4_{stamp}.md"
    ensure_dir(note_path.parent)
    note_path.write_text(content, encoding="utf-8")

    run_data.setdefault("notes", []).append(
        {"timestamp": now_iso(), "path": str(note_path), "type": "loop4"}
    )

    # Extract structured routing decision
    routing_match = re.search(r'^ROUTING:\s*(\S+)', content, re.IGNORECASE | re.MULTILINE)
    reasons_match = re.search(
        r'^REASONS:\s*(.+?)(?=\nREQUIRED_ACTIONS:|$)', content, re.IGNORECASE | re.MULTILINE | re.DOTALL
    )
    actions_match = re.search(r'^REQUIRED_ACTIONS:\s*(.+)', content, re.IGNORECASE | re.MULTILINE | re.DOTALL)

    routing = routing_match.group(1).strip().lower() if routing_match else "unknown"
    reasons = reasons_match.group(1).strip() if reasons_match else "(not extracted)"
    required_actions = actions_match.group(1).strip() if actions_match else "(not extracted)"

    add_loop4_decision(
        state,
        routing=routing,
        reasons=reasons,
        required_actions=required_actions,
        note_path=str(note_path),
    )

    if routing == "green":
        state["active_task"]["status"] = "loop4_green"
    elif routing in {"loop1", "loop2", "loop3", "human"}:
        state["active_task"]["status"] = f"routed_{routing}"
    else:
        state["active_task"]["status"] = "loop4_unknown"

    save_state(state, root)

    console.print(f"Stored loop4 note: [cyan]{note_path}[/cyan]")
    console.print(f"Extracted routing: [bold]{routing}[/bold]")
    if routing == "green":
        console.print("[green]Loop4 greenlighted![/green] Run: celeste-loop close")
    elif routing != "unknown":
        console.print(f"Routed to: [bold]{routing}[/bold]. Run the appropriate loop command.")
    else:
        console.print("[yellow]Could not extract ROUTING from note. Check format.[/yellow]")


# â”€â”€ Route commands â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

@route_app.command("status")
def route_status() -> None:
    """Show the latest Loop 4 routing decision."""
    root = Path.cwd()
    _assert_initialized(root)
    state = load_state(root)
    _, _ = current_run(state)

    decision = latest_loop4_decision(state)
    active_status = state.get("active_task", {}).get("status", "unknown")

    if not decision:
        console.print(
            Panel.fit(
                f"No Loop 4 decision recorded yet.\n"
                f"Active task status: {active_status}\n\n"
                "Run: celeste-loop loop4 review",
                title="Route Status",
            )
        )
        return

    routing_color = {
        "green": "green",
        "loop1": "cyan",
        "loop2": "cyan",
        "loop3": "cyan",
        "human": "yellow",
    }.get(decision.get("routing", ""), "white")

    lines = [
        f"routing: [{routing_color}]{decision.get('routing')}[/{routing_color}]",
        f"timestamp: {decision.get('timestamp')}",
        f"reasons: {decision.get('reasons', '')}",
        f"required_actions: {decision.get('required_actions', '')}",
        f"note_path: {decision.get('note_path')}",
        "",
        f"active_task_status: {active_status}",
    ]
    console.print(Panel("\n".join(lines), title="Route Status â€” Latest Loop 4 Decision"))


# â”€â”€ Bundle commands â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

@bundle_app.command("review")
def bundle_review() -> None:
    """Generate a review bundle (legacy task-level bundle)."""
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
    console.print(f"Wrote review bundle: [cyan]{out_path}[/cyan]")
    console.print(f"Rendered review prompt: [cyan]{prompt_review_path}[/cyan]")


@bundle_app.command("run")
def bundle_run(
    prompt_id: Optional[str] = typer.Option(
        None, "--prompt-id", help="Specific prompt id to bundle (default: current)"
    ),
) -> None:
    """Bundle diff/logs/context for loop4 review of the current execution."""
    root = Path.cwd()
    _assert_initialized(root)
    state = load_state(root)
    run_id, run_data = current_run(state)
    config = _load_config_or_error(root)
    run_dir = _run_dir(root, run_id)

    out_path = bundle.create_run_bundle(
        root=root,
        run_id=run_id,
        run_dir=run_dir,
        run_data=run_data,
        state=state,
        config=config,
        prompt_id=prompt_id,
    )
    console.print(f"Wrote run bundle: [cyan]{out_path}[/cyan]")
    console.print("Next: [bold]celeste-loop loop4 review[/bold]")


# â”€â”€ Test command â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

@app.command("test")
def test_cmd(tier: str = typer.Argument(..., help="One of: baseline, sanity, gate")) -> None:
    """Run a configured test tier and attach results to the current run."""
    root = Path.cwd()
    _assert_initialized(root)
    tier = tier.lower().strip()
    if tier not in {"baseline", "sanity", "gate"}:
        raise typer.BadParameter("tier must be one of: baseline, sanity, gate. Example: celeste-loop test baseline")

    config = _load_config_or_error(root)
    commands = list(config.get("tests", {}).get(tier, []))
    if not commands:
        raise typer.BadParameter(
            f"No commands configured for tier '{tier}' in .celeste-loop/config.yaml. "
            f"Add tests.{tier} command(s) and retry."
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
        "prompt_id": state.get("loop3", {}).get("current_prompt_id"),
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
    attach_test_result_to_current_prompt_run(
        state,
        tier=tier,
        result_path=str(result_path),
        log_path=str(log_path),
        exit_code=exit_code,
        duration_sec=duration,
        timestamp=now_iso(),
    )
    save_state(state, root)

    status_color = "green" if exit_code == 0 else "red"
    console.print(
        f"Completed tier '[bold]{tier}[/bold]' "
        f"with exit_code=[{status_color}]{exit_code}[/{status_color}]"
    )
    console.print(f"Log: [cyan]{log_path}[/cyan]")
    console.print(f"Result: [cyan]{result_path}[/cyan]")


# â”€â”€ Gate commands â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

@gate_app.command("status")
def gate_status(
    json_output: bool = typer.Option(False, "--json", help="Print machine-readable gate status JSON"),
) -> None:
    """Show current gate pass/fail status."""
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
    loop4_greenlit = gatekeeper.check_loop4_greenlit(state)

    table = Table(title="Gate Status")
    table.add_column("Gate", style="cyan")
    table.add_column("Status")
    table.add_column("Required", justify="center")
    table.add_row("baseline", _color_status(result["baseline"]), "yes")
    table.add_row("sanity", _color_status(result["sanity"]), "yes" if require_sanity else "no")
    table.add_row("phase_gate", _color_status(result["phase_gate"]), "yes" if result["phase_required"] else "no")
    table.add_row(
        "loop4_greenlit",
        "[green]yes[/green]" if loop4_greenlit else "[yellow]no[/yellow]",
        "recommended",
    )

    console.print(table)
    console.print(Panel.fit(f"NEXT ACTION: {result['next_action']}", title="Suggestion"))


# â”€â”€ Status command â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

@app.command("status")
def status_cmd() -> None:
    """Show current loop and run status."""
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
    active_task = state.get("active_task", {})
    decision = latest_loop4_decision(state)

    def _latest_tier(tier: str) -> str:
        entries = run_data.get("tests", {}).get(tier, [])
        if not entries:
            return "not_run"
        latest = entries[-1]
        code = latest.get("exit_code")
        return f"exit_code={code} ({latest.get('timestamp', 'unknown')})"

    queue = state.get("loop2", {}).get("prompt_queue", [])
    pending_count = sum(1 for p in queue if p.get("status") == "pending")
    done_count = sum(1 for p in queue if p.get("status") == "implemented")

    lines = [
        f"run_id: {run_id}",
        f"task_id: {active_task.get('id') or run_data.get('task_id')}",
        f"prev_task_id: {active_task.get('prev_id') or run_data.get('prev_task_id')}",
        f"status: {active_task.get('status', 'unknown')}",
        "",
        f"chunks: {len(state.get('chunks', []))}",
        f"prompt_queue: {done_count} done / {pending_count} pending / {len(queue)} total",
        "",
        f"baseline: {_latest_tier('baseline')}",
        f"sanity: {_latest_tier('sanity')}",
        f"gate: {_latest_tier('gate')}",
        f"next_action: {gate.get('next_action')}",
    ]
    if decision:
        lines.append(f"loop4_routing: {decision.get('routing')}")

    console.print(Panel("\n".join(lines), title="Celeste Loop Status"))


# â”€â”€ Recover command â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

@app.command("recover")
def recover_cmd(
    run_id: Optional[str] = typer.Option(None, "--run-id", help="Set this run id as active after recovery"),
    clear_active: bool = typer.Option(False, "--clear-active", help="Clear active run id after recovery"),
) -> None:
    """Repair and recover state.json from runtime artifacts."""
    root = Path.cwd()
    _assert_initialized(root)
    if run_id and clear_active:
        raise typer.BadParameter("Use either --run-id or --clear-active, not both.")

    try:
        repaired = recover_state(root=root, run_id=run_id, clear_active=clear_active)
    except ValueError as exc:
        raise typer.BadParameter(
            f"{exc} Run: celeste-loop status or inspect .celeste-loop/runs"
        ) from exc

    save_state(repaired, root)
    active = repaired.get("current_run_id")
    run_count = len((repaired.get("runs") or {}))
    if active:
        console.print(f"Recovered state.json. Active run set to: [bold]{active}[/bold] (runs indexed: {run_count})")
    else:
        console.print(f"Recovered state.json. Active run cleared (runs indexed: {run_count})")


# â”€â”€ Close command â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

@app.command("close")
def close_cmd(
    override: bool = typer.Option(False, "--override", help="Bypass unsatisfied gates"),
    reason: Optional[str] = typer.Option(None, "--reason", help="Reason for override"),
    skip_loop4_check: bool = typer.Option(
        False, "--skip-loop4-check", help="Skip loop4 greenlight requirement"
    ),
) -> None:
    """
    Close the active run.

    Requires both gate satisfaction AND Loop 4 greenlight (unless overridden).
    """
    root = Path.cwd()
    _assert_initialized(root)
    state = load_state(root)
    run_id, run_data = current_run(state)
    config = _load_config_or_error(root)
    run_dir = _run_dir(root, run_id)

    gate_status = gatekeeper.evaluate_gates(root, run_data, config)
    loop4_greenlit = gatekeeper.check_loop4_greenlit(state)

    not_ready_reasons: list[str] = []
    if not gate_status["close_ready"]:
        not_ready_reasons.append("gates not satisfied")
    if not loop4_greenlit and not skip_loop4_check:
        not_ready_reasons.append(
            "loop4 has not greenlighted (run loop4 review or use --skip-loop4-check)"
        )

    if not_ready_reasons:
        if not override:
            raise typer.BadParameter(
                f"Cannot close: {'; '.join(not_ready_reasons)}. "
                "Use --override --reason <text> to force close."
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
        f"- baseline: {gate_status['baseline']}",
        f"- sanity: {gate_status['sanity']}",
        f"- phase_gate: {gate_status['phase_gate']}",
        f"- phase_required: {gate_status['phase_required']}",
        f"- loop4_greenlit: {loop4_greenlit}",
    ]
    if override:
        report_lines.append("- override: true")
        report_lines.append(f"- override_reason: {reason}")
    else:
        report_lines.append("- override: false")

    report_lines += ["", "## Changed Files", ""]
    changed = gate_status.get("changed_files", [])
    report_lines.extend([f"- {item}" for item in changed] if changed else ["- (none)"])

    report_lines += ["", "## Loop Artifacts", ""]
    report_lines.append(f"- loop1_planning_report: {state.get('loop1', {}).get('planning_report_path')}")
    report_lines.append(f"- loop2_prompt_queue: {state.get('loop2', {}).get('prompt_queue_path')}")
    report_lines.append(f"- chunks: {len(state.get('chunks', []))}")
    decision = latest_loop4_decision(state)
    if decision:
        report_lines.append(f"- loop4_final_routing: {decision.get('routing')}")

    report_path.write_text("\n".join(report_lines) + "\n", encoding="utf-8")

    run_data["closed_at"] = now_iso()
    run_data["closed"] = True
    run_data["override"] = bool(override)
    if override:
        run_data["override_reason"] = reason
    state["active_task"]["status"] = "closed"
    state["current_run_id"] = run_id
    save_state(state, root)

    console.print(f"Wrote run report: [cyan]{report_path}[/cyan]")
    console.print(f"[green]Run {run_id} closed.[/green]")


# â”€â”€ Legacy plan commands â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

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
    console.print(f"Rendered: [cyan]{out_path}[/cyan]")


@plan_app.command("sanity")
def plan_sanity() -> None:
    """Render sanity test planning prompt (legacy)."""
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
    console.print(f"Rendered: [cyan]{out_path}[/cyan]")


@plan_app.command("triage")
def plan_triage() -> None:
    """Render triage planning prompt (legacy)."""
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
    console.print(f"Rendered: [cyan]{out_path}[/cyan]")


if __name__ == "__main__":
    app()
