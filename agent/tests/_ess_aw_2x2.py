# -*- coding: utf-8 -*-
"""ESS×A_w 诊断 2×2(2026-10-21;方案 §定值 ESS×A_w 2×2「进 eval 层作固定报告项」)。

口径(本脚本定稿):
- 数据:bench 九件回放产物(runs/v1_score/_work 的 ess.json,由 tests/_v1_score.py
  生成;先跑它再跑本脚本)× golden(golden_status + strength);
- 对齐:draft_id 直连(同 _v1_score;漏拆单列);
- 三态对错:ess.claims.status(=台账终态)vs golden_status;
- ESS 高低:实际锚点档∈{强,中}=高分,{弱,未触及}=低分(档界从 ess_rules.json
  tiers 读);冲突单列;
- 象限(方案原文命名):
  · 高分∧对 = 理想(判决正确且强度充分)
  · 高分∧错 = 自信过度(判准松)——系统性风险象限
  · 低分∧对 = 保守正确(判决对,强度分层如实)
  · 低分∧错 = 系统性漏报(该翻没翻)——诊断目标象限
- 共线性声明:ESS 锚点表第一维=三态,ESS 高低与判决天然共线,本 2×2 的
  价值=把 A_w 对错按强度档细分(同是漏报,漏到 5 还是 30;同是正确,
  强度充分与否),ESS 从"量 claim"升级"量仪器"。

用法:python tests/_ess_aw_2x2.py   (纯读,零 LLM 零采集;输出 md 报告)
"""
import json
import pathlib
import sys
from collections import Counter

sys.stdout.reconfigure(encoding="utf-8")

ROOT = pathlib.Path(__file__).resolve().parent.parent
BENCH = ROOT / "eval" / "bench"
WORK = ROOT / "runs" / "v1_score" / "_work"
RULES = ROOT / "data" / "config" / "ess_rules.json"
REPORT = pathlib.Path(r"D:/大创参考/金标与评测/ESS×Aw诊断2x2-初读数-20261021.md")


