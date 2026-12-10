# Sense2Act · SignalX

招投标商机发现与情报调查平台：**采集公告与新闻 → 发现信号 → Agent 深度调查 → 带证据链的报告 → 反馈迭代**。

市面产品回答"发生了什么"，Sense2Act 回答"这件事查实了没有、哪些还没查清、依据是什么"。

## 查看已完成的调查与说明文档

下载包含 `demo-data/` 的仓库版本后，安装 Docker Desktop（Docker Compose v2.24.4+）和 Python 3.10+，在仓库根目录运行：

```bash
python scripts/portable_demo.py
```

脚本会生成仅供本机使用的 `.env.portable`，在独立容器和数据库中恢复 Apple、Amazon、南通三个已完成案例。打开 `http://127.0.0.1:15200/`，使用 `analyst@sense2act.local` 和 `.env.portable` 中的 `SEED_ANALYST_PASSWORD` 登录，即可查看调查、报告、任务核验、媒体记录，并下载已保存的 Markdown 说明文档。再次运行会保留隔离数据库。详细范围与操作见 [可移植演示说明](docs/演示交付/可移植演示与既有数据说明-20261210.md)。

这套演示包含已保存的证据快照和媒体抽样结果，不含原始上传视频或云端会话。要用自己的 DeepSeek Key 在本机处理新调查及“我的 Agent”说明文档任务，在首次档案启动生成 `.env.portable` 后填写其中的 `DEEPSEEK_API_KEY`，再运行：

```bash
python scripts/portable_demo.py --interactive
```

交互模式会启动真实调查 agent、本机规划 worker 和本机文档 worker。新调查须选择已入库的起始材料；“我的 Agent”草稿须经用户确认，保存并独立回读后才能下载。外部网页办理仍需另行配置云执行器。切回零密钥档案模式前，先按[可移植演示说明](docs/演示交付/可移植演示与既有数据说明-20261210.md)停止交互 worker；隔离数据库及已生成成果会保留。

要从一份已核验的说明文档创建飞书跟进任务，可在 `.env.portable` 中设置 `FEISHU_APP_ID`、`FEISHU_APP_SECRET` 和可选的 `FEISHU_ASSIGNEE_OPEN_ID`、`FEISHU_TASKLIST_GUID`，然后重新运行 `python scripts/portable_demo.py --interactive`。本机 Feishu worker 通过认证后，文档页会出现任务预览和明确的创建按钮；创建后独立回读标题、正文、负责人及可选清单。详情、权限和未知结果处理见[飞书任务本机执行说明](docs/演示交付/飞书任务本机执行说明-20261210.md)。未配置飞书应用时，页面不显示该入口。

平时使用的常规环境也可启用这项功能：在本机 `.env` 或 `.env.portable` 配置飞书应用、负责人 `open_id` 和 `DEEPSEEK_API_KEY`，先运行 `python scripts/start_regular_feishu.py --check`，再运行 `python scripts/start_regular_feishu.py`。脚本读取本机配置并启动飞书执行、飞书文档草稿和任务需求补全 worker，不把密钥写入仓库。已核验文档页可让 Agent 起草标题、正文和负责人建议；若“我的 Agent”原任务明确提到飞书，保存文档后会自动起草一次。用户检查最终字段并点击确认后才创建真实飞书任务。常规 Compose 默认页面为 `http://127.0.0.1:5173/`；若你自行配置了端口覆盖文件，以 `docker compose ps` 显示的地址为准。具体操作见[飞书任务本机执行说明](docs/演示交付/飞书任务本机执行说明-20261210.md)。

“我的 Agent”现支持先补全需求：在选定报告后输入“创建一个飞书跟进任务”或“生成一份文档”，缺少用途时会给报告相关选项，也可自己填写；要求完整时直接展示待确认草稿。文档草稿确认后进入原核验与保存流程；飞书草稿可直接在本页确认创建，无需先交付一份说明文档。飞书的最后一步仍由用户点击确认触发，结果由远端独立回读。使用步骤与实测边界见[可移植演示说明](docs/演示交付/可移植演示与既有数据说明-20261210.md)和[飞书任务本机执行说明](docs/演示交付/飞书任务本机执行说明-20261210.md)。

任务草稿形成后，可在原任务对话继续提出修改；文档已经保存时也可在原任务说“缩短结论、补充地区核查步骤”。明确说“用英语写”后，下一版计划、说明文档草稿和 Agent 回复会使用英语；以后还可明确要求改回中文。Agent 会重新核验并给出待确认的新草稿，用户确认后同一文档追加新版本并独立回读。文档页可切换、阅读、分别下载历史版本；旧飞书任务仍关联原文档版本，新版不会自动更新远端任务。功能需要实际规划 worker 在线；零密钥档案模式只提供已保存版本的阅读和下载。当前随包的原三案例仍是各自第 1 版，本机隔离库实测的 Apple 第 2 版尚未重打包。具体范围见[可移植演示说明](docs/演示交付/可移植演示与既有数据说明-20261210.md)。

