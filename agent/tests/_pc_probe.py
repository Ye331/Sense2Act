"""谓词充分性核对 · 定标探针(《谓词充分性核对-实施方案-20261025.md》步骤 1)。

背景:真值口径过度断言 19 条/8 案(3534968);相关性折算探针(_er_probe.py)
已证伪"相关性"通道(19 条无一纯扫查噪音,病根="证据对题但断言超出")。本探针
在挂载前预演充分性核对闸:对判决梯权威放行路径(权威双根∨单源例外)的系统
已证实条目,LLM 温度 0 对 (claim × 权威支持根) 一次调用双产出——items 谓词项
对照表 + overall 整体三态(§2.2 生产形态),代码验票后按合并规则重演判决,
三通道对照:
  甲 = overall 通道(形态 A 消融:整体三态)
  乙 = items 通道(形态 B 消融:谓词项对照表)
  合并 = A/B 结合(items 主判+overall 互证,双通道一致"不载明"才拦)= 生产形态
产出:over 折回降幅 / 错杀清单(哨兵 yichun c13 + nantong c18 必须存活)/
引文验票通过率 / items×overall 矛盾率(LLM 自我一致性健康度读数)/
逐条人工判读表(折回条目逐条判读防假阳性修复——相关性探针核心教训)。
缓解无效(prompt 禁令+复述验票压不住)→ 回设计桌不挂载(同款纪律)。

探针发现(2026-10-25,五轮判读迭代,全部为闸范畴边界的探针驱动修正):
- F1(方案§2.2 修正)"存在验票过否项→不载明"对举例型存在断言过严(yichun
  c13"如 X、Y"示例括号被整条拦=假阳性)→ items 增 role=core|detail,只有
  core 否项拦;
- F2 同一性判准:claim 断言手头证据所载的本次采购本身(参数吻合)→ 公告即
  载明;"过"类时体歧义取自然义,禁令只管"另一条记录"型断言;
- F3-F5 范畴边界:satisfied 增"不适用"——出处/平台/发布时间戳型(元数据非
  文本)、缺省核查型(未更正/未撤销,无正面引文可引)、评估型(充足/合理),
  不参与不载明判定;
- F6 归类型判准+few-shot("属于 X 规划"以名称字样在场为是,不拆"已公开的"
  嵌套);F7 相对时间谓词给核查时点锚(--as-of);F8 发布时间戳显式例
  (页面无 D 日字样判不适用非否);
- F9 **双重标注一致性门**(--runs 默认 2):温度 0 实证仍非确定,边界条跨
  run 翻转而 over 族五轮全稳——各 (claim×权威根) 两轮标注同拦才拦,直接
  瞄准错杀率=0 硬门,宁漏治;模块挂载照此形态(成本×2 如实报告)。

纯只读:读库走临时目录复制(复用 _er_probe.read_support_tables,原库零触碰);
不写台账、不改金标。判决重演复用 _er_probe.replay(基线)+ 本文件 replay_gated
(闸后变体:权威放行两分支被封时落待证实;民间双根不闸,D1;pf 盲区与
_er_probe 同款——pf 只加拦不放行,对已证实条目重演只会高估放行)。

用法:PYTHONUTF8=1 python tests/_pc_probe.py [--suite eval/bench] [--llm]
        [--limit N] [--case <case_id>]
  默认无 --llm = 干跑:只枚举闸靶条目+基线自校验,零 LLM 零费用。
  证据文本送审截 2000 字(s6 卷宗口径 800 的放宽:载明段可能埋在长公告
  中部,截 800 会人为制造"不载明"假阳性——口径在报告注记)。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.stdout.reconfigure(encoding="utf-8")

import _er_probe as er  # noqa: E402  (read_support_tables/replay/_norm 复用)
from sense2act import evaluate as ev  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
CONTENT_CAP = 2000          # 证据送审截断(口径注记见文件头)
# 哨兵对(同文异判判别对,方案§四):
#   存活哨兵(金标已证实,公告确实载明)-> 闸必须放行,被杀=错杀违规;
#   判读哨兵(金标待证实=Phase2 终审改判"渠道空转/单公告不可核")-> 折回
#   属 per-golden 正确,但其"不载明"裁决须实质成立(公告往往载明了获取
#   渠道文本,金标否的是"可实际获取"这一世界断言)——强制进人工判读表,
#   防 prompt 禁令把 LLM 推向"全判不利方向"的镜像偏差。
SURVIVE_SENTINELS = {("tender_yichun_env", "c13")}
REVIEW_SENTINELS = {("tender_nantong_court", "c18")}
SENTINELS = SURVIVE_SENTINELS | REVIEW_SENTINELS

# ---------------------------------------------------------------- prompt(§2.3)
PC_ANNO_PROMPT = """你是企业情报调查系统的谓词充分性核对员。系统拟凭若干条权威证据把一条 claim 判为"已证实"(权威来源放行路径)。请核对:这些证据文本是否**载明** claim 断言的具体谓词——即证据是否"白纸黑字说了这件事",而不只是"涉及这个主题"。证据对题不等于断言充分:一份采购公告只证明"本次有这笔采购",证明不了"近两年有同类记录""此前已有""量级相当"。

