# -*- coding: utf-8 -*-
"""方案 B(双回放通道解禁)验证工具。

绕过 CLI 门禁直接装配(零代码改动,工作区零污染),验证
  --replay(LLM 段)× --collect-replay(采集段)
组合能否逐条复现录制台账。录制产物零扰动:
  - 回放 db 落 runs/_planb/<case>_r{k}/replay.db(不碰 data/rerecord 原库);
  - runs/<event_id>/ 录制产物先 copytree 备份,回放跑完原样恢复,
    回放版产物隔离落 runs/_planb/<case>_r{k}/runs_replay/。

用法(单行):
  PYTHONUTF8=1 python tests/_planb_replay.py --case tender_dalian_police --round 1
  PYTHONUTF8=1 python tests/_planb_replay.py --all
退出码:0=全部复现;1=存在不一致/错误。
"""
import argparse
import gc
import json
import shutil
import sqlite3
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")

from sense2act import cli                                  # noqa: E402
from sense2act.llm import model_call_budget                # noqa: E402
from sense2act.models.envelope import InvestigationEnvelope  # noqa: E402
from sense2act.run_meta import mismatches                  # noqa: E402

BENCH = ROOT / "eval" / "bench"
STG = ROOT / "eval" / "bench_staging"
PLANB = ROOT / "runs" / "_planb"
RERECORD = ROOT / "data" / "rerecord"

# meta 快照键 → args 属性(on/off 字符串口径,与 build_pipeline 消费一致)
_ONOFF_KEYS = ("disc", "calibration", "rumor_meta_seed", "predicate_form",
               "corpus_bound_code", "t1_independence", "ask_gate", "ask_final",
               "kb")


def build_args(case_id: str, k: int, meta: dict) -> argparse.Namespace:
    """按录制 meta 快照构造 argparse.Namespace(参数=录制值,保配对)。"""
    case_dir = BENCH / case_id
    out = PLANB / f"{case_id}_r{k}"
    # 信封路径从 case.json 读(v0.5 老案正本在 examples/,自包含打包挂账中)
    case = json.loads((case_dir / "case.json").read_text(encoding="utf-8-sig"))
    env_p = Path(case.get("envelope", case_dir / "envelope.json"))
    if not env_p.is_absolute():
        env_p = ROOT / env_p
    a = argparse.Namespace(
        command="investigate",
        envelope=str(env_p),
        envelope_batch=case.get("envelope_batch"),
        signal_index=case.get("signal_index", 0),
        replay=str(case_dir / f"responses_r{k}.json"), live=False,
        collect_replay=str(STG / case_id / f"collection_r{k}.json"),
        crawler="local",
        record=None, record_collection=None, seed=None, refresh_plan=None,
        variant=meta.get("variant") or "",
        assoc=meta.get("assoc", "entity"),
        max_rounds=meta.get("max_rounds", 6),
        max_llm_calls=meta.get("max_llm_calls", 160),
        max_collect_calls=meta.get("max_collect_calls", 80),
        dry_stop_rounds=meta.get("dry_stop_rounds", 3),
        no_interleave=not meta.get("interleave", True),
        deployment_mode="report_only", config_dir="data/config",
        ask_mode=meta.get("ask_mode", "headless"),
        sim_persona=meta.get("sim_persona", "cooperative"),
        sim_seed=meta.get("sim_seed", 20261009),
        ess="on",
        runs_dir="runs",
        db=str(out / "replay.db"),
        event_id=f"evt_{case_id}_r{k}",
    )
    for key in _ONOFF_KEYS:
        setattr(a, key, "on" if meta.get(key) else "off")
    a.red_team = "on" if meta.get("red_team") else "off"
    a.red_team_budget = meta.get("red_team_budget", 2)
    # 图片线附件开关(2026-10-27 合入):store_true 型布尔属性(dry_run 反形态)
    a.assets = bool(meta.get("assets"))
    a.snapshots = bool(meta.get("snapshots"))
    a.no_dry_run = not meta.get("dry_run", True)
    bad = mismatches(meta, a)   # 配对自检:构造 args 快照必须与录制 meta 一致
    if bad:
        raise SystemExit(f"[配对失败] {case_id}_r{k}: {bad}")
    return a


