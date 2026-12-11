"""统一重录波 Phase 1:54 run live 录制 runner(顺序执行,可断点续跑)。

用法: PYTHONUTF8=1 python tests/_rerecord_run.py [--only <case_id>] [--rounds 1|2|3]
纪律:
- 每 run 独立 db+event_id(evt_<case>_r{k})——N=3 必须独立采样,续查并账
  会破坏方差测量(运行方差>迭代效应);
- 全开三开关(META_KEYS 自动入 meta 旁车),rumor 案加 --rumor-meta-seed on;
- 断点续跑:responses_r{k}.json 已存在且含结束标记则跳过;
- 顺序执行对 ccgp 礼貌(run 间 sleep);429/拦截页如实失败,runner 记账继续。
"""
import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STG = ROOT / "eval" / "bench_staging"
LOG = ROOT / "runs" / "rerecord_log.txt"
BATCH = "examples/upstream_topk/agent_top_k_samples.json"

# (case_id, kind, envelope 参数列表)
CASES = [
    ("topkg_0", "tender", ["--envelope-batch", BATCH, "--signal-index", "0"]),
    ("topkg_1", "tender", ["--envelope-batch", BATCH, "--signal-index", "1"]),
    ("topkg_2", "tender", ["--envelope-batch", BATCH, "--signal-index", "2"]),
    ("topkg_3", "tender", ["--envelope-batch", BATCH, "--signal-index", "3"]),
    ("topkg_4", "tender", ["--envelope-batch", BATCH, "--signal-index", "4"]),
    ("ai_model_release", "rumor", ["--envelope", "examples/ai_model_release/envelope.json"]),
    ("xhs_opensource", "rumor", ["--envelope", "examples/xhs_opensource/envelope.json"]),
    ("tender_linlu_linye", "tender", ["--envelope", "eval/bench_staging/tender_linlu_linye/envelope.json"]),
    ("tender_lishi_chuban", "tender", ["--envelope", "eval/bench_staging/tender_lishi_chuban/envelope.json"]),
    ("tender_zhongshan_yiqi", "tender", ["--envelope", "eval/bench_staging/tender_zhongshan_yiqi/envelope.json"]),
    ("tender_nayong_streetlamp", "tender", ["--envelope", "eval/bench_staging/tender_nayong_streetlamp/envelope.json"]),
    ("tender_nantong_court", "tender", ["--envelope", "eval/bench_staging/tender_nantong_court/envelope.json"]),
    ("tender_yichun_env", "tender", ["--envelope", "eval/bench_staging/tender_yichun_env/envelope.json"]),
    ("tender_dalian_police", "tender", ["--envelope", "eval/bench_staging/tender_dalian_police/envelope.json"]),
    ("tender_xinzhou_college", "tender", ["--envelope", "eval/bench_staging/tender_xinzhou_college/envelope.json"]),
    ("rumor_huawei_mate90", "rumor", ["--envelope", "eval/bench_staging/rumor_huawei_mate90/envelope.json"]),
    ("rumor_oppo_oneplus16", "rumor", ["--envelope", "eval/bench_staging/rumor_oppo_oneplus16/envelope.json"]),
    ("rumor_apple_llm_filing", "rumor", ["--envelope", "eval/bench_staging/rumor_apple_llm_filing/envelope.json"]),
]

DONE_MARK = '"s7_recommend"'   # 录制件末槽=s7_recommend(交付完成,宽松判存)


def log(msg: str) -> None:
    line = f"[{time.strftime('%m-%d %H:%M:%S')}] {msg}"
    print(line, flush=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def done(case_id: str, k: int) -> bool:
    p = STG / case_id / f"responses_r{k}.json"
    if not p.exists() or p.stat().st_size < 1000:
        return False
    try:
        return DONE_MARK in p.read_text(encoding="utf-8-sig")
    except Exception:
        return False


def run_one(case_id: str, kind: str, env_args: list[str], k: int) -> str:
    d = STG / case_id
    d.mkdir(parents=True, exist_ok=True)
    rec = d / f"responses_r{k}.json"
    coll = d / f"collection_r{k}.json"
    cmd = [sys.executable, "-m", "sense2act", "investigate", *env_args,
           "--live", "--crawler", "local", "--assoc", "entity_text",
           "--record", str(rec.relative_to(ROOT)),
           "--record-collection", str(coll.relative_to(ROOT)),
           "--event-id", f"evt_{case_id}_r{k}",
           "--db", f"data/rerecord/{case_id}_r{k}.db",
           "--predicate-form", "on", "--corpus-bound-code", "on",
           "--t1-independence", "on"]
    if kind == "rumor":
        cmd += ["--rumor-meta-seed", "on"]
    t0 = time.time()
    proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True,
                          encoding="utf-8", errors="replace",
                          timeout=90 * 60)
    mins = (time.time() - t0) / 60
    if proc.returncode == 0 and done(case_id, k):
        log(f"[OK] {case_id}_r{k} {mins:.1f}min")
        return "ok"
    tail = (proc.stdout or "")[-300:].replace("\n", " ")
    log(f"[FAIL] {case_id}_r{k} rc={proc.returncode} {mins:.1f}min tail: {tail}")
    return "fail"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    ap.add_argument("--rounds", default="3")
    args = ap.parse_args()
    rounds = [int(r) for r in str(args.rounds).split(",")]
    todo = [(c, k, e) for (c, k, e) in CASES
            if not args.only or c == args.only]
    log(f"=== 重录波 runner 启动:{len(todo)} 案 × {rounds} ===")
    stats = {"ok": 0, "fail": 0, "skip": 0}
    for case_id, kind, env_args in todo:
        for k in rounds:
            if done(case_id, k):
                stats["skip"] += 1
                continue
            try:
                stats[run_one(case_id, kind, env_args, k)] += 1
            except subprocess.TimeoutExpired:
                stats["fail"] += 1
                log(f"[FAIL] {case_id}_r{k} 超时(90min)")
            time.sleep(20)   # 对源礼貌
    log(f"=== runner 结束 ok={stats['ok']} fail={stats['fail']} skip={stats['skip']} ===")


if __name__ == "__main__":
    main()
