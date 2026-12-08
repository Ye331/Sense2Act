$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path -Parent $PSScriptRoot
$secretFile = Join-Path $repoRoot '.env.preview-gate'
$gateScript = Join-Path $PSScriptRoot 'preview_cookie_gate.py'

if (-not (Test-Path -LiteralPath $secretFile)) {
    throw '缺少 .env.preview-gate；请先生成随机口令和签名密钥'
}
$names = Get-Content -LiteralPath $secretFile | ForEach-Object {
    if ($_ -match '^([A-Z0-9_]+)=(.+)$') { $matches[1] }
}
if (@($names | Where-Object { $_ -eq 'S2A_PREVIEW_PASSWORD' }).Count -ne 1 -or
    @($names | Where-Object { $_ -eq 'S2A_PREVIEW_SIGNING_KEY' }).Count -ne 1) {
    throw '.env.preview-gate 必须恰好包含随机口令和签名密钥'
}
if (-not (Test-Path -LiteralPath $gateScript)) {
    throw '找不到预览网关脚本'
}

docker run --rm -d --name sense2act-p0-gate --network sense2act_default `
    --user 65532:65532 --read-only --cap-drop ALL --security-opt no-new-privileges `
    --env-file $secretFile `
    --mount "type=bind,source=$gateScript,target=/app/gate.py,readonly" `
    python:3.11-slim python -u /app/gate.py | Out-Null
if ($LASTEXITCODE -ne 0) { throw '预览网关启动失败' }
Start-Sleep -Seconds 1
$running = docker inspect --format '{{.State.Running}}' sense2act-p0-gate
if ($running -ne 'true') { throw '预览网关未保持运行' }
Write-Host 'preview_gate_running=true（未发布本机端口）'
