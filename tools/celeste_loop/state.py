from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .contracts import SCHEMA_VERSION
from .util import now_iso, read_json, runtime_root, write_json


def _default_backlog() -> dict[str, Any]:
    return {"path": None, "cursor": None, "tasks": []}


def _default_active_task() -> dict[str, Any]:
    return {"id": None, "prev_id": None, "status": None}


def _default_loop1() -> dict[str, Any]:
    return {"planning_report_path": None, "scoping_prompt_path": None, "completed_at": None}


def _default_loop2() -> dict[str, Any]:
    return {"prompt_queue": [], "prompt_queue_path": None, "promptbuilder_prompt_path": None, "completed_at": None}


def _default_loop3() -> dict[str, Any]:
    return {"current_prompt_id": None, "runs": []}


def _default_loop4() -> dict[str, Any]:
    return {"decisions": []}


DEFAULT_STATE: dict[str, Any] = {
    "schema_version": SCHEMA_VERSION,
    "current_run_id": None,
    "backlog": _default_backlog(),
    "active_task": _default_active_task(),
    "chunks": [],
    "loop1": _default_loop1(),
    "loop2": _default_loop2(),
    "loop3": _default_loop3(),
    "loop4": _default_loop4(),
    "runs": {},
}


def state_path(root: Path | None = None) -> Path:
    return runtime_root(root) / "state.json"


def load_state(root: Path | None = None) -> dict[str, Any]:
    state = read_json(state_path(root), DEFAULT_STATE.copy())
    state.setdefault("schema_version", SCHEMA_VERSION)
    state.setdefault("current_run_id", None)
    state.setdefault("backlog", _default_backlog())
    state.setdefault("active_task", _default_active_task())
    state.setdefault("chunks", [])
    state.setdefault("loop1", _default_loop1())
    state.setdefault("loop2", _default_loop2())
    state.setdefault("loop3", _default_loop3())
    state.setdefault("loop4", _default_loop4())
    state.setdefault("runs", {})
    # Ensure nested keys exist for loop dicts
    for key, fn in (
        ("backlog", _default_backlog),
        ("active_task", _default_active_task),
        ("loop1", _default_loop1),
        ("loop2", _default_loop2),
        ("loop3", _default_loop3),
        ("loop4", _default_loop4),
    ):
        base = fn()
        for subkey, subval in base.items():
            state[key].setdefault(subkey, subval)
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
        "backlog": raw_state.get("backlog", _default_backlog()),
        "active_task": raw_state.get("active_task", _default_active_task()),
        "chunks": raw_state.get("chunks", []),
        "loop1": raw_state.get("loop1", _default_loop1()),
        "loop2": raw_state.get("loop2", _default_loop2()),
        "loop3": raw_state.get("loop3", _default_loop3()),
        "loop4": raw_state.get("loop4", _default_loop4()),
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
    # Update active_task
    state["active_task"]["id"] = task_id
    state["active_task"]["prev_id"] = prev_task_id
    state["active_task"]["status"] = "started"
    # Reset loop artifacts for new task
    state["chunks"] = []
    state["loop1"] = _default_loop1()
    state["loop2"] = _default_loop2()
    state["loop3"] = _default_loop3()
    state["loop4"] = _default_loop4()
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
        "prompt_runs": [],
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


# ── Backlog helpers ──────────────────────────────────────────────────────────

def set_backlog_path(state: dict[str, Any], path: str) -> None:
    state["backlog"]["path"] = path


def get_backlog_tasks(state: dict[str, Any]) -> list[dict[str, Any]]:
    return list(state.get("backlog", {}).get("tasks", []))


# ── Chunk helpers ─────────────────────────────────────────────────────────────

def upsert_chunk(state: dict[str, Any], chunk_id: str, title: str, scope: str, dependencies: list[str]) -> None:
    chunks: list[dict[str, Any]] = state.setdefault("chunks", [])
    for chunk in chunks:
        if chunk.get("chunk_id") == chunk_id:
            chunk.update({"title": title, "scope": scope, "dependencies": dependencies})
            return
    chunks.append(
        {
            "chunk_id": chunk_id,
            "title": title,
            "scope": scope,
            "dependencies": dependencies,
            "status": "pending",
        }
    )


