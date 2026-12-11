# -*- coding: utf-8 -*-
"""E1①②③ 存量 db 三项扫描(2026-10-22;《待跑实验清单》第一批收尾,E1④ 已做)。

① claim 证据数分布(P50/P90/P99)→ 定卷宗上限;
② 根分裂数:累积支持根(claim_evidence ruling='支持' ∘ evidence.lineage_root
   去重)⊃ 最新判决 payload.support_roots 的 claim 数——"缺判决被误诊为缺
   证据"是理论还是现实(门控手术包 Fix 0/复验触发);
③ 重语境化率:同一 (claim, evidence) 在 decision_log kind='意见' 的
   judgments 里方向被改判的次数——给方案 C(裁定一审终审)的语义损失定价;
顺带:corpus_bound∧终态待证实的自证漏报族,归因分裂机制 vs S6 意见方差
(回查 10-14 金标核对 13 条历史漏报发现)。

数据源:旧档案 13 真实 db(与 E6/E1④ 同款,可比)+ runs/e4e5 bench 回放
db(离线对照)。判据回填:P99 高→carry-forward 必要性强;分裂数>0→Fix 0
是现实需求;重语境化率≈0→方案 C 代价≈0 锁定。
产出:《实施方案/E1三项扫描-20261022.md》(每 db 计数+典型案例)。

用法:python tests/_e1_scan.py   (纯读,零 LLM 零写库)
"""
import json
import pathlib
import sqlite3
import sys
from collections import Counter, defaultdict

sys.stdout.reconfigure(encoding="utf-8")

REPO = pathlib.Path(__file__).resolve().parent.parent
ARCHIVE_DATA = REPO.parent / "Sense2act_agent" / "data"
REPORT = REPO.parent / "实施方案" / "E1三项扫描-20261022.md"

DEFAULT_DBS = [
    "p0acc.db", "p0acc2.db", "p0acc3.db", "p0acc4.db",
    "p0acc_news0.db", "p0acc_zhongshan.db",
    "submit_demo.db", "_bench_staging.db",
    "topkg2_0.db", "topkg2_1.db", "topkg2_2.db",
    "topkg2_3.db", "topkg2_4.db",
]


def scan_db(path: pathlib.Path) -> dict:
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    out = {"db": path.name, "claims": 0,
           "ev_counts": [], "split": [], "recontext": 0,
           "recontext_pairs": 0, "selfmiss": {"n": 0, "split": 0}}

    # ① 每 claim 证据数 + 累积支持根(E1② 的分子)
    claims = [dict(r) for r in db.execute(
        "SELECT claim_id, draft_id, status, corpus_bound FROM claims")]
    out["claims"] = len(claims)
    sup_roots: dict[str, set] = {}
    ev_n: dict[str, int] = Counter()
    for r in db.execute(
            "SELECT ce.claim_id AS cid, ce.ruling AS ruling,"
            " e.lineage_root AS root, e.evidence_id AS eid"
            " FROM claim_evidence ce JOIN evidence e"
            " ON ce.evidence_id=e.evidence_id"):
        ev_n[r["cid"]] += 1
        if r["ruling"] == "支持" and r["root"]:
            sup_roots.setdefault(r["cid"], set()).add(r["root"])
    out["ev_counts"] = sorted(ev_n.values())

    # ② 最新判决 payload.support_roots vs 累积支持根
    latest_verdict: dict[str, dict] = {}
    for r in db.execute(
            "SELECT payload_json FROM decision_log WHERE kind='判决'"
            " ORDER BY id"):
        p = json.loads(r["payload_json"])
        latest_verdict[p["claim_id"]] = p     # 后行覆盖=最新
    for c in claims:
        cid = c["claim_id"]
        v = latest_verdict.get(cid)
        if v is None or v.get("skipped"):
            continue
        vroots = set(v.get("support_roots") or [])
        acc = sup_roots.get(cid, set())
        if acc - vroots:                      # 真超集=累积有判决没记的根
            out["split"].append({
                "claim": c["draft_id"] or cid, "acc": sorted(acc),
                "verdict": sorted(vroots), "final": v.get("final")})
        if c["corpus_bound"] and c["status"] == "待证实":
            out["selfmiss"]["n"] += 1
            if acc - vroots:
                out["selfmiss"]["split"] += 1

    # ③ 重语境化:同一 (claim, evidence) 方向被改判
    seen_dir: dict[tuple, str] = {}
    for r in db.execute(
            "SELECT payload_json FROM decision_log WHERE kind='意见'"
            " ORDER BY id"):
        p = json.loads(r["payload_json"])
        for j in p.get("judgments") or []:
            key = (p["claim_id"], j.get("evidence_id"))
            d = j.get("direction")
            if key in seen_dir and seen_dir[key] != d:
                out["recontext_pairs"] += 1
            seen_dir[key] = d
    db.close()
    return out


