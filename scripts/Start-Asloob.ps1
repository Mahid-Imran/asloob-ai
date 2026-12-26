param([switch]$LocalApi, [switch]$DevEmail, [switch]$LocalWriting)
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
if ($DevEmail) {
    & $dockerPath compose --profile mail up -d mailpit
    if ($LASTEXITCODE -ne 0) { throw 'Could not start the development email inbox.' }
    Write-Host 'Development email inbox: http://127.0.0.1:8025'
    $env:ASLOOB_ENV = 'development'
    if (-not $env:ASLOOB_PUBLIC_URL) { $env:ASLOOB_PUBLIC_URL = 'http://127.0.0.1:8000' }
    $env:SMTP_HOST = '127.0.0.1'
    $env:ASLOOB_SMTP_HOST = 'mailpit'
    $env:SMTP_PORT = '1025'
    $env:SMTP_STARTTLS = 'false'
    $env:SMTP_SSL = 'false'
    $env:SMTP_USERNAME = ''
    $env:SMTP_PASSWORD = ''
}
if ($LocalApi) {
    if ($LocalWriting) {
        & (Join-Path $PSScriptRoot 'Start-LocalModel.ps1') -Background
        if ($LASTEXITCODE -ne 0) { throw 'Could not start the local writing model.' }
        $env:ASLOOB_PARAPHRASE_ENABLED = 'true'
        $env:ASLOOB_PARAPHRASE_MODEL = 'asloob-urdu-qwen3-4b'
        $env:ASLOOB_LOCAL_LLM_URL = 'http://127.0.0.1:8081'
    }
    $npmCommand = Get-Command npm.cmd -ErrorAction SilentlyContinue
    if (-not $npmCommand) { $npmCommand = Get-Command npm -ErrorAction SilentlyContinue }
    if (-not $npmCommand) { throw 'Install Node.js 24 LTS to build the React frontend, or use the Docker startup without -LocalApi.' }
    $frontendRoot = Join-Path $projectRoot 'frontend'
    $nodeModules = Join-Path $frontendRoot 'node_modules'
    $dependencyLock = Join-Path $frontendRoot 'package-lock.json'
    $installedLock = Join-Path $nodeModules '.package-lock.json'
    $needsInstall = -not (Test-Path -LiteralPath $installedLock)
    if (-not $needsInstall) {
        $needsInstall = (Get-Item -LiteralPath $dependencyLock).LastWriteTimeUtc -gt (Get-Item -LiteralPath $installedLock).LastWriteTimeUtc
    }
    if ($needsInstall) {
        & $npmCommand.Source --prefix $frontendRoot ci
        if ($LASTEXITCODE -ne 0) { throw 'Could not install the React frontend dependencies.' }
    }
    & $npmCommand.Source --prefix $frontendRoot run build
    if ($LASTEXITCODE -ne 0) { throw 'React frontend build failed. The API has not been started.' }
    & $dockerPath compose up -d qdrant
    if ($LASTEXITCODE -ne 0) { throw 'Could not start the full Qdrant collection. No sample database will be used.' }
    $pythonPath = Join-Path $projectRoot '.runtime/python312/python.exe'
    if (-not (Test-Path -LiteralPath $pythonPath)) { $pythonPath = Join-Path $projectRoot '.venv/Scripts/python.exe' }
    if (-not (Test-Path -LiteralPath $pythonPath)) { throw 'No local Python environment. Use the full Docker startup without -LocalApi.' }
    $env:QDRANT_URL = 'http://127.0.0.1:6333'
    $env:QDRANT_COLLECTION = if ($env:ASLOOB_COLLECTION) { $env:ASLOOB_COLLECTION } else { 'asloob_exact_full' }
    $env:QDRANT_TIMEOUT = '60'
    $env:QDRANT_MAX_RETRIES = '1'
    & $pythonPath -m uvicorn app:app --host 127.0.0.1 --port 8000 --no-access-log
    exit $LASTEXITCODE
}
$modelCache = Join-Path $env:USERPROFILE '.cache/huggingface'
if (-not $env:ASLOOB_MODEL_CACHE -and (Test-Path -LiteralPath $modelCache)) { $env:ASLOOB_MODEL_CACHE = $modelCache.Replace('\','/') }
if ($LocalWriting) {
    if (-not (Test-Path -LiteralPath 'data/generation/local-llm.key') -or -not (Test-Path -LiteralPath 'data/generation/Qwen3-4B-Instruct-2507-Q4_K_M.gguf')) {
        throw 'Run scripts/Setup-LocalModel.ps1 before enabling local writing.'
    }
    $env:ASLOOB_PARAPHRASE_ENABLED = 'true'
    & $dockerPath compose --profile writing up -d --build
} else {
    & $dockerPath compose up -d --build
}
if ($LASTEXITCODE -ne 0) { throw 'Docker startup failed. Inspect docker compose logs for details.' }
Write-Host 'Asloob: http://127.0.0.1:8000'
Write-Host 'Qdrant: http://127.0.0.1:6333/dashboard'
