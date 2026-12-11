"""无效证据(扫查噪音)相关性折算 · 定标探针(蓝图步骤 1,2026-10-25)。

在真值台账(data/rerecord/<case_id>_r1.db)全部"系统判已证实"条目的支持
证据上,离线重算相关性并重演判决规则,双配置对照预演:
  甲 = 纯代码双盲闸(实体闸+数字闸,零 LLM)
  乙 = 甲 + LLM 辅助层(三态标注+验票+保守合并;--llm 时启用,第二阶段)
产出:过度断言折回预演 / 错杀清单 / 灰区(留而未治)统计 / 口径盲区自校验。
合并规则由双配置数据定稿;错杀率超标 -> 回设计桌不挂载(件 6 v1 教训)。

纯只读:读库走临时目录复制(原库零触碰,照 evaluate.read_case_outputs);
不写台账、不改金标、不做任何入账。判决规则为探针私有重演(s6_verdict
判决梯等价复刻,标注差异=谓词形态标注 pf 不落库,重演只用 blocklist
下界——pf 只会加拦不会放行,故重演对"单源例外通过"只会高估不会低估)。

用法: PYTHONUTF8=1 python tests/_er_probe.py [--suite eval/bench] [--llm]
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sqlite3
import sys
import tempfile
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.stdout.reconfigure(encoding="utf-8")

from sense2act import evaluate as ev  # noqa: E402
from sense2act.t1_independence import distinct_support_roots  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
CONF = REPO / "data" / "config" / "credibility_rules.json"

# ---------------------------------------------------------------- 口径常量
# 数字闸:判别性 token(照件 6 v2 数字纪律——精确匹配,宁保留不错杀):
#   长编号/金额(连续 >=5 位数字)+ 3-4 位数带"万|元"单位胶水
#   + ISO 日期/时间(\d{4}-\d{2}-\d{2}、HH:MM)——投标截止/发布日是
#   tender 域强判别 token(裸 4 位年份仍不进闸,太宽)。
_NUM_LONG = re.compile(r"\d{5,}")
_NUM_UNIT = re.compile(r"\d{3,4}(?=万|元)")
_NUM_DATE = re.compile(r"\d{4}-\d{2}-\d{2}(?:[ T]\d{2}:\d{2}(?::\d{2})?)?")
# 中文日期("2026 年 10 月 22 日")-> ISO 归一(tender 域公告/claim 双格式并存)
_NUM_CN_DATE = re.compile(r"(\d{4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日")
# 实体注记后缀:"大连市公安局(本级)"->"大连市公安局"(剥后变短=更宽松=少折)
_PAREN_SUFFIX = re.compile(r"[（(][^()（）]*[)）]\s*$")


def strip_paren_note(term: str) -> str:
    return _PAREN_SUFFIX.sub("", term or "").strip()


def _norm(text: str) -> str:
    """词面口径:NFKC+casefold+去空白(与台账/引文比对同哲学)。"""
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", text or "")).lower()


def number_tokens(text: str) -> set[str]:
    toks = set(_NUM_LONG.findall(text or ""))
    toks |= set(_NUM_UNIT.findall(text or ""))
    toks |= {m.group(0) for m in _NUM_DATE.finditer(text or "")}
    toks |= {f"{y}-{int(m):02d}-{int(d):02d}"
             for y, m, d in _NUM_CN_DATE.findall(text or "")}
    return toks


# ---------------------------------------------------------------- 台账读取
def read_support_tables(db_path: Path, event_id: str) -> dict:
    """读 claim_evidence/entities/claims 相关性重算所需字段(只读,复制库)。"""
    tmp = Path(tempfile.mkdtemp(prefix="s2a_er_"))
    try:
        local = tmp / db_path.name
        shutil.copy2(db_path, local)
        for suffix in ("-wal", "-shm"):
            side = db_path.with_name(db_path.name + suffix)
            if side.exists():
                shutil.copy2(side, tmp / (db_path.name + suffix))
        conn = sqlite3.connect(local)
        conn.row_factory = sqlite3.Row
        try:
            support = {}    # draft_id -> [evidence_row dict]
            for r in conn.execute(
                    "SELECT ce.claim_id AS claim_id, ce.ruling AS ruling,"
                    " e.evidence_id AS evidence_id, e.title AS title,"
                    " e.content AS content, e.lineage_root AS lineage_root"
                    " FROM claim_evidence ce JOIN evidence e"
                    " ON e.evidence_id=ce.evidence_id"
                    " WHERE e.event_id=? AND ce.ruling IN ('支持','矛盾')",
                    (event_id,)):
                did = r["claim_id"].rsplit(":", 1)[-1]
                support.setdefault(did, []).append(dict(r))
            terms = {}      # draft_id -> 实体词集合(台账挂账)
            for r in conn.execute(
                    "SELECT ce.claim_id AS claim_id, en.name AS name,"
                    " en.canonical_name AS canonical FROM claim_entities ce"
                    " JOIN entities en ON en.entity_id=ce.entity_id"
                    " WHERE ce.claim_id LIKE ?",
                    (f"{event_id}:%",)):
                did = r["claim_id"].rsplit(":", 1)[-1]
                terms.setdefault(did, set())
                for t in (r["name"], r["canonical"]):
                    if t:
                        terms[did].add(_norm(t))
            rows = conn.execute(
                "SELECT draft_id, text, status, corpus_bound FROM claims"
                " WHERE event_id=?", (event_id,)).fetchall()
            claims = {r["draft_id"]: dict(r) for r in rows}
        finally:
            conn.close()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return {"support": support, "terms": terms, "claims": claims}


# ---------------------------------------------------------------- 甲:双盲闸
def code_blind(claim_text: str, ent_terms: set, ev: dict) -> tuple[bool, str]:
    """甲配置:双盲判定。返回 (无关票?, 命中说明)。

    实体闸:台账挂账实体词(name/canonical)任一命中证据 title+content;
    数字闸:claim 判别性数字 token(金额/长编号/ISO 日期)任一精确命中
    证据文本(token 与文本同过 _norm,口径一致)。
    双盲(两闸皆空)-> 无关票。宁保留不错杀:命中即保留。
    """
    text = _norm((ev.get("title") or "") + (ev.get("content") or ""))
    hit_terms = sorted(t for t in ent_terms
                       if t and (t in text or strip_paren_note(t) in text))
    if hit_terms:
        return False, "实体:" + ",".join(hit_terms[:3])
    toks = {_norm(t) for t in number_tokens(claim_text)}
    hit_nums = sorted(t for t in toks if t and t in text)
    if hit_nums:
        return False, "数字:" + ",".join(hit_nums[:3])
    return True, "双盲"


# ---------------------------------------------------------------- 乙:LLM 层
ER_ANNO_PROMPT = """你是企业情报调查系统的证据相关性标注员。给定一条 claim 与若干条候选证据(代码词面闸判为"字面无交集"),请逐条判断证据与 claim 的语义相关性,三态:
- 相关:证据实质性地涉及/支持 claim 所断言的对象(同一采购项目/同一主体/同一事件的直接记载);
- 无关:证据的主体、项目或事件与 claim 所指不同(不同采购人/不同项目/不同年份的另一件事);
- 不确定:信息不足以下判断。
纪律:只依据文本,不外推;对照词(quote)必须从 claim/证据原文逐字复制,禁止改写。
输出 JSON:{"items":[{"evidence_id":"...","relevance":"相关|无关|不确定","quote_claim":"claim原文对照词","quote_evidence":"证据原文对照词"}]},items 必须覆盖全部证据。"""


def llm_annotate(claim_text: str, rows: list[dict], llm) -> dict:
    """乙配置:对甲双盲的(claim×证据)对做三态标注+结构化验票。

    验票(代码,失败回退不确定,永不 fail-open,照件 4 validate):
    relevance 的对照词必须分别真实位于两边文本(_norm 子串)——防幻觉引文。
    返回 {evidence_id: (relevance, 验票过?)},llm 异常=全部不确定(保守保留)。
    """
    out: dict[str, tuple[str, bool]] = {}
    if not rows:
        return out
    user = ("claim:\n" + claim_text + "\n\n证据:\n" + json.dumps(
        [{"evidence_id": e["evidence_id"].rsplit(":", 1)[-1],
          "title": (e.get("title") or "")[:120],
          "content": (e.get("content") or "")[:800]} for e in rows],
        ensure_ascii=False))
    try:
        obj = llm.generate_json(ER_ANNO_PROMPT, user, stage="er_probe")
    except Exception as exc:  # 探针容错:标注失败=不确定(保守保留,不伪装)
        print(f"      [LLM标注失败→全保留] {str(exc)[:80]}")
        return {e["evidence_id"].rsplit(":", 1)[-1]: ("不确定", False)
                for e in rows}
    by_id = {str(i.get("evidence_id")): i for i in obj.get("items", [])}
    ctext = _norm(claim_text)
    for e in rows:
        eid = e["evidence_id"].rsplit(":", 1)[-1]
        item = by_id.get(eid)
        if not item:
            out[eid] = ("不确定", False)
            continue
        rel = str(item.get("relevance", ""))
        etext = _norm((e.get("title") or "") + (e.get("content") or ""))
        qc = _norm(str(item.get("quote_claim", "")))
        qe = _norm(str(item.get("quote_evidence", "")))
        valid = (rel in ("相关", "无关", "不确定")
                 and bool(qc) and qc in ctext
                 and bool(qe) and qe in etext)
        out[eid] = (rel if rel in ("相关", "无关", "不确定") else "不确定", valid)
    return out


# ---------------------------------------------------------------- 判决重演
def replay(claim: dict, sup_rows: list[dict], opp_rows: list[dict],
           auth: set, ss_blocklist: list[str], t1: bool) -> tuple[str, set]:
    """s6_verdict 判决梯私有重演(145-185 行等价;pf 盲区见文件头注)。

    返回 (终态, 支持根集合)。支持侧过相关性过滤由调用方做(本函数只
    数根+套规则);矛盾侧不折(第一版照 T1 先例只折支持侧)。
    """
    by_root: dict = {}
    for e in sup_rows:
        by_root.setdefault(e["lineage_root"] or "?", e["content"])
    roots = sorted(by_root)
    if t1 and roots:
        roots = distinct_support_roots(roots, lambda r: by_root.get(r, ""))
    sup_roots = set(roots)
    opp_roots = {e["lineage_root"] or "?" for e in opp_rows}
    auth_opp = bool(opp_roots & auth)
    auth_sup = bool(sup_roots & auth)
    ss = any(p in (claim.get("text") or "") for p in ss_blocklist)
    cb = bool(claim.get("corpus_bound"))
    if auth_opp:
        return "矛盾", sup_roots
    if len(sup_roots) >= 2:
        return "已证实", sup_roots
    if auth_sup and sup_roots and not ss:
        return "已证实", sup_roots        # 权威登记源单源例外(谓词门后)
    if cb and sup_roots and not opp_roots:
        return "已证实", sup_roots        # 自证例外(信封/语料内)
    if len(opp_roots) >= 2 and not sup_roots:
        return "矛盾", sup_roots
    return "待证实", sup_roots


# ---------------------------------------------------------------- 主流程
def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--suite", default="eval/bench")
    ap.add_argument("--runs", default="1", help="对账 run 序号(默认 r1=金标同基)")
    ap.add_argument("--llm", action="store_true", help="乙配置:叠加 LLM 辅助层")
    args = ap.parse_args()

    rules = json.loads(CONF.read_text(encoding="utf-8"))
    auth = set(rules.get("authoritative_roots", []))
    ss_blocklist = list(rules.get("single_source_exception_blocklist", []))

    suite_dir = REPO / args.suite
    suite_doc, cases = ev.load_suite(suite_dir)
    llm = None  # 乙配置延迟构造:首个甲双盲域出现时才建(离线跑零依赖)
    print(f"suite={suite_doc.get('suite_id')} 案例数={len(cases)} "
          f"权威域={sorted(auth)} 甲=纯代码双盲闸 乙={'on' if args.llm else 'off'}")

    agg = {c: {"over_base": 0, "reverted": 0, "over_still": 0, "killed": 0,
               "ev_folded": 0, "ev_kept": 0, "cb_exempt": 0}
           for c in ("a", "b")}
    kill_lines: dict[str, list[str]] = {"a": [], "b": []}
    selfcheck_lines: list[str] = []
    gray_lines: dict[str, list[str]] = {"a": [], "b": []}

    for case in cases:
        if not case.get("enabled", True):
            continue
        case_dir = suite_dir / case["case_id"]
        rec = ev.recorded_outputs_dir(case)
        if rec is None:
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
        tabs = read_support_tables(db, case["event_id"])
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
            # 自校验:不过滤重演应复现台账终态(口径盲区显式暴露)
            base_final, base_roots = replay(claim, sup, opp, auth,
                                            ss_blocklist, t1=True)
            ok = base_final == claim["status"]
            if not ok:
                selfcheck_lines.append(
                    f"{case['case_id']} {did}: 台账={claim['status']} "
                    f"重演={base_final} 根={sorted(base_roots)}")
            # 甲:相关性过滤(只折支持侧)。
            # 豁免(甲 v2,首跑 36 错杀的定标结论):corpus_bound=1 的语料内
            # 自证条(解读类/信封载明/线索卡复述)——语义=「语料这么说」,
            # 相关性基准是语料自身,外部双盲闸范畴错误(s6 自证例外纪律:
            # 忠实文本单根即证);折它=错杀自证(件 6 v1 同款教训)。
            terms = tabs["terms"].get(did, set())
            cb = bool(claim.get("corpus_bound"))
            kept_a: list[tuple[dict, str]] = []
            folded_a: list[tuple[dict, str]] = []
            if cb:
                kept_a = [(e, "cb豁免") for e in sup]
                agg["a"]["cb_exempt"] += 1
            else:
                for e in sup:
                    blind, why = code_blind(claim["text"], terms, e)
                    (folded_a if blind else kept_a).append((e, why))

            def settle(cfg: str, kept: list, folded: list) -> str:
                new_final, new_roots = replay(claim, [e for e, _ in kept],
                                              opp, auth, ss_blocklist, t1=True)
                a = agg[cfg]
                a["ev_folded"] += len(folded)
                a["ev_kept"] += len(kept)
                g_status = p["golden_status"]
                is_over = p["verdict"] == ev.OVER
                is_ok = p["verdict"] == ev.CONSISTENT
                tag = ""
                if is_over:
                    a["over_base"] += 1
                    if new_final == g_status:
                        a["reverted"] += 1
                        tag = "✓折回"
                    else:
                        a["over_still"] += 1
                        tag = "△未折回(灰区/漏治)"
                        gray_lines[cfg].append(
                            f"{case['case_id']} {did} 金标={g_status} "
                            f"重演={new_final} 留根={sorted(new_roots)}")
                elif is_ok and new_final != "已证实":
                    a["killed"] += 1
                    tag = "✗错杀!"
                    kill_lines[cfg].append(
                        f"{case['case_id']} {did} 金标={g_status} "
                        f"重演={new_final} "
                        f"折={[e['evidence_id'].rsplit(':', 1)[-1] for e, _ in folded]} "
                        f"留根={sorted(new_roots)}")
                fid = ",".join(e["evidence_id"].rsplit(":", 1)[-1]
                               for e, _ in folded) or "-"
                kid = ",".join(e["evidence_id"].rsplit(":", 1)[-1]
                               for e, _ in kept) or "-"
                return (f"{did} 金标={g_status} 系统={p['system_status']}"
                        f"{'/自校验✗' if not ok else ''}"
                        f" 根{sorted(base_roots)}->{sorted(new_roots)}"
                        f" 重演={new_final} 折[{fid}] 留[{kid}] {tag}")

            head = (f"{did} 金标={p['golden_status']}"
                    f" 系统={p['system_status']}"
                    f"{'/自校验✗' if not ok else ''}")
            line_a = settle("a", kept_a, folded_a)
            print(f"[甲] {line_a}" if not cb else f"[甲/乙·cb豁免] {head}")
            for e, why in folded_a:
                print(f"      甲折 {e['evidence_id'].rsplit(':', 1)[-1]}"
                      f" ({why}) {((e.get('title') or '')[:36])}")
            # 乙:LLM 层只作用于甲双盲域(蓝图合并规则——词面有交集从严
            # 不轻折;救回=双盲∧LLM相关∧验票过;不确定/验票败=保守保留)
            if args.llm and folded_a and not cb:
                if llm is None:
                    from sense2act.llm import DeepSeekLLM
                    llm = DeepSeekLLM()
                annos = llm_annotate(claim["text"], [e for e, _ in folded_a],
                                     llm)
                kept_b, folded_b = list(kept_a), []
                for e, _why in folded_a:
                    eid = e["evidence_id"].rsplit(":", 1)[-1]
                    rel, valid = annos.get(eid, ("不确定", False))
                    if rel == "相关" and valid:
                        kept_b.append((e, f"LLM救回({rel}/验票过)"))
                    else:
                        folded_b.append((e, f"LLM维持折({rel}"
                                         f"{'' if valid else '/验票败'})"))
                print(f"[乙] {settle('b', kept_b, folded_b)}")
                for e, why in folded_b:
                    print(f"      乙折 {e['evidence_id'].rsplit(':', 1)[-1]}"
                          f" ({why})")

    print("\n" + "=" * 64)
    for cfg, name in (("a", "甲=纯代码双盲闸"), ("b", "乙=甲+LLM辅助层")):
        a = agg[cfg]
        if cfg == "b" and not args.llm:
            continue
        print(f"【{name}】基线过度断言={a['over_base']}"
              f" 折回={a['reverted']} 未折回={a['over_still']}"
              f" 错杀={a['killed']}")
        print(f"  支持证据:折 {a['ev_folded']} / 留 {a['ev_kept']}"
              f" | cb豁免条目={a['cb_exempt']}")
    print(f"自校验失败(口径盲区)={len(selfcheck_lines)}")
    for cfg in ("a", "b"):
        if cfg == "b" and not args.llm:
            continue
        if kill_lines[cfg]:
            print(f"\n-- [{cfg}] 错杀清单(金标已证实被折回,人工判读定生死)--")
            for ln in kill_lines[cfg]:
                print("  " + ln)
        if gray_lines[cfg]:
            print(f"\n-- [{cfg}] 灰区(保留后仍过度,证据对题断言超出族/LLM靶)--")
            for ln in gray_lines[cfg]:
                print("  " + ln)
    if selfcheck_lines:
        print("\n-- 自校验失败(重演≠台账终态;pf 不落库等口径盲区)--")
        for ln in selfcheck_lines:
            print("  " + ln)


if __name__ == "__main__":
    main()
