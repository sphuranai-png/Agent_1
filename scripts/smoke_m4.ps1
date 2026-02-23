param(
    [string]$TaskId = "M4-smoke",
    [string]$PrevTaskId = "M3",
    [switch]$Reinit
)

$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

$repoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $repoRoot

$python = "C:/Program Files/Python313/python.exe"
$cli = "C:/Users/Prabhash/AppData/Roaming/Python/Python313/Scripts/celeste-loop.exe"

if (-not (Test-Path $python)) {
    throw "Python executable not found at: $python"
}

Write-Host "[M4 smoke] Installing project in editable mode..."
& $python -m pip install -e . | Out-Host

if (-not (Test-Path $cli)) {
    throw "celeste-loop executable not found at: $cli"
}

if ($Reinit -and (Test-Path ".celeste-loop")) {
    Write-Host "[M4 smoke] Removing existing .celeste-loop for clean run..."
    Remove-Item -Recurse -Force ".celeste-loop"
}

Write-Host "[M4 smoke] Running verbose init..."
& $cli -v init | Out-Host

Write-Host "[M4 smoke] Validating status with no active run..."
& $cli status | Out-Host

Write-Host "[M4 smoke] Starting run and validating active status..."
& $cli task start $TaskId --prev $PrevTaskId | Out-Host
& $cli status | Out-Host

Write-Host "[M4 smoke] Checking Rich gate output..."
& $cli gate status | Out-Host

Write-Host "[M4 smoke] Checking JSON gate output and non-pass exit semantics..."
& $cli gate status --json | Out-Host
$gateJsonExit = $LASTEXITCODE
Write-Host "[M4 smoke] gate status --json exit code: $gateJsonExit"
if ($gateJsonExit -eq 0) {
    throw "Expected non-zero exit code for unsatisfied gates in --json mode"
}

Write-Host "[M4 smoke] Verifying generated .vscode/tasks.json..."
& $python -c "import json, pathlib; p=pathlib.Path('.vscode/tasks.json'); assert p.exists(), '.vscode/tasks.json is missing'; d=json.loads(p.read_text(encoding='utf-8')); tasks=d.get('tasks', []); assert isinstance(tasks, list) and len(tasks) >= 8, 'Expected at least 8 tasks'; labels={t.get('label') for t in tasks}; required={'celeste: init','celeste: task start','celeste: plan','celeste: test baseline','celeste: test sanity','celeste: gate status','celeste: bundle review','celeste: close'}; missing=required-labels; assert not missing, f'Missing tasks: {sorted(missing)}'; print('tasks_ok', len(tasks))" | Out-Host

Write-Host "[M4 smoke] Completed successfully."
