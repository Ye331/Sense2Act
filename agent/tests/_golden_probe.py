# -*- coding: utf-8 -*-
"""旧案核对材料:新增/变化条的系统终态+判决+名下证据根(纯读)。"""
import json, sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")
case = sys.argv[1]
cids = sys.argv[2].split(",")
g = json.load(open(f"eval/bench_staging/{case}/golden.json", encoding="utf-8"))
texts = {c["draft_id"]: (c["golden_status"], c["text"], c["claim_kind"]) for c in g["claims"]}
con = sqlite3.connect(f"data/rerecord/{case}_r1.db")
con.row_factory = sqlite3.Row
roots = {}
for r in con.execute("SELECT lineage_root, COUNT(*) n FROM evidence GROUP BY lineage_root"):
    roots[r["lineage_root"]] = r["n"]
print("根构成:", roots)
for cid in cids:
    st, tx, kind = texts[cid]
    print(f"\n[{cid}] {st} ({kind}) {tx[:110]}")
    row = con.execute("SELECT payload_json FROM decision_log WHERE kind='判决'"
                      " AND payload_json LIKE ? ORDER BY id DESC LIMIT 1",
                      (f'%:{cid}"%',)).fetchone()
    if row:
        p = json.loads(row[0])
        if p.get("claim_id", "").endswith(":" + cid):
            print(f"   判决: {p.get('final')} sup={p.get('support_roots')} {str(p.get('note'))[:55]}")
    for r in con.execute("SELECT e.lineage_root, e.title, substr(e.content,1,55) c"
                         " FROM claim_evidence ce JOIN evidence e ON e.evidence_id=ce.evidence_id"
                         " WHERE ce.claim_id LIKE ?", (f"%:{cid}",)):
        print(f"   [{r['lineage_root'][:18]}] {r['title'][:36]} | {r['c'][:45]}")
