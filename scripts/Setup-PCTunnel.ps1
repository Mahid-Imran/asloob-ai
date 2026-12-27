$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $projectRoot
& '.runtime/python312/python.exe' scripts/setup_pc_tunnel.py
if ($LASTEXITCODE -ne 0) { throw 'PC tunnel setup failed; no tunnel was started.' }
& '.runtime/python312/python.exe' scripts/run_pc_backend.py --prepare-only
if ($LASTEXITCODE -ne 0) { throw 'Private relay preparation failed.' }
