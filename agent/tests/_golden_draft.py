"""统一重录波 Phase 2 前置:金标草稿生成器(SOP 20261014 步骤 1.5)。

用法: PYTHONUTF8=1 python tests/_golden_draft.py <case_id> <db路径> [--from-response <n>]
从台账生成金标草稿:claims 清单+系统建议终态+claim_kind 机械标注
(REPORTING_MARKERS 14 词口径,与评测器 _is_reporting 同源);
golden_status 初始=系统终态(SOP 纪律:核对者必须独立判断,不得顺着系统走),
置 verified=false。幂等可重跑;已有草稿不覆盖(核对工作件保护)。
多 run 案(同名 r1/r2/r3)草稿默认取 r1——应然与 run 无关,claim 集差异
留给人工核对(LLM 辅助核对时对照 r2/r3 的 claims 补差)。
"""
import argparse
import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STG = ROOT / "eval" / "bench_staging"
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")

from sense2act.evaluate import _is_reporting  # 同口径 import(2026-10-22)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("case_id")
    ap.add_argument("db")
    ap.add_argument("--run", default="r1")
    args = ap.parse_args()
    out = STG / args.case_id / "golden.json"
    if out.exists():
        print(f"[SKIP] {out} 已存在(草稿保护,不覆盖)")
        return
    con = sqlite3.connect(args.db)
    cur = con.cursor()
    cur.execute("SELECT claim_id, text, status, corpus_bound FROM claims "
                "ORDER BY claim_id")
    rows = cur.fetchall()
    claims = []
    for cid, text, status, cb in rows:
        draft_id = cid.rsplit(":", 1)[-1]
        claims.append({
            "draft_id": draft_id,
            "text": text,
            "golden_status": status,   # 初始=系统终态(SOP 纪律:核对者独立判断)
            "note": f"建议终态(系统):{status}",
            "claim_kind": "corpus" if _is_reporting(text, cb) else "world",
        })
    doc = {
        "case_id": args.case_id,
        "event_id": rows[0][0].rsplit(":", 1)[0] if rows else "",
        "verified": False,
        "draft_warning": "草稿:golden_status=系统终态起始,须按 SOP 步骤 2/3 "
                         "LLM 辅助核对+人工终审后置 verified=true",
        "claims": claims,
    }
    out.write_text(json.dumps(doc, ensure_ascii=False, indent=1),
                   encoding="utf-8")
    n_corpus = sum(1 for c in claims if c["claim_kind"] == "corpus")
    print(f"[OK] {args.case_id}: {len(claims)} claims "
          f"(corpus={n_corpus}/world={len(claims)-n_corpus}) -> {out}")


if __name__ == "__main__":
    main()
