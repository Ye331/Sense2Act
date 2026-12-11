# -*- coding: utf-8 -*-
"""K1 验收工具(2026-10-26):bench 台账 → kb.db 全量派生 + 预注册断言。

蓝图 §九 K1 验收标准:
  ① 20 案台账→KB 卡逐条对照(案卷卡 claim 数=源库 claims 数,一条不丢);
  ② 入卡门槛断言(纯种子复述型零对象卡;分区与状态则/来源则逐条互证——
     断言用独立重算的合格根谓词,不信任派生层内部实现);
  ③ 管道版本标注断言(kb_anchor.flags 含录制时三开关);
  ④ 幂等:同源两遍全量重建逐字节一致(sha256);
  ⑤ 主库零写入(mode=ro + 文件哈希不变)。

用法:
  PYTHONUTF8=1 python tests/_kb_verify.py --suite eval/bench
产物:runs/_kb/kb_verify.json(明细)+ 两遍 kb.db(kb_pass1/kb_pass2)。
退出码:0=全过;1=有断言失败(逐条打印)。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from helpers import ROOT  # noqa: E402
from sense2act import evaluate as ev  # noqa: E402
from sense2act.corpus_bound import _strip_heads  # noqa: E402
from sense2act.kb_derive import (  # noqa: E402
    _known_names, derive_event, load_rules, open_main_ro, write_kb)
from sense2act.models.envelope import InvestigationEnvelope  # noqa: E402
from sense2act.kb_store import KbStore  # noqa: E402
from sense2act.run_meta import read_run_meta  # noqa: E402
from sense2act.store.ledger import alias_key  # noqa: E402

OUT_DIR = ROOT / "runs" / "_kb"


def _sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _eligible_any(conn, claim_id: str, gate: dict) -> bool:
    """独立重算的来源则谓词(验收口径,不 import 派生层实现)。"""
    rows = conn.execute(
        "SELECT e.round AS rnd, e.lineage_root AS lr, e.platform AS pf,"
        " e.author_type AS at FROM evidence e"
        " JOIN claim_evidence ce ON ce.evidence_id=e.evidence_id"
        " WHERE ce.claim_id=?", (claim_id,)).fetchall()
    for r in rows:
        if (r["lr"] or "") in gate["eligible_lineage_roots"]:
            return True
        if (r["pf"] or "") in gate["eligible_platforms"]:
            return True
        if (r["rnd"] or 0) >= gate["eligible_round_min"]:
            return True
        if gate.get("browser_marker") and \
                gate["browser_marker"] in (r["at"] or ""):
            return True
    return False


def main() -> int:
    ap = argparse.ArgumentParser(description="K1 kb.db 派生验收")
    ap.add_argument("--suite", default="eval/bench")
    ap.add_argument("--keep", action="store_true", help="保留产物目录")
    args = ap.parse_args()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    rules = load_rules(ROOT / "data/config/kb_rules.json",
                       ROOT / "data/config")
    gate = rules["source_gate"]
    zones = rules["zones"]
    patterns = rules["_trigger_patterns"]
    excl_self = bool((rules.get("substance_gate") or {})
                     .get("exclude_self_contained", True))
    _suite, cases = ev.load_suite(ROOT / args.suite)
    cases = sorted((c for c in cases if c.get("enabled", True)),
                   key=lambda c: c["event_id"])

    work = Path(tempfile.mkdtemp(prefix="s2a_kbver_"))
    fails: list[str] = []
    rows: list[dict] = []
    per_event: list[dict] = []
    src_hashes: dict[str, str] = {}
    h1 = h2 = ""

    try:
        for case in cases:
            cid = case["case_id"]
            meta = read_run_meta(ev.case_path(case, "responses")) or {}
            rec = ev.recorded_outputs_dir(case)
            channel = "真值库"
            if rec is not None:
                db_path, _runs = rec
            else:
                r = ev.run_case(case, work / cid, 180)
                if r["run_status"] not in ("ok", "budget_stop"):
                    fails.append(f"{cid}: 回放失败({r['run_status']})")
                    print(f"  - [ERR] {cid}: 回放失败({r['run_status']})")
                    continue
                db_path = Path(r["db"])
                channel = "回放"
            h_before = _sha256(db_path)
            src_hashes[cid] = h_before
            conn = open_main_ro(db_path)
            try:
                res = derive_event(conn, case["event_id"], rules, meta,
                                   pipeline_note=case.get("pipeline_note", ""))
                # ---- ② 门槛互证(逐 claim;来源则/状态则独立口径重算,
                #      关联则=归一名表命中预判,无候选的 claim 本就不入对象卡)
                env_row = conn.execute(
                    "SELECT envelope_json FROM events WHERE event_id=?",
                    (case["event_id"],)).fetchone()
                envelope = InvestigationEnvelope.model_validate(
                    json.loads(env_row["envelope_json"]))
                known = _known_names(rules, envelope)
                known_keys = list(known)
                claim_rows = conn.execute(
                    "SELECT claim_id,status,text,corpus_bound FROM claims"
                    " WHERE event_id=?", (case["event_id"],)).fetchall()
                ent_of = {r["claim_id"] for r in conn.execute(
                    "SELECT ce.claim_id AS claim_id FROM claim_entities ce"
                    " JOIN claims c ON c.claim_id=ce.claim_id"
                    " WHERE c.event_id=?", (case["event_id"],))}
                rows_by_claim = {r["claim_id"]: (r["status"], r["text"] or "",
                                                 r["corpus_bound"])
                                 for r in claim_rows}
                kb_links = {}   # claim_id → set(zone)
                for l in res["links"]:
                    if l["ref_kind"] == "claim" and l["zone"]:
                        kb_links.setdefault(l["ref_id"], set()).add(l["zone"])
                for claim_id, (status, text, cb) in rows_by_claim.items():
                    elig = _eligible_any(conn, claim_id, gate)
                    tk = alias_key(text)
                    has_cand = claim_id in ent_of or any(
                        k in tk for k in known_keys)
                    # 自证出局互证(corpus_bound 列 ∨ 框架词前缀,同派生口径)
                    self_contained = bool(cb) or (
                        excl_self and _strip_heads(text) != text)
                    got = kb_links.get(claim_id, set())
                    if self_contained:
                        if got:
                            fails.append(f"{cid} {claim_id}: 自证复述族却有"
                                         f"分区 {got}(substance_gate 失守)")
                        continue
                    if not elig or not has_cand:
                        if got and not elig:
                            fails.append(f"{cid} {claim_id}: 无合格根却有"
                                         f"分区 {got}(来源则失守)")
                        if got and elig and not has_cand:
                            fails.append(f"{cid} {claim_id}: 无实体候选却有"
                                         f"分区 {got}(关联则失守)")
                        continue
                    if not elig:
                        if got:
                            fails.append(f"{cid} {claim_id}: 无合格根却有"
                                         f"分区 {got}(来源则失守)")
                        continue
                    if status in zones["正卡"]:
                        want = {"正卡", zones["待复核"]}
                    elif status in zones["未决"]:
                        want = {"未决"}
                    else:
                        want = set()
                    if not got <= want or (want and not got):
                        fails.append(f"{cid} {claim_id}: 状态={status}"
                                     f" 期望⊆{want} 实得={got}")
                    if zones["待复核"] in got:
                        if not any(p in text for p in patterns):
                            fails.append(
                                f"{cid} {claim_id}: 待复核但文本不命中病根族")
                        elif (meta or {}).get("predicate_check"):
                            fails.append(
                                f"{cid} {claim_id}: predicate_check on 仍待复核")
                # ---- ②b OQ 挂载互证(C1,2026-10-26)——独立口径重算:
                # 期望 oq = 待证实 ∧ 未挂对象卡链接 ∧ 锚定 join 命中
                # ∧ 目标实体卡已注册;ent_id 换算独立做(ensure_entity
                # 同款 scheme,不 import 派生层实现)
                reg_ents = {e["entity_id"] for e in res["entities"]
                            if e["kind"] == "实体"}
                claim_linked = {l["ref_id"] for l in res["links"]
                                if l["ref_kind"] == "claim" and l["zone"]}
                oq_of: dict[str, set] = {}
                for l in res["links"]:
                    if l["ref_kind"] == "oq":
                        oq_of.setdefault(l["ref_id"], set()).add(l["entity_id"])
                for claim_id, (status, _text, _cb) in rows_by_claim.items():
                    want_oq: set = set()
                    if status == "待证实" and claim_id not in claim_linked:
                        for r in conn.execute(
                                "SELECT e.canonical_name AS cn FROM"
                                " claim_entities ce JOIN entities e ON"
                                " e.entity_id=ce.entity_id WHERE ce.claim_id=?",
                                (claim_id,)):
                            eid = "ent_" + hashlib.sha256(
                                alias_key(r["cn"]).encode("utf-8")
                            ).hexdigest()[:10]
                            if eid in reg_ents:
                                want_oq.add(eid)
                    got_oq = oq_of.get(claim_id, set())
                    if got_oq != want_oq:
                        fails.append(
                            f"{cid} {claim_id}: OQ 挂载互证失守 "
                            f"期望={sorted(want_oq)} 实得={sorted(got_oq)}")
            finally:
                conn.close()
            # ---- ③ 管道版本标注 ----
            anchor = res["anchor"]
            for key in ("predicate_form", "corpus_bound_code",
                        "t1_independence"):
                if (meta or {}).get(key) and \
                        anchor["flags"].get(key) is not True:
                    fails.append(f"{cid}: kb_anchor.flags 缺 {key}=true")
            per_event.append(res)
            n_claims = res["stats"]["n_claims"]
            print(f"  - [{channel}] {cid}: claims={n_claims} "
                  f"对象链接={res['stats']['n_object_links']} "
                  f"实体+项目={res['stats']['n_entities']} "
                  f"证据={res['stats']['n_evidence']}")
            rows.append({"case_id": cid, "channel": channel,
                         "n_claims": n_claims,
                         "n_object_links": res["stats"]["n_object_links"],
                         "flags": anchor["flags"]})

        # ---- ① 案卷全量对照 + 写库 ----
        def _free(p: Path) -> Path:
            """产物被占用(DB Browser 正开着看)时自动换名,不打断验收。"""
            try:
                if p.exists():
                    p.unlink()
                return p
            except PermissionError:
                alt = p.with_name(p.stem + "_new.db")
                print(f"  - [注] {p.name} 被占用(正被浏览),产物改写 {alt.name}")
                if alt.exists():
                    alt.unlink()
                return alt

        kb1 = _free(OUT_DIR / "kb_pass1.db")
        kb2 = _free(OUT_DIR / "kb_pass2.db")
        signal_rows = []
        total = write_kb(kb1, per_event, signal_rows, rules["version"])
        store = KbStore.open(kb1)
        for res in per_event:
            eid = res["anchor"]["event_id"]
            dos = [e for e in store.entities()
                   if e["kind"] == "案卷"
                   and e["names"]["canonical"] == eid]
            if len(dos) != 1:
                fails.append(f"{eid}: 案卷卡数={len(dos)}(应为 1)")
                continue
            n = len(store.links(dos[0]["entity_id"], "claim"))
            if n != res["stats"]["n_claims"]:
                fails.append(f"{eid}: 案卷链接 {n}≠claims {res['stats']['n_claims']}")
        # ---- ④ 幂等(第二遍全量重建) ----
        write_kb(kb2, per_event, signal_rows, rules["version"])
        h1, h2 = _sha256(kb1), _sha256(kb2)
        if h1 != h2:
            fails.append(f"幂等失守:两遍 sha256 不一致 {h1[:12]}≠{h2[:12]}")
        # ---- ⑤ 主库零写入(哈希复核;ro 强制在派生层已断言) ----
        for case in cases:
            cid = case["case_id"]
            rec = ev.recorded_outputs_dir(case)
            if rec is None:
                continue    # 回放临时库已删,哈希在派生前已取
            if _sha256(rec[0]) != src_hashes[cid]:
                fails.append(f"{cid}: 录制库哈希变化(零写入失守)")
    finally:
        if args.keep:
            print(f"[产物保留] {work}")
        else:
            shutil.rmtree(work, ignore_errors=True)

    report = {"suite": args.suite, "n_cases": len(rows), "totals": total,
              "sha256_pass1": h1 if rows else "", "rows": rows,
              "fails": fails}
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "kb_verify.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[kb-verify] 案例={len(rows)} 卡={total['n_entities']} "
          f"链接={total['n_links']} 证据={total['n_evidence']} "
          f"幂等={'PASS' if h1 == h2 else 'FAIL'} "
          f"断言={'PASS' if not fails else f'FAIL({len(fails)})'}")
    for f in fails:
        print(f"  - [FAIL] {f}")
    return 0 if not fails and len(rows) == len(cases) else 1


if __name__ == "__main__":
    sys.exit(main())