def load_claims(db_path: str) -> dict:
    con = sqlite3.connect(db_path)
    try:
        rows = con.execute(
            "SELECT claim_id, status, text FROM claims").fetchall()
    finally:
        con.close()
    return {r[0]: (r[1], r[2]) for r in rows}


def diff_claims(rec_db: Path, rep_db: Path) -> tuple[int, int, list]:
    """逐条 diff(claim_id 对齐;status 终态+text 防 同号异文 撞号)。
    升格:sections(state+draft_text)一并比——双回放语义=全链复现,
    节文本错位(模板 vs 冻结 LLM 文本)也算失真。"""
    rec, rep = load_claims(str(rec_db)), load_claims(str(rep_db))
    bad = []
    for cid in sorted(set(rec) | set(rep)):
        a, b = rec.get(cid), rep.get(cid)
        if a is None:
            bad.append((cid, "回放多出", "-", b[0]))
        elif b is None:
            bad.append((cid, "回放缺失", a[0], "-"))
        elif a[0] != b[0]:
            bad.append((cid, "status", a[0], b[0]))
        elif a[1] != b[1]:
            bad.append((cid, "同号异文", a[0], b[0]))
    import hashlib

    def secs(p):
        con = sqlite3.connect(p)
        rows = con.execute(
            "SELECT section_id, state, draft_text FROM sections"
            " WHERE kind='standard' ORDER BY ord").fetchall()
        con.close()
        return {r[0]: (r[1], r[2] or "") for r in rows}

    rs, ps = secs(str(rec_db)), secs(str(rep_db))
    for sid in sorted(set(rs) | set(ps)):
        a, b = rs.get(sid), ps.get(sid)
        if a is None or b is None:
            bad.append((f"{sid}", "section 缺失", "-", "-"))
        elif a[0] != b[0]:
            bad.append((f"{sid}", "section.state", a[0], b[0]))
        elif a[1] != b[1]:
            ha = hashlib.sha256(a[1].encode()).hexdigest()[:8]
            hb = hashlib.sha256(b[1].encode()).hexdigest()[:8]
            bad.append((f"{sid}", "draft_text", ha, hb))
    return len(rec), len(rep), bad


