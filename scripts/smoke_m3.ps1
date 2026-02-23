param(
    [string]$TaskId = "M3-smoke",
    [string]$PrevTaskId = "M2",
    [switch]$Reinit,
    [switch]$CheckOverride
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

Write-Host "[M3 smoke] Installing project in editable mode..."
& $python -m pip install -e . | Out-Host

if (-not (Test-Path $cli)) {
    throw "celeste-loop executable not found at: $cli"
}

if ($Reinit -and (Test-Path ".celeste-loop")) {
    Write-Host "[M3 smoke] Removing existing .celeste-loop for clean run..."
    Remove-Item -Recurse -Force ".celeste-loop"
}

Write-Host "[M3 smoke] Initializing runtime workspace..."
& $cli init | Out-Host

Write-Host "[M3 smoke] Configuring test tiers to echo commands..."
& $python -c "import yaml, pathlib; p=pathlib.Path('.celeste-loop/config.yaml'); d=yaml.safe_load(p.read_text(encoding='utf-8')) or {}; t=d.setdefault('tests', {}); t['baseline']=['echo baseline ok']; t['sanity']=['echo sanity ok']; t['gate']=['echo gate ok']; p.write_text(yaml.safe_dump(d, sort_keys=False), encoding='utf-8')" | Out-Host

Write-Host "[M3 smoke] Starting task run..."
& $cli task start $TaskId --prev $PrevTaskId | Out-Host

Write-Host "[M3 smoke] Rendering implementation prompt..."
& $cli plan | Out-Host

Write-Host "[M3 smoke] Running baseline + sanity tiers..."
& $cli test baseline | Out-Host
& $cli test sanity | Out-Host

Write-Host "[M3 smoke] Building review bundle and prompt..."
& $cli bundle review | Out-Host

Write-Host "[M3 smoke] Capturing reviewer note..."
"M3 smoke reviewer note" | & $cli note review --stdin | Out-Host

Write-Host "[M3 smoke] Evaluating gate status..."
& $cli gate status | Out-Host

Write-Host "[M3 smoke] Closing run..."
& $cli close | Out-Host

if ($CheckOverride) {
    Write-Host "[M3 smoke] Verifying override flow..."
    & $cli task start "$TaskId-override" --prev $TaskId | Out-Host
    & $cli close | Out-Host
    if ($LASTEXITCODE -eq 0) {
        throw "Expected close without satisfied gates to fail"
    }
    & $cli close --override --reason "smoke override verification" | Out-Host
}

Write-Host "[M3 smoke] Completed successfully."
