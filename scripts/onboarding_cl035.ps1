param(
    [string]$Engineer = "non-author-engineer",
    [string]$TaskId = "CL-035-onboarding",
    [string]$PrevTaskId = "M4",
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

if (-not (Test-Path $cli)) {
    throw "celeste-loop executable not found at: $cli"
}

if ($Reinit -and (Test-Path ".celeste-loop")) {
    Write-Host "[CL-035] Removing existing .celeste-loop for clean run..."
    Remove-Item -Recurse -Force ".celeste-loop"
}

Write-Host "[CL-035] Installing project in editable mode..."
& $python -m pip install -e . | Out-Host

Write-Host "[CL-035] Initializing runtime workspace..."
& $cli init | Out-Host

Write-Host "[CL-035] Configuring deterministic baseline/sanity/gate commands..."
& $python -c "import yaml, pathlib; p=pathlib.Path('.celeste-loop/config.yaml'); d=yaml.safe_load(p.read_text(encoding='utf-8')) or {}; t=d.setdefault('tests', {}); t['baseline']=[r'$cli --help']; t['sanity']=[r'$cli status']; t['gate']=[r'$cli gate status --json']; p.write_text(yaml.safe_dump(d, sort_keys=False), encoding='utf-8')" | Out-Host

Write-Host "[CL-035] Starting onboarding run..."
& $cli task start $TaskId --prev $PrevTaskId | Out-Host

Write-Host "[CL-035] Rendering planner prompt..."
& $cli plan | Out-Host

Write-Host "[CL-035] Running baseline and sanity tiers..."
& $cli test baseline | Out-Host
& $cli test sanity | Out-Host

Write-Host "[CL-035] Building review bundle..."
& $cli bundle review | Out-Host

Write-Host "[CL-035] Recording reviewer note..."
"Onboarding reviewer note by $Engineer" | & $cli note review --stdin | Out-Host

Write-Host "[CL-035] Checking gates and closing run..."
& $cli gate status | Out-Host
& $cli close | Out-Host

Write-Host "[CL-035] Completed successfully for engineer: $Engineer"