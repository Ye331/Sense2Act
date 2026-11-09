# -*- coding: utf-8 -*-
"""E4/E5 基线存档(2026-10-21;《待跑实验清单-20261019.md》第一批纯读,【A】级)。

E4 目标分布基线(Goodhart 防御预注册):
  每次 run 记录:目标 claim 类型构成(golden claim_kind world/corpus 占比)/
  锚点分布(ess.json)/新入账证据根多样性(evidence lineage_root 去重)。
  用途:未来任何行为变更(诊断通道上线等)的对照基线——无预注册基线,
  一切 A/B 不可证伪(HESP 预注册回填教训)。

E5 措辞分布基线(隐性梯度漂移监测):
  三率:谓词门命中率(判决 note 含信源条件谓词文案)/corpus_bound 标注率/
  category 分布(均台账视角)。

范围:bench 九件 + invariants/ai3_middle(bench 覆盖 cases 四件;ai3_middle
为 invariants 专属录制件,补齐使基线覆盖全部评测案例)。
存档:eval/baselines/e4_e5_baseline-<日期>.json(含 generated_at + git HEAD
短 hash = AV 版本锚;录制件 recorded_at/pipeline_note 随案入档)。

用法:python tests/_e4_e5_baseline.py   (零 LLM 零采集;回放到独立 work 目录)
"""
import json
import pathlib
import sqlite3
import subprocess
import sys
from collections import Counter
from datetime import datetime, timezone

sys.stdout.reconfigure(encoding="utf-8")

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sense2act import evaluate  # noqa: E402
from sense2act.credibility import load_rules  # noqa: E402

BENCH = ROOT / "eval" / "bench"
INV = ROOT / "eval" / "invariants"
WORK = ROOT / "runs" / "e4e5" / "_work"
OUT = ROOT / "eval" / "baselines"
TIMEOUT = 300


def roots_diversity(db_path: pathlib.Path) -> dict:
    """新入账证据根多样性(E4 第三项):总证据/去重谱系根/支持根池。"""
    db = sqlite3.connect(db_path)
    n_ev = db.execute("SELECT COUNT(*) FROM evidence").fetchone()[0]
    roots = [r[0] for r in db.execute(
        "SELECT DISTINCT lineage_root FROM evidence WHERE lineage_root<>''")]
    sup = [r[0] for r in db.execute(
        "SELECT DISTINCT e.lineage_root FROM evidence e "
        "JOIN claim_evidence ce ON ce.evidence_id=e.evidence_id "
        "WHERE ce.ruling='支持' AND e.lineage_root<>''")]
    db.close()
    return {"evidence_total": n_ev, "distinct_lineage_roots": len(roots),
            "distinct_support_roots": len(sup)}


def e5_rates(db_path: pathlib.Path) -> dict:
    """E5 三率:谓词门命中/corpus_bound 率/category 分布(台账视角)。"""
    db = sqlite3.connect(db_path)
    n_claims = db.execute("SELECT COUNT(*) FROM claims").fetchone()[0]
    # decision_log 无 claim_id 列——payload_json 提取后 Python 侧去重
    pred_ids = set()
    for (pj,) in db.execute(
            "SELECT payload_json FROM decision_log "
            "WHERE kind='判决' AND payload_json LIKE '%含信源条件谓词%'"):
        try:
            pred_ids.add(json.loads(pj).get("claim_id"))
        except ValueError:
            continue
    cb = db.execute(
        "SELECT COUNT(*) FROM claims WHERE corpus_bound=1").fetchone()[0]
    cats = dict(db.execute(
        "SELECT category, COUNT(*) FROM claims GROUP BY category").fetchall())
    db.close()
    return {"claims_total": n_claims,
            "predicate_gate_hit_claims": len(pred_ids),
            "corpus_bound_claims": cb,
            "corpus_bound_rate": round(cb / n_claims, 4) if n_claims else 0.0,
            "category_dist": cats}


def run_one(case_path: pathlib.Path, case_id: str) -> dict:
    case = json.load(open(case_path, encoding="utf-8"))
    db = WORK / f"{case_id}.db"
    if db.exists():
        db.unlink()
    run = evaluate.run_case(case, WORK, TIMEOUT, "中")
    if run["run_status"] not in evaluate._SCOREABLE:
        return {"case_id": case_id, "run_status": run["run_status"],
                "note": run.get("note", "")[:200]}
    ess = json.loads((WORK / "runs" / case["event_id"] / "ess.json")
                     .read_text(encoding="utf-8"))
    golden_path = (BENCH / case_id / "golden.json")
    kind_dist = {}
    if golden_path.exists():
        golden = json.load(open(golden_path, encoding="utf-8"))
        kind_dist = dict(Counter(
            c.get("claim_kind", "?") for c in golden["claims"]))
    return {
        "case_id": case_id,
        "run_status": run["run_status"],
        "event_id": case["event_id"],
        "recorded_at": case.get("recorded_at", ""),
        "pipeline_note": case.get("pipeline_note", ""),
        # ---- E4 ----
        "e4": {
            "golden_claim_kind_dist": kind_dist,
            "world_ratio": round(kind_dist.get("world", 0)
                                 / max(sum(kind_dist.values()), 1), 4),
            "anchor_dist": dict(Counter(
                c["anchor_name"] for c in ess["claims"])),
            "roots": roots_diversity(db),
        },
        # ---- E5 ----
        "e5": e5_rates(db),
    }


def main() -> int:
    WORK.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    suite = json.load(open(BENCH / "suite.json", encoding="utf-8"))["cases"]
    cases = [(BENCH / c / "case.json", c) for c in suite]
    if (INV / "ai3_middle" / "case.json").exists():
        cases.append((INV / "ai3_middle" / "case.json", "ai3_middle"))

    rules = load_rules(ROOT / "data" / "config" / "ess_rules.json")
    head = subprocess.run(["git", "rev-parse", "--short", "HEAD"],
                          cwd=str(ROOT), capture_output=True, text=True
                          ).stdout.strip()
    doc = {
        "baseline_id": "e4_e5_baseline",
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "git_head": head,
        "rule_version": rules["version"],
        "scope": "bench 九件 + invariants/ai3_middle(E4/E5 预注册基线,清单 20261019)",
        "cases": [],
    }
    for path, cid in cases:
        rec = run_one(path, cid)
        doc["cases"].append(rec)
        st = rec["run_status"]
        if st in evaluate._SCOREABLE:
            print(f"[E4/E5] {cid}: ok 锚点 {rec['e4']['anchor_dist']} "
                  f"| world 比 {rec['e4']['world_ratio']} "
                  f"| 根 {rec['e4']['roots']['distinct_lineage_roots']} "
                  f"| cb 率 {rec['e5']['corpus_bound_rate']} "
                  f"| 谓词门 {rec['e5']['predicate_gate_hit_claims']}")
        else:
            print(f"[E4/E5] {cid}: {st}——{rec.get('note', '')[:100]}")

    out = OUT / f"e4_e5_baseline-{doc['generated_at'][:10]}.json"
    out.write_text(json.dumps(doc, ensure_ascii=False, indent=2),
                   encoding="utf-8")
    print(f"[E4/E5] 存档 → {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