规划正在排队或生成时，任务对话会提示等草稿出现后再发送修改；这段时间的修改请求不会被接受或默默记为已处理。简短文档指令先经过需求补全，补全草稿出现后可要求重写；确认进入正式规划时，原始指令、每轮回答和修改意见会与整理后的目标一并提交。

任务详情右侧可切换“任务内容 / 任务对话”：内容页保留原始目标和后续补充要求原文，并显示计划、已核验产物与下载入口；对话页可继续提出修改。规划或保存进行中可以先写文字，待当前阶段结束后再发送，未发送文字在两个视图之间切换时会保留。

## 可选：AgentArts 云端办理

AgentArts 在本项目中承担两项可选工作：使用已部署的云运行时规划任务，以及使用已登录的云浏览器执行**用户确认过的**保存动作。执行器会在 Sense2Act 的业务事项或说明文档页面保存产物，再由系统回读核对；它不会替用户自动登录，也不提供任意外部网站的通用自动操作。飞书任务走上文的本机飞书 API worker，与 AgentArts 云浏览器是两条独立路径。

首次下载后，无需 AgentArts 就能阅读随包案例；配置自己的 DeepSeek Key 并启用 `--interactive` 后，也可在本机调查、规划和保存说明文档。要复现 AgentArts 云端办理，还需自己的已部署运行时和浏览器、有效的云会话、从云浏览器可访问的受保护 Sense2Act HTTPS 地址，以及本机 `.env.agentarts`。仓库不包含云密钥或会话。具体配置、启动命令与已验证边界见[AgentArts 云端办理说明](docs/演示交付/AgentArts云端办理说明-20261210.md)。

## 架构

```mermaid
flowchart LR
    CO[collector<br/>常驻采集] -->|领取 ingest-queue<br/>POST documents · ingest-runs| API
    subgraph Backend [Backend · Spring Boot + PostgreSQL]
        API[REST + SSE<br/>状态机 · 留痕 · 证据 · 报告]
    end
    SW[signal-worker<br/>招投标 + 新闻检测] -->|GET detection-queue<br/>POST signals| API
    API -->|EMBEDDING_ENDPOINT| SA[signal-api<br/>/embed · bge-small-zh]
    AG[agent<br/>Sense2act S1–S7] -->|领取 · steps · evidences<br/>report · complete| API
    FE[frontend<br/>React] -->|REST + SSE| API
```

后端是唯一的数据与流程中枢：外部服务只调后端、互不直连；所有不变量（状态机、轮次/预算上限、证据引用）在后端强制。

| 环节 | 谁做 | 怎么交接 |
| --- | --- | --- |
| 采集 | `collector` 的 `python -m collector` | 领取到期信息源（前端「信息源管理」配置），复用 agent 的爬虫适配器抓取，`POST /internal/documents`（去重、快照、机构归一、基线），`POST /internal/ingest-runs` 回报健康度 |
| 信号 | `signal-service` 的 `python -m bridge` | 拉 `detection-queue`。招投标公告：取同单位历史跑检测；新闻：从快照读原文时间，按主体与事件归组、多来源共振评分。命中 `POST /internal/signals`，评分达策略阈值后端自动立项 |
| 调查 | `agent` 的 `python -m sense2act worker` | 领取 `created` 调查 → `start` → `context` 装配信封（招投标 → tender，新闻 → rumor）→ S1–S7 循环；台账每条决策实时回写为 steps / questions / evidences |
| 报告 | agent 提交，后端校验 | 每条结论必须引用已登记证据；fact / inference / speculation 分开；`complete` 后信号 confirmed |
| 呈现 | `frontend` | REST 读数据，SSE 实时看调查时间线与全局通知；反馈写回 |
| 语义检索 | `signal-service` 的 `/embed` | 后端 `EMBEDDING_ENDPOINT` 线约，与检测共用同一个 512 维模型 |

字段级映射见 [docs/integration.md](docs/integration.md)；后端接口契约见 [Backend/docs/api-design.md](Backend/docs/api-design.md)。

## 目录

```
Sense2Act/
├── Backend/          Spring Boot 后端：数据、流程、契约（文档在 Backend/docs）
├── collector/        常驻采集：领取到期信息源 → 抓取 → 推文档（适配器复用 agent/sense2act/crawler）
├── signal-service/   信号服务：招投标/新闻检测算法 + bridge/（后端检测 worker）+ /embed
├── agent/            Sense2act 调查 Agent：S1–S7 循环 + sense2act/bridge/（后端调查 worker）
├── frontend/         SignalX 工作台：React + Vite，直连后端
├── scripts/demo.py   全链路演示（招投标 + 新闻）
├── docs/             跨组件文档
├── deploy/           服务器部署：生产变量模板、宿主机 nginx 示例、步骤说明
├── .github/workflows/ci.yml   按目录只跑改动组件的测试
├── docker-compose.yml / docker-compose.prod.yml / .env.example
└── _archive/         重构前的原始压缩包（不入库）
```

