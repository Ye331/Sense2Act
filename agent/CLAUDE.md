# CLAUDE.md · Sense2act 开发约定（新会话/新成员必读）

> 仓库：面向企业直接使用的企业情报调查 Agent（S1–S7 调查循环、claim 三态台账、
> 本地采集框架）。架构全貌、开关和操作手册见 `README.md`；本文件只保留**当前状态、
> 稳定开发契约、门禁、陷阱和高频命令**。历次施工细节查对应实施方案、
> README 更新日志和 Git 历史，不在这里重复。

## 1. 当前状态（2026-11-11）

### 1.1 已完成并验收

- **证据链详情稳定性、节点防重叠与结论同源补全**已完成（2026-11-11，
  本地工作树未提交；施工单：`D:\大创参考\实施方案\证据链详情稳定性、节点防重叠与结论同源补全-施工单-20261111.md`）：
  `gap` 支持 object/string/null，前后端严格验型并专门渲染，抽屉加局部 Error
  Boundary；c20/c21/c23 及全可见节点遍历 `pageerror=0`。事实卡三行限幅，
  实测最大 190.4px，高度模型/row 回填为 196/224px；结论卡最大
  170.3px，模型/row=176/210px；`verify-lines` 新增节点×节点硬门禁，
  c14/c19 与全场重叠均为 0。新增 `conclusion_present.py` 作为报告/Web
  共享结论投影，h1/h2/h3 均带假设说明、当前判断、依据、缺口、改变
  条件、下一步和快照来源；h3 明确“潜在机会≠可执行商机”，c18/c19
  仍为待证实。主链保持 54 节点/118 边/28 claims/16 已证实+12 待证实/
  独立根 1/h3 chosen。验收：全量 Python `1128 OK, 1 skipped`，前端
  typecheck/build 与 demo、demo+同源、忻州全几何/交互门禁全绿；新增
  `chain_semantic_xinzhou_gap_c20.png` 和 `chain_semantic_xinzhou_conclusion_h3.png`。

- **证据链语义分层、事实归并与推理增强**已完成（2026-11-11，本地工作树未提交；施工单：`D:\大创参考\实施方案\证据链语义分层、事实归并与推理增强-施工单-20261111.md`）：保持主链 `claims=28`、`supported/pending/contested=16/12/0`、唯一根 `h3` 及 `h1/h2` runner-up 不变；新鲜产物 `agent/runs/chain_web_xinzhou_semantic_r1.json` 为 `54 nodes / 118 edges`、默认可见 `44`，证据状态为 `supported=14 / contested=0 / unadjudicated=3 / no_direct_evidence=4`，含 1 个 `equivalence_group(E2)`（10 个成员）、2 个事实家族（3 个合并成员）和 3 条结构化推理桥。相关测试 `105 passed, 1 skipped`，受影响模块在仓库全量复核中 `132 passed`；前端 typecheck/build、三场景浏览器校验及几何硬门禁通过。

- **chain_web.v1 交互契约 Phase 0**已完成（2026-11-09，方案=
  `实施方案/证据链交互化与专业化-设计方案-20261109.md` §四）：新增
  `sense2act/chain_web_payload.py` 纯投影适配层（`build_chain_web`/`from_graph`
  双入口 + `validate_chain_web` 九条不变量），`chain-graph --format web` 出件
  （strict 校验不过不出件）。五泳道 source/fact/verification/reasoning/
  conclusion；节点 `provenance_ids` 反查、边三向回指；`details` 按 ref 延迟
  加载（摘录≤160 字，全文留台账）；internal 证据压净只留定位符；LLM 旁车
  `sidecar` 诚实标注不冒充裁定；折叠照行式贴身链人看语义；确定性全排序。
  `chain_graph.py`/`chain_svg.py`/`ledger.py` 零改动、台账零写入。23 新测
  （`tests/test_chain_web.py`）。
- **chain_web.v1 交互工作台 Phase 1** 已完成（2026-11-09，`1a4bf79`；方案
  同上 §四，实录=§九.6）：落点全在 `frontend/`（agent 零改动）——
  @xyflow/react v12.12.1 五泳道主链+`src/types/chainWeb.ts` 契约类型
  （校验不过拒渲染）+详情抽屉+筛选/路径高亮+omissions 显式面板；离线版
  `chain.html`（`--mode chain-offline` IIFE+`scripts/make-offline.mjs`，
  file:// 双击可用；ES module 在 file:// 被 CORS 拦=实测坑）；主应用挂点
  `#/chain`；深链 `?src=&open=`；拍板与核实偏差见方案 §九.6。前端自动化
  测试零（vitest 挂账）。Phase 2（ECharts+REST）与 `feat/frontend-ui`
  合流待排；**对该前端所在远端（Ye331/Sense2Act）未经明确指示永不 push。**
