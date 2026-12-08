# AgentArts 接入准备与历史联调记录

2026-12-09 最新验收：个人 Agent 已经由现有前端接收用户指令，使用已完成调查和任务相关可信核验上下文，经 AgentArts 受限判断后在云浏览器中创建业务事项。南通、Apple、Amazon 三组新案例都有真实网页事项与刷新回读；修复人工接管后的控制权后，Apple、Amazon、Apple 三条独立任务连续自动成功。完整复现、验证和范围重置见 [个人 Agent 云端执行复现与重置](../docs/演示交付/个人Agent云端执行复现与重置-20261209.md)。本文件下面保留接入时的故障排查过程，历史“尚未实现”描述以日期为准。

当前已验证运行时模型调用、云浏览器公开网页导航/读取/截图，以及在受保护的 Sense2Act HTTPS 页面填写事项、保存、刷新和按编号重新打开回读。配置文件存在不等于运行时已部署。

1. 登录华为云 AgentArts 控制台，按“授权管理”提示开通服务。选择同时具备所需模型、运行时和浏览器能力的地域，记录地域代码。官方示例使用 `cn-southwest-2`，实际以账号可用地域为准。
2. “开发中心 → 智能体管理 → 单智能体”：创建应用，接入可用模型，先完成简单试运行。提交版本，例如 `sense2act_p0_v1`，勾选部署至实例。首次部署选 API Key 认证。
3. 部署完成后，“渠道管理 → 查看 API”复制完整调用 URL；也可从应用卡片“调用路径”获取运行时名称，从运行时详情获取访问域名。URL 应指向实际部署实例的 `/runtimes/{name}/invocations`，不可照抄示例域名。记录已部署版本。
4. 在运行时的入站身份认证配置中找到 API Key/URN 入口，进入 Agent Identity 基本信息获取值，填入本地文件的 `AGENTARTS_RUNTIME_API_KEY`。
5. “托管与运行 → 浏览器 → 创建浏览器”：完成服务授权、委托、网络配置，入站认证选 API Key。需要访问公网业务网页时选择相应出网配置。创建后记录浏览器名称、ID、配置信息里的访问域名。点击 URN，在基本信息页取得 API Key，填入 `HUAWEICLOUD_SDK_BROWSER_API_KEY`。该密钥与运行时密钥分别管理。
6. 将 `agentarts.env.example` 复制到仓库根目录 `.env.agentarts`，在本机编辑值。该文件已被现有 `.gitignore` 忽略。不要放入 `VITE_*` 环境变量，浏览器前端不能持有云端密钥。文件不是云平台生成的，也不是填写后自动部署：接入程序还需显式加载。
7. 后端工具接口和目标业务页面必须能够从云浏览器网络访问。开发机 `localhost` 不可直接用于云端。部署地址填写 `SENSE2ACT_PUBLIC_BASE_URL`，业务系统仍要求登录与逐任务授权。

用户可只告知 `.env.agentarts` 已填好，不需要在聊天中发送密钥。首次联调需保存运行版本、会话编号、页面填写/保存记录，以及刷新后独立回读的业务字段。HTTP 200、截图和模型自称成功都不算产物验收。

官方依据：