def pct(sorted_vals: list, q: float) -> int:
    if not sorted_vals:
        return 0
    i = min(len(sorted_vals) - 1, int(round(q / 100 * (len(sorted_vals) - 1))))
    return sorted_vals[i]


def main() -> int:
    dbs = [ARCHIVE_DATA / n for n in DEFAULT_DBS
           if (ARCHIVE_DATA / n).exists()]
    dbs += sorted((REPO / "runs" / "e4e5" / "_work").glob("*.db"))
    rows = [scan_db(p) for p in dbs]

    all_counts = sorted(v for r in rows for v in r["ev_counts"])
    n_split = sum(len(r["split"]) for r in rows)
    n_pairs = sum(r["recontext_pairs"] for r in rows)
    L = [
        "# E1①②③ 存量 db 三项扫描(2026-10-22)",
        "",
        f"> 门控:①P99→卷宗上限与 carry-forward 定价;②分裂数>0→手术包 Fix 0/",
        f"> 复验触发是现实需求;③重语境化率→方案 C(裁定一审终审)语义损失定价。",
        f"> 数据源:旧档案 {len([r for r in rows if not r['db'].endswith('.db') or True])}"
        f" db(13 真实件+bench 回放对照);纯读零 LLM。",
        "",
        "## 全池判据读数",
        "",
        f"- **① 证据数分布**:n={len(all_counts)} claims 有证据,P50="
        f"{pct(all_counts, 50)} / P90={pct(all_counts, 90)} / "
        f"P99={pct(all_counts, 99)} / max={max(all_counts) if all_counts else 0};",
        f"- **② 根分裂**:{n_split} 条(累积支持根 ⊃ 最新判决根)——"
        + ("**>0:Fix 0 是现实需求**" if n_split else "=0:分裂是理论担忧,"
           "Fix 0 降级为防御性"),
        f"- **③ 重语境化**:{n_pairs} 对 (claim,证据) 方向被改判——"
        + ("≈0:方案 C(一审终审)语义损失≈0,锁定" if n_pairs == 0
           else ">0:方案 C 有真实语义损失,须在重录波对照"),
        "",
        "## 逐 db",
        "",
        "| db | claims | 有证 claims | P50/P90/P99 | 分裂 | 重语境化对 | 自证漏报族(分裂/数) |",
        "|---|---:|---:|---|---:|---:|---|",
    ]
    for r in rows:
        ev = r["ev_counts"]
        L.append(f"| {r['db']} | {r['claims']} | {len(ev)} "
                 f"| {pct(ev, 50)}/{pct(ev, 90)}/{pct(ev, 99)} "
                 f"| {len(r['split'])} | {r['recontext_pairs']} "
                 f"| {r['selfmiss']['split']}/{r['selfmiss']['n']} |")
    if n_split:
        L += ["", "## 分裂典型案例(前 10)", "",
              "| db | claim | 判决根 | 累积支持根 | 终态 |", "|---|---|---|---|---|"]
        for r in rows:
            for s in r["split"][:10]:
                L.append(f"| {r['db']} | {s['claim']} | {s['verdict']} "
                         f"| {s['acc']} | {s['final']} |")
    REPORT.write_text("\r\n".join(L) + "\r\n", encoding="utf-8")
    print(f"[E1] 报告 → {REPORT}")
    print(f"[E1] 全池:P50={pct(all_counts, 50)}/P90={pct(all_counts, 90)}/"
          f"P99={pct(all_counts, 99)} | 分裂 {n_split} | 重语境化 {n_pairs} 对"
          f" | 自证漏报族 {sum(r['selfmiss']['split'] for r in rows)}/"
          f"{sum(r['selfmiss']['n'] for r in rows)} 分裂")
    return 0


if __name__ == "__main__":
    sys.exit(main())
