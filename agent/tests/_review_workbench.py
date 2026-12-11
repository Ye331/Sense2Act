# -*- coding: utf-8 -*-
"""Phase 2 LLM 辅助核对工作台(SOP 20261014 步骤 2 的机械件)。

用法:
  PYTHONUTF8=1 python tests/_review_workbench.py material <case_id>
      -> 打印判读材料包(claims 草稿+信封字段+详情字段+正文摘要),供 LLM 判读
  PYTHONUTF8=1 python tests/_review_workbench.py write <case_id> <judgments.json>
      -> 判读结果写入 golden.json review 字段 + 生成 golden_review.md
         (复刻 linlu 格式;judgments.json 由判读侧产出)

judgments.json 形态:
  {"c01": {"agree": true, "status": null, "evidence": "..."},   # agree=false 时
  ...                                                            # status=改判终态
   "_adds": [{"text": "...", "source": "_detail_fields.json", "why": "漏拆"}],
   "_note": "案级备注"}
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STG = ROOT / "eval" / "bench_staging"
BENCH = ROOT / "eval" / "bench"
sys.stdout.reconfigure(encoding="utf-8")


def _load(case: str) -> dict:
    d = STG / case
    g = json.loads((d / "golden.json").read_text(encoding="utf-8"))
    env: dict = {}
    for cand in (d / "envelope.json", BENCH / case / "envelope.json",
                 BENCH / case / "case.json"):     # 旧案仅 case.json(含信封)
        if cand.exists():
            try:
                env = json.loads(cand.read_text(encoding="utf-8"))
                break
            except ValueError:
                continue
    detail = {}
    body = ""
    if (d / "_detail_fields.json").exists():
        detail = json.loads((d / "_detail_fields.json").read_text(encoding="utf-8"))
    if (d / "_detail_body.txt").exists():
        body = (d / "_detail_body.txt").read_text(encoding="utf-8")
    return {"g": g, "env": env, "detail": detail, "body": body, "dir": d}


def material(case: str) -> None:
    m = _load(case)
    g, env, detail = m["g"], m["env"], m["detail"]
    print(f"# 判读材料包:{case}(claims={len(g['claims'])})")
    t = env.get("tender") or {}
    r = env.get("rumor") or {}
    print("\n## 信封关键字段")
    for k in ("projectId", "projectName", "purchaser", "amountYuan",
              "publishedDate", "projectSummary", "sourceUrl"):
        if t.get(k):
            print(f"  {k}: {str(t[k])[:200]}")
    for k in ("platform", "authorType", "content"):
        if r.get(k):
            print(f"  rumor.{k}: {str(r[k])[:200]}")
    if detail:
        print("\n## 详情字段(_detail_fields.json)")
        print(json.dumps(detail, ensure_ascii=False)[:1200])
    if m["body"]:
        print(f"\n## 公告正文摘要(_detail_body.txt 共 {len(m['body'])} 字,前 1500)")
        print(m["body"][:1500])
    print("\n## claims 草稿(系统终态=golden_status,独立判读勿顺从)")
    for c in g["claims"]:
        print(f"[{c['draft_id']}] {c['golden_status']} ({c['claim_kind']}) "
              f"{c['text'][:160]}")


def write(case: str, jpath: str) -> None:
    m = _load(case)
    j = json.loads(Path(jpath).read_text(encoding="utf-8"))
    g = m["g"]
    flipped, agreed = [], 0
    for c in g["claims"]:
        d = j.get(c["draft_id"])
        if d is None:
            continue
        if d.get("agree", True):
            c["review"] = {"reviewer": "LLM-辅助",
                           "agree_with_system": True,
                           "evidence": d.get("evidence", "与系统终态一致(字段/正文可核)")}
            agreed += 1
        else:
            new = d.get("status") or c["golden_status"]
            c["review"] = {"reviewer": "LLM-辅助",
                           "agree_with_system": False,
                           "evidence": d.get("evidence", ""),
                           "proposed_status": new}
            c["golden_status"] = new          # SOP:LLM 改判落 review+草稿态,人工终审把关
            flipped.append((c["draft_id"], d.get("evidence", "")))
    adds = j.get("_adds", [])
    if adds:
        exist = {c["draft_id"] for c in g["claims"]}
        for i, a in enumerate(adds, 1):
            gid = f"g-add-{i}"
            while gid in exist:
                gid += "b"
            g["claims"].append({
                "draft_id": gid, "text": a["text"],
                "golden_status": a.get("status", "已证实"),
                "note": f"漏拆补录:{a.get('why', '')}(量漏拆用)",
                "claim_kind": a.get("kind", "corpus"),
                "review": {"reviewer": "LLM-辅助", "agree_with_system": False,
                           "evidence": a.get("source", "")}})
    g["review_v2"] = {"agree": agreed, "flipped": len(flipped),
                      "added": len(adds),
                      "protocol": "LLM 辅助核对 + 人工终审"}
    (m["dir"] / "golden.json").write_text(
        json.dumps(g, ensure_ascii=False, indent=2), encoding="utf-8")
    lines = [f"# 金标核对单:{case}(LLM 辅助二稿,待人工终审)", "",
             f"- 与系统一致:{agreed} 条 | **改判 {len(flipped)} 条** | 漏拆补录 {len(adds)} 条"]
    if j.get("_note"):
        lines.append(f"- 案级备注:{j['_note']}")
    if flipped:
        lines += ["", "## 改判明细"]
        for did, ev in flipped:
            lines.append(f"- **{did}**: {ev[:180]}")
    if adds:
        lines += ["", "## 漏拆补录(提案,请确认)"]
        for a in adds:
            lines.append(f"- {a['text']}〔{a.get('source', '')}〕")
    lines += ["", "## 终审指引", "",
              "1. 抽查改判条目(重点:改判理由是否成立);",
              "2. 确认/修改补录条目;3. 置 verified=true、case.json enabled=true、填 qc.checked_by。"]
    (m["dir"] / "golden_review.md").write_text(
        "\n".join(lines) + "\n", encoding="utf-8")
    print(f"[OK] {case}: agree={agreed} flipped={len(flipped)} added={len(adds)}")


def main() -> None:
    cmd, case = sys.argv[1], sys.argv[2]
    if cmd == "material":
        material(case)
    elif cmd == "write":
        write(case, sys.argv[3])
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
