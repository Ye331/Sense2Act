# SignalX 前端

React 19 + TypeScript + Vite 工作台，直连 Sense2Act 后端（REST + SSE）。接口契约见 `../Backend/docs/api-design.md`。

## 运行

```bash
npm install
npm run dev        # http://127.0.0.1:5173，/api 代理到 BACKEND_URL（默认 http://127.0.0.1:8080）
npm run build      # 类型检查 + 产物
```

后端在 IDEA 或 `docker compose` 里跑在 8080 即可；同源代理，无需配置 CORS。全栈容器里由 nginx 提供同样的代理（`nginx.conf`，SSE 关缓冲）。
两处代理都保留浏览器的原始 Host（Vite 不开 `changeOrigin`，nginx 用 `$http_host`）：后端按 Host 与 Origin 判断同源，Host 被改写时登录等 POST 会被当成跨域拒掉（403）。

## 结构

```
src/api/client.ts            唯一的后端客户端：{code,message,data} 解包、JWT、401 回登录、快照/Markdown 文本响应、SSE
src/services/investigations.ts  视图模型：investigation + signal + steps + report 拼成调查任务；步骤文案
src/pages/                   页面（总览、信号、调查、报告、我的 Agent、可信核验、媒体核验、说明文档、证据链工作台、信息源、系统管理）
src/pages/ChainPage.tsx      证据链工作台主页面（导入 / 筛选 / 路径高亮 / omissions，零后端依赖）
src/components/chain/        证据链画布：chainLayout（五泳道确定性布局 + 边样式）、ChainNodes（五类节点 + 泳道头）、ChainDrawer（详情抽屉）
src/types/chainWeb.ts        chain_web.v1 数据契约类型 + 运行时轻校验（校验失败拒绝渲染）
src/components/              通用组件
```

## 证据链工作台（chain_web.v1 只读投影）

消费 agent 侧 `chain-graph --format web` 出件（`.web.json`），展示五泳道证据链
（来源材料 → 抽取事实 → 交叉验证 → 推理关系 → 结论假设）。**前端是只读投影：
不改写 claim 状态、独立根数、结论；校验不过拒绝渲染；internal 材料只显示定位符。**

三个入口：

- 主应用 `#/chain`（登录墙内，侧边栏「资料与关联 → 证据链工作台」）。
- 离线版 `chain.html`（无登录壳）：`npm run build` 时以 `--mode chain-offline`
  单独构建为 IIFE 单 chunk（`scripts/make-offline.mjs` 去掉 module 标记——ES module
  在 file:// 下被 CORS 拦），**双击即可打开**，答辩/离线演示用。
- 深链：`chain.html?src=<同源 json 路径>&open=<detail_ref>` 自动加载并直开某条
  详情（也是 headless 截图验收的通道）。

出件方法（agent 目录）：

```bash
python -m sense2act chain-graph --event-id <id> --db data/<库>.db --format web --out runs/xxx.web.json
```

视觉规范：审计卷宗风（低饱和五泳道色 + 三重编码），变量组在 `src/pages/chain.css`
的 `.chain-page` 作用域，复用 `brand.css --s2-*` 基础色板。

“我的 Agent”任务详情在同一任务内切换内容与对话；内容页展示原始目标、补充要求、计划和产物，对话页用于提出修订。可移植启动、历史案例和交互运行条件见[仓库 README](../README.md)及[可移植演示说明](../docs/演示交付/可移植演示与既有数据说明-20261210.md)。

## 数据流

- 登录：`POST /auth/token`（邮箱 + 密码），token 存 `localStorage`，失效（401）回到登录页。
- 全局通知：`GET /stream?token=` 订阅 `signal_created / report_ready / investigation_completed / source_degraded`，到达即刷新数据。
- 调查详情：进行中的调查订阅 `GET /investigations/{id}/stream?token=`，Agent 每上报一条步骤，时间线实时更新；断线由 EventSource 带 `Last-Event-ID` 自动补发。
- 步骤按 `cursor` 翻页读全；报告按 `investigation_id` 查询（一调查一报告）。
- 新闻信号：命中 `news_event` 的信号按监测主体展示，详情逐篇列出归组的报道（来源 · 原文日期）。
- 角色：系统管理与信息源写操作仅 admin 可见；后端独立鉴权。