- **证据链工作台免选文件直查（梯度0）**已完成（2026-11-11，本地工作树
  未提交；施工单：`D:\大创参考\实施方案\证据链工作台免选文件直查-施工单-20261110.md`）：
  `sync-chain-runs.mjs` 将本地 `.web.json` 同步到被 Git 整目录忽略的
  `frontend/public/runs/` 并全量重建确定性清单；`#/chain` 在无 `?src=` 时
  自动加载最新出件，顶栏可切换 run，404/空清单显式回落到导入态；`?src=`
  优先级、`file://` 纯导入、chain_web.v1 严格校验和两个 file input 均保持。
  `verify-lines` 新增自清理直查场及 404 回落态留图；前端 typecheck/build、
  浏览器全门禁与 Python 全量 `1128 OK, 1 skipped` 通过。
- **证据链工作台 Backend REST 直查（梯度1）原方案已被下条闭环方案吸收**（2026-11-11；
  施工单：`D:\大创参考\实施方案\证据链工作台Backend REST直查-梯度1施工单-20261111.md`）。
  当前真实边界：bridge worker 已实时回写 steps/questions/evidences、提交普通报告并
  complete，但不会自动生成 `chain_web.v1`；因此梯度1不是“Backend 两只读接口”
  的半天小改。施工范围锁定为 P0 worker 复用 `build_chain_web` 严格校验并原子写
  `<investigation_id>/runs/chain.web.json` → P1 Backend 只读挂 `agentdata`，提供
  JWT 列表与 `/investigations/{id}/chain-web` 详情 → P2 前端 REST 主数据源、
  `?investigation=` 直达及任务/报告入口 → P3 Compose replay 全栈冒烟。梯度0与
  file:// 导入保留；本批不做 JSONB、迁表、HTTP 大 JSON 上传，梯度2留给跨主机、
  历史版本和保留策略。原方案曾暂缓且未施工；固定路径、只读共享卷和 REST 骨架继续
  有效，失败语义与新增采集前置项以下条闭环方案为准。
- **忻州证据质量与证据链工作台闭环方案已写定、待施工**（2026-11-11；仓内方案：
  `docs/忻州证据质量与证据链工作台闭环-实施方案-20261111.md`）。现场只读核对基线：
  Agent 台账候选证据 43 条（天津政采 30/官网 10/信号层 2/CCGP 1），Backend 最终登记
  12 条（内部 2/网页 10）；唯一相关 CCGP 忻州公告有 URL 但缺 `published_at`，未登记，
  已登记网页却全部是无关北大人民医院新闻。旧运行栈最终报告 24 条结论中，第 6–24 条
  被旧投影错误回退到同一 E1 信封。该任务目录没有 `chain.web.json`，前端静态清单也只
  有两个 demo。新方案按 P0 采集日期/地域/主体相关性闸 → P1 部署报告治理并新建调查重跑
  → P2 Worker 自动链出件与历史 backfill → P3 Backend 只读 REST → P4 前端动态数据源
  → P5 Compose 忻州冒烟施工。它吸收并更新上条梯度1方案：**报告是主交付，链生成失败
  不得阻断报告或 completed；必须写 `chain.status.json` 显式降级、可观测且可补生成。**
- **Agent 更新报告内容与前端最小对接已完成**（2026-11-11，本地工作树未提交；施工单：
  `D:\大创参考\实施方案\Agent更新报告内容与前端最小对接-施工单-20261111.md`）：
  demo/忻州审计确认新版结论是 S7 渲染期投影、台账 section 仍留旧稿，原 bridge
  因而漏传；现复用 `build_conclusion_views` 同源投影，把当前判断/依据/缺口/改变
  条件/下一步写入既有 `summary`，2000 字边界改完整行确定性装箱，不再硬切半句或
  引用 ID。`title/claims/action_suggestions/event_extraction` 与 evidence ID 契约不变，
  前端/Backend 零改。bridge 专项 10 passed；全量 1129 passed, 1 skipped；前端
  typecheck/build 通过。梯度1共享卷/REST/跳链仍未做。
- **第八波「行式链与缺口退场」**已完成（照
  `实施方案/证据链卷面改造-行式链与缺口退场-施工单-20261109.md`）：①缺口退出
  人看主图——撤待查证小区、四型徽章、补证通道和翻回行；总览计数、OQ、
  `md-chain` 待查证清单与 JSON `gap` 全量保留，证据形态行保留（=论证语义）；
  ②自研**行式贴身链**升为 HTML/SVG/report 人看主引擎——每行一条推理线，证据堆
  贴身本行左侧，论点/事实组以圆角框包命题行（框名条在框顶，框右缘收束结论），
  `group` 独立列撤销，Graphviz dot 只保留 PNG 直出，「降级布局」注记退役；
  ③「裁定明细」改名「支撑明细」——人看层只列支持/矛盾/时效刷新，未裁/无关
  不逐条（总览计数与 JSON `rulings` 全量不动）。**数据层 `chain_graph.py` 零改动**
  （JSON 全量口径不动）；列头（证据/命题/结论）退役=组名条+自标注卡承载。