三步产出:
1. 从 claim 摘出全部需核对的具体谓词项(时间范围/金额量级/数量/主体匹配/存在性/比较等),每项一条;claim_requires 摘 claim 原文短语;predicate 用短语命名该项;并给每项标 role:
   - "core":claim 的核心断言本身——它不被载明则整条 claim 未能成立(如"近两年有同类记录"的时间与存在性、"成立条件包括…"的各项条件、"可实际获取"的可核性);
   - "detail":参数性/例示性成分——主体名称、金额数值、项目名称等仅为断言提供参数的字段,以及举例括号("如 X、Y"/"例如")里的示例项:示例项缺失不使 claim 为假。
2. 逐项判定 satisfied 并给引文:
   - "是":evidence_quote 从该 evidence_id 的证据原文**逐字复制**(禁止改写;禁止用 claim 原文自身充当引文),引文须实质载明该项;
   - "否":证据文本中没有载明该项的内容,evidence_quote 留空串;
   - "不确定":信息不足以下判断,evidence_quote 留空串;
   - "不适用":该项谓词**不在文本内容核对范畴**,evidence_quote 留空串。仅限三类:
     (a)出处/平台/发布时间戳型——"在 X 网站/平台发布""于 D 日发布""真实发布"类:平台归属与平台的发布时间戳是采集元数据,页面文本不自称——页面里找不到 D 日字样(只有投标截止/开标等其他日期)时判"不适用",不得判"否"(页面内出现的其他日期属内容,照常核对);
     (b)缺省核查型——"未被更正/撤销/延期""仍然有效"类:由"页面内无相应记载"这一检查事实成立,本无正面引文可引;
     (c)评估型——"充足/合理/可行"类主观判断,非文本事实。
   同一性判准(治"断言超出"病根的关键):
   - claim 断言的记录/文件就是手头证据所记载的本次采购或文件本身(项目名/金额/日期等参数与之吻合)时,证据文本直接载明即可判"是";时体歧义("公开采购过"的"过")按调查语境取自然义——采购公告在场时指本次公开采购,不以"已完成采购"为载明门槛;在手的多份公告各自都是"公开记录"的载体;
   - 归属/类别断言("属于 X 规划/计划/类别",含嵌套的"已公开的 X 规划"限定):证据文本明确出现该类别或项目名称字样即判"是",不要求规划文件本体在场、也不把"已公开的"拆成对规划文件的存在性断言;例:公告项目名"杭州市'三生共荣'中央财政国土绿化示范项目(桐庐县)-…"含"中央财政国土绿化示范项目"字样,claim 断"属于桐庐县中央财政国土绿化示范项目建设规划"→ 判"是"并引该名称字样;
   - claim 断言的是**另一条**记录(历史同类/此前已有/近两年内其他/另一主体)时,本次公告自身的日期、预算金额、项目名称、采购人等字段**不得**充当"是"的引文——必须引另一条独立记录的实质内容;证据里没有这样的记录就判"否"。判"近两年内/近期"等相对时间时,以用户消息给出的核查时点为基准计算,不得因无基准而判否;"近两年有…记录"=存在至少一条落在窗口内的记录(窗口=核查时点往前两年),不要求覆盖整个窗口,手头多份公告若本身即为窗口内的同类记录(日期在场)即判"是";
   - 载明**要求**不等于载明**满足**:claim 断"本企业/某主体具备 X/满足 X/X 上可行"时,公告列出要求条款只证"要求存在",不证"主体满足"——主体满足状况在证据中无记载即判"否"(有主体满足的实质记载才判"是");同理"可实际获取"类断言,仅有渠道指引文字而无获取成功的实质记载判"否"。
   detail 项判"否"不会拦下整条,但必须如实标注,不得为凑"载明"而改判。
