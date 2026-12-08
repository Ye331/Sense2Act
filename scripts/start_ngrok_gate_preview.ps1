$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path -Parent $PSScriptRoot
$tokenFile = Join-Path $repoRoot '.env.ngrok'
if (-not (Test-Path -LiteralPath $tokenFile)) { throw '缺少本地 .env.ngrok' }
$line = Get-Content -LiteralPath $tokenFile | Where-Object { $_ -match '^\s*NGROK_AUTHTOKEN\s*=' } | Select-Object -Last 1
if (-not $line -or $line -notmatch '^\s*NGROK_AUTHTOKEN\s*=\s*(.*)$') {
    throw '本地 .env.ngrok 中缺少 NGROK_AUTHTOKEN'
}
$token = $matches[1].Trim().Trim('"').Trim("'")
if ($token.Length -lt 10) { throw 'NGROK_AUTHTOKEN 为空或格式不完整' }

$running = docker inspect --format '{{.State.Running}}' sense2act-p0-gate 2>$null
if ($running -ne 'true') { throw '临时口令网关未运行，拒绝开放隧道' }
$published = docker port sense2act-p0-gate
if ($published) { throw '临时口令网关不应发布本机端口' }

$env:NGROK_AUTHTOKEN = $token
$token = $null
try {
    docker run --rm --name sense2act-p0-ngrok --network sense2act_default `
        --env NGROK_AUTHTOKEN `
        ngrok/ngrok:latest http sense2act-p0-gate:8088 --log stdout
} finally {
    Remove-Item Env:NGROK_AUTHTOKEN -ErrorAction SilentlyContinue
}
