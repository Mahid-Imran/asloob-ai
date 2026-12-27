$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $projectRoot
$pythonPath = Join-Path $projectRoot '.runtime/python312/python.exe'
if (-not (Test-Path -LiteralPath $pythonPath)) { $pythonPath = Join-Path $projectRoot '.venv/Scripts/python.exe' }
if (-not (Test-Path -LiteralPath $pythonPath)) { throw 'Prepare the project Python environment first.' }
& $pythonPath scripts/setup_local_model.py
if ($LASTEXITCODE -ne 0) { throw 'Local model setup failed. No unverified asset was activated.' }
