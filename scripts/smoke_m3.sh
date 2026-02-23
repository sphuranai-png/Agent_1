#!/usr/bin/env bash
set -euo pipefail

TASK_ID="${1:-M3-smoke}"
PREV_TASK_ID="${2:-M2}"

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

PYTHON_BIN="${PYTHON_BIN:-python3}"
CLI_BIN="${CLI_BIN:-celeste-loop}"

echo "[M3 smoke] Installing project in editable mode..."
"$PYTHON_BIN" -m pip install -e .

echo "[M3 smoke] Initializing runtime workspace..."
"$CLI_BIN" init

echo "[M3 smoke] Configuring test tiers to echo commands..."
"$PYTHON_BIN" -c "import yaml, pathlib; p=pathlib.Path('.celeste-loop/config.yaml'); d=yaml.safe_load(p.read_text(encoding='utf-8')) or {}; t=d.setdefault('tests', {}); t['baseline']=['echo baseline ok']; t['sanity']=['echo sanity ok']; t['gate']=['echo gate ok']; p.write_text(yaml.safe_dump(d, sort_keys=False), encoding='utf-8')"

echo "[M3 smoke] Starting task run..."
"$CLI_BIN" task start "$TASK_ID" --prev "$PREV_TASK_ID"

echo "[M3 smoke] Rendering implementation prompt..."
"$CLI_BIN" plan

echo "[M3 smoke] Running baseline + sanity tiers..."
"$CLI_BIN" test baseline
"$CLI_BIN" test sanity

echo "[M3 smoke] Building review bundle and prompt..."
"$CLI_BIN" bundle review

echo "[M3 smoke] Capturing reviewer note..."
printf "M3 smoke reviewer note\n" | "$CLI_BIN" note review --stdin

echo "[M3 smoke] Evaluating gate status..."
"$CLI_BIN" gate status

echo "[M3 smoke] Closing run..."
"$CLI_BIN" close

echo "[M3 smoke] Completed successfully."
