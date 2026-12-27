param([switch]$Background)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$server = Join-Path $projectRoot '.runtime/llama-b13368-cpu/llama-server.exe'
$model = Join-Path $projectRoot 'data/generation/Qwen3-4B-Instruct-2507-Q4_K_M.gguf'
$key = Join-Path $projectRoot 'data/generation/local-llm.key'
foreach ($path in @($server, $model, $key)) {
    if (-not (Test-Path -LiteralPath $path)) { throw 'Run scripts/Setup-LocalModel.ps1 first.' }
}
# Validate the process accepting this port rather than starting another model owner.
try {
    $health = Invoke-RestMethod 'http://127.0.0.1:8081/health' -TimeoutSec 3
    $models = Invoke-RestMethod 'http://127.0.0.1:8081/v1/models' -Headers @{Authorization=('Bearer ' + (Get-Content -LiteralPath $key -Raw).Trim())} -TimeoutSec 3
    if ($health.status -eq 'ok' -and $models.data.id -contains 'asloob-urdu-qwen3-4b') {
        Write-Host 'Local writing model is already ready.'
        exit 0
    }
    throw 'Port 8081 is occupied by another service.'
} catch [System.Net.WebException] {
    if ($_.Exception.Response) { throw 'Port 8081 is occupied or the model is loading. Wait and retry.' }
}
$arguments = @('--model', ('"' + $model + '"'), '--alias', 'asloob-urdu-qwen3-4b',
    '--host', '127.0.0.1', '--port', '8081', '--ctx-size', '4096', '--parallel', '1',
    '--threads', '4', '--threads-batch', '4', '--n-predict', '1024', '--batch-size', '128',
    '--ubatch-size', '128', '--sleep-idle-seconds', '120', '--no-webui', '--log-disable', '--api-key-file', ('"' + $key + '"'))
if ($Background) {
    Start-Process -FilePath $server -ArgumentList $arguments -WorkingDirectory $projectRoot -WindowStyle Hidden
    Write-Host 'Local model started in the background. Loading may take a minute.'
} else {
    $directArguments = $arguments | ForEach-Object { $_.Trim('"') }
    & $server @directArguments
    exit $LASTEXITCODE
}
