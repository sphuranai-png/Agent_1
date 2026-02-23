param(
    [string]$TaskId = "M2-smoke",
    [string]$PrevTaskId = "M1",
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

Write-Host "[M2 smoke] Installing project in editable mode..."
& $python -m pip install -e . | Out-Host

if (-not (Test-Path $cli)) {
    throw "celeste-loop executable not found at: $cli"
}

if ($Reinit -and (Test-Path ".celeste-loop")) {
    Write-Host "[M2 smoke] Removing existing .celeste-loop for clean run..."
    Remove-Item -Recurse -Force ".celeste-loop"
}

Write-Host "[M2 smoke] Running init..."
& $cli init | Out-Host

Write-Host "[M2 smoke] Starting task run..."
& $cli task start $TaskId --prev $PrevTaskId | Out-Host

Write-Host "[M2 smoke] Rendering implementation prompt..."
& $cli plan | Out-Host

Write-Host "[M2 smoke] Rendering sanity + triage prompts..."
& $cli plan sanity | Out-Host
& $cli plan triage | Out-Host

Write-Host "[M2 smoke] Setting baseline test command to echo ok..."
& $python -c "import yaml, pathlib; p=pathlib.Path('.celeste-loop/config.yaml'); d=yaml.safe_load(p.read_text(encoding='utf-8')) or {}; d.setdefault('tests', {})['baseline']=['echo ok']; p.write_text(yaml.safe_dump(d, sort_keys=False), encoding='utf-8')" | Out-Host

Write-Host "[M2 smoke] Running baseline tier..."
& $cli test baseline | Out-Host

Write-Host "[M2 smoke] Checking gate status..."
& $cli gate status | Out-Host

Write-Host "[M2 smoke] Completed successfully."
