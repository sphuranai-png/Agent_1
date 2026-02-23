from __future__ import annotations

from typing import Any

SCHEMA_VERSION = 1

CONFIG_SCHEMA_KEYS = {
    "version",
    "tests",
    "gates",
    "bundle",
}

STATE_SCHEMA_KEYS = {
    "schema_version",
    "current_run_id",
    "backlog",
    "active_task",
    "chunks",
    "loop1",
    "loop2",
    "loop3",
    "loop4",
    "runs",
}

TEST_RESULT_SCHEMA_KEYS = {
    "schema_version",
    "tier",
    "timestamp",
    "exit_code",
    "duration_sec",
    "commands",
    "log_path",
}

GATE_RESULT_SCHEMA_KEYS = {
    "schema_version",
    "baseline",
    "sanity",
    "phase_gate",
    "phase_required",
    "phase_prefixes",
    "changed_files",
    "next_action",
    "close_ready",
}

BUNDLE_REVIEW_SECTION_HEADINGS = [
    "# Review Bundle",
    "## Context",
    "## Changed Files",
    "## Latest Test Summary",
    "## Diff Excerpt",
    "## Log Excerpts",
]

LOOP4_ROUTING_VALUES = {"loop1", "loop2", "loop3", "human", "green"}


def ensure_schema_version(payload: dict[str, Any]) -> dict[str, Any]:
    payload.setdefault("schema_version", SCHEMA_VERSION)
    return payload
