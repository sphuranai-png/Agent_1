#!/usr/bin/env bash
set -euo pipefail

TASK_ID="${1:-M2-smoke}"
PREV_TASK_ID="${2:-M1}"

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

PYTHON_BIN="${PYTHON_BIN:-python3}"
CLI_BIN="${CLI_BIN:-celeste-loop}"

echo "[M2 smoke] Installing project in editable mode..."
"$PYTHON_BIN" -m pip install -e .

echo "[M2 smoke] Running init..."
"$CLI_BIN" init

echo "[M2 smoke] Starting task run..."
"$CLI_BIN" task start "$TASK_ID" --prev "$PREV_TASK_ID"

echo "[M2 smoke] Rendering implementation prompt..."
"$CLI_BIN" plan

echo "[M2 smoke] Rendering sanity + triage prompts..."
"$CLI_BIN" plan sanity
"$CLI_BIN" plan triage

echo "[M2 smoke] Setting baseline test command to echo ok..."
"$PYTHON_BIN" -c "import yaml, pathlib; p=pathlib.Path('.celeste-loop/config.yaml'); d=yaml.safe_load(p.read_text(encoding='utf-8')) or {}; d.setdefault('tests', {})['baseline']=['echo ok']; p.write_text(yaml.safe_dump(d, sort_keys=False), encoding='utf-8')"

echo "[M2 smoke] Running baseline tier..."
"$CLI_BIN" test baseline

echo "[M2 smoke] Checking gate status..."
"$CLI_BIN" gate status

echo "[M2 smoke] Completed successfully."