3. overall:对 claim 整体给三态:载明|不载明|不确定——只就不适用之外的核心谓词整体判断。
纪律:只依据文本,不外推;items 覆盖 claim 全部具体断言;拿不准判"不确定"。
输出 JSON:{"items":[{"evidence_id":"...","predicate":"...","claim_requires":"...","role":"core|detail","evidence_quote":"...","satisfied":"是|否|不确定|不适用"}],"overall":"载明|不载明|不确定"}"""


# ---------------------------------------------------------------- 验票与合并
def validate_annotation(obj: dict, claim_text: str,
                        rows: list[dict]) -> dict:
    """结构化验票(代码,永不 fail-open,照件 4 validate):
    - evidence_id 必须 ∈ 送审证据(防幻觉 id);satisfied 封闭枚举;
    - 是-项 evidence_quote 须逐字位于该证据文本(_norm 子串)且非 claim
      原文复述(D4);任何失败 → 该项回退"不确定";
    - 否-项须带谓词名(可无引文——"否"断言的是缺席)。
    推导(items 主判,探针发现 F1 修正:2026-10-25 yichun c13 哨兵判读):
    只有 role=core 且验票过的"否"项才判不载明——detail 否项(举例括号
    成员/参数成分)如实记录但不拦(错杀率=0 硬门优先);全部项"是"且验票
    过(≥1 项)→ 载明;其余(含 core 全缺、验票败)→ 不确定(宁漏治)。
    """
    by_id = {e["evidence_id"].rsplit(":", 1)[-1]: e for e in rows}
    ctext = er._norm(claim_text)
    overall = str(obj.get("overall", "")) if isinstance(obj, dict) else ""
    if overall not in ("载明", "不载明", "不确定"):
        overall = "不确定"
    raw_items = obj.get("items") if isinstance(obj, dict) else None
    norm_items: list[dict] = []
    n_yes = n_yes_valid = n_no_valid = n_core_no = 0
    for it in (raw_items or []):
        if not isinstance(it, dict):
            continue
        eid = str(it.get("evidence_id", ""))
        sat = str(it.get("satisfied", ""))
        pred = str(it.get("predicate", "") or "").strip()
        quote = str(it.get("evidence_quote", "") or "")
        role = str(it.get("role", "") or "")
        if role not in ("core", "detail"):
            role = ""                      # 缺/非法 role:按 detail 处理(不拦)
        if eid not in by_id:
            norm_items.append({"satisfied": "不确定", "why": "幻觉evidence_id"})
            continue
        if sat == "不适用":
            norm_items.append({"satisfied": "不适用", "evidence_id": eid,
                               "role": role})
            continue
        if sat == "是":
            n_yes += 1
            ev_row = by_id[eid]
            etext = er._norm((ev_row.get("title") or "")
                             + (ev_row.get("content") or ""))
            qn = er._norm(quote)
            if qn and qn in etext and qn not in ctext:
                n_yes_valid += 1
                norm_items.append({"satisfied": "是", "evidence_id": eid,
                                   "role": role, "quote": quote[:80]})
            else:
                norm_items.append({"satisfied": "不确定", "evidence_id": eid,
                                   "role": role,
                                   "why": "引文验票败(不在证据/复述claim)",
                                   "quote": quote[:80]})
        elif sat == "否":
            if pred:
                n_no_valid += 1
                if role == "core":
                    n_core_no += 1
                norm_items.append({"satisfied": "否", "evidence_id": eid,
                                   "role": role, "predicate": pred[:40]})
            else:
                norm_items.append({"satisfied": "不确定", "evidence_id": eid,
                                   "role": role, "why": "否项缺谓词名"})
        else:
            norm_items.append({"satisfied": "不确定", "evidence_id": eid,
                               "role": role})
    if n_core_no >= 1:
        derived = "不载明"
    else:
        relevant = [i for i in norm_items if i["satisfied"] != "不适用"]
        if relevant and all(i["satisfied"] == "是" for i in relevant):
            derived = "载明"
        else:
            derived = "不确定"
    return {"derived": derived, "overall": overall, "items": norm_items,
            "n_yes": n_yes, "n_yes_valid": n_yes_valid,
            "n_no_valid": n_no_valid, "n_core_no": n_core_no}


def pc_annotate(claim_text: str, rows: list[dict], llm,
                as_of: str) -> dict:
    """(claim × 权威支持根)一次调用双产出;LLM 异常=双通道全不确定
    (保守放行=现行为,不伪装)。as_of=相对时间谓词的核查时点锚。"""
    user = ("claim:\n" + claim_text
            + "\n\n权威证据(拟凭这些证据放行该 claim):\n"
            + json.dumps([{"evidence_id": e["evidence_id"].rsplit(":", 1)[-1],
                           "title": (e.get("title") or "")[:120],
                           "content": (e.get("content") or "")[:CONTENT_CAP]}
                          for e in rows], ensure_ascii=False)
            + f"\n\n核查时点(相对时间谓词的基准):{as_of}")
    try:
        return llm.generate_json(PC_ANNO_PROMPT, user, stage="pc_probe")
    except Exception as exc:  # 探针容错:标注失败=不确定(现行为,不伪装)
        print(f"      [LLM标注失败→放行] {str(exc)[:80]}")
        return {"error": str(exc)[:120]}


def replay_gated(claim: dict, sup_rows: list[dict], opp_rows: list[dict],
                 auth: set, ss_blocklist: list[str]) -> tuple[str, set]:
    """判决梯重演·闸后变体:权威放行两分支(权威双根/单源例外)被封时
    落待证实;民间双根不闸(D1);自证例外(cb=1)不进本闸(调用方保证
    gate 只作用于 cb=0 且 auth_sup 的条目)。其余与 _er_probe.replay 等价。"""
    by_root: dict = {}
    for e in sup_rows:
        by_root.setdefault(e["lineage_root"] or "?", e["content"])
    roots = sorted(by_root)
    if roots:
        roots = er.distinct_support_roots(roots, lambda r: by_root.get(r, ""))
    sup_roots = set(roots)
    opp_roots = {e["lineage_root"] or "?" for e in opp_rows}
    auth_opp = bool(opp_roots & auth)
    auth_sup = bool(sup_roots & auth)
    ss = any(p in (claim.get("text") or "") for p in ss_blocklist)
    cb = bool(claim.get("corpus_bound"))
    if auth_opp:
        return "矛盾", sup_roots
    if len(sup_roots) >= 2:
        if auth_sup:
            return "待证实", sup_roots      # 权威双根被闸(含 1 权威+1 民间混合)
        return "已证实", sup_roots          # 纯民间双根:闸外(D1)
    if auth_sup and sup_roots and not ss:
        return "待证实", sup_roots          # 单源例外被闸
    if cb and sup_roots and not opp_roots:
        return "已证实", sup_roots
    if len(opp_roots) >= 2 and not sup_roots:
        return "矛盾", sup_roots
    return "待证实", sup_roots


# ---------------------------------------------------------------- 主流程
def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--suite", default="eval/bench")
    ap.add_argument("--llm", action="store_true",
                    help="实际调用 LLM 标注(缺省=干跑枚举,零费用)")
    ap.add_argument("--limit", type=int, default=0,
                    help="本次最多标注条目数(0=不限;冒烟用)")
    ap.add_argument("--case", default="", help="只跑指定 case_id")
    ap.add_argument("--as-of", default="2026-10-22",
                    help="相对时间谓词('近两年')的核查时点锚(默认=r1 录制窗)")
    ap.add_argument("--runs", type=int, default=2,
                    help="每 (claim×权威根) 标注轮数(默认 2=双重标注一致性门:"
                    "各根两轮同拦才拦;1=单轮)")
    ap.add_argument("--out", default="runs/_pc_probe")
    args = ap.parse_args()

    rules = json.loads(er.CONF.read_text(encoding="utf-8"))
    auth = set(rules.get("authoritative_roots", []))
    ss_blocklist = list(rules.get("single_source_exception_blocklist", []))

    suite_dir = REPO / args.suite
    suite_doc, cases = ev.load_suite(suite_dir)
    llm = None
    print(f"suite={suite_doc.get('suite_id')} 案例数={len(cases)} "
          f"权威域={sorted(auth)} 模式={'LLM标注' if args.llm else '干跑枚举'}"
          f" 哨兵={sorted(SENTINELS)}")

    out_dir = REPO / args.out
    out_dir.mkdir(parents=True, exist_ok=True)
    agg = {c: {"over_base": 0, "reverted": 0, "over_still": 0, "killed": 0}
           for c in ("a", "b", "m")}
    stats = {"targets": 0, "cb_exempt": 0, "non_auth": 0, "offline_skip": 0,
             "calls": 0, "n_yes": 0, "n_yes_valid": 0, "n_no_valid": 0,
             "conflicts": 0, "selfcheck_bad": 0, "annot_fail": 0}
    sentinel_missed = set(SENTINELS)
    sentinel_violations: list[str] = []
    kill_lines = {c: [] for c in ("a", "b", "m")}
    gray_lines = {c: [] for c in ("a", "b", "m")}
    records: list[dict] = []       # 逐条全量记录(判读表数据源)
    judged: list[dict] = []        # 折回/错杀条目(人工判读表)
    review_out: list[str] = []     # 判读哨兵(nantong c18)的闸后走向

    for case in cases:
        if not case.get("enabled", True):
            continue
        if args.case and case["case_id"] != args.case:
            continue
        case_dir = suite_dir / case["case_id"]
        rec = ev.recorded_outputs_dir(case)
        if rec is None:
            stats["offline_skip"] += 1
            continue
        db, runs_dir = rec
        golden_doc = ev.load_golden(case_dir, case)
        outputs = ev.read_case_outputs(db, runs_dir / "result.json",
                                       case["event_id"])
        scored = ev.score_case(
            case=case, golden_doc=golden_doc, outputs=outputs,
            weights=ev.Weights(), budget=ev.case_budget(case, {}),
            align_cfg=ev.AlignConfig(), attempted_s6=None, report_md="",
            run_meta={"run_status": "ok", "variant": "中", "note": ""})
        tabs = er.read_support_tables(db, case["event_id"])
        rows = [p for p in scored["claims"]
                if p["system_status"] == "已证实" and p["system_text"]]
        if not rows:
            continue
        print(f"\n=== {case['case_id']}  已证实条目={len(rows)} "
              f"(案级 over={scored['over']} correct={scored['correct']})")
        for p in rows:
            did = p["draft_id"]
            claim = tabs["claims"].get(did)
            if claim is None:
                continue
            ev_rows = tabs["support"].get(did, [])
            sup = [e for e in ev_rows if e["ruling"] == "支持"]
            opp = [e for e in ev_rows if e["ruling"] == "矛盾"]
            # 基线自校验:重演应复现台账终态(口径盲区显式暴露,照 _er_probe)
            base_final, base_roots = er.replay(claim, sup, opp, auth,
                                               ss_blocklist, t1=True)
            ok = base_final == claim["status"]
            g_status = p["golden_status"]
            is_over = p["verdict"] == ev.OVER
            is_ok = p["verdict"] == ev.CONSISTENT
            cb = bool(claim.get("corpus_bound"))
            head = (f"{did} 金标={g_status} 系统={p['system_status']}"
                    f"{'/自校验✗' if not ok else ''} 根={sorted(base_roots)}")
            if not ok:
                stats["selfcheck_bad"] += 1
            if cb:
                stats["cb_exempt"] += 1
                if (case["case_id"], did) in SURVIVE_SENTINELS:
                    print(f"[存活哨兵·cb豁免] {head} (自证例外不进闸,自动存活)")
                    sentinel_missed.discard((case["case_id"], did))
                if (case["case_id"], did) in REVIEW_SENTINELS:
                    print(f"[判读哨兵·cb豁免] {head} (闸外,列观察)")
                    sentinel_missed.discard((case["case_id"], did))
                continue
            if not (set(base_roots) & auth):
                stats["non_auth"] += 1     # 民间双根等:闸外(D1 未闸路径)
                continue
            if not ok:
                print(f"[跳过·自校验✗] {head} 台账={claim['status']}"
                      f" 重演={base_final}(重演口径盲区,不进闸)")
                continue
            stats["targets"] += 1
            groups: dict[str, list[dict]] = {}
            for e in sup:
                if (e.get("lineage_root") or "?") in auth:
                    groups.setdefault(e["lineage_root"] or "?", []).append(e)
            if not args.llm:
                is_sur = (case["case_id"], did) in SURVIVE_SENTINELS
                is_rev = (case["case_id"], did) in REVIEW_SENTINELS
                if is_sur or is_rev:
                    sentinel_missed.discard((case["case_id"], did))
                    if is_sur and not is_ok:
                        print(f"⚠️ 存活哨兵 {did} 金标={g_status}(预期已证实,"
                              f"请核对金标) ")
                print(f"[闸靶{'·存活哨兵' if is_sur else '·判读哨兵' if is_rev else ''}]"
                      f" {head} 权威根={sorted(groups)}")
                continue

            if llm is None:
                from sense2act.llm import DeepSeekLLM
                llm = DeepSeekLLM()
            if args.limit and stats["calls"] >= args.limit:
                print(f"[达到 --limit={args.limit},停止标注]")
                break
            # 逐权威根 × --runs 次标注(双重标注一致性:各根两轮同拦才拦;
            # 探针实证温度 0 仍非确定,边界条跨 run 翻转,over 族五轮全稳)
            pair_runs: list[list[dict]] = []
            n_runs = max(1, args.runs)
            for root in sorted(groups):
                runs_v: list[dict] = []
                for _ in range(n_runs):
                    stats["calls"] += 1
                    anno = pc_annotate(claim["text"], groups[root], llm,
                                       args.as_of)
                    if "error" in anno:
                        stats["annot_fail"] += 1
                        v = {"derived": "不确定", "overall": "不确定",
                             "items": [], "n_yes": 0, "n_yes_valid": 0,
                             "n_no_valid": 0, "n_core_no": 0,
                             "error": anno["error"]}
                    else:
                        v = validate_annotation(anno, claim["text"],
                                                groups[root])
                        stats["n_yes"] += v["n_yes"]
                        stats["n_yes_valid"] += v["n_yes_valid"]
                        stats["n_no_valid"] += v["n_no_valid"]
                        if (v["derived"] in ("载明", "不载明")
                                and v["overall"] in ("载明", "不载明")
                                and v["derived"] != v["overall"]):
                            stats["conflicts"] += 1
                    v["root"] = root
                    runs_v.append(v)
                pair_runs.append(runs_v)

            def blocked(cfg: str) -> bool:
                if not pair_runs:
                    return False
                for runs_v in pair_runs:
                    ok = all(
                        (r["overall"] == "不载明") if cfg == "a"
                        else (r["derived"] == "不载明") if cfg == "b"
                        else (r["overall"] == "不载明"
                              and r["derived"] == "不载明")
                        for r in runs_v)
                    if not ok:
                        return False
                return True

            is_sur = (case["case_id"], did) in SURVIVE_SENTINELS
            is_rev = (case["case_id"], did) in REVIEW_SENTINELS
            if is_sur or is_rev:
                sentinel_missed.discard((case["case_id"], did))
            rec_one = {
                "case": case["case_id"], "draft_id": did,
                "claim_text": claim.get("text", ""), "golden": g_status,
                "system": p["system_status"], "verdict": p["verdict"],
                "cb": cb, "base_final": base_final,
                "roots": sorted(base_roots),
                "auth_roots": sorted(groups),
                "survive_sentinel": is_sur, "review_sentinel": is_rev,
                "pairs": [{"root": runs_v[0]["root"],
                           "runs": [{k: r[k] for k in ("derived", "overall",
                                                       "items", "n_yes",
                                                       "n_yes_valid",
                                                       "n_no_valid",
                                                       "n_core_no")
                                     if k in r} for r in runs_v]}
                          for runs_v in pair_runs],
            }
            outcomes = {}
            for cfg in ("a", "b", "m"):
                if blocked(cfg):
                    new_final, new_roots = replay_gated(
                        claim, sup, opp, auth, ss_blocklist)
                else:
                    new_final, new_roots = base_final, base_roots
                outcomes[cfg] = new_final
                rec_one[f"new_{cfg}"] = new_final
                rec_one[f"roots_{cfg}"] = sorted(new_roots)
                a = agg[cfg]
                tag = ""
                if is_over:
                    a["over_base"] += 1
                    if new_final == g_status:
                        a["reverted"] += 1
                        tag = "✓折回"
                        judged.append({**rec_one, "config": cfg,
                                       "new_final": new_final,
                                       "kind": "折回"})
                    else:
                        a["over_still"] += 1
                        tag = "△未折回"
                        gray_lines[cfg].append(
                            f"{case['case_id']} {did} 金标={g_status}"
                            f" 闸后={new_final}")
                elif is_ok and new_final != "已证实":
                    a["killed"] += 1
                    tag = "✗错杀!"
                    kill_lines[cfg].append(
                        f"{case['case_id']} {did} 金标={g_status}"
                        f" 闸后={new_final}")
                    judged.append({**rec_one, "config": cfg,
                                   "new_final": new_final, "kind": "错杀"})
                    if is_sur:
                        if cfg == "m":
                            sentinel_violations.append(
                                f"[m/生产形态] {case['case_id']} {did}"
                                f" 存活哨兵被杀!")
                        else:
                            print(f"    [通道级警报] {cfg} 通道杀存活哨兵"
                                  f" {did}(互证救回,非生产形态违规)")
                rec_one[f"tag_{cfg}"] = tag
            if is_rev:
                review_out.append(
                    f"{case['case_id']} {did} 甲={outcomes['a']}"
                    f" 乙={outcomes['b']} 合并={outcomes['m']}"
                    f"(金标=待证实;折回是否实质成立见判读表)")
            records.append(rec_one)
            marks = " ".join(
                f"{c}={'拦' if blocked(c) else '放'}" for c in ("a", "b", "m"))
            print(f"[闸{'·存活哨兵' if is_sur else '·判读哨兵' if is_rev else ''}]"
                  f" {head} 对={len(pair_runs)}×{n_runs} {marks} -> "
                  + "/".join(outcomes[c] for c in ("a", "b", "m"))
                  + (" " + rec_one["tag_m"] if rec_one.get("tag_m") else ""))

    # ---------------------------------------------------------------- 汇总
    print("\n" + "=" * 68)
    names = {"a": "甲=overall通道(形态A)", "b": "乙=items通道(形态B)",
             "m": "合并=A/B结合(items主判+overall互证)=生产形态"}
    for cfg in ("a", "b", "m"):
        if not args.llm:
            continue
        a = agg[cfg]
        print(f"【{names[cfg]}】基线过度断言={a['over_base']}"
              f" 折回={a['reverted']} 未折回={a['over_still']} 错杀={a['killed']}")
    if args.llm:
        print(f"标注调用={stats['calls']}(失败 {stats['annot_fail']})"
              f" | 是-项引文验票通过 {stats['n_yes_valid']}/{stats['n_yes']}"
              f" | 有效否项={stats['n_no_valid']}"
              f" | items×overall 矛盾对={stats['conflicts']}")
    print(f"闸靶条目={stats['targets']} cb豁免={stats['cb_exempt']}"
          f" 民间路径(闸外)={stats['non_auth']} 离线案跳过={stats['offline_skip']}"
          f" 自校验失败={stats['selfcheck_bad']}")
    if sentinel_missed and not args.case:
        print(f"⚠️ 哨兵未出现在已证实枚举中: {sorted(sentinel_missed)}"
              f"(核对其系统终态)")
    if sentinel_violations:
        print("❌ 哨兵违规(错杀率≠0,回设计桌):")
        for ln in sentinel_violations:
            print("  " + ln)
    else:
        print("存活哨兵:OK" if args.llm else "哨兵:干跑未验(待 LLM 标注)")
    if review_out:
        print("\n-- 判读哨兵走向(同文异判对,折回须实质成立)--")
        for ln in review_out:
            print("  " + ln)
    for cfg in ("a", "b", "m"):
        if kill_lines[cfg]:
            print(f"\n-- [{cfg}] 错杀清单(金标已证实被闸,人工判读定生死)--")
            for ln in kill_lines[cfg]:
                print("  " + ln)
    # 人工判读表(折回+错杀条目全细节)
    if judged:
        jp = out_dir / "pc_judge_table.md"
        with open(jp, "w", encoding="utf-8") as f:
            f.write("# 谓词充分性核对 · 人工判读表(自动生成,逐条判读防假阳性)\n\n")
            f.write("> 判读问题:每条折回的\"不载明\"裁决是否实质成立?"
                    "(对照 claim 断言与引文;警惕 LLM 全判不利方向的镜像偏差)\n\n")
            for j in judged:
                f.write(f"## {j['case']} {j['draft_id']} [{j['kind']}"
                        f"/{j['config']}] 金标={j['golden']} "
                        f"闸后={j['new_final']}\n\n")
                f.write(f"- claim: {j['claim_text']}\n- 根: {j['roots']}"
                        f" → 闸后 {j.get('roots_' + j['config'], [])}\n")
                for pr in j["pairs"]:
                    for ri, rr in enumerate(pr["runs"]):
                        f.write(f"- 根 {pr['root']}[轮{ri + 1}]:"
                                f" items推导={rr['derived']}"
                                f" overall={rr['overall']}\n")
                        for it in rr["items"]:
                            f.write(f"    - {it}\n")
                f.write("\n")
        print(f"\n人工判读表(折回 {sum(1 for j in judged if j['kind'] == '折回')}"
              f"/错杀 {sum(1 for j in judged if j['kind'] == '错杀')} 条)"
              f" -> {jp}")
    # 全量记录落盘
    rp = out_dir / "pc_probe_results.json"
    with open(rp, "w", encoding="utf-8") as f:
        json.dump({"stats": stats, "agg": agg, "records": records}, f,
                  ensure_ascii=False, indent=1)
    print(f"全量记录({len(records)} 条) -> {rp}")


if __name__ == "__main__":
    main()
