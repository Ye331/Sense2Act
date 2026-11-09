# -*- coding: utf-8 -*-
"""V1 序一致率打分器(2026-10-21;口径=锚点层为主,用户拍板)。

背景:结构半 151 条 strength 已并入 bench golden(_v1_confirm)。其中
148 条已证实条期望全部=中(自证)60 → 期望侧零方差,Spearman/Kendall
秩相关不可算,"序一致率"落成锚点序位一致率形态(标注稿文末"待打分器
实现时定稿"节就此定稿)。

口径(定稿):
- 主读数(锚点层):期望 anchor(strength.anchor)vs 实际 anchor_name
  (回放所生 ess.json)——锚点对锚点,口径对齐;decay/oppose 属时点
  效应,不进金标读数;
  - 一致:锚点名逐字同;
  - 偏强:实际序位 < 期望序位(过度自信侧);
  - 偏弱:实际序位 > 期望序位(漏报侧);
  - 序位差 = 实际序位 − 期望序位(正=偏弱;连续均值随报告输出);
- 冲突=分类一致项单列:期望"冲突" ↔ 实际 anchor_name=="冲突",
  不进序一致率分母(不一致=三态判决错位,明细列出);
- 参考读数(score 层,注明时点效应):mean|Δscore|、tier 一致率、
  decay/oppose 触发计数——bench 录制件证据多为 9 月录制,回放 decay
  打满(60 锚→45 分)属 ESS"此刻强度"时点语义,非缺陷。

数据流(全程零 LLM 零采集):
  bench case.json ─ evaluate.run_case(复用 meta 配对对齐)─▶
  runs/v1_score/_work/<case>.db + _work/runs/<event>/ess.json
  golden strength ─ draft_id 直连对齐 ─▶ 读数 ─▶
  《金标与评测/V1强度金标-序一致率初读数-20261021.md》

用法:
    python tests/_v1_score.py                  # 全量 9 案
    python tests/_v1_score.py --case supplier_b  # 单案冒烟(不出汇总池)

纪律:序位表从 data/config/ess_rules.json 读(数值/序从表消费,不硬
编码);不碰录制件、不碰 golden;runs/v1_score/ 为中间件(不入库);
退出码:有错误(案失败/对齐失败/形态未覆盖)→ 1。
"""
import json
import pathlib
import sys

sys.stdout.reconfigure(encoding="utf-8")

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sense2act import evaluate  # noqa: E402  (复用 run_case:meta 配对对齐)
from sense2act.credibility import load_rules, tier_of  # noqa: E402

BENCH = ROOT / "eval" / "bench"
RULES = ROOT / "data" / "config" / "ess_rules.json"
WORK = ROOT / "runs" / "v1_score" / "_work"
REPORT = pathlib.Path(r"D:/大创参考/金标与评测/V1强度金标-序一致率初读数-20261021.md")
TIMEOUT = 300

_NON_TIER_ANCHORS = ("冲突", "已证实但形态未覆盖")


def anchor_rank_map(rules: dict) -> dict:
    """锚点名 → 序位(降序表位置 0..7;数值/序从规则表消费)。"""
    return {a["name"]: i for i, a in enumerate(rules["anchors"])}


