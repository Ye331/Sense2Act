# -*- coding: utf-8 -*-
"""旧案金标增量比对(Phase 2『旧 7 案增量复用』机械件)。

用法: PYTHONUTF8=1 python tests/_golden_diff.py <case_id>
对齐: draft_id 主对齐 + 文本相似次对齐(difflib ratio>=0.55 + claim_kind 同类闸,
评测器双闸同款思路)。输出四类:继承(终态同)/变化(系统终态 vs 旧金标不一致,
需核对)/新增(草稿有旧无)/丢失(旧有草稿无)。
"""
import difflib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STG = ROOT / "eval" / "bench_staging"
BENCH = ROOT / "eval" / "bench"
sys.stdout.reconfigure(encoding="utf-8")

TH = 0.55


def norm(t: str) -> str:
    import re, unicodedata
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", t or ""))


def diff(case: str) -> dict:
    draft = json.loads((STG / case / "golden.json").read_text(encoding="utf-8"))
    old = json.loads((BENCH / case / "golden.json").read_text(encoding="utf-8"))
    olds = {c["draft_id"]: c for c in old["claims"]}
    out = {"继承": [], "变化": [], "新增": [], "丢失": []}
    used_old = set()
    for c in draft["claims"]:
        o = olds.get(c["draft_id"])
        if o is None or o.get("claim_kind") != c.get("claim_kind"):
            o = None
            for oid, oc in olds.items():
                if oid in used_old or oc.get("claim_kind") != c.get("claim_kind"):
                    continue
                if difflib.SequenceMatcher(
                        None, norm(oc["text"]), norm(c["text"])).ratio() >= TH:
                    o = oc
                    break
        if o is None:
            out["新增"].append(c)
            continue
        used_old.add(o["draft_id"])
        if o["golden_status"] == c["golden_status"]:
            out["继承"].append((c, o))
        else:
            out["变化"].append((c, o))
    for oid, oc in olds.items():
        if oid not in used_old:
            out["丢失"].append(oc)
    return out


def main() -> None:
    case = sys.argv[1]
    out = diff(case)
    print(f"# {case}: 继承{len(out['继承'])} 变化{len(out['变化'])} "
          f"新增{len(out['新增'])} 丢失{len(out['丢失'])}")
    for c, o in out["变化"]:
        print(f"  [变化 {c['draft_id']}] 旧金标={o['golden_status']} -> 系统终态={c['golden_status']}")
        print(f"      旧: {o['text'][:90]}")
        print(f"      新: {c['text'][:90]}")
    for c in out["新增"]:
        print(f"  [新增 {c['draft_id']}] ({c['claim_kind']}) {c['text'][:100]}")
    for c in out["丢失"]:
        print(f"  [丢失 {c['draft_id']}] ({c.get('claim_kind','?')}) {c['text'][:100]}")


if __name__ == "__main__":
    main()
