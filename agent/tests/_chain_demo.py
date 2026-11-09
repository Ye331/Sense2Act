# -*- coding: utf-8 -*-
"""C1 链演示(真实数据,2026-10-26):bench 20 案聚合库上跑话题链/结论链。

用法:PYTHONUTF8=1 python tests/_chain_demo.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sense2act import evaluate as ev                       # noqa: E402
from sense2act.kb_chain import (chain_conclusion, chain_topic,  # noqa: E402
                                load_context, open_kb_ro, open_mains, render)
from sense2act.kb_store import KbStore                     # noqa: E402


def main() -> int:
    _s, cases = ev.load_suite("eval/bench")
    db_paths = []
    for case in sorted((c for c in cases if c.get("enabled", True)),
                       key=lambda c: c["event_id"]):
        rec = ev.recorded_outputs_dir(case)
        if rec is not None:
            db_paths.append(rec[0])
    mains = open_mains(db_paths, "data/config")
    kb = open_kb_ro("data/kb.db")
    ctx = load_context("data/config")
    kw = {"ess_rules": ctx["ess_rules"], "auth_roots": ctx["auth_roots"]}
    try:
        # 忻州案实体卡话题链(OQ 行有真实内容:c15/c16)
        target = None
        for e in KbStore(kb).entities(kind="实体"):
            if "忻州" in json.dumps(e["names"], ensure_ascii=False):
                target = e["entity_id"]
                break
        if target is None:
            print("(未找到忻州实体卡,改列前 3 张实体卡)")
            for e in KbStore(kb).entities(kind="实体")[:3]:
                print(" -", e["entity_id"], e["names"]["canonical"])
            return 1
        t = chain_topic(mains, kb, target, **kw)
        print(render("topic", t))
        # 结论链一行样例:取成员第一条点开
        if t["members"]:
            cid = t["members"][0]["claim_id"]
            print("\n" + render("conclusion",
                                chain_conclusion(mains, kb, cid, **kw)))
        return 0
    finally:
        kb.close()
        from sense2act.kb_chain import close_mains
        close_mains(mains)


if __name__ == "__main__":
    raise SystemExit(main())