def score_case(case_id: str, rules: dict, ranks: dict):
    """单案:回放 → 读 ess.json × golden → 逐条判定。返回 (案记录, 错误数)。"""
    case = json.load(open(BENCH / case_id / "case.json", encoding="utf-8"))
    golden = json.load(open(BENCH / case_id / "golden.json", encoding="utf-8"))
    golden_by_id = {c["draft_id"]: c for c in golden["claims"]}
    # 打分对象=凡有 strength 且 anchor 非空(2026-10-25 起 structural+supply
    # 双类全打:供给半 15 条并入后是序一致率的主要方差来源;旧过滤只取
    # structural 曾致重录波 11 案 n_seq=0 空转)。冲突条 anchor='冲突' 走
    # 下方分类单列分支,与结构半冲突条同路径。
    targets = {c["draft_id"]: c for c in golden["claims"]
               if isinstance(c.get("strength"), dict)
               and c["strength"].get("anchor")}

    db = WORK / f"{case_id}.db"
    if db.exists():
        db.unlink()  # investigate 对已有 db 续写会撞 UNIQUE,跑前清
    run = evaluate.run_case(case, WORK, TIMEOUT, "中")
    rec = {"case_id": case_id, "run_status": run["run_status"],
           "note": run.get("note", ""), "n_targets": len(targets),
           "rows": [], "errors": []}
    if run["run_status"] not in evaluate._SCOREABLE:
        rec["errors"].append(f"回放未成功: run_status={run['run_status']}")
        return rec, 1
    # 真值口径(2026-10-25):优先读录制 run 的 ess.json(录制时 --ess on
    # 已生成,对齐录制台账);无录制件 fallback 回放产物。回放丢采集证据
    # (与 --collect-replay 架构互斥),回放 ess 全落"未触及"是仪器失真。
    ess_path = evaluate.RECORDED_RUNS_DIR / case["event_id"] / "ess.json"
    if not ess_path.exists():
        ess_path = WORK / "runs" / case["event_id"] / "ess.json"
    if not ess_path.exists():
        rec["errors"].append(f"ess.json 缺失: {ess_path}")
        return rec, 1
    ess = json.loads(ess_path.read_text(encoding="utf-8"))
    ess_by_id = {c["draft_id"]: c for c in ess["claims"]}

    for draft_id in sorted(targets, key=lambda d: (len(d), d)):
        g = targets[draft_id]
        e = ess_by_id.get(draft_id)
        if e is None:
            # 台账无此 draft_id=系统漏拆(金标核对补录条,如 xhs c6)——
            # 最彻底的漏报形态,分类单列不进序分母,非仪器错误不计 errors
            rec["rows"].append({"draft_id": draft_id, "want": want_anchor,
                                "got": "(无此 claim)", "got_score": None,
                                "got_tier": None, "decay": 0, "oppose": 0,
                                "text": g.get("text", "")[:60],
                                "verdict": "漏拆"})
            continue
        want_anchor = g["strength"]["anchor"]
        want_score = g["strength"]["score"]
        got_anchor = e["anchor_name"]
        row = {"draft_id": draft_id, "want": want_anchor,
               "got": got_anchor, "got_score": e["score"], "got_tier": e["tier"],
               "decay": e["decay"], "oppose": e["oppose"],
               "text": g.get("text", "")[:60]}
        if got_anchor == "已证实但形态未覆盖":
            rec["errors"].append(f"{draft_id}: 形态未覆盖(理论不可达,查脏状态)")
            rec["rows"].append({**row, "verdict": "未覆盖"})
            continue
        if want_anchor == "冲突":
            row["verdict"] = "冲突一致" if got_anchor == "冲突" else "冲突错位"
        elif got_anchor == "冲突":
            row["verdict"] = "冲突错位"
        else:
            diff = ranks[got_anchor] - ranks[want_anchor]
            row["seq_diff"] = diff
            row["verdict"] = "一致" if diff == 0 else ("偏弱" if diff > 0 else "偏强")
            row["want_score"] = want_score
            row["abs_ds"] = abs(e["score"] - want_score)
            row["tier_match"] = (e["tier"] == tier_of(want_score, rules))
        rec["rows"].append(row)
    return rec, len(rec["errors"])


def case_summary(rec: dict) -> dict:
    """案级读数(冲突单列,不进序分母)。"""
    seq = [r for r in rec["rows"] if "seq_diff" in r]
    conflict = [r for r in rec["rows"] if r["verdict"].startswith("冲突")]
    missing = [r for r in rec["rows"] if r["verdict"] == "漏拆"]
    return {
        "n_seq": len(seq),
        "match": sum(1 for r in seq if r["seq_diff"] == 0),
        "stronger": sum(1 for r in seq if r["seq_diff"] < 0),
        "weaker": sum(1 for r in seq if r["seq_diff"] > 0),
        "mean_diff": (sum(r["seq_diff"] for r in seq) / len(seq)) if seq else 0.0,
        "mean_abs_ds": (sum(r["abs_ds"] for r in seq) / len(seq)) if seq else 0.0,
        "tier_match": sum(1 for r in seq if r["tier_match"]),
        "decay_hit": sum(1 for r in seq if r["decay"] > 0),
        "oppose_hit": sum(1 for r in seq if r["oppose"] > 0),
        "n_conflict": len(conflict),
        "conflict_ok": sum(1 for r in conflict if r["verdict"] == "冲突一致"),
        "n_missing": len(missing),
    }


