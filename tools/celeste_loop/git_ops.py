from __future__ import annotations

import subprocess
from pathlib import Path


def _git(repo_root: Path, *args: str) -> tuple[int, str]:
    proc = subprocess.run(
        ["git", *args],
        cwd=repo_root,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    return proc.returncode, (proc.stdout or proc.stderr).strip()


def current_branch(repo_root: Path) -> str:
    code, out = _git(repo_root, "rev-parse", "--abbrev-ref", "HEAD")
    return out if code == 0 else "(unknown)"


def head_commit(repo_root: Path) -> str:
    code, out = _git(repo_root, "rev-parse", "HEAD")
    return out if code == 0 else "(unknown)"


def changed_files(repo_root: Path) -> list[str]:
    code, out = _git(repo_root, "diff", "--name-only", "HEAD")
    if code != 0:
        return []
    return [line.strip().replace("\\", "/") for line in out.splitlines() if line.strip()]


def diff_excerpt(repo_root: Path, max_lines: int = 900) -> str:
    code, out = _git(repo_root, "diff", "HEAD")
    if code != 0:
        return "(diff unavailable)"
    lines = out.splitlines()
    if len(lines) <= max_lines:
        return out or "(no diff)"
    clipped = "\n".join(lines[:max_lines])
    return f"{clipped}\n\n... [truncated {len(lines) - max_lines} lines]"