- **证据链呈现完整化 B 线**已完成：机器层 `graph.rulings` 全量记录挂账对；
  `s6_verdict` 归档 `quote/reason`，旧台账无键时回落为只列方向（B-2 待查证小区
  已随后被第八波撤出主图，见上条）。详见本地
  `实施方案/证据链呈现完整化-施工单-20261109.md`。
- **I2 研判说明**已完成：代码生成 `verdict_brief` 素材，LLM 只负责“判据×本案”
  措辞，机器执行锚点、数值、升格、实体、形态五闸；句级失败撤句、段级失败整段
  回落。定标探针忻州 r2 + Dalian 双轮 `4/4 PASS`；新录制件 live 仍归 P6。
  详见 `实施方案/报告结论研判说明-I2施工单-20261109.md`。
- **D4 维持偏置闸 + D2 复验收口**已完成：`--flip-guard` 默认 off，进入
  `META_KEYS`（实数 25 键）；off 对旧链零行为。规则来自
  `data/config/flip_rules.json`：7 天冷却（权威反证豁免）、降级需硬反证、
  降级后升回已证实需 2 个独立根、30 天内翻转 `>2` 报警。当事方自述和转述级
  材料只观察、不直接翻转。详见
  `实施方案/动态信念修正-D4+D2收口施工单-20261108.md`。
- **I1 结论启发式、报告文风线一至三批及 P 波、证据链三阶段/批1/批1.5/批2及
  二改**均已施工；稳定行为见下文模块地图和开发纪律，过程记录不再在本文件展开。
- **证据链线条渲染修正批**已完成（2026-11-10，方案=
  `实施方案/证据链线条渲染修正方案-20261110.md`，实录=其 §七；纯前端，
  agent 零改动）：`buildRelPath` 唯一几何源（positions 透传，起笔水平率
  100%）+同列边列间通道贪心分道+长线（泳道差≥2）`zIndex:1` 压卡+hover 邻域
  精准淡化；**计划外根治 Phase 1 遗留 bug**——边样式误读 `data.style`
  （实际在 Edge 顶层）致线色/粗细/虚实/箭头全程未渲染（全灰默认线），透传
  修复后 RELATION_STYLE 全表首次上屏。回归验收
  `frontend/scripts/verify-lines.mjs`（playwright-core+本机 Edge，五断言×
  demo 默认/demo+同源/忻州 r1 三场 20/20）入仓，
  `npm run verify:lines` 可复跑。挂账：MiniMap 全白（nodeColor CSS var 在
  SVG fill 不解析，Phase 1 起观感问题，另批）。
- **证据链图布局与边路由治理施工单四批（P0 诊断器/P1 标签避让/P2b 动态车道
  与列间距/P2a 节点端口分配）**已完成（2026-11-10，`7b3893c`+`a1d4334`+
  `a103d49`+`b1cfed4`，方案=仓库外本地《实施方案/证据链图布局与边路由治理
  -施工单-20261110.md》实录=其 §七；纯前端，agent 零改动）：P0 四指标 [diag]
  只读诊断+P1 labelLayout.ts 避让引擎+P2b 车道不封顶/列间距容量驱动+P2a
  节点端口分配（拍板=高入出度节点溢出扇出；同列折返边目标接右侧 Handle，
  根治非长线穿卡 2/6/5→0/0/0 并转正硬断言）。verify-lines 现六断言+四硬断言
  （①②④+非长线穿卡）+确定性断言，三场 **36/36**（`npm run verify:lines
  -- --xinzhou <忻州.web.json 绝对路径>`）；diag 三场 ①0②0④0，长线压卡
  9/9/15 拍板保留。实测坑四件见施工单 §七与记忆 chain-lines-frontend-pitfalls。
  挂账：长线穿卡待数据复议、P3 全局路由、P4 ELK.js。
