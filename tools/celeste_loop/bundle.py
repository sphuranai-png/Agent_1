from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from . import git_ops
from .util import ensure_dir, now_iso, ts_compact

# Patterns for redacting secrets from log/diff content
_SECRET_PATTERNS = [
    re.compile(r'(Authorization:\s*Bearer\s+)\S+', re.IGNORECASE),
    re.compile(r'(api[_-]?key\s*[:=]\s*)["\']?\S+["\']?', re.IGNORECASE),
    re.compile(r'(token\s*[:=]\s*)["\']?\S+["\']?', re.IGNORECASE),
    re.compile(r'(password\s*[:=]\s*)["\']?\S+["\']?', re.IGNORECASE),
    re.compile(r'(secret\s*[:=]\s*)["\']?\S+["\']?', re.IGNORECASE),
]


def _redact_secrets(text: str) -> str:
    for pattern in _SECRET_PATTERNS:
        text = pattern.sub(r'\1[REDACTED]', text)
    return text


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
    diff = _redact_secrets(git_ops.diff_excerpt(root, max_lines=max_diff_lines))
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
        excerpt = _redact_secrets(_tail_lines(log_path, log_excerpt_lines))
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


def create_run_bundle(
    root: Path,
    run_id: str,
    run_dir: Path,
    run_data: dict[str, Any],
    state: dict[str, Any],
    config: dict[str, Any],
    prompt_id: str | None = None,
) -> Path:
    """Bundle artifacts at the prompt-run level for loop4 consumption."""
    stamp = ts_compact()
    current_prompt_id = prompt_id or state.get("loop3", {}).get("current_prompt_id") or "no-prompt"
    bundle_dir = ensure_dir(run_dir / "bundles" / f"run_{current_prompt_id}_{stamp}")
    out_path = bundle_dir / "BUNDLE_RUN.md"

    max_diff_lines = int(config.get("bundle", {}).get("diff_max_lines", 900))
    log_excerpt_lines = int(config.get("bundle", {}).get("log_excerpt_lines", 80))

    changed = git_ops.changed_files(root)
    diff = _redact_secrets(git_ops.diff_excerpt(root, max_lines=max_diff_lines))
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
        excerpt = _redact_secrets(_tail_lines(log_path, log_excerpt_lines))
        log_sections.append(f"## Log excerpt: {tier}\n\n````text\n{excerpt}\n````\n")

    changed_section = "\n".join(f"- {p}" for p in changed) if changed else "- (none)"

    # Include loop1 planning report path if available
    loop1_ref = ""
    loop1_path = state.get("loop1", {}).get("planning_report_path")
    if loop1_path:
        loop1_ref = f"\n- loop1_planning_report: {loop1_path}"

    # Include current prompt path if available
    prompt_ref = ""
    queue: list[dict[str, Any]] = state.get("loop2", {}).get("prompt_queue", [])
    for item in queue:
        if item.get("id") == current_prompt_id:
            prompt_ref = f"\n- prompt_path: {item.get('path')}"
            break

    body = (
        f"# Run Bundle (prompt-level)\n\n"
        f"- run_id: {run_id}\n"
        f"- task_id: {run_data.get('task_id')}\n"
        f"- prompt_id: {current_prompt_id}"
        f"{loop1_ref}{prompt_ref}\n\n"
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


def create_loop4_review_bundle(
    root: Path,
    run_id: str,
    run_dir: Path,
    run_data: dict[str, Any],
    state: dict[str, Any],
    config: dict[str, Any],
) -> tuple[Path, Path]:
    """Create LOOP4_REVIEW_BUNDLE.md and PROMPT_LOOP4_REVIEW.md for the auditor LLM."""
    stamp = ts_compact()
    bundle_dir = ensure_dir(run_dir / "bundles" / f"loop4_review_{stamp}")
    bundle_path = bundle_dir / "LOOP4_REVIEW_BUNDLE.md"
    prompt_path = run_dir / "PROMPT_LOOP4_REVIEW.md"

    max_diff_lines = int(config.get("bundle", {}).get("diff_max_lines", 900))
    log_excerpt_lines = int(config.get("bundle", {}).get("log_excerpt_lines", 80))

    changed = git_ops.changed_files(root)
    diff = _redact_secrets(git_ops.diff_excerpt(root, max_lines=max_diff_lines))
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
        excerpt = _redact_secrets(_tail_lines(log_path, log_excerpt_lines))
        log_sections.append(f"## Log excerpt: {tier}\n\n````text\n{excerpt}\n````\n")

    changed_section = "\n".join(f"- {p}" for p in changed) if changed else "- (none)"

    # Chunk summary
    chunks = state.get("chunks", [])
    chunk_lines = [
        f"- [{c.get('status','?')}] {c.get('chunk_id')}: {c.get('title')}"
        for c in chunks
    ] or ["- (no chunks defined)"]

    # Prompt queue summary
    queue: list[dict[str, Any]] = state.get("loop2", {}).get("prompt_queue", [])
    queue_lines = [
        f"- [{p.get('status','?')}] {p.get('id')} (seq={p.get('sequence')}): {p.get('path','')}"
        for p in sorted(queue, key=lambda x: x.get("sequence", 0))
    ] or ["- (no prompts queued)"]

    # Loop4 decisions history
    decisions = state.get("loop4", {}).get("decisions", [])
    decision_lines = [
        f"- [{d.get('timestamp')}] routing={d.get('routing')} reasons={d.get('reasons')}"
        for d in decisions
    ] or ["- (no previous decisions)"]

    bundle_body = (
        f"# Loop 4 Review Bundle\n\n"
        f"- run_id: {run_id}\n"
        f"- task_id: {run_data.get('task_id')}\n"
        f"- prev_task_id: {run_data.get('prev_task_id')}\n"
        f"- generated_at: {now_iso()}\n\n"
        f"## Active Task Status\n\n"
        f"- status: {state.get('active_task', {}).get('status')}\n\n"
        f"## Chunks\n\n" + "\n".join(chunk_lines) + "\n\n"
        f"## Prompt Queue\n\n" + "\n".join(queue_lines) + "\n\n"
        f"## Previous Loop4 Decisions\n\n" + "\n".join(decision_lines) + "\n\n"
        f"## Changed Files\n\n{changed_section}\n\n"
        f"## Latest Test Summary\n\n" + "\n".join(test_summary_lines) + "\n\n"
        f"## Diff Excerpt\n\n````diff\n" + diff + "\n````\n\n"
        + "\n".join(log_sections)
    )

    bundle_path.write_text(bundle_body, encoding="utf-8")

    prompt_body = (
        f"# Loop 4 — Auditor / Verifier / Router Prompt\n\n"
        f"You are the Auditor (Loop 4). Review the execution evidence below and:\n\n"
        f"1. Identify any gaps, failures, or risks in the implementation.\n"
        f"2. Determine the correct routing decision:\n"
        f"   - `loop1` — planning gaps or scope issues\n"
        f"   - `loop2` — prompt or test gaps, missing coverage\n"
        f"   - `loop3` — implementation not complete, needs another execution pass\n"
        f"   - `human` — needs human decision or clarification\n"
        f"   - `green` — all gates satisfied, task can be closed\n"
        f"3. List required actions for the chosen routing target.\n\n"
        f"## Evidence\n\n"
        f"Bundle location: `{bundle_path}`\n\n"
        f"---\n\n"
        f"Paste your structured decision below in this format:\n\n"
        f"```\n"
        f"ROUTING: <loop1|loop2|loop3|human|green>\n"
        f"REASONS: <concise bullet list of reasons>\n"
        f"REQUIRED_ACTIONS: <what the target loop must do>\n"
        f"```\n"
    )

    prompt_path.write_text(prompt_body, encoding="utf-8")
    return bundle_path, prompt_path
