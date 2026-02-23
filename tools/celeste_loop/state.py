from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .contracts import SCHEMA_VERSION
from .util import now_iso, read_json, runtime_root, write_json


DEFAULT_STATE: dict[str, Any] = {
    "schema_version": SCHEMA_VERSION,
    "current_run_id": None,
    "runs": {},
}


def state_path(root: Path | None = None) -> Path:
    return runtime_root(root) / "state.json"


def load_state(root: Path | None = None) -> dict[str, Any]:
    state = read_json(state_path(root), DEFAULT_STATE.copy())
    state.setdefault("schema_version", SCHEMA_VERSION)
    state.setdefault("current_run_id", None)
    state.setdefault("runs", {})
    return state


def _derive_task_id_from_run_id(run_id: str) -> str:
    marker = "_task-"
    if marker in run_id:
        return run_id.split(marker, maxsplit=1)[1]
    return "unknown"


def _discover_run_ids(root: Path | None = None) -> list[str]:
    runs_dir = runtime_root(root) / "runs"
    if not runs_dir.exists():
        return []
    run_ids = [item.name for item in runs_dir.iterdir() if item.is_dir()]
    run_ids.sort()
    return run_ids


def recover_state(root: Path | None = None, run_id: str | None = None, clear_active: bool = False) -> dict[str, Any]:
    path = state_path(root)
    raw_state: dict[str, Any] = {}
    if path.exists():
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                raw_state = loaded
        except (json.JSONDecodeError, OSError):
            raw_state = {}

    repaired_runs: dict[str, Any] = {}
    source_runs = raw_state.get("runs", {}) if isinstance(raw_state.get("runs"), dict) else {}
    for key, value in source_runs.items():
        if isinstance(key, str) and isinstance(value, dict):
            repaired_runs[key] = value

    discovered_run_ids = _discover_run_ids(root)
    for discovered in discovered_run_ids:
        if discovered not in repaired_runs:
            repaired_runs[discovered] = {
                "task_id": _derive_task_id_from_run_id(discovered),
                "prev_task_id": "",
                "started_at": None,
                "tests": {
                    "baseline": [],
                    "sanity": [],
                    "gate": [],
                },
                "notes": [],
                "recovered": True,
            }

    current = raw_state.get("current_run_id") if isinstance(raw_state.get("current_run_id"), str) else None
    if clear_active:
        selected_run: str | None = None
    elif run_id:
        if run_id not in repaired_runs:
            raise ValueError(f"Run id '{run_id}' was not found in state or runtime runs directory.")
        selected_run = run_id
    elif current and current in repaired_runs:
        selected_run = current
    elif discovered_run_ids:
        selected_run = discovered_run_ids[-1]
    else:
        selected_run = None

    repaired_state = {
        "schema_version": SCHEMA_VERSION,
        "current_run_id": selected_run,
        "runs": repaired_runs,
    }
    return repaired_state


def save_state(state: dict[str, Any], root: Path | None = None) -> Path:
    path = state_path(root)
    write_json(path, state)
    return path


def ensure_default_state(root: Path | None = None) -> Path:
    path = state_path(root)
    if path.exists():
        return path
    return save_state(DEFAULT_STATE.copy(), root)


def start_run(state: dict[str, Any], run_id: str, task_id: str, prev_task_id: str) -> None:
    state["current_run_id"] = run_id
    runs = state.setdefault("runs", {})
    runs[run_id] = {
        "task_id": task_id,
        "prev_task_id": prev_task_id,
        "started_at": now_iso(),
        "tests": {
            "baseline": [],
            "sanity": [],
            "gate": [],
        },
        "notes": [],
    }


def current_run(state: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    run_id = state.get("current_run_id")
    if not run_id:
        raise ValueError("No active run. Use 'celeste-loop task start <TASK_ID> --prev <PREV_TASK_ID>'.")
    run_data = (state.get("runs") or {}).get(run_id)
    if not run_data:
        raise ValueError(f"Active run '{run_id}' is missing from state.")
    return run_id, run_data


def add_test_result(
    run_data: dict[str, Any],
    tier: str,
    result_path: str,
    log_path: str,
    exit_code: int,
    duration_sec: float,
    commands: list[str],
    timestamp: str,
) -> None:
    tests = run_data.setdefault("tests", {}).setdefault(tier, [])
    tests.append(
        {
            "timestamp": timestamp,
            "result_path": result_path,
            "log_path": log_path,
            "exit_code": exit_code,
            "duration_sec": round(duration_sec, 3),
            "commands": commands,
        }
    )
