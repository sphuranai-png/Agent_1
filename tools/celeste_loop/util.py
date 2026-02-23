from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def ts_compact() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def safe_task_id(task_id: str) -> str:
    safe = task_id.strip().replace("\\", "-").replace("/", "-").replace(" ", "-")
    return safe or "unknown"


def repo_root() -> Path:
    return Path.cwd()


def runtime_root(root: Path | None = None) -> Path:
    base = root or repo_root()
    return base / ".celeste-loop"


def ensure_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


def read_json(path: Path, default: dict[str, Any]) -> dict[str, Any]:
    if not path.exists():
        return default
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        return default
    return data


def write_json(path: Path, data: dict[str, Any]) -> None:
    ensure_dir(path.parent)
    payload = json.dumps(data, indent=2, sort_keys=True)
    tmp_path = path.with_suffix(f"{path.suffix}.tmp")
    with tmp_path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(payload)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp_path, path)
