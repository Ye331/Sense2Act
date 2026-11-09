# -*- coding: utf-8 -*-
"""Phase 2 人工终审并排表 v1.1(只读;SOP 20261014 步骤 3 的看件)。

用法:
  PYTHONUTF8=1 python tests/_review_table.py [case_id ...]   # 缺省=全部 staging 案

对每案生成 <staging>/<案>/golden_review_table.md:在 v1 单表全量结构的
基础上增「池内证据(实拍)」列——改判/补判行自动嵌入证据池(取自
data/rerecord/<案>_r1.db,claim_evidence⋈evidence,同 _golden_probe 口径),
agree 行留 —。类型列对过度断言改判(已证实→待证实)加 ★★ 角标=必须亲判。
"""
from __future__ import annotations

import difflib
import json
import re
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STG = ROOT / "eval" / "bench_staging"
sys.stdout.reconfigure(encoding="utf-8")

_SYS = re.compile(r"建议终态[（(]系统[)）][：:]\s*(.+?)\s*$")
_SYS_OLD = re.compile(r"系统判(待证实|已证实|矛盾)")
_ARROW = re.compile(r"->\s*(待证实|已证实|矛盾)\s*$")


def _sys_stat(c: dict) -> str:
    note = c.get("note") or ""
    m = _SYS.search(note)
    cand = m.group(1) if m else None
    if cand is None:
        m2 = _SYS_OLD.search(note)
        cand = m2.group(1) if m2 else None
    if cand is None:
        return "—" if str(c.get("draft_id", "")).startswith("g-add") else "?"
    m3 = _ARROW.search(cand)          # 规则note尾部箭头后的才是真终态
    return m3.group(1) if m3 else cand


def _cell(s: str) -> str:
    return (s or "").replace("|", "/").replace("\n", " ")


def _verdict_evidence(con: sqlite3.Connection | None, cid: str,
                      text: str = "") -> str:
    """判决证据=claims 表终态 + 该 claim 本人判决 payload 的采信根与证据。

    三重防错:①id 匹配必须过**文本相似度闸**(difflib≥0.45,防跨 run
    同号异文撞号——对齐器 floor 同哲学);②终态以 claims.status 为准
    (台账权威);③判决 payload 按**精确 claim_id** 取(候选倒序),防
    引用了本 id 的其他 payload(如派生条 parent 引用)被误取。
    """
    if con is None:
        return "(无 db)"
    best = None
    for r in con.execute("SELECT claim_id, status, text FROM claims"):
        if str(r[0]).endswith(":" + cid):
            ratio = difflib.SequenceMatcher(
                None, re.sub(r"\s+", "", text or ""),
                re.sub(r"\s+", "", r[2] or "")).ratio()
            if best is None or ratio > best[0]:
                best = (ratio, r)
    if best is None or best[0] < 0.45:
        return "(r1 未复现此条或同号异文,不采信)"
    ratio, (claim_id, final, _) = best
    payload = None
    for row in con.execute(
            "SELECT payload_json FROM decision_log WHERE kind='判决'"
            " AND payload_json LIKE ? ORDER BY id DESC LIMIT 50",
            (f'%:{cid}"%',)):
        try:
            p = json.loads(row[0])
        except ValueError:
            continue
        if p.get("claim_id") == claim_id:
            payload = p
            break
    sup = (payload or {}).get("support_roots") or []
    note = str((payload or {}).get("note") or "")[:36]
    head = (f"判{final}·sup={'+'.join(sup) if sup else '无'}({note})"
            f"〔文似{ratio:.2f}〕")
    if not sup:
        return head
    ph = ",".join("?" * len(sup))
    rows = con.execute(
        f"SELECT e.lineage_root, e.title, substr(e.content,1,36) c"
        f" FROM claim_evidence ce JOIN evidence e ON e.evidence_id=ce.evidence_id"
        f" WHERE ce.claim_id = ? AND e.lineage_root IN ({ph})"
        f" ORDER BY e.evidence_id",
        (claim_id, *sup)).fetchall()
    items = [f"[{r[0]}]{(r[1] or r[2] or '')[:24]}" for r in rows]
    s = head + "→ " + " ; ".join(items)
    return s[:180] + ("…" if len(s) > 180 else "")


def main() -> None:
    cases = sys.argv[1:] or sorted(
        d.name for d in STG.iterdir()
        if d.is_dir() and (d / "golden.json").exists())
    for case in cases:
        g = json.loads((STG / case / "golden.json").read_text(encoding="utf-8"))
        claims = g.get("claims", [])
        con = None
        db = ROOT / "data" / "rerecord" / f"{case}_r1.db"
        if db.exists():
            try:
                con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
            except sqlite3.Error:
                con = None
        rows_out = []
        n = {"agree": 0, "改判": 0, "★★": 0, "补录": 0, "⚠": 0}
        for c in claims:
            cid = c.get("draft_id", "?")
            rv = c.get("review") or {}
            if str(cid).startswith("g-add"):
                kind = "⊕补录"
            elif not rv:
                kind = "⚠缺review"
            elif rv.get("agree_with_system") is False:
                kind = "改判"
            else:
                kind = "agree"
            if kind == "改判" and c.get("golden_status") == "待证实":
                kind = "改判★★"
            n[{"agree": "agree", "改判": "改判", "改判★★": "★★",
               "⊕补录": "补录", "⚠缺review": "⚠"}[kind]] += 1
            pool = ("—" if kind == "agree"
                    else _verdict_evidence(con, cid, c.get("text", "")))
            rows_out.append(
                f"| {cid} | {kind} | {_sys_stat(c)} | {c.get('golden_status','?')} "
                f"| {_cell(c.get('text',''))} | {_cell(rv.get('evidence') or '(无 review.evidence)')} "
                f"| {pool} |")
        lines = [
            f"# {case} 终审并排表(共 {len(claims)} 条;★★=过度断言亲判,"
            f"判决证据列=系统终判实采的支持根证据)",
            f"- agree {n['agree']} | 改判 {n['改判'] + n['★★']}"
            f"(★★过度断言亲判 {n['★★']})"
            f" | ⊕补录 {n['补录']} | ⚠缺review {n['⚠']}",
        ]
        if case in ("tender_linlu_linye", "tender_lishi_chuban",
                    "tender_zhongshan_yiqi"):
            lines.append(
                "- ⚠本案为 10-11 期旧案:「系统原判」列=旧 run 原判(note 沿袭);"
                "「判决证据」列=10-23 重录 r1 的终判——两代 run 原判可不同,"
                "以判决证据列为准审新分布")
        lines += [
            "",
            "| id | 类型 | 系统原判 | LLM终审稿 | claim 文本 | 核对源实测值 | 判决证据(系统实采) |",
            "|---|---|---|---|---|---|---|",
        ]
        lines += rows_out
        (STG / case / "golden_review_table.md").write_text(
            "\n".join(lines) + "\n", encoding="utf-8")
        print(f"{case}: agree {n['agree']} / 改判 {n['改判']}(★★{n['★★']}) / "
              f"补录 {n['补录']} / 缺review {n['⚠']} -> golden_review_table.md")
        if con is not None:
            con.close()


if __name__ == "__main__":
    main()
