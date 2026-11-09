# -*- coding: utf-8 -*-
"""LLM 两件套定标探针(2026-10-27):S1b 出生标注 subject(主语归属)+
source_group(半证实重组候选,链方案 §六-11a)。

定位=定标探针(照 _pc_probe/_er_probe 先例):**不改生产代码**——扩展指令
写在本文件内;施工(--subject-tag/--source-group 开关+schema 落库+kb_derive
消费)等用户对判读表拍板后另批。真 LLM 花钱须显式 --llm(默认 dry-run 只
打印采样计划);温度 0 两遍=一致性门(F9 先例)。

判读指标:
- subject:产出率 / 机械验票(∈claim 文本 ∨ ∈已知名表)/ 归一挽回(现三源
  发现无候选∧subject 合法=可挽回;基线=10-26 实测 25 条归一未命中);
- source_group:成组率 / 组内成员存在性 / 两遍组划分一致(配对同组判定);
- 两遍 subject 逐条一致率 + 拆解文本匹配率(分解稳定性的旁证读数)。

用法:
  PYTHONUTF8=1 python tests/_sg_probe.py                    # dry-run 采样计划
  PYTHONUTF8=1 python tests/_sg_probe.py --llm              # 真跑(默认 6 案×2 遍)
  PYTHONUTF8=1 python tests/_sg_probe.py --llm --case tender_nantong_court --runs 2
产物:runs/_sg_probe/sg_judge_table.md + sg_probe_results.json。零写台账/金标
(录制产物备份恢复哈希核验纪律同 _planb)。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from helpers import ROOT  # noqa: E402
from sense2act import evaluate as ev  # noqa: E402
from sense2act.config import load_domain_config  # noqa: E402
from sense2act.kb_derive import _known_names, load_rules, open_main_ro  # noqa: E402
from sense2act.models.envelope import InvestigationEnvelope  # noqa: E402
from sense2act.prompts import s1b_prompt  # noqa: E402
from sense2act.store.ledger import alias_key  # noqa: E402

OUT_DIR = ROOT / "runs" / "_sg_probe"
DEFAULT_CASES = ["tender_nantong_court", "tender_dalian_police",
                 "tender_linlu_linye", "rumor_apple_llm_filing",
                 "rumor_huawei_mate90", "xhs_opensource"]

# 探针专用扩展指令(生产版拍板后照 predicate_form 的 S1B_*_INSTRUCTION
# 先例移入 prompts.py,默认 off 时系统 prompt 字节不变)
SG_INSTRUCTION = """
- 主语归属标注:对每条 claim 附 subject 字段(该断言所述事实的主语实体名,
  单个名称字符串,从 claim 文本或信封主体中取;禁止发明文中不存在的名称;
  确实无主语实体时填空串)。
- 半证实重组候选标注:对每条 claim 附 sourceGroup 字段(整数组号,默认 0
  =不组):当多条 claim 是同一事实在不同来源的复述/转述(同一聚合粒度,
  如"公告称 X"与"采集确认 X"),给它们标同一非零组号;组内成员须有公共
  主语与同指事实;单条独立事实保持 0。