- **证据链长线零压卡路由与扇区曲线化（P3）**已完成（2026-11-10，`3660236`，
  方案=仓库外本地《实施方案/证据链长线零压卡路由与扇区曲线化-P3施工单
  -20261110.md》实录=其 §七；纯前端，agent 零改动）：P3-A 长线走物理通道竖缝
  +行间空隙跳越（V 形绕行两级分配+gapFallback 显式注记），根治长线压卡
  9/9/15→**③ 穿卡全量 0/0/0 转正硬断言**；`data.xTurn` 退役改 `route` 点
  序列（渲染≡模型）+`curveK`/`gapFallback`。P3-B2 hub 曲线扇（拍板=直角为
  常态、hub 扇区曲线为例外，唯一命中忻州 E2 出边 15）：贝塞尔退出缝分道+
  端口 P2a 保留+标签 tMin 剔根；**k 下限 50→8 实测坑=贝塞尔回绕**（保序⇒不
  相交仅 x 单调成立，修后 sup×sup 0 对）。P3-C ⑧ 交叉数 [diag] 入仓（先在旧
  几何验证与基线精确一致再开工）；⑧ 读数 demo 95/62、demo+同源 105/70、
  忻州 **153/93（−38%），同源扇区 186 点→4 对达标**；残余交叉（B1 束线/
  ELK 对照）挂账。verify-lines 三场全 PASS+确定性断言；长线 z=1/细线/半透明
  三件套保留（断言②口径零改动）。实测坑四件见施工单 §七与记忆
  chain-lines-frontend-pitfalls。**后续（2026-11-10 同日用户目检）**：B2 曲线
  扇判退役（曲线退出车道致通道收缩，15 线压进 44px 净空带重叠成束）——新
  施工单《实施方案/证据链线条形态统一与交叉区别化-施工单-20261110.md》（仓库
  外本地）已写定待开工：B2 删净回直角+交叉区别化（color-mix 向白混色步进，
  先探针实证）+标签末尾锚定（dy=−12，断言④ 整体改口径）；P3-A 长线路由/
  P2a 端口/F4 hover 保留不动；⑧ 回弹 ~245 量级=拍板接受非回归（单内 §1.2）。
- **最新门禁基线**（本仓 2026-11-11 报告内容最小对接批后复验）：全量
  **1129 OK, 1 skipped**；双回放最近已知基线 **18/18**（claims +
  sections）；三套评测 `rc=0`（Dalian `0.7368` 零扰动）；KB 幂等
  **76 卡 / 628 链接 / 390 证据**；demo/忻州 r1-r2 `--format web` 出件
  目检（strict 过+敏感压净+r2 引文 legacy 回落如实；demo 件 2026-11-10 重出
  含核验/入组边=边 28→44，悬空 14→0）。这里是
  “最近一次已知基线”，改代码后必须重跑，不可把数字当免测证明。

### 1.2 第八波已施工、挂账项（行式链与缺口退场）

第八波主体已施工完成（见 §1.1 首条）。**本波未做、仍挂账**：

1. **支撑明细人话化**：全文+来源+谱系等（去 `_clip_ev` 30 字/引文 40 字裁断），
   涉及行式与清单两处行宽版面，另立小批。
2. **PDF 输出**：计划自动产 `report.pdf + brief.pdf`，Edge headless + print CSS、
   `brief.html` 和开关/meta 形态在施工时细化；与 P6 live 批同批验收。
3. 聚合卡 A 档升级、resume 未裁先过堂、few-shot 多样性未触发、种子表扩充净化
   等遗留，见对应施工单挂账。

### 1.3 待办与协作边界

- **Agent 报告证据治理与前端结构化对接代码施工完成**（2026-11-11；方案：
  `docs/Agent报告证据治理与前端结构化对接-实施方案-20261111.md`，工作树未提交）。
  bridge 已删除普通 claim 的 E1 全局兜底，并把报告证据方向切为 exact：支持与反证
  不再互相替代；只有字段锚与信封原值同时命中的项目名/采购人/金额/日期/编号等基础
  事实可引用 E1。无专属同向证据的终态条目与待证推导进入 `pending_findings`，
  interpretation/meta 进入 `process_notes`。新增 `report_projection.py`，同源输出
  `conclusions/claims/pending_findings/process_notes/attachments`，结构化结论的
  supporting IDs 再与实际提交 claims 取交集，避免 Backend 引用漂移。
  Backend 新增 Flyway V10、稳定 `source_claim_id/status`、四类 JSONB 投影字段以及
  JWT 附件读取接口；附件只接受同调查证据绑定的 png/jpeg/webp、相对 storage key、
  受限大小和匹配 SHA-256，Compose 对 `agentdata` 只读挂载。前端报告页按当前判断/
  已有依据/待补证/改变条件/下一步/事实依据/调查说明分区，图片经鉴权 blob 读取，
  旧报告仍回退 `summary + claims`，不解析 Agent HTML。
  验收：bridge 13/13；Agent 全量 1132 中 1124 通过、1 skipped，另 8 个仅因受限系统
  TEMP 的 Windows rename 权限失败，改用仓内 TEMP 后 8/8 通过；Backend
  `ReportFlowTest` 5/5（含 Flyway V10、旧 Draft 兼容、路径越界、篡改检测）；前端
  typecheck/build 与 Agent/API/Frontend 三镜像构建通过。当前已有 Compose 栈在运行，
  本次未擅自重启迁移其持久数据库；忻州录制信号的部署后浏览器冒烟仍须在获准重启后做。

- **Agent 新报告内容最小对接已收口**（施工单见 §1.1）；当前工作树仍含梯度0与
  语义/布局等未提交改动，后续不得覆盖或清理。梯度1 已被上述忻州闭环方案吸收，当前
  状态是“方案已写定、尚未施工”，不能把静态 demo 直查描述成实时工作台；未经授权不
  commit、不 push。

