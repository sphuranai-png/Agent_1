from __future__ import annotations

from pathlib import Path
from typing import Any

from .contracts import SCHEMA_VERSION
from . import git_ops


def _latest_exit(run_data: dict[str, Any], tier: str) -> int | None:
    entries = run_data.get("tests", {}).get(tier, [])
    if not entries:
        return None
    return entries[-1].get("exit_code")


def evaluate_gates(root: Path, run_data: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
    gates_cfg = config.get("gates", {})
    require_sanity = bool(gates_cfg.get("require_sanity", True))
    prefixes = [str(p).replace("\\", "/") for p in gates_cfg.get("phase_prefixes", [])]

    changed = git_ops.changed_files(root)
    phase_required = any(
        changed_path.startswith(prefix)
        for changed_path in changed
        for prefix in prefixes
    )

    baseline_exit = _latest_exit(run_data, "baseline")
    sanity_exit = _latest_exit(run_data, "sanity")
    gate_exit = _latest_exit(run_data, "gate")

    baseline_status = "not_run" if baseline_exit is None else ("green" if baseline_exit == 0 else "red")
    sanity_status = "not_required"
    if require_sanity:
        sanity_status = "not_run" if sanity_exit is None else ("green" if sanity_exit == 0 else "red")

    phase_status = "not_required"
    if phase_required:
        phase_status = "not_run" if gate_exit is None else ("green" if gate_exit == 0 else "red")

    if baseline_status != "green":
        next_action = "Run: celeste-loop test baseline"
    elif require_sanity and sanity_status != "green":
        next_action = "Run: celeste-loop test sanity"
    elif phase_required and phase_status != "green":
        next_action = "Run: celeste-loop test gate"
    else:
        next_action = "Run: celeste-loop loop4 review (or close if loop4 greenlighted)"

    close_ready = baseline_status == "green"
    if require_sanity:
        close_ready = close_ready and sanity_status == "green"
    if phase_required:
        close_ready = close_ready and phase_status == "green"

    return {
        "schema_version": SCHEMA_VERSION,
        "baseline": baseline_status,
        "sanity": sanity_status,
        "phase_gate": phase_status,
        "phase_required": phase_required,
        "phase_prefixes": prefixes,
        "changed_files": changed,
        "next_action": next_action,
        "close_ready": close_ready,
    }


def check_loop4_greenlit(state: dict[str, Any]) -> bool:
    """Return True if the latest Loop 4 decision was 'green'."""
    decisions = state.get("loop4", {}).get("decisions", [])
    if not decisions:
        return False
    return decisions[-1].get("routing") == "green"