def main() -> int:
    rules = json.load(open(RULES, encoding="utf-8"))
    tier_bounds = rules["tiers"]  # {强:75, 中:45, 弱:8}——高分=score≥tiers.中
    anchors = {a["name"]: a["value"] for a in rules["anchors"]}
    suite = json.load(open(BENCH / "suite.json", encoding="utf-8"))["cases"]

    quad = Counter()
    quad_rows = {"高分∧对": [], "高分∧错": [], "低分∧对": [], "低分∧错": []}
    conflict = Counter()
    missing = []
    per_case = {}
    for cid in suite:
        ess_path = WORK / "runs" / _event_of(cid) / "ess.json"
        golden_path = BENCH / cid / "golden.json"
        if not ess_path.exists():
            print(f"[2x2] 跳过 {cid}:ess.json 缺失(先跑 tests/_v1_score.py)")
            continue
        ess = json.loads(ess_path.read_text(encoding="utf-8"))
        golden = json.load(open(golden_path, encoding="utf-8"))
        ess_by_id = {c["draft_id"]: c for c in ess["claims"]}
        c_quad = Counter()
        for g in golden["claims"]:
            st = g.get("strength")
            if not (isinstance(st, dict) and st.get("v1_class") == "structural"):
                continue
            e = ess_by_id.get(g["draft_id"])
            if e is None:
                missing.append((cid, g["draft_id"], g["text"][:50]))
                continue
            aw_ok = (e["status"] == g["golden_status"])
            if g["golden_status"] == "矛盾" or e["anchor_name"] == "冲突":
                key = "冲突一致" if (aw_ok) else "冲突错位"
                conflict[key] += 1
                c_quad[key] += 1
                continue
            hi = e["score"] is not None and e["score"] >= tier_bounds["中"]
            name = ("高分∧对" if aw_ok else "高分∧错") if hi \
                else ("低分∧对" if aw_ok else "低分∧错")
            quad[name] += 1
            c_quad[name] += 1
            if name in quad_rows:
                quad_rows[name].append(
                    (cid, g["draft_id"], e["anchor_name"],
                     anchors.get(e["anchor_name"]), e["score"]))
        per_case[cid] = dict(c_quad)
        print(f"[2x2] {cid}: {dict(c_quad)}")

    n_conf = sum(conflict.values())
    n_seq = sum(quad.values())
    L = [
        "# ESS×A_w 诊断 2×2 · 初读数(2026-10-21)",
        "",
        f"> 方案 §定值:「高分低 A_w=系统性自信过度(判准松)/低分高 A_w=系统性漏报",
        f"(该翻没翻)——进 eval 层作固定报告项,ESS 从『量 claim』升级『量仪器』」。",
        f"> 数据=bench 九件回放 ess.json(tests/_v1_score.py 产物)× golden strength;",
        f"> 规则表 {rules['version']};高分=score≥{tier_bounds['中']}(tiers.中)。",
        "> 共线性声明:ESS 锚点表第一维=三态,高低与判决共线——本 2×2 的价值=",
        "> 把 A_w 对错按强度档细分(同是漏报,漏到 5 还是 30;同是正确,强度足否)。",
        "",
        "## 全池象限(结构半 strength 条)",
        "",
        "| 象限 | 条数 | 占比(序比较池) |",
        "|---|---:|---:|",
    ]
    for k in ("高分∧对", "高分∧错", "低分∧对", "低分∧错"):
        pct = f"{quad[k] / n_seq:.3f}" if n_seq else "—"
        L.append(f"| {k} | {quad[k]} | {pct} |")
    L += [
        f"| **序比较池合计** | **{n_seq}** | 1.000 |",
        f"| 冲突(一致 {conflict['冲突一致']} / 错位 {conflict['冲突错位']}) "
        f"| {n_conf} | 单列 |",
        f"| 漏拆 | {len(missing)} | 单列 |",
        "",
        "## 象限解读锚点细分",
        "",
    ]
    for k in ("高分∧错", "低分∧错", "低分∧对", "高分∧对"):
        if not quad_rows[k]:
            continue
        dist = Counter(r[2] for r in quad_rows[k])
        L.append(f"- **{k}({quad[k]} 条)**:"
                 + ",".join(f"{a}×{c}" for a, c in dist.most_common()))
    L += ["", "## 逐案象限", "",
          "| 案 | 高∧对 | 高∧错 | 低∧对 | 低∧错 | 冲突一致 | 冲突错位 |",
          "|---|---:|---:|---:|---:|---:|---:|"]
    for cid, q in per_case.items():
        L.append(f"| {cid} | {q.get('高分∧对', 0)} | {q.get('高分∧错', 0)} "
                 f"| {q.get('低分∧对', 0)} | {q.get('低分∧错', 0)} "
                 f"| {q.get('冲突一致', 0)} | {q.get('冲突错位', 0)} |")
    if missing:
        L += ["", "## 漏拆单列(台账无此 draft_id)", ""]
        L += [f"- `{cid}` {did}:{txt}" for cid, did, txt in missing]
    REPORT.write_text("\r\n".join(L) + "\r\n", encoding="utf-8")
    print(f"[2x2] 报告 → {REPORT}")
    print(f"[2x2] 全池:高∧对 {quad['高分∧对']} / 高∧错 {quad['高分∧错']} "
          f"/ 低∧对 {quad['低分∧对']} / 低∧错 {quad['低分∧错']}"
          f"(冲突 {dict(conflict)},漏拆 {len(missing)} 单列)")
    return 0


def _event_of(case_id: str) -> str:
    c = json.load(open(BENCH / case_id / "case.json", encoding="utf-8"))
    return c["event_id"]


if __name__ == "__main__":
    sys.exit(main())
