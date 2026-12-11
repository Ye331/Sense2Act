$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path -Parent $PSScriptRoot
$tokenFile = Join-Path $repoRoot '.env.ngrok'
$policyFile = Join-Path $repoRoot '.env.ngrok-policy.json'

if (-not (Test-Path -LiteralPath $tokenFile)) {
    throw '缺少本地 .env.ngrok；请在该文件中填写 NGROK_AUTHTOKEN=...（不要在聊天中发送令牌）'
}
if (-not (Test-Path -LiteralPath $policyFile)) {
    throw '缺少本地 .env.ngrok-policy.json；拒绝启动无访问限制的隧道'
}
$policy = Get-Content -Raw -LiteralPath $policyFile | ConvertFrom-Json
if ($policy.on_http_request.Count -lt 2 -or
    $policy.on_http_request[0].actions[0].type -ne 'oauth' -or
    $policy.on_http_request[0].actions[0].config.provider -ne 'github' -or
    $policy.on_http_request[1].actions[0].type -ne 'deny' -or
    $policy.on_http_request[1].expressions[0] -notmatch 'actions\.ngrok\.oauth\.identity\.email') {
    throw 'ngrok 访问策略必须先进行 OAuth 登录，再限制允许的邮箱'
}
$line = Get-Content -LiteralPath $tokenFile | Where-Object { $_ -match '^\s*NGROK_AUTHTOKEN\s*=' } | Select-Object -Last 1
if (-not $line -or $line -notmatch '^\s*NGROK_AUTHTOKEN\s*=\s*(.*)$') {
    throw '本地 .env.ngrok 中缺少 NGROK_AUTHTOKEN'
}
$token = $matches[1].Trim().Trim('"').Trim("'")
if ($token.Length -lt 10) { throw 'NGROK_AUTHTOKEN 为空或格式不完整' }

$env:NGROK_AUTHTOKEN = $token
$token = $null
try {
    docker run --rm --name sense2act-p0-ngrok --network sense2act_default `
        --env NGROK_AUTHTOKEN `
        --mount "type=bind,source=$policyFile,target=/etc/ngrok/policy.json,readonly" `
        ngrok/ngrok:latest http frontend:80 --traffic-policy-file /etc/ngrok/policy.json --log stdout
} finally {
    Remove-Item Env:NGROK_AUTHTOKEN -ErrorAction SilentlyContinue
}
