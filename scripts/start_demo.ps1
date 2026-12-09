param([switch]$Build, [switch]$CheckOnly, [switch]$WithCloudWorker, [switch]$WithPlanningWorker)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $projectRoot
$pythonPath = Join-Path $projectRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $pythonPath)) { throw 'Missing .venv Python. See the demo setup guide.' }
if (-not $CheckOnly) {
    docker info --format '{{.ServerVersion}}' *> $null
    if ($LASTEXITCODE -ne 0) {
        docker desktop start
        if ($LASTEXITCODE -ne 0) { throw 'Docker Desktop could not start.' }
    }
    $composeArguments = @('compose','up','-d')
    if ($Build) { $composeArguments += '--build' }
    $composeArguments += @('postgres','api','frontend','agent','signal-api','signal-worker')
    & docker @composeArguments
    if ($LASTEXITCODE -ne 0) { throw 'Service startup failed.' }
}
$ready = $false
for ($attempt=0; $attempt -lt 30; $attempt++) {
    try { $health=Invoke-RestMethod -Uri 'http://127.0.0.1:8080/actuator/health' -TimeoutSec 3
        if ($health.status -eq 'UP') { $ready=$true; break }
    } catch {}
    if ($CheckOnly) { break }
    Start-Sleep -Seconds 2
}
if (-not $ready) { throw 'API unavailable. Run docker compose ps and check API logs.' }
try { $page=Invoke-WebRequest -UseBasicParsing -Uri 'http://127.0.0.1:5190/' -TimeoutSec 5
    if ($page.StatusCode -ne 200) { throw 'Frontend unavailable' }
} catch { throw 'Frontend unavailable. Run docker compose logs frontend.' }
if (-not $CheckOnly) {
    foreach ($tool in @('ffmpeg','ffprobe')) { if (-not (Get-Command $tool -ErrorAction SilentlyContinue)) { throw "Missing $tool on PATH. See the demo setup guide." } }
    & $pythonPath -c 'from PIL import Image'
    if ($LASTEXITCODE -ne 0) { throw 'Missing Pillow in .venv. See the demo setup guide.' }
    $mediaPath = Join-Path $projectRoot 'scripts\media_review_worker.py'
    $mediaWorker = Get-CimInstance Win32_Process | Where-Object { $_.Name -match '^python(w)?\.exe$' -and $_.CommandLine -and $_.CommandLine.Contains($mediaPath) }
    if (-not $mediaWorker) {
        Start-Process -FilePath $pythonPath -ArgumentList @("`"$mediaPath`"") -WorkingDirectory $projectRoot -WindowStyle Hidden -RedirectStandardOutput (Join-Path $projectRoot '.venv\media-worker.out.log') -RedirectStandardError (Join-Path $projectRoot '.venv\media-worker.err.log') | Out-Null
    }
}
if ($WithCloudWorker -and -not $CheckOnly) {
    $workerPath = Join-Path $projectRoot 'scripts\agentarts_execution_worker.py'
    $existing = Get-CimInstance Win32_Process | Where-Object { $_.Name -match '^python(w)?\.exe$' -and $_.CommandLine -and $_.CommandLine.Contains($workerPath) }
    if (-not $existing) {
        Start-Process -FilePath $pythonPath -ArgumentList @("`"$workerPath`"") -WorkingDirectory $projectRoot -WindowStyle Hidden -RedirectStandardOutput (Join-Path $projectRoot '.venv\execution-worker.out.log') -RedirectStandardError (Join-Path $projectRoot '.venv\execution-worker.err.log') | Out-Null
    }
}
Write-Host 'API: ready'
if (($WithPlanningWorker -or $WithCloudWorker) -and -not $CheckOnly) {
    $planningPath = Join-Path $projectRoot 'scripts\agentarts_planning_worker.py'
    $planningProcess = Get-CimInstance Win32_Process | Where-Object { $_.Name -match '^python(w)?\.exe$' -and $_.CommandLine -and $_.CommandLine.Contains($planningPath) }
    if (-not $planningProcess) {
        Start-Process -FilePath $pythonPath -ArgumentList @("`"$planningPath`"") -WorkingDirectory $projectRoot -WindowStyle Hidden -RedirectStandardOutput (Join-Path $projectRoot '.venv\planning-worker.out.log') -RedirectStandardError (Join-Path $projectRoot '.venv\planning-worker.err.log') | Out-Null
    }
}
Write-Host 'Frontend: ready'
Write-Host 'Demo: http://127.0.0.1:5190/#/demo'
Write-Host 'Cloud browser login and preview access are checked when an authorized task runs. Worker heartbeat is visible on the demo page.'
