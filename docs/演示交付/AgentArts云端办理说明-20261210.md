# AgentArts 云端办理说明

## 在 Sense2Act 中负责什么

AgentArts 是可选的云端执行路径。项目可调用已部署的 AgentArts 运行时，为用户任务生成结构化规划；在用户检查草稿、核验结果并明确授权后，云执行器才使用已登录的 AgentArts 浏览器，在 Sense2Act 页面保存业务事项或说明文档。保存后，Sense2Act 按任务和授权字段独立回读。已有 Apple、Amazon、南通业务事项，以及说明文档的云保存路径有本机联调记录；这些记录不代表新下载者的云账号和会话已经配置好。

它与两条本机路径相互独立：`python scripts/portable_demo.py` 可在没有云账号时阅读随包数据；配置自己的 DeepSeek Key 后运行 `--interactive`，可在本机调查、规划并保存说明文档。创建飞书任务使用单独的飞书 API worker。当前云浏览器执行器面向本项目已授权的 Sense2Act 页面，不是任意第三方网站的通用操作器。

## 首次配置

1. 准备自己的 AgentArts 运行时和云浏览器，取得运行时调用地址、版本、运行时 API Key、浏览器地域/名称/数据端点及浏览器 API Key。资源开通步骤见[接入准备](../../deploy/agentarts-setup.md)顶部；该文件后面的日期分节是历史联调记录。
2. 将仓库中的 `deploy/agentarts.env.example` 复制为根目录 `.env.agentarts`，在本机填写对应字段。该文件被 Git 忽略，云密钥不要写进前端的 `VITE_*` 变量。常规后端使用的 `INTERNAL_API_KEY` 仍从本机 `.env` 读取。
3. 给 Sense2Act 前端和同源 `/api/v1` 提供一个受保护的 HTTPS 根地址，填入 `SENSE2ACT_PUBLIC_BASE_URL`。云浏览器无法直接访问你电脑上的 `127.0.0.1`；根地址不要附加 `/#/...` 或 `/api/v1`。对外开放前应换掉示例登录密码和内部密钥，并限制入口访问。
4. 在云浏览器中自行完成入口和 Sense2Act 登录，取得实际会话 ID，填入 `AGENTARTS_BROWSER_SESSION_ID`。将该会话登录的 Sense2Act 用户 ID 填入 `AGENTARTS_EXECUTION_OWNER_ID`，两者必须对应。人工接管浏览器后需把控制权交还智能体。执行器不会创建会话、输入密码或续期登录。
5. 在本机 Python 环境安装脚本所需的 `agentarts-sdk` 和 `Pillow`。云端会话、受保护入口和前端页面布局都可能变化，执行真实任务前先检查当前状态；现有网页定位器按 1280×720 云浏览器画面开发。

## 启动与检查

在**常规 Compose 环境**中启动 API 和前端，确认登录正常。下面命令在仓库根目录执行，`python` 应指向已经安装上述依赖的本机环境：

```bash
python scripts/agentarts_browser_smoke.py
python scripts/check_agentarts_session.py --status
python scripts/agentarts_execution_worker.py --dry-run
```

第一条只验证云浏览器访问公开测试页；第二条检查配置的会话；第三条只读待办队列，不领取任务。确认会话登录、HTTPS 入口和账号一致后，可运行：

```bash
python scripts/agentarts_execution_worker.py
```

需要用 AgentArts 运行时承担规划时，另运行 `python scripts/agentarts_planning_worker.py`。同一计划队列只保留一个规划 worker；不要同时运行它和本机规划 worker。前端在选定报告后发起任务，用户审阅草稿并确认授权，云执行器才会领取任务。执行结果应在任务页打开产物并核对回读；遇到中断或结果未知，先检查是否已保存，不要盲目重发。

## 已验证范围与携带内容

本项目曾在已配置的云账号、受保护 HTTPS 入口和已登录浏览器会话下，完成业务事项的真实网页保存与刷新回读；说明文档云保存路径也有本机联调。每次复现仍取决于当前云资源、会话和网络。随仓库的 `demo-data/` 只有已保存的调查与文档数据，不含 AgentArts 密钥、浏览器会话、原始上传视频或云服务额度。要只看已有成果，请从[可移植演示说明](可移植演示与既有数据说明-20261210.md)开始。