def render(recs: list[dict], rules: dict) -> str:
    """报告(CRLF/utf-8;汇总池只收回放成功案)。"""
    ranks = anchor_rank_map(rules)
    order = list(ranks)  # 降序锚点名(偏强/偏弱明细用)
    ok = [r for r in recs if r["run_status"] in evaluate._SCOREABLE]
    bad = [r for r in recs if r not in ok]
    sums = [case_summary(r) for r in ok]
    # 全池:计数类字段案间相加=正确;mean 类是均值,相加=错——按合并 rows 重算
    pool = {k: sum(s[k] for s in sums) for k in sums[0]} if sums else {}
    if ok:
        merged = case_summary({"rows": [row for r in ok for row in r["rows"]]})
        pool["mean_diff"] = merged["mean_diff"]
        pool["mean_abs_ds"] = merged["mean_abs_ds"]
    n_seq = pool.get("n_seq", 0)
    lines = [
        "# V1 强度金标 · 序一致率初读数(2026-10-21)",
        "",
        "> 口径定稿(标注稿『待打分器实现时定稿』节就此关闭,用户拍板):",
        "> **锚点层为主**——序一致率 = 实际锚点名(回放所生 ess.json)== 期望锚点名",
        "> (golden strength)。期望 60 为裸锚值,decay/oppose 属时点效应不进金标读数;",
        "> 期望侧零方差(148 条全=中(自证)60),秩相关不可算,故落成序位一致率形态。",
        "> 冲突=分类一致项单列。score 层(mean|Δ|/tier 一致)仅作参考读数。",
        "",
        "- 数据流:bench 9 案 investigate --replay(零 LLM 零采集,meta 配对由",
        "  evaluate.run_case 复用)→ runs/v1_score/_work/<event>/ess.json × golden;",
        f"- 规则表:{rules['version']};中间件=runs/v1_score/(不入库);",
        "- **时点效应声明**:bench 录制件证据多为 9 月录制,回放日 decay 打满",
        "  (60 锚→45 分)属 ESS『此刻强度』时点语义,非缺陷——故 score 层只列参考。",
        "",
        "## 逐案",
        "",
        "| 案 | 状态 | 结构条 | 序比较 | 一致 | 偏强 | 偏弱 | 漏拆 | 锚点一致率 | 序位差均值 | 冲突(一致/数) |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r, s in zip(ok, sums):
        rate = f"{s['match'] / s['n_seq']:.3f}" if s["n_seq"] else "—"
        lines.append(
            f"| {r['case_id']} | {r['run_status']} | {r['n_targets']} "
            f"| {s['n_seq']} | {s['match']} | {s['stronger']} | {s['weaker']} "
            f"| {s['n_missing']} "
            f"| {rate} | {s['mean_diff']:+.2f} "
            f"| {s['conflict_ok']}/{s['n_conflict']} |")
    for r in bad:
        lines.append(f"| {r['case_id']} | {r['run_status']} | {r['n_targets']} "
                     f"| — | — | — | — | — | — | — | — |")
    if n_seq:
        lines += [
            f"| **全池** | — | {sum(r['n_targets'] for r in ok)} | **{n_seq}** "
            f"| **{pool['match']}** | {pool['stronger']} | {pool['weaker']} "
            f"| {pool['n_missing']} "
            f"| **{pool['match'] / n_seq:.3f}** | {pool['mean_diff']:+.2f} "
            f"| {pool['conflict_ok']}/{pool['n_conflict']} |",
            "",
            "## 参考读数(score 层,含时点效应,不作主读数)",
            "",
            f"- mean|Δscore| = {pool['mean_abs_ds']:.2f}"
            f"(期望裸锚值 vs 实际含衰减分数);",
            f"- tier 一致率 = {pool['tier_match']}/{n_seq}"
            f" = {pool['tier_match'] / n_seq:.3f}(g(score) 档位读数);",
            f"- decay 触发 {pool['decay_hit']}/{n_seq}、oppose 触发 "
            f"{pool['oppose_hit']}/{n_seq}(时点效应计数)。",
        ]
    # 偏弱条实际锚点分布(机械统计,不解读成因——读数随金标/管道演化会变)
    from collections import Counter
    weaker_anchors = Counter(row["got"] for r in ok for row in r["rows"]
                             if row.get("seq_diff", 0) > 0)
    if weaker_anchors:
        anchor_value_of = {a["name"]: a["value"] for a in rules["anchors"]}
        lines += ["", "## 偏弱条实际锚点分布(机械统计)", ""]
        for aname, cnt in weaker_anchors.most_common():
            lines.append(f"- 实际={aname}:{cnt} 条(锚值 {anchor_value_of[aname]})。")
    miss = [(r["case_id"], row) for r in ok for row in r["rows"]
            if row["verdict"] == "漏拆"]
    if miss:
        lines += ["", "## 漏拆明细(台账无此 draft_id;最彻底的漏报形态,", "",
                  "| 案 | draft_id | 期望 | claim |", "|---|---|---|---|"]
        lines += [f"| {cid} | {row['draft_id']} | {row['want']} | {row['text']} |"
                  for cid, row in miss]
    for tag, sel in (("偏弱(漏报侧)", lambda r: r.get("seq_diff", 0) > 0),
                     ("偏强(过度自信侧)", lambda r: r.get("seq_diff", 0) < 0),
                     ("冲突错位(三态判决错位信号)", lambda r: r["verdict"] == "冲突错位")):
        hits = [(r["case_id"], row) for r in ok for row in r["rows"] if sel(row)]
        if not hits:
            continue
        lines += ["", f"## {tag}明细({len(hits)} 条)", "",
                  "| 案 | draft_id | 期望 | 实际锚点 | 实际分 | 序位差 | claim |",
                  "|---|---|---|---|---:|---:|---|"]
        for cid, row in hits:
            sd = row.get("seq_diff", "—")
            lines.append(f"| {cid} | {row['draft_id']} | {row['want']} "
                         f"| {row['got']} | {row['got_score']} | {sd} "
                         f"| {row['text']} |")
    lines += ["", "## 锚点降序表(序位依据)", "",
              "| 序位 | 锚点 | 锚值 |", "|---:|---|---:|"]
    for a in rules["anchors"]:
        lines.append(f"| {ranks[a['name']]} | {a['name']} | {a['value']} |")
    if any(r["errors"] for r in recs):
        lines += ["", "## 错误与异常", ""]
        lines += [f"- `{r['case_id']}`: {e}" for r in recs for e in r["errors"]]
    return "\r\n".join(lines) + "\r\n"


def main() -> int:
    only = None
    if "--case" in sys.argv:
        only = sys.argv[sys.argv.index("--case") + 1]
    rules = load_rules(RULES)
    ranks = anchor_rank_map(rules)
    suite = json.load(open(BENCH / "suite.json", encoding="utf-8"))["cases"]
    cases = [only] if only else suite
    WORK.mkdir(parents=True, exist_ok=True)

    recs, errors = [], 0
    for cid in cases:
        rec, err = score_case(cid, rules, ranks)
        recs.append(rec)
        errors += err
        s = case_summary(rec)
        if rec["run_status"] in evaluate._SCOREABLE:
            rate = (f"{s['match']}/{s['n_seq']}"
                    if s["n_seq"] else f"冲突 {s['conflict_ok']}/{s['n_conflict']}")
            print(f"[V1] {cid}: {rec['run_status']} 一致 {rate} "
                  f"(偏强 {s['stronger']}/偏弱 {s['weaker']})")
        else:
            print(f"[V1] {cid}: {rec['run_status']}——{rec['note'][:120]}")

    if only:
        print(f"[V1] 单案模式不出汇总池与报告(冒烟用)")
        return 1 if errors else 0
    REPORT.write_text(render(recs, rules), encoding="utf-8")
    print(f"[V1] 报告 → {REPORT}")
    pool = case_summary({"rows": [row for r in recs
                                  if r["run_status"] in evaluate._SCOREABLE
                                  for row in r["rows"]]})
    if pool["n_seq"]:
        print(f"[V1] 全池锚点序位一致率 = {pool['match']}/{pool['n_seq']} "
              f"= {pool['match'] / pool['n_seq']:.3f}"
              f"(偏强 {pool['stronger']}/偏弱 {pool['weaker']};"
              f"冲突分类一致 {pool['conflict_ok']}/{pool['n_conflict']} 单列)")
    print(f"[V1] 错误 {errors} 项")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