## 快速开始（全栈容器）

前置：Docker Desktop。

```bash
cp .env.example .env              # 默认值即可跑；国内网络把 HF_ENDPOINT 改成 https://hf-mirror.com
docker compose up -d --build      # 首次构建会下载 CPU 版 torch 与语义模型
python scripts/demo.py            # 招投标与新闻两条链路：入库 → 检测 → 立项 → 调查 → 报告
```

打开 http://127.0.0.1:5173 ，用 `analyst@sense2act.local / analyst123` 登录（另有 `admin / admin123`、`viewer / viewer123`）。
这组固定密码仅适用于本节的常规全栈容器；`15200` 端口的可移植演示使用 `.env.portable` 中随机生成的 `SEED_ANALYST_PASSWORD`，不能用 `analyst123` 登录。
demo 运行时打开对应调查页，可实时看到 Agent 的每一轮查证。`--scenario tender|news` 只跑其中一条。

两条演示链路：

- **招投标**：「XX市第一人民医院」4 条历史公告 + 1 条 480 万 AI 辅助诊断招标 → 金额与新颖性异常信号 → 调查。
- **新闻**：4 家媒体对"科大讯飞等联合发布智能化工大模型 3.0Pro"的真实报道 → 竞品动态信号（4 个独立来源共振）→ 传闻核实调查。样本日期为 2026-08-31 / 09-03，平台新闻配置回看 180 天，2027-02 底前有效。

Agent 默认 `AGENT_MODE=replay`：招投标信号回放 `agent/examples/tender_medical_ai`，新闻信号回放 `agent/examples/ai_model_release`，零 key、结果可复现，写回后端的是真实的调查、证据和报告。
接真实模型：`.env` 里设 `AGENT_MODE=live` 和 `DEEPSEEK_API_KEY`，再 `docker compose up -d agent`。

真实数据：在前端「信息源管理」新增信息源（适配器如 `ccgp` 中国政府采购网，采集配置写关键词、品目等，见 [collector/README.md](collector/README.md)），采集服务到点自动抓取入库。

## 服务器部署

```bash
cp deploy/prod.env.example .env       # 填强随机值;必填项留空会拒绝启动
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
```

宿主机 nginx 终止 TLS 后反代到前端容器（`deploy/nginx.conf.example`）。完整步骤、更新与备份见 [deploy/README.md](deploy/README.md)。

## 本地开发

各组件可单独在 IDE 里跑，其余用容器补齐：

```bash
docker compose up -d postgres signal-api      # 数据库 + 向量端点
# Backend：IDEA 运行 BackendApplication（local profile，连 localhost:5432）
#   环境变量 INTERNAL_API_KEY=local-dev-internal-key，EMBEDDING_ENDPOINT=http://127.0.0.1:8001/embed（可选）
cd frontend && npm install && npm run dev     # http://127.0.0.1:5173，/api 自动代理到 8080
cd agent && INTERNAL_API_KEY=local-dev-internal-key python -m sense2act worker --mode replay
cd signal-service && INTERNAL_API_KEY=local-dev-internal-key python -m bridge   # 需本地语义模型，见其 README
cd collector && PYTHONPATH=../agent INTERNAL_API_KEY=local-dev-internal-key python -m collector
```

## 测试

| 组件 | 命令 |
| --- | --- |
| Backend | `cd Backend && mvn -B verify`（Testcontainers，需 Docker） |
| signal-service | `cd signal-service && python -m pytest -q`（Windows 加 `PYTHONUTF8=1`） |
| agent | `cd agent && pip install -r requirements.txt && python -m unittest discover -s tests -p "test_*.py"`（Windows 加 `PYTHONUTF8=1`） |
| collector | `cd collector && pip install -r requirements.txt && PYTHONPATH=../agent python -m unittest discover -s tests -p "test_*.py"` |
| frontend | `cd frontend && npm run build`（含类型检查） |

CI（`.github/workflows/ci.yml`）在 push / PR 时按改动目录只跑相关组件，命令与上表一致；后端改动的 PR 另跑 oasdiff 契约破坏性检查。
三个 worker 各有契约测试（`collector/tests`、`signal-service/tests/test_bridge*.py`、`agent/tests/test_bridge.py`），用假后端校验与后端一致的不变量。

## 当前边界

- **真实模型**：默认 replay 只回放两个录制案例；live 模式需要 DeepSeek key，真实公告上的调查质量、token 消耗与耗时还没系统测过。
- **采集范围**：已接中国政府采购网、天津政采、乙方宝（仅列表级）和头条/南周/央视/搜狗微信（新闻检索）。不做验证码对抗、签名逆向、代理池；被拦截如实回报，源健康度随之降级。
- **新闻监测主体**：由 `signal-service/signals/news/platform.json` 配置（医疗 AI 竞品与行业主体），换监测对象改这个文件，或用 `SIGNAL_NEWS_CONFIG` 指向别的配置。
- **前端 Mock 已移除**：页面只读真实后端。原 Mock 版本在 `_archive/前端.rar`。