# ── Loop 2 helpers ────────────────────────────────────────────────────────────

def enqueue_prompt(state: dict[str, Any], prompt_id: str, chunk_id: str, sequence: int, path: str) -> None:
    queue: list[dict[str, Any]] = state["loop2"].setdefault("prompt_queue", [])
    queue.append(
        {
            "id": prompt_id,
            "chunk_id": chunk_id,
            "sequence": sequence,
            "status": "pending",
            "path": path,
            "created_at": now_iso(),
        }
    )


def next_pending_prompt(state: dict[str, Any]) -> dict[str, Any] | None:
    queue: list[dict[str, Any]] = state.get("loop2", {}).get("prompt_queue", [])
    sorted_queue = sorted(queue, key=lambda p: p.get("sequence", 0))
    for item in sorted_queue:
        if item.get("status") == "pending":
            return item
    return None


def mark_prompt_implemented(state: dict[str, Any], prompt_id: str) -> bool:
    queue: list[dict[str, Any]] = state.get("loop2", {}).get("prompt_queue", [])
    for item in queue:
        if item.get("id") == prompt_id:
            item["status"] = "implemented"
            item["implemented_at"] = now_iso()
            return True
    return False


# ── Loop 3 helpers ────────────────────────────────────────────────────────────

def add_loop3_run(state: dict[str, Any], prompt_id: str, run_id: str) -> dict[str, Any]:
    run_record: dict[str, Any] = {
        "prompt_id": prompt_id,
        "run_id": run_id,
        "started_at": now_iso(),
        "completed_at": None,
        "log_paths": [],
        "diff_path": None,
        "result_summary": None,
        "tests": {
            "baseline": [],
            "sanity": [],
            "gate": [],
        },
    }
    state["loop3"].setdefault("runs", []).append(run_record)
    state["loop3"]["current_prompt_id"] = prompt_id
    return run_record


def attach_test_result_to_current_prompt_run(
    state: dict[str, Any],
    tier: str,
    result_path: str,
    log_path: str,
    exit_code: int,
    duration_sec: float,
    timestamp: str,
) -> None:
    current_prompt_id = state.get("loop3", {}).get("current_prompt_id")
    if not current_prompt_id:
        return

    loop3_runs: list[dict[str, Any]] = state.get("loop3", {}).get("runs", [])
    target_run: dict[str, Any] | None = None
    for run_record in reversed(loop3_runs):
        if run_record.get("prompt_id") == current_prompt_id:
            target_run = run_record
            break

    if not target_run:
        return

    tests = target_run.setdefault("tests", {}).setdefault(tier, [])
    tests.append(
        {
            "timestamp": timestamp,
            "result_path": result_path,
            "log_path": log_path,
            "exit_code": exit_code,
            "duration_sec": round(duration_sec, 3),
        }
    )
    target_run.setdefault("log_paths", []).append(log_path)
    target_run["result_summary"] = {
        "latest_tier": tier,
        "latest_exit_code": exit_code,
        "updated_at": timestamp,
    }


# ── Loop 4 helpers ────────────────────────────────────────────────────────────

def add_loop4_decision(
    state: dict[str, Any],
    routing: str,
    reasons: str,
    required_actions: str,
    note_path: str,
) -> None:
    state["loop4"].setdefault("decisions", []).append(
        {
            "timestamp": now_iso(),
            "routing": routing,  # loop1 | loop2 | loop3 | human | green
            "reasons": reasons,
            "required_actions": required_actions,
            "note_path": note_path,
        }
    )


def latest_loop4_decision(state: dict[str, Any]) -> dict[str, Any] | None:
    decisions = state.get("loop4", {}).get("decisions", [])
    if not decisions:
        return None
    return decisions[-1]
