"""ESS 前置实验扫描:E6 锚点分布试算 + E1④ 跨根近重复率(纯读存量 db)。

用法(在 _agent_export 下):
    PYTHONUTF8=1 python tests/_ess_scan.py                # 默认真实数据件清单
    PYTHONUTF8=1 python tests/_ess_scan.py --all          # data/ 下全部 db
    PYTHONUTF8=1 python tests/_ess_scan.py data/p0acc.db  # 指定 db

E6:按最新台账状态对每 claim 试算 Anchor 锚点命中(降序查表,与
《ESS证据强度分-实施方案》§4.1 同表),输出锚点使用分布——锚点数值拍板辅助。
E1④:对"已证实 ∧ s>=2"的 claim,支持证据按根分组后跨根两两算 simhash 汉明
距离,统计"名义独立根实为近重复"比例——ESS 效度门(假独立残留定量)。

只读打开(sqlite mode=ro),不写任何库;扫描报告写 D:\\大创参考\\实施方案\\。
s/o 口径与 ledger.independent_roots() 完全一致(累积 claim_evidence 按
ruling 分组数非空 lineage_root)——锚点行 5(待证实∧s>=2)只有此口径可达
(卷宗 topk 截断/谓词门场景),与方案"分数误差可容忍"一致。

已知限制(诚实):查证尝试=unreachable ∨ 无关票(两支 db 可查);采集失败
回执不落库(只进内存观察包),第三支不可算——锚点 15(查过没有)在
"只有失败回执无关联票"的少数据件会略低估。
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sense2act.store.ledger import simhash_distance  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
# 存量 db 在旧档案目录(主仓库是新 clone,data/ 只有 config);
# 本脚本只读旧档案,不写任何库
ARCHIVE_DATA = REPO.parent / "Sense2act_agent" / "data"
RULES = json.loads(
    (REPO / "data" / "config" / "credibility_rules.json").read_text(encoding="utf-8-sig"))
AUTH = set(RULES.get("authoritative_roots", []))

# E6 锚点表(降序首个命中;与方案 §4.1 逐行同构)
# (锚值, 锚点名)
ANCHORS = [
    (85, "强(双根权威)"), (75, "强(权威单源)"), (70, "中(双根普通)"),
    (60, "中(自证)"), (50, "候审"), (30, "弱(孤证)"),
    (15, "弱(查过没有)"), (5, "未触及"),
]

# 默认扫描清单:真实数据 live 件(判决 payload 与真实采集形态的代表性样本)
DEFAULT_DBS = [
    "p0acc.db", "p0acc2.db", "p0acc3.db", "p0acc4.db",
    "p0acc_news0.db", "p0acc_zhongshan.db",
    "submit_demo.db", "_bench_staging.db",
    "topkg2_0.db", "topkg2_1.db", "topkg2_2.db",
    "topkg2_3.db", "topkg2_4.db",
]


def open_ro(path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def anchor_hit(status: str, s: int, a: bool, o: int, cb: bool, tried: bool):
    """降序查表返回 (锚值, 锚点名);矛盾=冲突不评分。"""
    if status == "矛盾":
        return None, "冲突"
    if status == "已证实":
        if s >= 2 and a:
            return 85, "强(双根权威)"
        if s == 1 and a:
            return 75, "强(权威单源)"
        if s >= 2:
            return 70, "中(双根普通)"
        if cb and s >= 1:
            return 60, "中(自证)"
        return None, "已证实但形态未覆盖"  # 理论不可达(判决梯只出这四种已证实路径)
    # 待证实
    if s >= 2 or (s == 1 and a):
        return 50, "候审"
    if s == 1:
        return 30, "弱(孤证)"
    if tried:
        return 15, "弱(查过没有)"
    return 5, "未触及"


def scan_db(path: Path) -> dict:
    conn = open_ro(path)
    tables = {r["name"] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'")}
    out = {"db": str(path), "events": [], "anchor_dist": Counter(),
           "anchor_events": {}, "e1v4": {"claims_checked": 0,
                                         "cross_pairs": 0,
                                         "suspect_strict": 0,   # simhash<=1
                                         "suspect_loose": 0,    # simhash<=3
                                         "suspect_diffuse": 0,  # difflib>=0.9
                                         "examples": []}}
    if "claims" not in tables:
        conn.close()
        return out
    ev_cols = {r["name"] for r in conn.execute(
        "PRAGMA table_info(evidence)")} if "evidence" in tables else set()
    sh_sel = "e.simhash" if "simhash" in ev_cols else "''"
    claim_cols = {r["name"] for r in conn.execute("PRAGMA table_info(claims)")}

    events = [r["event_id"] for r in conn.execute(
        "SELECT DISTINCT event_id FROM claims ORDER BY event_id")]
    for eid in events:
        claims = conn.execute(
            "SELECT * FROM claims WHERE event_id=? ORDER BY claim_id",
            (eid,)).fetchall()
        for c in claims:
            cid = c["claim_id"]
            roots = {"支持": set(), "矛盾": set()}
            tried = bool(c["unreachable"])
            rows = conn.execute(
                "SELECT e.lineage_root AS root, e.evidence_id AS evid,"
                f" {sh_sel} AS sh, e.content AS content, ce.ruling AS ruling"
                " FROM evidence e JOIN claim_evidence ce"
                " ON ce.evidence_id=e.evidence_id WHERE ce.claim_id=?",
                (cid,)).fetchall()
            support_by_root: dict[str, list[sqlite3.Row]] = {}
            for r in rows:
                if r["ruling"] == "无关":
                    tried = True
                if r["ruling"] in roots and r["root"]:
                    roots[r["ruling"]].add(r["root"])
                    if r["ruling"] == "支持":
                        support_by_root.setdefault(r["root"], []).append(r)
            s, a = len(roots["支持"]), bool(roots["支持"] & AUTH)
            o = len(roots["矛盾"])
            cb = bool(c["corpus_bound"]) if "corpus_bound" in claim_cols else False
            val, name = anchor_hit(c["status"], s, a, o, cb, tried)
            out["anchor_dist"][name] += 1
            out["anchor_events"].setdefault(name, []).append(cid)
            # E1④:已证实且名义 s>=2 的 claim 做跨根近重复检查
            if c["status"] == "已证实" and s >= 2:
                out["e1v4"]["claims_checked"] += 1
                rlist = sorted(support_by_root)
                for i in range(len(rlist)):
                    for j in range(i + 1, len(rlist)):
                        best = 64
                        for x in support_by_root[rlist[i]]:
                            for y in support_by_root[rlist[j]]:
                                d = simhash_distance(x["sh"], y["sh"])
                                best = min(best, d)
                        out["e1v4"]["cross_pairs"] += 1
                        if best <= 1:
                            out["e1v4"]["suspect_strict"] += 1
                        if best <= 3:
                            out["e1v4"]["suspect_loose"] += 1
                            if len(out["e1v4"]["examples"]) < 8:
                                ex = support_by_root[rlist[i]][0]
                                ey = support_by_root[rlist[j]][0]
                                out["e1v4"]["examples"].append({
                                    "claim": cid, "dist": best,
                                    "root_a": rlist[i], "root_b": rlist[j],
                                    "ev_a": ex["evid"], "ev_b": ey["evid"],
                                    "title_a": (ex["content"] or "")[:60],
                                    "title_b": (ey["content"] or "")[:60]})
    conn.close()
    out["anchor_dist"] = dict(out["anchor_dist"])
    return out


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("dbs", nargs="*", help="db 路径(默认真实数据件清单)")
    ap.add_argument("--all", action="store_true", help="扫 data/ 下全部 db")
    ap.add_argument("--out", default="", help="报告 md 输出路径(空=只打印)")
    args = ap.parse_args()

    if args.all:
        dbs = sorted(ARCHIVE_DATA.glob("*.db"))
    elif args.dbs:
        dbs = [Path(d) for d in args.dbs]
    else:
        dbs = [ARCHIVE_DATA / d for d in DEFAULT_DBS]
    dbs = [d for d in dbs if d.exists()]
    if not dbs:
        print(f"未找到任何 db(查找目录:{ARCHIVE_DATA})")
        return 1

    total_anchor: Counter = Counter()
    e1 = {"claims_checked": 0, "cross_pairs": 0, "suspect_strict": 0,
          "suspect_loose": 0, "examples": []}
    per_db = []
    for d in dbs:
        r = scan_db(d)
        per_db.append(r)
        total_anchor.update(r["anchor_dist"])
        for k in ("claims_checked", "cross_pairs", "suspect_strict",
                  "suspect_loose"):
            e1[k] += r["e1v4"][k]
        e1["examples"] += r["e1v4"]["examples"]
    e1["examples"] = e1["examples"][:8]

    total_claims = sum(total_anchor.values())
    print(f"== E6 锚点分布(扫描 {len(dbs)} 个 db,共 {total_claims} claims)==")
    for val, name in ANCHORS:
        n = total_anchor.get(name, 0)
        pct = f"{100 * n / total_claims:.1f}%" if total_claims else "-"
        print(f"  {val:>3} {name:<12} {n:>5}  {pct}")
    for extra in ("冲突", "已证实但形态未覆盖"):
        n = total_anchor.get(extra, 0)
        if n:
            print(f"  --- {extra:<12} {n:>5}")
    print("== E1④ 跨根近重复(已证实∧s>=2)==")
    print(f"  claims={e1['claims_checked']} 跨根对={e1['cross_pairs']}")
    print(f"  疑似假独立:严格口径(simhash<=1)={e1['suspect_strict']}"
          f"  宽口径(<=3)={e1['suspect_loose']}")
    rate = (f"{100 * e1['suspect_loose'] / e1['cross_pairs']:.1f}%"
            if e1["cross_pairs"] else "-")
    print(f"  宽口径比例={rate}")
    for ex in e1["examples"]:
        print(f"  [dist={ex['dist']}] {ex['claim']} {ex['root_a']} vs"
              f" {ex['root_b']}: {ex['title_a'][:40]} | {ex['title_b'][:40]}")

    if args.out:
        lines = [f"# ESS 前置实验扫描报告(E6+E1④,自动生成 "
                 f"{datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M')} UTC)", "",
                 f"扫描 {len(dbs)} 个 db,共 {total_claims} claims。", "",
                 "## E6 锚点分布(Anchor 查表试算,累积 claim_evidence 口径)", "",
                 "| 锚值 | 锚点名 | 条数 | 占比 |", "|---:|---|---:|---:|"]
        for val, name in ANCHORS + [(None, "冲突"), (None, "已证实但形态未覆盖")]:
            n = total_anchor.get(name, 0)
            if n or name not in ("冲突", "已证实但形态未覆盖"):
                pct = f"{100 * n / total_claims:.1f}%" if total_claims else "-"
                lines.append(f"| {val or '—'} | {name} | {n} | {pct} |")
        lines += ["", "## E1④ 跨根近重复(已证实∧s≥2 的支持证据跨根 simhash)",
                  "",
                  f"- claims 检查数:{e1['claims_checked']};跨根对:{e1['cross_pairs']}",
                  f"- 疑似假独立:严格口径(汉明距离≤1)={e1['suspect_strict']},"
                  f"宽口径(≤3,转载微调带上缘)={e1['suspect_loose']}"]
        if e1["examples"]:
            lines += ["", "### 疑似样例", ""]
            for ex in e1["examples"]:
                lines.append(f"- [dist={ex['dist']}] `{ex['claim']}`"
                             f" {ex['root_a']} vs {ex['root_b']}:"
                             f" {ex['title_a']} | {ex['title_b']}")
        lines += ["", "## 各 db 明细", "",
                  "| db | claims | 85强双权 | 75强单权 | 70中双普 | 60自证 |"
                  " 50候审 | 30孤证 | 15查无 | 5未触 | 冲突 |", "|---|---:|---:|---:|"
                  "---:|---:|---:|---:|---:|---:|---:|"]
        for r in per_db:
            n = sum(r["anchor_dist"].values())
            g = lambda k: r["anchor_dist"].get(k, 0)  # noqa: E731
            lines.append(
                f"| {Path(r['db']).name} | {n} | {g('强(双根权威)')} |"
                f" {g('强(权威单源)')} | {g('中(双根普通)')} | {g('中(自证)')} |"
                f" {g('候审')} | {g('弱(孤证)')} | {g('弱(查过没有)')} |"
                f" {g('未触及')} | {g('冲突')} |")
        Path(args.out).write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"\n报告已写:{args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
