"""ESS 验证体系首版读数:V3 锚点敏感性 + V2 翻转预测初算(纯读存量 db)。

V3(方案 §八):锚点表 ±10% 变体矩阵,梯度敏感性——纯函数红利,批处理零重跑。
    读数=变体下档位(g(score))相对基线的迁移率;迁移率高=锚点间距过敏感。
V2/E7(生存分析初算):翻转(→矛盾)事件前一步的 ESS 分 vs 同快照未翻转 claim
    的分,秩 AUC——"分数低者先翻"的排序方向初验。正例稀少(历次 live 0 反转,
    翻转集中在合成 fixture),诚实报告 n。

用法:PYTHONUTF8=1 python tests/_ess_v2v3.py [--all]
"""
from __future__ import annotations

import argparse
import copy
import json
import sqlite3
import sys
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from helpers import make_domain  # noqa: E402
from sense2act import credibility  # noqa: E402
from sense2act.credibility import compute_all, load_rules  # noqa: E402

ARCHIVE_DATA = REPO.parent / "Sense2act_agent" / "data"
DEFAULT_DBS = [
    "p0acc.db", "p0acc2.db", "p0acc3.db", "p0acc4.db",
    "p0acc_news0.db", "p0acc_zhongshan.db",
    "submit_demo.db", "_bench_staging.db",
    "topkg2_0.db", "topkg2_1.db", "topkg2_2.db", "topkg2_3.db",
    "topkg2_4.db",
]
AS_OF = credibility.datetime(2026, 10, 20, 12, 0, tzinfo=credibility.timezone.utc)


class _RoLedger:
    """compute_all 的只读 ledger 壳(只实现它消费的两个方法)。

    旧库(2026-10-04 前)缺 corpus_bound 列——补 0 缺省(AV1 时代本无此标注),
    让全量口径能吃到 fixture 翻转正例;生产代码不加历史兼容垫片。
    """

    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn
        cols = {r["name"] for r in conn.execute("PRAGMA table_info(claims)")}
        self._no_cb = "corpus_bound" not in cols

    def all_claims(self, event_id):
        rows = [dict(r) for r in self.conn.execute(
            "SELECT * FROM claims WHERE event_id=?", (event_id,))]
        if self._no_cb:
            for r in rows:
                r.setdefault("corpus_bound", 0)
        return rows

    def transitions(self, event_id):
        return self.conn.execute(
            "SELECT t.* FROM claim_transitions t JOIN claims c"
            " ON c.claim_id=t.claim_id WHERE c.event_id=? ORDER BY t.id",
            (event_id,)).fetchall()


