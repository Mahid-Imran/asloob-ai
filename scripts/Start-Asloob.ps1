param([switch]$LocalApi)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $projectRoot
$dockerCommand = Get-Command docker -ErrorAction SilentlyContinue
$dockerPath = if ($dockerCommand) { $dockerCommand.Source } else { Join-Path $env:LOCALAPPDATA 'Programs/DockerDesktop/resources/bin/docker.exe' }
if (-not (Test-Path -LiteralPath $dockerPath)) { $dockerPath = 'C:/Program Files/Docker/Docker/resources/bin/docker.exe' }
if (-not (Test-Path -LiteralPath $dockerPath)) { throw 'Docker Desktop is not installed. Install it and start the Linux engine first.' }
& $dockerPath info --format '{{.ServerVersion}}'
if ($LASTEXITCODE -ne 0) { throw 'Start Docker Desktop and wait for the Linux engine, then rerun this script.' }
$originalRunning = @(& $dockerPath ps --filter 'name=^/asloob-qdrant$' --format '{{.Names}}')
if ($LASTEXITCODE -ne 0) { throw 'Could not check the original Qdrant container. Check Docker Desktop before continuing.' }
if ($originalRunning -contains 'asloob-qdrant') {
    throw 'The original asloob-qdrant container is running. Stop it before using this launcher: both containers use the same database volume, which must have only one running owner.'
}
if ($LocalApi) {
    & $dockerPath compose up -d qdrant
    if ($LASTEXITCODE -ne 0) { throw 'Could not start the full Qdrant collection. No sample database will be used.' }
    $pythonPath = Join-Path $projectRoot '.runtime/python312/python.exe'
    if (-not (Test-Path -LiteralPath $pythonPath)) { $pythonPath = Join-Path $projectRoot '.venv/Scripts/python.exe' }
    if (-not (Test-Path -LiteralPath $pythonPath)) { throw 'No local Python environment. Use the full Docker startup without -LocalApi.' }
    $env:QDRANT_URL = 'http://127.0.0.1:6333'
    $env:QDRANT_COLLECTION = if ($env:ASLOOB_COLLECTION) { $env:ASLOOB_COLLECTION } else { 'asloob_exact_full' }
    $env:QDRANT_TIMEOUT = '60'
    $env:QDRANT_MAX_RETRIES = '1'
    & $pythonPath -m uvicorn app:app --host 127.0.0.1 --port 8000
    exit $LASTEXITCODE
}
$modelCache = Join-Path $env:USERPROFILE '.cache/huggingface'
if (-not $env:ASLOOB_MODEL_CACHE -and (Test-Path -LiteralPath $modelCache)) { $env:ASLOOB_MODEL_CACHE = $modelCache.Replace('\','/') }
& $dockerPath compose up -d --build
if ($LASTEXITCODE -ne 0) { throw 'Docker startup failed. Inspect docker compose logs for details.' }
Write-Host 'Asloob: http://127.0.0.1:8000'
Write-Host 'Qdrant: http://127.0.0.1:6333/dashboard'
