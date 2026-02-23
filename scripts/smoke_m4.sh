#!/usr/bin/env bash
set -euo pipefail

TASK_ID="${1:-M4-smoke}"
PREV_TASK_ID="${2:-M3}"

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

PYTHON_BIN="${PYTHON_BIN:-python3}"
CLI_BIN="${CLI_BIN:-celeste-loop}"

echo "[M4 smoke] Installing project in editable mode..."
"$PYTHON_BIN" -m pip install -e .

echo "[M4 smoke] Running verbose init..."
"$CLI_BIN" -v init

echo "[M4 smoke] Validating status with no active run..."
"$CLI_BIN" status

echo "[M4 smoke] Starting run and validating active status..."
"$CLI_BIN" task start "$TASK_ID" --prev "$PREV_TASK_ID"
"$CLI_BIN" status

echo "[M4 smoke] Checking Rich gate output..."
"$CLI_BIN" gate status

echo "[M4 smoke] Checking JSON gate output and non-pass exit semantics..."
set +e
"$CLI_BIN" gate status --json
gate_json_exit=$?
set -e

echo "[M4 smoke] gate status --json exit code: $gate_json_exit"
if [ "$gate_json_exit" -eq 0 ]; then
  echo "Expected non-zero exit code for unsatisfied gates in --json mode" >&2
  exit 1
fi

echo "[M4 smoke] Verifying generated .vscode/tasks.json..."
"$PYTHON_BIN" -c "import json, pathlib; p=pathlib.Path('.vscode/tasks.json'); assert p.exists(), '.vscode/tasks.json is missing'; d=json.loads(p.read_text(encoding='utf-8')); tasks=d.get('tasks', []); assert isinstance(tasks, list) and len(tasks) >= 8, 'Expected at least 8 tasks'; labels={t.get('label') for t in tasks}; required={'celeste: init','celeste: task start','celeste: plan','celeste: test baseline','celeste: test sanity','celeste: gate status','celeste: bundle review','celeste: close'}; missing=required-labels; assert not missing, f'Missing tasks: {sorted(missing)}'; print('tasks_ok', len(tasks))"

echo "[M4 smoke] Completed successfully."