def load_ro(path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def scale_anchors(rules: dict, factor: float) -> dict:
    v = copy.deepcopy(rules)
    for a in v["anchors"]:
        a["value"] = max(1, int(round(a["value"] * factor)))
    return v


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--all", action="store_true")
    args = ap.parse_args()
    dbs = (sorted(ARCHIVE_DATA.glob("*.db")) if args.all
           else [ARCHIVE_DATA / d for d in DEFAULT_DBS])
    dbs = [d for d in dbs if d.exists()]
    domain = make_domain()
    auth = domain.authoritative_roots
    rules = load_rules(REPO / "data" / "config" / "ess_rules.json")
    variants = {
        "base": rules,
        "anchor_x0.9": scale_anchors(rules, 0.9),
        "anchor_x1.1": scale_anchors(rules, 1.1),
    }

    # ---------------- V3:档位迁移率(真实数据件口径)
    tier_move: Counter = Counter()
    base_tiers: dict[tuple, str] = {}
    max_abs_delta = 0
    near_boundary = 0
    v2_scores: list[tuple[float, bool]] = []   # (翻转前得分, 是否翻转事件)
    for d in dbs:
        conn = load_ro(d)
        led = _RoLedger(conn)
        tables = {r["name"] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        if "claims" not in tables:
            conn.close()
            continue
        dbtag = d.stem
        tiers: dict[str, dict[tuple, dict]] = {name: {} for name in variants}
        for name, rl in variants.items():
            for eid in [r["event_id"] for r in conn.execute(
                    "SELECT DISTINCT event_id FROM claims")]:
                try:
                    res = compute_all(led, eid, rl, AS_OF, auth)
                except Exception:
                    continue
                for c in res["claims"]:
                    tiers[name][(dbtag, eid, c["claim_id"])] = c
        for key, bc in tiers["base"].items():
            base_tiers[key] = bc["tier"]
            if bc["score"] is not None:
                for b in (75, 45, 8):
                    if abs(bc["score"] - b) <= 5:
                        near_boundary += 1
                        break
            for name in ("anchor_x0.9", "anchor_x1.1"):
                vc = tiers[name].get(key)
                if vc is None:
                    continue
                if vc["tier"] != bc["tier"]:
                    tier_move[name] += 1
                if bc["score"] is not None and vc["score"] is not None:
                    max_abs_delta = max(max_abs_delta,
                                        abs(vc["score"] - bc["score"]))
        # ---------------- V2:翻转前一步得分(全量,含 fixture 正例)
        if "claim_transitions" in tables:
            evs = [r["event_id"] for r in conn.execute(
                "SELECT DISTINCT event_id FROM claims")]
            for eid in evs:
                snaps: dict[int, dict] = {}
                max_round = conn.execute(
                    "SELECT MAX(t.round) AS m FROM claim_transitions t"
                    " JOIN claims c ON c.claim_id=t.claim_id"
                    " WHERE c.event_id=?", (eid,)).fetchone()["m"]
                for rnd in range(1, (max_round or 0) + 1):
                    try:
                        snaps[rnd] = compute_all(led, eid, rules, AS_OF, auth,
                                                 as_of_round=rnd)
                    except Exception:
                        continue
                trans = led.transitions(eid)
                flipped_ids = set()
                for t in trans:
                    if t["new_status"] == "矛盾" and t["round"] in snaps:
                        cid = t["claim_id"]
                        if cid in flipped_ids:
                            continue        # 同 claim 多次翻转只取首次
                        flipped_ids.add(cid)
                        pre = snaps[t["round"]]["claims"]
                        row = next((c for c in pre if c["claim_id"] == cid), None)
                        if row is not None and row["score"] is not None:
                            v2_scores.append((float(row["score"]), True))
                # 同快照未翻转让分(每事件最多采 20 条对照)
                taken = 0
                for rnd in sorted(snaps):
                    for c in snaps[rnd]["claims"]:
                        if taken >= 20:
                            break
                        if (c["claim_id"] not in flipped_ids
                                and c["score"] is not None):
                            v2_scores.append((float(c["score"]), False))
                            taken += 1
        conn.close()

    print(f"== V3 锚点敏感性({len(dbs)} db,{len(base_tiers)} claims)==")
    for name in ("anchor_x0.9", "anchor_x1.1"):
        n = tier_move[name]
        pct = (f"{100 * n / len(base_tiers):.1f}%"
               if base_tiers else "-")
        print(f"  {name}: 档位迁移 {n} ({pct})")
    print(f"  分数级最大漂移 |Δscore|={max_abs_delta};"
          f"距档位边界(75/45/8)≤5 分的 claim={near_boundary}"
          f"(迁移率读数的敏感带样本量)")
    print("== V2 翻转预测初算(秩 AUC,翻转=→矛盾)==")
    pos = [s for s, y in v2_scores if y]
    neg = [s for s, y in v2_scores if not y]
    if pos and neg:
        wins = sum(1 for p in pos for q in neg if p < q) + \
               0.5 * sum(1 for p in pos for q in neg if p == q)
        auc = wins / (len(pos) * len(neg))
        print(f"  正例(翻转)={len(pos)} 对照={len(neg)} AUC={auc:.3f}"
              f"(方向:翻转者分更低)")
    else:
        print(f"  正例不足(翻转={len(pos)},对照={len(neg)})——真实数据历次"
              f" live 0 反转,生存分析待重录波积累正例后重跑(诚实无读数)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