"""

_RELATION_FALLBACK = ["持股", "供货", "委托代理", "竞争", "合作"]


def _get(claim: dict, *keys, default=None):
    """兼容 camelCase/snake_case(模型可能任返回一种)。"""
    for k in keys:
        if k in claim:
            return claim[k]
    return default


def build_user(envelope: dict, qualification: dict) -> str:
    """忠实镜像 s1_signal.analyze_deep 的 user 组装(信封 JSON+已定性解读
    +固定节+关系词表;s1a 解读取自录制响应,零额外调用)。"""
    return (
        "信号信封:\n"
        + json.dumps(envelope, ensure_ascii=False)
        + "\n\n已定性的解读:\n"
        + json.dumps(qualification, ensure_ascii=False)
        + "\n\n报告固定节(claim 的 sectionIndex 只能取 0-3):\n"
        + json.dumps(["0 主体与事件背景", "1 动态时间线与关联方",
                      "2 核心事实", "3 结论"], ensure_ascii=False)
        + "\n\n关系类型词表(关系类 claim 的 relationType 须命中):\n"
        + json.dumps(_RELATION_FALLBACK, ensure_ascii=False)
    )


def load_case_inputs(case: dict):
    """录制库取信封(envelope_json),录制响应取 s1a 解读;两者都只读。"""
    rec = ev.recorded_outputs_dir(case)
    if rec is None:
        return None
    db, _runs = rec
    conn = open_main_ro(db)
    try:
        row = conn.execute("SELECT envelope_json FROM events WHERE event_id=?",
                           (case["event_id"],)).fetchone()
        envelope = json.loads(row["envelope_json"])
    finally:
        conn.close()
    responses = json.loads(
        Path(ev.case_path(case, "responses")).read_text(encoding="utf-8-sig"))
    qualification = None
    for entry in responses:
        if isinstance(entry, dict) and entry.get("stage") == "s1a":
            r = entry.get("response")
            qualification = r if isinstance(r, dict) else json.loads(r)
            break
    return {"envelope": envelope, "qualification": qualification or {}}


def current_candidates(claim_text: str, entity_names: list[str],
                       known: dict[str, str]) -> bool:
    """现三源发现的机械复算(claim_entities 等价=entityNames + 名表子串)。"""
    if entity_names:
        return True
    tk = alias_key(claim_text or "")
    return any(k in tk for k in known)


def validate_subject(subject: str, claim_text: str,
                     known: dict[str, str]) -> str:
    """>>文本 / >>名表 / >>无(subject 合法性机械验票)。"""
    s = (subject or "").strip()
    if not s:
        return "空"
    if alias_key(s) in alias_key(claim_text or ""):
        return "文本"
    if alias_key(s) in known:
        return "名表"
    return "无"


def run_case(llm, case: dict, inputs: dict, rules: dict, runs: int):
    domain = load_domain_config(ROOT / "data" / "config")
    envelope_model = InvestigationEnvelope.model_validate(inputs["envelope"])
    known = _known_names(rules, envelope_model)
    system = s1b_prompt("中") + SG_INSTRUCTION
    user = build_user(inputs["envelope"], inputs["qualification"])
    runs_out = []
    for i in range(runs):
        resp = llm.generate_json(system, user, stage="sg_probe")
        claims = resp.get("claims", []) if isinstance(resp, dict) else []
        rows = []
        for c in claims:
            text = _get(c, "text", default="") or ""
            subject = (_get(c, "subject", "subjectName", default="") or "")
            group = _get(c, "sourceGroup", "source_group", default=0) or 0
            names = _get(c, "entityNames", "entity_names", default=[]) or []
            rows.append({
                "text": text,
                "subject": str(subject).strip(),
                "verdict": validate_subject(str(subject), text, known),
                "had_candidate": current_candidates(text, names, known),
                "group": int(group) if str(group).strip().lstrip("-").isdigit() else 0,
            })
        runs_out.append(rows)
    return runs_out, known


def _align(a: list[dict], b: list[dict], floor: float = 0.75) -> list[tuple]:
    """模糊文本对齐(difflib 比率≥floor,贪心首最优;温度 0 措辞级非确定
    ——F9 同源发现,逐字对齐会坍塌到~0)。"""
    import difflib
    pairs, used = [], set()
    for r in a:
        best_j, best = -1, floor
        for j, q in enumerate(b):
            if j in used:
                continue
            ratio = difflib.SequenceMatcher(
                None, alias_key(r["text"]), alias_key(q["text"])).ratio()
            if ratio > best:
                best_j, best = j, ratio
        if best_j >= 0:
            used.add(best_j)
            pairs.append((r, b[best_j]))
    return pairs


def judge_case(runs_out: list[list[dict]]) -> dict:
    """两遍判读:模糊对齐后 subject 一致率 / 组划分一致(配对同组判定)。"""
    a, b = (runs_out + [[], []])[:2]
    matched = _align(a, b)
    subj_same = sum(1 for x, y in matched if x["subject"] == y["subject"])
    pairs = [(x, y) for i, x in enumerate(matched) for y in matched[i + 1:]]
    grp_total = grp_same = 0
    for (xa, xb), (ya, yb) in pairs:
        # xa=(claimX run1行, run2行);同组关系在两遍中是否一致(组号重标
        # 不影响划分判定)
        same_a = xa["group"] != 0 and xa["group"] == ya["group"]
        same_b = xb["group"] != 0 and xb["group"] == yb["group"]
        if same_a or same_b:
            grp_total += 1
            grp_same += 1 if same_a == same_b else 0
    return {"n_claims_a": len(a), "n_matched": len(matched),
            "subj_same": subj_same,
            "grp_pairs": grp_total, "grp_same": grp_same}


def rescue_pass(llm, rules: dict, runs: int = 1) -> dict:
    """定向挽回读数:对录制件中"过门槛但归一未命中"的 claims(10-26 基线
    25 条;同一门槛筛=来源则+状态则+自证筛)直接标 subject——直接回答
    拍板点7 的价值问题(重拆流的挽回数不能等同此口径,如实分列)。"""
    from sense2act.corpus_bound import _strip_heads
    from sense2act.kb_derive import is_eligible
    _suite, cases = ev.load_suite(ROOT / "eval/bench")
    gate = rules["source_gate"]
    zones = rules["zones"]
    valid_status = zones["正卡"] + zones["未决"]
    known_global = {**rules.get("_aliases", {}),
                    **{alias_key(w.get("canonical_name", "")):
                       w.get("canonical_name") for w in rules.get("_watchlist", [])
                       if isinstance(w, dict)}}
    system = s1b_prompt("中") + (
        "\n- 主语归属标注:对给定的每条 claim 逐条附 subject 字段(该断言"
        "所述事实的主语实体名;从 claim 文本取,禁止发明;无主语填空串)。"
        "输出必须是 JSON 对象:{\"claims\":[{\"claim_id\":原文,"
        "\"subject\":…}]},逐条同序。")
    total = rescued = filled = 0
    details = []
    for case in sorted((c for c in cases if c.get("enabled", True)),
                       key=lambda c: c["event_id"]):
        rec = ev.recorded_outputs_dir(case)
        if rec is None:
            continue
        db, _ = rec
        conn = open_main_ro(db)
        try:
            env_row = conn.execute(
                "SELECT envelope_json FROM events WHERE event_id=?",
                (case["event_id"],)).fetchone()
            envelope = InvestigationEnvelope.model_validate(
                json.loads(env_row["envelope_json"]))
            known = _known_names(rules, envelope)
            rows = conn.execute(
                "SELECT claim_id,text,corpus_bound,status FROM claims"
                " WHERE event_id=?", (case["event_id"],)).fetchall()
            ent_of = {r["claim_id"] for r in conn.execute(
                "SELECT ce.claim_id AS claim_id FROM claim_entities ce"
                " JOIN claims c ON c.claim_id=ce.claim_id WHERE c.event_id=?",
                (case["event_id"],))}
            targets = []
            for r in rows:
                text = r["text"] or ""
                if r["status"] not in valid_status:
                    continue
                fa = [dict(x) for x in conn.execute(
                    "SELECT e.round AS round, e.lineage_root AS lineage_root,"
                    " e.platform AS platform, e.author_type AS author_type"
                    " FROM evidence e JOIN claim_evidence ce"
                    " ON ce.evidence_id=e.evidence_id WHERE ce.claim_id=?",
                    (r["claim_id"],))]
                if not any(is_eligible(x, gate) for x in fa):
                    continue
                if r["corpus_bound"] or _strip_heads(text) != text:
                    continue
                tk = alias_key(text)
                if r["claim_id"] in ent_of or any(k in tk for k in known):
                    continue
                targets.append({"claim_id": r["claim_id"], "text": text})
        finally:
            conn.close()
        if not targets:
            continue
        user = ("待标注 claims(JSON 数组,逐条输出同序 subject 字段):\n"
                + json.dumps([{"claim_id": t["claim_id"], "text": t["text"]}
                              for t in targets], ensure_ascii=False))
        resp = llm.generate_json(system, user, stage="sg_probe_rescue")
        out = {c.get("claim_id"): (c.get("subject") or "")
               for c in resp.get("claims", []) if isinstance(c, dict)}
        for t in targets:
            total += 1
            subj = (out.get(t["claim_id"]) or "").strip()
            v = validate_subject(subj, t["text"], known)
            if subj and v in ("文本", "名表"):
                filled += 1
                details.append({"case_id": case["case_id"],
                                "claim_id": t["claim_id"],
                                "text": t["text"][:50], "subject": subj,
                                "verdict": v})
                if v == "名表" and alias_key(subj) in known_global:
                    rescued += 1
    return {"total": total, "filled": filled, "rescued": rescued,
            "details": details}


def main() -> int:
    ap = argparse.ArgumentParser(description="LLM 两件套定标探针")
    ap.add_argument("--suite", default="eval/bench")
    ap.add_argument("--case", default="",
                    help="逗号分隔 case_id 子集(默认六案采样)")
    ap.add_argument("--limit", type=int, default=6)
    ap.add_argument("--runs", type=int, default=2,
                    help="每案调用遍数(默认 2=温度 0 一致性门)")
    ap.add_argument("--llm", action="store_true",
                    help="真跑(花 LLM 调用);缺省 dry-run 只打印采样计划")
    ap.add_argument("--rescue", action="store_true",
                    help="追加定向挽回读数(对录制件归一未命中 claims 直接标"
                         " subject;直接回答拍板点7 的价值口径)")
    args = ap.parse_args()

    _suite, cases = ev.load_suite(ROOT / args.suite)
    by_id = {c["case_id"]: c for c in cases if c.get("enabled", True)}
    picks = ([c.strip() for c in args.case.split(",") if c.strip()]
             or DEFAULT_CASES)[:args.limit] if not args.case else \
            [c.strip() for c in args.case.split(",") if c.strip()]
    picked = [by_id[cid] for cid in picks if cid in by_id]
    print(f"[sg-probe] 采样={len(picked)} 案 runs={args.runs} "
          f"调用数≈{len(picked) * args.runs} dry_run={not args.llm}")
    if not args.llm:
        for c in picked:
            print(f"  - {c['case_id']} ({c['event_id']})")
        print("[sg-probe] dry-run 结束(--llm 真跑)")
        return 0

    from sense2act.llm import DeepSeekLLM
    llm = DeepSeekLLM()
    rules = load_rules(ROOT / "data/config/kb_rules.json", ROOT / "data/config")
    records, fails = [], []
    agg = {"n_claims": 0, "subject_filled": 0, "v_text": 0, "v_names": 0,
           "v_none": 0, "rescued": 0, "grouped": 0, "n_matched": 0,
           "subj_same": 0, "grp_pairs": 0, "grp_same": 0}
    for case in picked:
        try:
            inputs = load_case_inputs(case)
            if inputs is None:
                fails.append(f"{case['case_id']}: 无录制库(离线案跳过)")
                continue
            runs_out, _known = run_case(llm, case, inputs, rules, args.runs)
            jd = judge_case(runs_out)
            for r in runs_out[0]:
                agg["n_claims"] += 1
                if r["subject"]:
                    agg["subject_filled"] += 1
                if r["verdict"] == "文本":
                    agg["v_text"] += 1
                elif r["verdict"] == "名表":
                    agg["v_names"] += 1
                elif r["verdict"] == "无":
                    agg["v_none"] += 1
                if r["subject"] and r["verdict"] in ("文本", "名表") \
                        and not r["had_candidate"]:
                    agg["rescued"] += 1
                if r["group"]:
                    agg["grouped"] += 1
            agg["n_matched"] += jd["n_matched"]
            agg["subj_same"] += jd["subj_same"]
            agg["grp_pairs"] += jd["grp_pairs"]
            agg["grp_same"] += jd["grp_same"]
            records.append({"case_id": case["case_id"], "runs": runs_out,
                            "judge": jd})
            print(f"  - [OK] {case['case_id']}: claims={jd['n_claims_a']} "
                  f"对齐={jd['n_matched']} subject一致={jd['subj_same']}")
        except Exception as exc:    # noqa: BLE001 —— 探针逐案容错,如实记录
            import traceback
            tb = traceback.format_exc(limit=6)
            fails.append(f"{case['case_id']}: {type(exc).__name__}: {exc}"
                         f"\n{tb}")
            print(f"  - [ERR] {case['case_id']}: {exc}\n{tb}")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    rescue = rescue_pass(llm, rules) if args.rescue else None
    (OUT_DIR / "sg_probe_results.json").write_text(
        json.dumps({"agg": agg, "records": records, "fails": fails,
                    "rescue": rescue}, ensure_ascii=False, indent=2),
        encoding="utf-8")
    lines = ["# LLM 两件套定标判读表(subject + source_group)", "",
             f"采样={len(records)} 案 / 失败={len(fails)}", ""]
    n = max(agg["n_claims"], 1)
    lines += [
        "| 指标 | 读数 |", "|---|---|",
        f"| claims(第一遍) | {agg['n_claims']} |",
        f"| subject 产出率 | {agg['subject_filled']}/{n}"
        f" = {agg['subject_filled'] / n:.3f} |",
        f"| 验票·文本 | {agg['v_text']} |",
        f"| 验票·名表 | {agg['v_names']} |",
        f"| 验票·无(发明名,需审) | {agg['v_none']} |",
        f"| **归一挽回**(现三源无候选∧subject 合法) | **{agg['rescued']}**"
        f"(基线 10-26 实测未命中 25 条) |",
        f"| source_group 成组 claim | {agg['grouped']}/{n} |",
        f"| 两遍文本对齐率(模糊≥0.75) | {agg['n_matched']}/{n} |",
        f"| 两遍 subject 一致 | {agg['subj_same']}/{max(agg['n_matched'], 1)} |",
        f"| 两遍组划分一致(配对) | {agg['grp_same']}/"
        f"{max(agg['grp_pairs'], 1)} |",
    ]
    if rescue is not None:
        lines += ["", "## 定向挽回读数(录制件未命中集直接标注)", "",
                  f"- 覆盖未命中 claim:{rescue['total']}",
                  f"- subject 合法填写:{rescue['filled']}(验票=文本∨名表)",
                  f"- **可挽回**(subject 命中名表=归一可直接并卡):"
                  f"**{rescue['rescued']}/{rescue['total']}**",
                  "- 注:subject=文本(仅原文子串、不在名表)不构成归一并卡,"
                  "须人审/别名扩充后才有用——如实分列。"]
    for f in fails:
        lines.append(f"- 失败:{f}")
    (OUT_DIR / "sg_judge_table.md").write_text(
        "\n".join(lines), encoding="utf-8")
    print("\n".join(lines))
    print(f"[sg-probe] 产物={OUT_DIR}")
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