- **P6/live 合批**：K2 `--kb on` 热路径与集成死锁验收；gist/P 波/I2 新录制件；
  D4 `--flip-guard on` 配对验收；F4、I3；如仍同批则含 PDF。live 前先复跑
  `_s7_probe.py --llm`、`_insight_probe.py --llm` 等对应定标探针。
- Bench v1.0 自包含打包、归一仲裁/别名扩充、Phase 3 专项读数仍挂账，按上级
  项目规划另排，不与当前第八波混做。
- **本仓=开发主阵地**（2026-11-09 迁入；clone 自 github.com/Ye331/Sense2Act）：
  当前分支 `main`，本地领先远端 24 笔待用户 push（`2bee203` 调查引擎快照同步/
  `a3d66d0` bridge 适配/`036f80a` chain_web.v1 Phase 0/`a9b1126`+`b5b159f`
  docs 回填与仓口径适配/`1a4bf79`+`158aeac` Phase 1 前端与 docs/
  `8fc3fde`+`a96abc5` 画布高度两修/`be73dc3`+`5a16e22` 边降噪与标签错位/
  `c2e5aea` 泳道从属边契约增量/`6e83809` barycenter 拓扑对齐/`14cc2b8` 样板同步/
  `63c404c` docs 同步/`38836e6` 线条修正批/`7b3893c`+`a1d4334`+`a103d49`+
  `b1cfed4` 图布局 P0/P1/P2b/P2a/`3660236` 图布局 P3 零压卡路由与扇区曲线化/
  `8583f8e`+本笔 docs 同步；笔数勘误：8583f8e 记 22 漏计自身，实为 23+本笔=24）。
  开工先 `git fetch origin` 查队友新笔（活跃分支 `feat/frontend-ui` 等，勿踩），
  施工前 fast-forward；不照抄旧数字。
- 前身仓 `D:\大创参考\_agent_export`（git.xmu）已转档案：与 origin/fix 同步停
  `0376fa6`，其工作区未提交件已按快照同步进本仓，是否在彼侧补 commit+PR 由
  用户另行决定；本仓禁止用 HEAD 重建、清理或覆盖既有成果。
- **未经用户明确指示不 commit；commit 授权不蕴含 push 授权；未经明确指示永不
  push（两远端均然，尤其 Ye331/Sense2Act）。** PR 由用户亲自操作。不可因
  “已验收”自行 add/commit/push。

## 2. 稳定目录与模块地图

- `sense2act/models/`：Pydantic 模型与枚举；claim 状态只有
  `待证实 / 已证实 / 矛盾`。
- `sense2act/store/`：schema 与 `ledger.py`，**台账唯一写入口**；负责事件、证据、
  claim、状态迁移、判决审计、信封读回、复查和报告历史。`investigate --event`
  从台账恢复信封；纯时钟只可把到期且本轮未触及的 claim 降回待证实，终态翻转
  必须挂证据。
- `sense2act/stages/`：S1–S7 和 clarify/adjudicate/askgate/calibrate/sim_user；
  每文件一环，Protocol 依赖倒置。`s6_verdict.py` 是判决口，`d_hooks.py` 是轮间
  上下文，`s7_report.py` 负责报告，`s7_assets.py` 的图片/截图旁路与 S4–S6
  物理隔离。
- `sense2act/collect/`：平台路由、词族扩展、服务边界闸门；
  `sense2act/crawler/`：本地爬虫，`egress` 是唯一出网和录制点；
  `sense2act/browser_auto/`：浏览器捕获隔离通道，默认 dry-run、有硬限额。
- `sense2act/assemble.py`：上游 v1 批量/v2 统一提交信号转调查信封。
- `sense2act/evaluate.py`、`ask_metrics.py`、`run_meta.py`：评测、澄清指标、运行参数
  配对。Bench 主读数保持 KB-off，避免检索泄漏。
- `credibility.py`、`predicate_form.py`、`predicate_check.py`、
  `corpus_bound.py`、`t1_independence.py`：可信度、谓词形态/充分性、语料边界和
  同源折算；`--predicate-check` 等行为开关默认 off，开启后必须与录制 meta 配对。
- `ess_present.py` 与 ESS 规则：判决后只读派生，S6 不反向 import；规则条件在代码、
  数值在 `ess_rules.json`，分数永不直接决定 claim 状态。
- `delta_report.py` / `delta_present.py`：按秒级结算锚做跨 run 修正呈现；首跑无锚
  零痕迹，锚粒度须与 ledger `_now` 一致。
- `kb_store.py` / `kb_derive.py`：独立 `kb.db` 对主库只读派生，卡只存引用不复制
  状态，派生幂等、时间戳取源数据；对象卡只收世界断言。
- `kb_retrieve.py`（K2）：S3 第四通道，默认 off；只服务正卡区且 public，internal
  永不进 prompt；复曝继承 lineage，不虚增独立根；`--kb-path` 版本纳入回放配对。
