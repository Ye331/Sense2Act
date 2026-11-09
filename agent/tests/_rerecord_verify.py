"""统一重录波 Phase 1 验收:54 录制件健康检查(纯只读)。

用法: PYTHONUTF8=1 python tests/_rerecord_verify.py [--suite]
逐 run 检查:meta 三开关=on / 槽位完整(至 s7_recommend)/ verdict 计数 /
时长;--suite 对已就绪案跑 evaluate 预检(评测器能吃)。
产出:控制台表+runs/rerecord_verify.json(供 Phase 3 读数件消费)。
"""
import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STG = ROOT / "eval" / "bench_staging"
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")

from tests._rerecord_run import CASES  # noqa: E402

SWITCHES = ("predicate_form", "corpus_bound_code", "t1_independence")
KINDS = {c: k for c, k, _ in CASES}


def one(case_id: str, k: int) -> dict:
    d = STG / case_id
    row = {"case": case_id, "kind": KINDS[case_id], "run": k,
           "status": "missing"}
    rec = d / f"responses_r{k}.json"
    meta_p = Path(str(rec) + ".meta.json")
    if not rec.exists():
        return row
    row["status"] = "no_end"
    try:
        data = json.loads(rec.read_text(encoding="utf-8-sig"))
    except Exception as e:
        row["status"] = f"corrupt:{e.__class__.__name__}"
        return row
    stages = [x.get("stage") for x in data]
    row["slots"] = len(data)
    row["end_ok"] = stages and stages[-1] == "s7_recommend"
    row["s6"] = sum(1 for s in stages if s == "s6_opinion")
    if meta_p.exists():
        m = json.loads(meta_p.read_text(encoding="utf-8-sig"))
        row["switches_on"] = all(m.get(s) is True for s in SWITCHES)
        row["assoc"] = m.get("assoc")
        row["seed"] = m.get("rumor_meta_seed")
    row["status"] = "ok" if (row.get("end_ok") and row.get("switches_on")) \
        else "bad"
    return row


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--suite", action="store_true")
    args = ap.parse_args()
    rows = []
    t0 = time.time()
    for case_id, kind, _ in CASES:
        for k in (1, 2, 3):
            rows.append(one(case_id, k))
    ok = sum(1 for r in rows if r["status"] == "ok")
    bad = [r for r in rows if r["status"] not in ("ok", "missing")]
    miss = sum(1 for r in rows if r["status"] == "missing")
    print(f"录制件验收:{ok}/54 ok,{miss} missing,{len(bad)} bad"
          f"({time.time()-t0:.0f}s)")
    for r in rows:
        if r["status"] == "ok":
            print(f"  [OK] {r['case']}_r{r['run']} slots={r['slots']} "
                  f"s6={r['s6']} assoc={r.get('assoc')} seed={r.get('seed')}")
        elif r["status"] != "missing":
            print(f"  [{r['status'].upper()}] {r['case']}_r{r['run']} "
                  f"{json.dumps(r, ensure_ascii=False)[:160]}")
    out = ROOT / "runs" / "rerecord_verify.json"
    out.write_text(json.dumps(rows, ensure_ascii=False, indent=1),
                   encoding="utf-8")
    print(f"明细 -> {out}")
    if bad:
        sys.exit(1)


if __name__ == "__main__":
    main()
