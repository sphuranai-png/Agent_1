from __future__ import annotations

from pathlib import Path
from typing import Any

from . import git_ops
from .util import ensure_dir, ts_compact


def _tail_lines(path: Path, max_lines: int) -> str:
    if not path.exists():
        return "(missing log)"
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    if len(lines) <= max_lines:
        return "\n".join(lines)
    return "\n".join(lines[-max_lines:])


def _latest_tests(run_data: dict[str, Any]) -> dict[str, dict[str, Any]]:
    tests = run_data.get("tests", {})
    latest: dict[str, dict[str, Any]] = {}
    for tier in ("baseline", "sanity", "gate"):
        entries = tests.get(tier, [])
        if entries:
            latest[tier] = entries[-1]
    return latest


def create_review_bundle(
    root: Path,
    run_id: str,
    run_dir: Path,
    run_data: dict[str, Any],
    config: dict[str, Any],
) -> Path:
    stamp = ts_compact()
    bundle_dir = ensure_dir(run_dir / "bundles" / f"review_{stamp}")
    out_path = bundle_dir / "BUNDLE_REVIEW.md"

    max_diff_lines = int(config.get("bundle", {}).get("diff_max_lines", 900))
    log_excerpt_lines = int(config.get("bundle", {}).get("log_excerpt_lines", 80))

    changed = git_ops.changed_files(root)
    diff = git_ops.diff_excerpt(root, max_lines=max_diff_lines)
    latest = _latest_tests(run_data)

    test_summary_lines: list[str] = []
    log_sections: list[str] = []
    for tier in ("baseline", "sanity", "gate"):
        info = latest.get(tier)
        if not info:
            test_summary_lines.append(f"- {tier}: not run")
            continue
        test_summary_lines.append(
            f"- {tier}: exit_code={info.get('exit_code')} duration={info.get('duration_sec')}s"
        )
        log_path = Path(info.get("log_path", ""))
        excerpt = _tail_lines(log_path, log_excerpt_lines)
        log_sections.append(
            f"## Log excerpt: {tier}\n\n````text\n{excerpt}\n````\n"
        )

    changed_section = "\n".join(f"- {p}" for p in changed) if changed else "- (none)"

    body = (
        f"# Review Bundle\n\n"
        f"- run_id: {run_id}\n"
        f"- task_id: {run_data.get('task_id')}\n"
        f"- prev_task_id: {run_data.get('prev_task_id')}\n\n"
        f"## Changed Files\n\n{changed_section}\n\n"
        f"## Latest Test Summary\n\n"
        + "\n".join(test_summary_lines)
        + "\n\n## Diff Excerpt\n\n````diff\n"
        + diff
        + "\n````\n\n"
        + "\n".join(log_sections)
    )

    out_path.write_text(body, encoding="utf-8")
    return out_path