- `kb_import.py`（K3）与 `kb_check.py`（K5）：内部上传及规则卡比对。规则卡是尺子
  不是证据；每格仍走三态，文本沉默不等于否认，数值谓词只信结构化属性。
- `kb_chain.py`（C1）：查询时现算结论/时序/话题/履历/假设五投影，不在 kb.db
  固化链；敏感信息只出存在性和定位符。
- `chain_graph.py`：证据链**机器层第一公民**，确定性装配 nodes/rows/supports/
  rulings/gaps/fusions/meta；人看层折叠不得改写这里的全量口径。
- `chain_gen.py`：可选 LLM 旁车（极性、通道、材料概括、分组、章首、解读锚、
  命题级融合）；人工 seeds 优先，所有结果必须经过成员、覆盖、数字、形态、白名单、
  指纹等机器闸；invalid 不落库，insights 永不回流判决。
- `chain_svg.py`：人看链投影。第八波已把**行式贴身链**扶正为 HTML/SVG/report
  主引擎（每行一条推理线，证据堆贴身本行，论点/事实组圆角框包命题行，框右缘
  收束结论）；Graphviz dot 只保留 `render_chain_png` PNG 直出（`_dot_source`
  仍供 PNG）；`render_chain_svg` 恒走行式（`engine` 参数保留签名）。「裁定明细」
  已改名「支撑明细」（`ruling_list_lines` 只列 `DRAW_RULINGS` 三类）。
- `chain_web_payload.py`：chain_web.v1 **交互契约适配层**（纯只读投影，消费
  graph+台账证据明细/实体/状态史，零 LLM 零网络零写台账）；`--format web`
  出件=前端证据工作台数据源；internal 压净、旁车诚实标注、确定性全排序；
  strict 校验失败不出件。Phase 1 前端将消费本契约。
- `bridge/worker.py` 当前（2026-11-11）只负责调查、报告提交和 complete，**尚未自动
  生成 chain-web**；`frontend/public/runs/` 只是构建期/开发期静态样本，不代表最新
  调查。后续以闭环方案为准：worker 生成 `chain.web.json + chain.status.json`，Backend
  只读 REST 提供，前端按 investigation/latest ready 加载；链失败软降级但必须可见。
- `data/config/`：可信度、ESS、KB、平台、别名、官网、呈现和翻转规则的唯一版本化
  来源。`claim_present_rules.json` 管壳词、分流、报告短语、桥/汇流/融合阈值；
  `flip_rules.json` 独立管 D4。缺文件/缺键的关闭语义按各模块测试，不得硬编码兜底。
- `examples/`：端到端 fixture 与上游示例；`eval/`：cases/invariants/bench/sweep；
  `tests/`：单元、回放、验收和诊断工具。

## 3. 不可变架构纪律

1. **分权**：触发、钩子、验票、状态转换和最终判决一律由确定性代码负责；LLM
   只出意见、措辞、摘要或旁车。LLM 输出不能直接成为 claim 终态。
2. **失败不伪装**：采集失败走 8 态回执，不装 empty；查不到保持待证实并进入 OQ；
   无效 LLM 旁车/文案整项拒收、回落或零痕迹，不伪造成功。
3. **三态只属于 claim**：解读、假设、规则卡、ESS 和证据本身不冒用三态。双权威
   口径冲突判矛盾，不压成已证实；终态 claim 仍可被新证据触及并复验。
4. **独立根纪律**：同源转载十家仍是一根；近重复查重/同文归并与 lineage_root
   独立性是两件事，不得混用。一般需独立根 ≥2，权威登记源单源例外按判决规则。
5. **机器层完整、人看层克制**：台账、附录 B、result/graph JSON 留全量核对口径；
   报告可确定性过滤、折叠、转写，但不能改状态或吞掉计数。最高呈现纪律是
   **读者不知情**：报告读者不了解 agent loop，判决梯、轮次、台账动词、内部机制名
   不进入人看正文；零信息过程行整行省略。
6. **回放配对**：录制件必须与管道版本、`event_id`、行为参数、writer/provider、
   人答和 claim 集配对。`event_id` 参与 `{event}:E{n}`；回放对照必须同时比较
   claims 与 sections。参数不一致应由 `run_meta` 以 rc=2 拒绝，不能勉强跑。
7. **规则表是真源**：凡版本化数值必须从配置读取，不准代码常量兜底；回归测试必须
   含“改表即生效”。当前 D4 锚值是 7 天、2 根、30 天内 >2 次，`META_KEYS=25`。
8. **live 不可被离线替代**：跨层路由、采集、KB、录制/回放或外部模型改动，即使
   全量离线绿也可能合谋死锁；必须做 live 热路径验收。
9. **fixture 语义冻结**：fixture 是回归基线；流程或 claim 集改变时要显式说明并
   同步录制，不能静默修到测试绿。新源、新环节必须带 fixture 测试。
