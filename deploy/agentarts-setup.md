# AgentArts 接入准备（2026-12-07）

当前交付为接入准备与指令持久化基础，未完成云端网页执行验收。配置文件存在不等于运行时已部署。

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

## 当前实现与验证边界

`ExecutionIntentService` 保存原始指令、报告上下文版本和空动作授权。当前任务进入 `waiting_user` 并明确记录接入未完成，尚无自动云端调度器。只允许本人查询和取消；既有 Spring Security 限制 viewer 写入。V11 迁移需在已有 V10 基线上应用。

报告页新增任务保存区，刷新时通过服务端查询。取消是非破坏性的任务终止。当前不提供演示数据删除工具，避免误删已有调查；重新演示可提交新任务，网络失败重试沿用同一幂等键。

`agent/sense2act/bridge/execution_context.py` 为独立可信契约模块，尚未连接 S1–S3 检查登记和后端持久化；后端目前将五维全标未检查。Python 模块测试的 eligible/refuted/unknown 是契约测试结果，不代表真实调查或云端操作通过。

尚需完成：原子调度/租约、任务工具凭据、业务事项页面与产物回读、主动调查来源迁移、等待恢复、可信检查持久化、视频定位、三组新案例端到端和连续三次演示。当前不能作为已完成录制包交付。

## 本地验证

- 云浏览器只读冒烟（从仓库根目录）：`python -m venv .venv`、`.\.venv\Scripts\python.exe -m pip install agentarts-sdk`、`.\.venv\Scripts\python.exe scripts\agentarts_browser_smoke.py`。脚本只读取被 Git 忽略的 `.env.agentarts`，在独立云浏览器会话中打开 `https://example.com`，核对页面标题并调用截图；不保存截图，结束时自动关闭会话。它不执行表单写入，也不代表产物回读验收。
- agent 目录：`python -m unittest discover -s tests -p "test_execution_context.py"`；`python -m unittest discover -s tests -p "test_agentarts.py"`。
- Windows 全量回归应将 TEMP/TMP 指向工作区可写目录，再运行 `python -m unittest discover -s tests -p "test_*.py"`。不要改动冻结回放数据来掩盖失败。
- frontend 目录：`npm run build`。
- Backend 目录：`mvn -B -ntp verify`。集成测试需要 Docker/PostgreSQL；仅 compile 和 Mockito 单测不能替代迁移、权限及并发验收。