def run_case(case_id: str, k: int, keep_db: bool = False) -> dict:
    meta_p = BENCH / case_id / f"responses_r{k}.json.meta.json"
    if not meta_p.exists():
        return {"case": f"{case_id}_r{k}", "error": "录制参数旁车缺失"}
    meta = json.loads(meta_p.read_text(encoding="utf-8-sig"))
    coll = STG / case_id / f"collection_r{k}.json"
    if not coll.exists():
        return {"case": f"{case_id}_r{k}", "error": "采集录制件缺失(bench_staging)"}
    args = build_args(case_id, k, meta)
    out = PLANB / f"{case_id}_r{k}"
    out.mkdir(parents=True, exist_ok=True)
    Path(args.db).unlink(missing_ok=True)   # 重跑:清旧库防 event_id 撞唯一约束
    runs_dir = ROOT / "runs" / args.event_id
    backup, replay_runs = out / "runs_backup", out / "runs_replay"
    if runs_dir.exists():
        shutil.copytree(runs_dir, backup, dirs_exist_ok=True)

    if args.envelope_batch:   # topkg 系:batch 按 signal_index 装配
        from sense2act.assemble import load_batch, signal_to_envelope
        batch = load_batch(str(ROOT / args.envelope_batch))
        envelope = signal_to_envelope(batch["signals"][args.signal_index])
    else:
        envelope = InvestigationEnvelope.model_validate(json.loads(
            Path(args.envelope).read_text(encoding="utf-8-sig")))
    t0, err = time.time(), None
    try:
        llm, _recorder = cli._build_llm(args)          # noqa: SLF001
        pipeline = cli.build_pipeline(args, llm, args.db, ask_answers=[])
        with model_call_budget(args.max_llm_calls):
            pipeline.run(envelope, args.event_id, {})
    except Exception as exc:                           # noqa: BLE001
        err = f"{type(exc).__name__}: {exc}"
    finally:
        if runs_dir.exists():                          # 录制产物原样恢复
            shutil.rmtree(replay_runs, ignore_errors=True)
            shutil.move(str(runs_dir), str(replay_runs))
            shutil.copytree(backup, runs_dir, dirs_exist_ok=True)
        # Windows 文件锁兜底(2026-10-27):pipeline 持有台账 sqlite 连接,
        # 不显式关闭则下方 unlink 撞 WinError 32(10-25 曾靠 GC 时机侥幸
        # 通过,连接存活时不可靠)——离线工具直接 close 无副作用。
        try:
            pipeline._ledger.conn.close()              # noqa: SLF001
            del pipeline
        except Exception:
            pass

    res = {"case": f"{case_id}_r{k}", "secs": round(time.time() - t0, 1)}
    if err:
        res["error"] = err
        return res
    rec_db = RERECORD / f"{case_id}_r{k}.db"
    n_rec, n_rep, bad = diff_claims(rec_db, Path(args.db))
    res.update(claims_rec=n_rec, claims_replay=n_rep,
               mismatch=[{"id": c, "kind": kind, "rec": s1, "rep": s2}
                         for c, kind, s1, s2 in bad])
    if not keep_db:
        gc.collect()       # 回收残余连接/游标后再删(Windows 瞬时锁兜底)
        Path(args.db).unlink(missing_ok=True)
    return res


def main() -> int:
    ap = argparse.ArgumentParser(description="方案B双回放复现验证")
    ap.add_argument("--case", help="case_id(单案)")
    ap.add_argument("--round", type=int, default=1, help="重录轮次(默认 1)")
    ap.add_argument("--all", action="store_true", help="bench 全案(有采集录制件者)")
    ap.add_argument("--keep-db", action="store_true", help="保留回放 db 供深查")
    a = ap.parse_args()

    if a.all:
        cases = sorted(p.parent.name for p in
                       STG.glob("*/collection_r1.json")
                       if (BENCH / p.parent.name / "case.json").exists())
    elif a.case:
        cases = [a.case]
    else:
        ap.error("必须给 --case 或 --all")
    results = [run_case(c, a.round, keep_db=a.keep_db) for c in cases]

    ok_n = sum(1 for r in results
               if "error" not in r and not r.get("mismatch"))
    print(f"\n===== 方案B复现验证:{ok_n}/{len(results)} 案全条一致 =====")
    for r in results:
        if "error" in r:
            print(f"[ERR ] {r['case']} ({r['secs']}s): {r['error']}")
        elif r["mismatch"]:
            print(f"[DIFF] {r['case']} ({r['secs']}s) "
                  f"录制={r['claims_rec']} 回放={r['claims_replay']} "
                  f"不一致={len(r['mismatch'])}")
            for m in r["mismatch"][:20]:
                print(f"       {m['id']}  {m['kind']}  录制={m['rec']} 回放={m['rep']}")
        else:
            print(f"[OK  ] {r['case']} ({r['secs']}s) "
                  f"claims={r['claims_rec']} 逐条一致")
    out_report = PLANB / f"replay_verify_r{a.round}.json"
    PLANB.mkdir(parents=True, exist_ok=True)
    out_report.write_text(json.dumps(results, ensure_ascii=False, indent=1),
                          encoding="utf-8")
    print(f"明细={out_report}")
    return 0 if ok_n == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
