param([string]$PublicUrl='https://asloob-ai.amplify.app', [switch]$VerifyPublic)
$ErrorActionPreference='Stop'
$projectRoot=Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $projectRoot
$python=Join-Path $projectRoot '.runtime/python312/python.exe'
$docker=Join-Path $env:LOCALAPPDATA 'Programs/DockerDesktop/resources/bin/docker.exe'
& $docker info --format '{{.ServerVersion}}'
if ($LASTEXITCODE -ne 0) { throw 'Start Docker Desktop and wait for its Linux engine, then rerun this script.' }
$legacy=@(& $docker ps --filter 'name=^/asloob-qdrant$' --format '{{.Names}}')
if ($legacy -contains 'asloob-qdrant') { throw 'Stop the original Qdrant container first; the database volume must have only one owner.' }
& $docker compose up -d qdrant
if ($LASTEXITCODE -ne 0) { throw 'Qdrant startup failed.' }
& $python scripts/run_pc_backend.py --prepare-only
if ($LASTEXITCODE -ne 0) { throw 'PC relay preparation failed.' }
& (Join-Path $PSScriptRoot 'Start-LocalModel.ps1') -Background
$key=(Get-Content -LiteralPath '.runtime/pc-relay.key' -Raw).Trim()
$headers=@{Host=([uri]$PublicUrl).Host; 'X-Asloob-Relay-Token'=$key}
$ready=$false
try { $ready=(Invoke-RestMethod 'http://127.0.0.1:8000/api/live' -Headers $headers -TimeoutSec 3).service -eq 'asloob' } catch {}
if (-not $ready) {
    if (Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue) { throw 'An existing API owns port 8000. Finish its jobs and stop it before using public mode.' }
    Start-Process -FilePath $python -ArgumentList @('-u','scripts/run_pc_backend.py','--public-url',$PublicUrl) -WorkingDirectory $projectRoot -WindowStyle Hidden -RedirectStandardOutput (Join-Path $projectRoot '.runtime/pc-backend.stdout.log') -RedirectStandardError (Join-Path $projectRoot '.runtime/pc-backend.stderr.log')
    for ($attempt=0; $attempt -lt 120; $attempt++) {
        try { $ready=(Invoke-RestMethod 'http://127.0.0.1:8000/api/live' -Headers $headers -TimeoutSec 2).service -eq 'asloob' } catch {}
        if ($ready) { break }
        Start-Sleep -Seconds 2
    }
    if (-not $ready) { throw 'Protected API did not finish starting. Check .runtime/pc-backend.stderr.log.' }
}
$existing=Get-CimInstance Win32_Process | Where-Object { $_.Name -like 'cloudflared*' -and $_.ExecutablePath -eq (Join-Path $projectRoot '.runtime/cloudflared-2026.12.2.exe') }
if ($existing) { Write-Host 'The PC tunnel is already running. Use the settings in .runtime/amplify-pc.env.'; exit 0 }
$tunnelArguments=@('scripts/start_pc_tunnel.py','--public-url',$PublicUrl)
if ($VerifyPublic) { $tunnelArguments+='--verify-public' }
& $python @tunnelArguments
if ($LASTEXITCODE -ne 0) { throw 'PC tunnel startup or verification failed.' }