10. **敏感与外发**：internal 内容不进外部 prompt；图片附件旁路不参与 S4–S6
    判决；任何新增出境/外发点先过现有泄漏墙和授权边界。

## 4. 开发与验收门禁

### 4.1 改动纪律

- 改 S1–S7、钩子或判决前，先读对应架构/施工单，勿轻易推翻 S1a/S1b 分工、
  S6 判决梯、三态和分权边界。
- 改 prompt 后必须：真实样例定标 → `--record` 固化 → replay 回归；探针通过不能
  代替新录制件。
- live 异常第一步是 `python tests/_inspect.py <db>` 查 claims/transitions/sections/
  判决/降级，不凭感觉猜。
- 新采集源三步：adapter（只依赖注入 `http_get`，8 态失败不伪装）→ registry 注册
  → fixture 单测。
- 测试只增不减；旧断言因语义演进修改时须写明原因。文档压缩、注释清理不借机改
  行为。

### 4.2 五门禁

1. **全量**：`PYTHONUTF8=1 python -m unittest discover -s tests -p "test_*.py"`。
   `PYTHONUTF8=1` 不可省：Windows GBK 下父进程可能错误解码子进程 UTF-8。
2. **双回放**：`PYTHONUTF8=1 python tests/_planb_replay.py --all`，比较 18 案
   claims + sections，录制产物零扰动。
3. **三套评测**：`eval/cases`、`eval/invariants`、`eval/bench` 均 `rc=0`。
4. **KB 幂等**：`tests/_kb_verify.py --suite eval/bench`，核对派生、门槛、哈希、
   主库零写入。
5. **专项验收**：按改动选择真模型探针、旧台账重渲染、demo 四格式目检和 live
   集成；热路径改动必须 live。

## 5. 高频陷阱（症状 → 根因 → 必须动作）

- `ReplayLLM` 报期望 stage 与下一条不符：fixture 与流程错位；同步管道对应录制，
  意见必须覆盖该 claim 当时全部证据（含复验轮和信封 E1）。
- 判决静默掉回待证实：常见于 replay `event_id` 不一致，证据前缀全部验票失败；
  回放必须使用录制时 event id。
- claims 一致但报告失真：writer/provider 没按 `live or replay` 同侧装配，或只比了
  claims；必须比较 sections，可 hook `ReplayLLM.generate_json` 打印 want/next。
- 改信封字段后大量引用失效：证据编号按入账顺序，信封种子在前；fixture 引用应
  脚本化平移，不手改漏项。
- interactive/mixed 回放错位：`meta.ask_answers` 必须按问题文本逐项配对；缺键是
  半配对 rc=2，空列表是合法零问询。
- 远程回执校验炸：`SourceReport` 必须含 `message`（`extra=forbid`）。
- S6 调用倍增：provider retry 必须为 0，重试只放验票引擎外层。
- 关联结果异常：回放基线常用 `--assoc entity`，live 用 `entity_text`；不要混跑。
- 时间字段触发 Pydantic 错：toutiao 等解析所有分支必须返回 ISO 字符串，不留
  `datetime` 对象。
- 工具误路由：history 关键词必须窄（如“历史中标”而非“历史”）。
- Windows 中文脚本乱码：临时脚本用 `sys.stdout.reconfigure(encoding='utf-8')`
  或 `PYTHONUTF8=1`；PowerShell 续行符是反引号，不是 `^`，长命令优先单行。
- 已证实条目无法翻转：关联/挂账必须面向**全部 claim**，终态也可被新证据触及。
- 探索器反复命中同 URL：egress 有运行内 URL 记忆缓存；不要删掉缓存来掩盖路由问题。
- 同题 N 稿被误当 N 根：simhash 查重归并 ≠ lineage 独立根折算；同题异文不合并，
  报告标〔同题 N 稿〕。
- 人答审计破 schema：复用 `kind='澄清'` payload，勿新增 decision_log kind；
  假设覆写只钉 standings，不动 claims/transitions；人答根为 `human`。
- 合成 fixture 后续 stage 平移：空种子零采集时 S5 派生短路，不消费 `s5_derive`；
  不要多塞该条目。
- 金标并发覆盖：同一文件只允许单会话写，改 `evaluate.py`/golden 前查 git log；
  权威源为 `eval/sweep2/ai2_middle/golden.json`。跨 run 的 A_w 受冻结撞号影响，
  不可直接横比。
- 离线全绿但 live 51 次空转：深搜措辞、tools 路由和 service 早退可合谋死锁；
  跨层改动必须 live 验收，不能拿单层测试替代。
- 版本化参数改表无效：代码里出现了常量兜底；参数只从规则表取，并保留敏感性/
  “改表即生效”测试。
- Delta 漏同秒修正：结算锚必须与 ledger 一样为秒级；微秒锚与秒级 transition
  字符串比较会错分锚前后。