- [发布并部署应用](https://support.huaweicloud.com/lowcode-agentarts/agentarts_05_0031.html)
- [调用工作流/智能体](https://support.huaweicloud.com/api-agentarts/InvokeRuntime.html)
- [创建浏览器](https://support.huaweicloud.com/highcode-agentarts/agentarts_10_167.html)
- [浏览器密钥获取](https://support.huaweicloud.com/highcode-agentarts/agentarts_10_225.html)
- [Browser SDK](https://support.huaweicloud.com/highcode-agentarts/agentarts_10_117.html)

## 2026-12-07 实现与验证边界（历史）

`ExecutionIntentService` 保存原始指令、报告上下文版本和空动作授权。当前任务进入 `waiting_user` 并明确记录接入未完成，尚无自动云端调度器。只允许本人查询和取消；既有 Spring Security 限制 viewer 写入。V11 迁移需在已有 V10 基线上应用。

报告页新增任务保存区，刷新时通过服务端查询。取消是非破坏性的任务终止。当前不提供演示数据删除工具，避免误删已有调查；重新演示可提交新任务，网络失败重试沿用同一幂等键。

`agent/sense2act/bridge/execution_context.py` 为独立可信契约模块，尚未连接 S1–S3 检查登记和后端持久化；后端目前将五维全标未检查。Python 模块测试的 eligible/refuted/unknown 是契约测试结果，不代表真实调查或云端操作通过。

尚需完成：原子调度/租约、任务工具凭据、业务事项的真实产物回读、主动调查来源迁移、等待恢复、可信检查持久化、视频定位、三组新案例端到端和连续三次演示。当前不能作为已完成录制包交付。

## 用 Sense2Act 前端做业务系统

1. 本机启动 Docker Desktop，确认引擎运行。在仓库根目录执行 `docker compose up -d --build postgres api frontend`，再执行 `docker compose ps`。本工作区的本地 `docker-compose.override.yml` 将前端映射为 `127.0.0.1:5190`，联调时访问 `http://127.0.0.1:5190/#/work-items`；若在其他机器没有该覆盖文件，以 `docker compose ps` 的前端 `PORTS` 为准。
2. 用分析员账号登录，进入“业务事项”。创建一个仅含非敏感测试文本的事项；保存后应跳到带 `wki_` 编号的详情页。刷新页面后再次打开编号，核对标题、正文、负责人、完成条件和状态。负责人可接手、答复，创建者可验收。也可从仓库根目录执行 `node frontend/scripts/smoke-work-item-ui.mjs`，用本地 `.env` 的测试账号经 Edge 自动完成登录、表单保存与刷新回读；脚本不会打印口令或 JWT，会留下一条明确标记的测试事项。
3. 云浏览器不能访问开发机的 `127.0.0.1`。若不部署正式域名，仍需给当前前后端提供临时 HTTPS 地址，并保持服务运行。将这个根地址填入本地 `.env.agentarts` 的 `SENSE2ACT_PUBLIC_BASE_URL`，例如 `https://<实际临时主机>`；不要填写 `/#/work-items` 或 `/api/v1`。该地址须同时可访问前端页面及同源 `/api/v1`。
4. 对外持续开放前，先把种子账号密码、`JWT_SECRET` 和 `INTERNAL_API_KEY` 换成强值，限制测试入口的访问范围；不要把本地默认演示口令直接暴露到无保护的公网入口。云浏览器通过页面登录后，才能用 SDK 完成填写、保存、刷新及按编号回读。记录实际页面字段、会话编号和执行任务状态，不以 HTTP 200 或模型文本代替验收。

目前本地容器与表单回读、公网口令网关未登录拦截和登录后同源 API、云浏览器事项保存与独立回读均已验证。临时 HTTPS 根地址已填入本机忽略的 `.env.agentarts`。这只完成 P0 网页操作可行性验收；个人 Agent 的自动调度与执行任务闭环仍待实现。

### 无正式域名时的 P0 临时 HTTPS 入口

仅用于临时网页保存回读。按 [Cloudflare Windows 下载页](https://developers.cloudflare.com/tunnel/downloads/)下载最新版 64 位 `cloudflared-windows-amd64.exe`，放在用户下载目录。在新的 PowerShell 窗口执行：

```powershell
$cloudflared = Join-Path $env:USERPROFILE 'Downloads\cloudflared-windows-amd64.exe'
& $cloudflared --version
$allowedMail = Read-Host '接收临时入口验证码的邮箱'
& $cloudflared tunnel --url http://127.0.0.1:5190 --allowed-mail $allowedMail
```

版本必须不低于 2026.9.2；`--allowed-mail` 通过邮件一次性验证码限制访问。保持该 PowerShell 窗口运行，复制日志中的 `https://...trycloudflare.com` **根地址**到 `SENSE2ACT_PUBLIC_BASE_URL`，不附加 `/#/work-items` 或 `/api/v1`。在云浏览器中首次打开需由邮箱持有人完成验证码交互；不要在聊天中发送验证码或 Sense2Act 密码。结束测试时在隧道窗口按 `Ctrl+C`，临时地址随之失效。

如果 GitHub 的 Windows 下载链接不可访问，使用 Docker 官方镜像。镜像 `cloudflare/cloudflared:2026.12.0` 已在本机下载并核对版本、`--allowed-mail` 参数；`sense2act_default` 网络中的 `http://frontend:80/` 已返回 200。在新的 PowerShell 窗口执行：

```powershell
$allowedMail = Read-Host '接收临时入口验证码的邮箱'
docker run --rm --name sense2act-p0-tunnel --network sense2act_default cloudflare/cloudflared:2026.12.0 tunnel --url http://frontend:80 --allowed-mail "$allowedMail"
```

此命令连接现有 Docker Compose 前端容器，无需 GitHub 下载或购买域名。保持窗口打开；测试结束按 `Ctrl+C`，若容器未退出可在另一 PowerShell 窗口执行 `docker stop sense2act-p0-tunnel`。

当前本地 `.env` 仍使用默认演示账号和密钥，禁止移除邮箱访问限制后直接公开。Quick Tunnel 不支持 SSE，不适合后续要求实时调查状态的完整演示；P0 之后需改用支持 SSE 的受保护正式入口。见 [Cloudflare Quick Tunnel 说明](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/)。

### Cloudflare 申请地址返回 429 时

`quick tunnel provisioning failed with status 429` 表示临时地址尚未生成；不要把本机地址填入 `SENSE2ACT_PUBLIC_BASE_URL`。可以稍后重试一次；持续失败则改用已在本机下载的 ngrok 官方 Docker 镜像。ngrok 需要免费账号和 authtoken，但不需要 Windows 可执行文件。入口使用 GitHub OAuth 会话 Cookie，并限制到本地策略列出的邮箱，以免把演示账号直接暴露。见 [ngrok Docker 说明](https://ngrok.com/download/docker)和 [OAuth Traffic Policy 说明](https://ngrok.com/docs/gateway/traffic-policy/examples/oauth-protection)。

1. 在 [ngrok 注册页](https://dashboard.ngrok.com/signup)注册并登录，进入控制台 **Your Authtoken**，复制 authtoken。将其填入仓库根目录已创建、被 Git 忽略的 `.env.ngrok`：`NGROK_AUTHTOKEN=<实际值>`。不要在聊天中发送令牌。策略保存在同样被忽略的 `.env.ngrok-policy.json`，当前仅允许指定 GitHub 邮箱登录。
2. 保持 Sense2Act 容器运行，在仓库根目录 PowerShell 执行 `./scripts/start_ngrok_preview.ps1`。脚本在策略或令牌缺失时拒绝启动；运行后从输出读取 `https://...ngrok-free.app` 或控制台分配的 HTTPS 根地址。保持窗口运行。
3. 首次访问可能先出现 ngrok 的免费版确认页；继续后用允许的 GitHub 账号登录，再登录 Sense2Act。将实际 HTTPS 根地址填入 `.env.agentarts` 的 `SENSE2ACT_PUBLIC_BASE_URL`。结束时按 `Ctrl+C`；必要时在另一窗口执行 `docker stop sense2act-p0-ngrok`。不要将 `.env.ngrok` 或 `.env.ngrok-policy.json` 提交到仓库。

### GitHub 设备验证不可用时的临时口令网关

本次云浏览器在 GitHub 官方 `github.com/sessions/verified-device` 页面遇到 404。可改用仓库提供的临时口令网关：ngrok 只连接网关容器，网关在未登录时拦截页面和 API；登录后设置一小时的 Secure/HttpOnly Cookie，再代理同源前端和 `/api/v1`。这是本次测试入口，不能替代正式部署的身份服务。

1. 在仓库根目录的本机 PowerShell 中生成被 Git 忽略的口令文件（只需一次）：

   ```powershell
   .\.venv\Scripts\python.exe -c "import pathlib,secrets; p=pathlib.Path('.env.preview-gate'); assert not p.exists(); p.write_text('S2A_PREVIEW_PASSWORD='+secrets.token_urlsafe(24)+'\nS2A_PREVIEW_SIGNING_KEY='+secrets.token_urlsafe(48)+'\n',encoding='utf-8')"
   ```

2. 运行 `./scripts/start_preview_cookie_gate.ps1`。脚本以只读、无特权容器启动网关，且不发布本机端口。再运行 `./scripts/start_ngrok_gate_preview.ps1`，只把 `sense2act-p0-gate:8088` 暴露给 ngrok。不要同时启动前一节的 GitHub OAuth 隧道；若已启动，先执行 `docker stop sense2act-p0-ngrok`。从 ngrok 输出记录实际 HTTPS 根地址并更新本地 `SENSE2ACT_PUBLIC_BASE_URL`。
3. 从本机把临时口令复制到剪贴板，不要在聊天中发送：

   ```powershell
   $line = Get-Content -LiteralPath '.env.preview-gate' | Where-Object { $_.StartsWith('S2A_PREVIEW_PASSWORD=') } | Select-Object -First 1
   Set-Clipboard -Value $line.Substring('S2A_PREVIEW_PASSWORD='.Length)
   ```

   在云浏览器打开 HTTPS 根地址，在“Sense2Act 临时预览入口”粘贴口令，随后用 Sense2Act 账号登录。人工接管后须点“交还智能体”，SDK 才能继续操作。
4. 本机可运行 `./.venv/Scripts/python.exe scripts/probe_preview_gate_public.py`，只输出是否通过，不打印口令或 Cookie。结束时分别停止 `sense2act-p0-ngrok` 和 `sense2act-p0-gate` 容器，删除本地临时口令文件以撤销会话。

本次验证：内网及公网均确认未登录页面被重定向、未登录 API 返回 401、正确口令后前端返回 200 且同源 API 到达应用、篡改 Cookie 被拒绝。AgentArts 云浏览器在人工完成网关与 Sense2Act 登录后，由 SDK 在业务事项页填写并保存测试事项；刷新及离开页面后按编号重新打开，截图显示标题、正文、完成条件、负责人和状态均保留。会话已停止；截图仅保存在本地未提交的验收目录。

## 本地验证

已完成登录的演示环境可启动 `scripts/agentarts_execution_worker.py`，自动领取指定用户已授权的排队任务。配置、启动、失败核查与录制流程见 [云端执行复现与重置](../docs/演示交付/个人Agent云端执行复现与重置-20261209.md)。此进程需要保持运行；它不会创建浏览器会话或替用户登录。

- 云浏览器只读冒烟（从仓库根目录）：`python -m venv .venv`、`.\.venv\Scripts\python.exe -m pip install agentarts-sdk Pillow`、`.\.venv\Scripts\python.exe scripts\agentarts_browser_smoke.py`。脚本只读取被 Git 忽略的 `.env.agentarts`，在独立云浏览器会话中打开 `https://example.com`，核对页面标题并调用截图；不保存截图，结束时自动关闭会话。它不执行表单写入，也不代表产物回读验收。
- agent 目录：`python -m unittest discover -s tests -p "test_execution_context.py"`；`python -m unittest discover -s tests -p "test_agentarts.py"`。
- Windows 全量回归应将 TEMP/TMP 指向工作区可写目录，再运行 `python -m unittest discover -s tests -p "test_*.py"`。不要改动冻结回放数据来掩盖失败。
- frontend 目录：`npm run build`。
- Backend 目录：`mvn -B -ntp verify`。集成测试需要 Docker/PostgreSQL；仅 compile 和 Mockito 单测不能替代迁移、权限及并发验收。