- Mermaid 机器对账图语法/截字：标签先过 `_mq()`；查实分组只收已证实 claim。
  Mermaid 已不是人看主载体，勿为修旧图破坏 chain JSON/SVG 主链。

## 6. 运行速查

```powershell
# 全量与核心门禁
PYTHONUTF8=1 python -m unittest discover -s tests -p "test_*.py"
PYTHONUTF8=1 python tests/_planb_replay.py --all
python -m sense2act evaluate --suite eval/cases
python -m sense2act evaluate --suite eval/invariants
python -m sense2act evaluate --suite eval/bench

# 离线回放（供应商 B）
python -m sense2act investigate --envelope examples/supplier_b/envelope.json --replay examples/supplier_b/responses.json --seed examples/supplier_b/evidence_seed.json --refresh-plan examples/supplier_b/refresh_plan.json --event-id evt_supplier_b --db data/t.db

# 真模型 / 真采集（需 .env；采集 live 必配 --crawler）
python -m sense2act investigate --envelope examples/xhs_opensource/envelope.json --live --record runs/recorded/l.json --seed examples/xhs_opensource/evidence_seed.json --event-id evt_x --db data/t.db
python -m sense2act investigate --envelope examples/news_ev/envelope.json --live --crawler local --assoc entity_text --record-collection runs/recorded/eg.json --event-id evt_n --db data/t.db

# 异常先查账
python tests/_inspect.py <db>

# 上游批信号装配
python -m sense2act assemble --batch examples/upstream_topk/agent_top_k_samples.json

# KB 派生、验收、规则比对与 live K2
python -m sense2act kb-derive --suite eval/bench --kb data/kb.db
PYTHONUTF8=1 python tests/_kb_verify.py --suite eval/bench
python -m sense2act kb-check --kb data/kb.db --db <主库...> --rule <规则卡名> --subject ent_self
python -m sense2act investigate --envelope <信封> --live --crawler local --kb on --kb-path data/kb.db ...

# 证据链：出图零 LLM；旁车生成需 DEEPSEEK_API_KEY
python -m sense2act chain-graph --event <id> --db <主库...> --kb data/kb.db [--claim <条目>] [--format json|md|svg|html|png|md-chain] [--out <路径>] [--seeds <seeds.json>]
python -m sense2act chain-gen --event <id> --db <主库...> --kb data/kb.db [--seeds <seeds.json>]

# 旁车/报告定标与旧账重渲染
PYTHONUTF8=1 python tests/_fusion_probe.py --db <主库> --event <id> [--llm --rounds 2]
PYTHONUTF8=1 python tests/_s7_probe.py --db <主库> --event <id> [--llm --rounds 2] [--sections 背景,结论]
PYTHONUTF8=1 python tests/_insight_probe.py [--db <主库...>] [--event <id>] [--llm --rounds 2]
python tests/_render_report.py <db> <event_id> <envelope.json> <run_dir>
PYTHONUTF8=1 python tests/_chain_demo_v3.py [--put-sidecars|--register-reborn]
```

配对硬约束：`--replay` 必须配 `--seed` 或 `--collect-replay`；`--crawler` 只配
live 或双回放；`--record-collection` 必须配 crawler；任何进入 `META_KEYS` 的行为开关
在录制和回放两侧一致。完整开关表、K3 导入、K5、图片附件、主动澄清和复查命令见
`README.md`。产物默认在 `runs/<event_id>/`：`report.md`、`brief.md`、
`report.html`、`result.json`、`audit.json`。

## 7. Git、隐私、归档与红线

- 开工先看 `git status`，必要时 fetch 后核对 `origin/fix`；工作区有既有改动时按
  文件辨认写权，不覆盖、不清理、不擅自 stash。提交和推送遵守 1.3 的授权纪律。
- 上级 `D:\大创参考\CLAUDE.md` 含论文、答辩和协作策略，**永不上传任何远程**，
  不得合并进本仓库 CLAUDE.md；
  `D:\大创参考\主文档与规划\CLAUDE状态史归档-20261022.md` 也是本地历史来源，
  不是当前代码状态真源。
- `D:\大创参考\Sense2act_agent\` 是旧开发档案，只读；当前开发仓库只有
  `_agent_export/`。`F:\monitor\new\Crawler-Agent` 亦只读参考。
- 验证码对抗、签名逆向、代理池不做；页面改版如实报 `parser_changed`；微博、
  小红书、抖音、微信正文等坚硬平台不走 S3；`browser_auto` 只走隔离通道且默认关。
- `.env`、`runs/`、`data/*.db` 永不入库；敏感附件、录制件和内部上传件按现有
  ignore/泄漏墙处理，不因演示方便外发。

历史查阅顺序：当前代码/配置 → 本文件当前状态 → README →
对应实施方案施工实录 → Git 历史 → 上级本地状态归档。旧记录只能解释来路，不能覆盖
当前代码和最新施工单。
