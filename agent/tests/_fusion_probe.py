"""组内材料融合 · 定标探针(批2 施工单 §四 F0,照 predicate_check 探针
先例 _pc_probe.py)。

背景:F1 ev_fusion(chain-gen-4)挂载前预演六重机器闸——成员幻觉/全覆盖/
不重复/fusion_min_members/数字保真/形态闸(反机械拼接)。prompt 硬纪律
(「写成一段连贯的话,禁止分号罗列与序号列表」)之外的机器闸,阈值首批值
需要真实材料+真实模型输出校准(机器闸阈值拍板的仪器,照 ESS 敏感性分析
纪律:参数不能拍脑袋)。

探针读数(定标口径):
  ①触发组清单(真实台账形态:每组材料数分布/数字密度/当事方件数);
  ②--llm 真模型小批跑:写通率/各拒收原因分布(成员幻觉/覆盖不全/
    数字失真/列表形态——**形态闸触发率与实例全文**=阈值校准主读数);
  ③--rounds N(默认 2,照 _pc_probe F9 双重标注一致性门先例:温度 0
    仍非确定,两轮读数对照——生成型任务看输出稳定性而非标注一致性);
  ④数字保真细查:被拒文本与冲突数字并排打印(千分位变形是否放行=
    归一比对口径的定标证据);
  ⑤写通文本人工判读表(逐组打印,防「过了闸但概括失真」假阴性)。

纯只读:主库走临时目录复制(原库零触碰);kb 旁车写探针临时库;
不写台账、不改金标、不动生产 kb.db。

用法:
  PYTHONUTF8=1 python tests/_fusion_probe.py --db data/rerecord/tender_xinzhou_college_r1.db --event <evt_id>
      默认干跑:只枚举触发组+闸自校验样例,零 LLM 零费用。
  PYTHONUTF8=1 python tests/_fusion_probe.py --db <主库...> --event <id> --llm [--rounds 2] [--limit N]
      真模型跑(DEEPSEEK_API_KEY;温度 0)。产出定标读数→prompt 冻结。

探针发现(2026-11-07,三真实案×2 轮定标,prompt chain-gen-4 据此冻结):
- **施工自抓真 bug 一件**:has_list_form 分号计数把全角分号(0xFF1B)写成
  半角字面(count 参数两处均 0x3B)——全角分号罗列全数漏放行。修复=码点
  明写 chr(0xFF1B)(字面全角字符在编辑/传输中退化成半角的同款笔误,
  ASCII 场合不显,恰是探针这类「真实模型输出」才抓得住);
- 定标读数(拒收原因分布,两轮零翻转):zhongshan(三个不同采购项目公告
  =异主题组)两轮拒[列表形态]/apple(Apple 智能备案时间线=时序演进组)
  两轮拒[列表形态]/huawei(Mate90 发布会多源=同主题组)两轮写通(归纳型
  「发布会推出五款旗舰机型,其中…」;价格三档 5999/6999/9499 数字全保真);
- **阈值维持首批值**(分号≥2/序号≥2/fusion_min_members=2):形态闸语义
  正确——拦「逐材料参数罗列」与「时间线罗列」(后者职责在 D 线时序投影,
  融合卡不越界),放「单主题归纳句」;拒=零落库=无融合卡,材料卡照画
  (=失败不伪装,宁拒勿拼);写通率≈1/3=融合卡稀有事件=省线初衷;
- 数字保真:三案零失真实例(prompt 硬纪律有效,机器闸=第二道防线);
  千分位变形未见实例——归一比对口径(45,232≡45232)维持宽松档;
- 融合触发面注记:真实台账材料普遍 1-4 件(18 案扫描:≥2 件的 5 案),
  fusion_min_members=2 下触发面有限=稀有出卡,与省线定位一致。
"""
from __future__ import annotations

import argparse
import json
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from helpers import ROOT   # noqa: E402
from sense2act import chain_gen as cg   # noqa: E402
from sense2act.chain_graph import (fusion_fp, load_present_rules,   # noqa: E402
                                   pick_argument)
from sense2act.credibility import collect_factors   # noqa: E402

_GATE_SAMPLES = [
    # (text, members, 期望拒收原因/""=过)——闸自校验样例(阈值边界;
    # 2026-11-07 命题级修正:合法句=先共同事实+「共同印证/共同指向/
    # 相互印证」收束;「获N路」的 N=成员件数,结构量不算失真)
    ("中标金额45,232元获2路独立材料共同印证", 0, ""),            # 千分位归一放行
    ("公告载明中标;政采公告载明;论坛帖称拖欠", 0, "列表形态"),    # 3 段并列
    ("1.公告载明中标 2.政采公告确认", 0, "列表形态"),             # 序号前缀
    ("中标金额9988元获2路独立材料共同印证", 0, "数字失真"),       # 虚构数字
    ("中标获2路材料共同印证。中标获2路材料共同印证", 0, "文本重复"),
    ("论坛帖称中标,公告亦确认", 0, "非共同归纳"),                 # 来源逐条复述
    ("中标事实获2路材料共同指向", 0, ""),                          # 连贯归纳句
]


def _collect_groups(led, event_id: str, rules: dict) -> list[tuple[dict, dict]]:
    """真实触发命题清单(生成期 fusion_scope 同轴=定标仪器与生产同判据)。"""
    claims = {r["claim_id"]: dict(r) for r in led.all_claims(event_id)}
    conn_tmp: sqlite3.Connection | None = None
    kb = getattr(led, "_probe_kb", None)   # 探针注入的空 kb(routed 反查用)
    factors = {f["claim_id"]: f for f in collect_factors(led, event_id)}
    status_by_id = {cid: (factors[cid]["status"] if cid in factors
                          else c["status"]) for cid, c in claims.items()}
    hyp_rows = [dict(r) for r in led.conn.execute(
        "SELECT hypothesis_id, label, description FROM hypotheses"
        " WHERE event_id=? ORDER BY hypothesis_id", (event_id,))]
    hc_map: dict[str, list[str]] = {}
    for r in led.conn.execute(
            "SELECT hc.hypothesis_id, hc.claim_id FROM hypothesis_claims hc"
            " JOIN hypotheses h ON h.hypothesis_id=hc.hypothesis_id"
            " WHERE h.event_id=? ORDER BY hc.hypothesis_id, hc.claim_id",
            (event_id,)):
        hc_map.setdefault(r["hypothesis_id"], []).append(r["claim_id"])
    routed_ids: set[str] = set()
    if kb is not None:
        for row in kb.execute(
                "SELECT legacy_claim_id, fingerprint FROM insights"
                " WHERE event_id=? AND legacy_claim_id!='' AND kind IN"
                " ('signal_interpretation','gap_hint','signal_meta',"
                "'detector_field')", (event_id,)).fetchall():
            crow = led.claim_row(row["legacy_claim_id"])
            if (crow is not None
                    and cg.legacy_fp(crow["text"]) == row["fingerprint"]):
                routed_ids.add(row["legacy_claim_id"])
    standings = {s["hypothesis_id"]: s
                 for s in led.hypothesis_standings(event_id)}
    top, _runners = pick_argument(
        [{"hypothesis_id": h["hypothesis_id"], "label": h["label"],
          "score": standings.get(h["hypothesis_id"], {}).get("score", 0)}
         for h in hyp_rows], hc_map, status_by_id, exclude_ids=routed_ids)
    fm_raw = rules.get("fusion_min_members", 2)
    try:
        fusion_min = int(fm_raw) if fm_raw is not None else 2
    except (TypeError, ValueError):
        fusion_min = 2
    return cg.fusion_scope(led, event_id, claims, top=top,
                           groups_for_nar=[], routed_ids=routed_ids,
                           fusion_min=fusion_min)


def main() -> int:
    ap = argparse.ArgumentParser(description="融合六重机器闸定标探针")
    ap.add_argument("--db", nargs="+", required=True)
    ap.add_argument("--event", required=True)
    ap.add_argument("--llm", action="store_true", help="真模型跑(需 KEY)")
    ap.add_argument("--rounds", type=int, default=2)
    ap.add_argument("--limit", type=int, default=0, help="限组数(0=全部)")
    args = ap.parse_args()

    rules = load_present_rules(str(ROOT / "data" / "config"))
    from sense2act.kb_chain import close_mains, open_mains
    with tempfile.TemporaryDirectory() as td:
        dbs = []
        for src in args.db:
            dst = Path(td) / Path(src).name
            shutil.copy2(src, dst)
            dbs.append(str(dst))
        kbp = Path(td) / "kb.db"     # 探针旁车库(routed 反查+落库隔离)
        conn = cg.open_insights_rw(kbp)
        conn.close()
        mains = open_mains(dbs, str(ROOT / "data" / "config"))
        led = mains.get(args.event)
        if led is None:
            print(f"[探针] 主库无该 event: {args.event}(候选="
                  f"{sorted(mains)})")
            close_mains(mains)
            return 2
        # 生产 kb.db 只读挂载(routed 反查=解读型排除口径与生产一致;
        # 纯只读 mode=ro,原库零触碰)
        prod_kb_path = ROOT / "data" / "kb.db"
        if prod_kb_path.exists():
            try:
                rk = sqlite3.connect(f"file:{prod_kb_path.as_posix()}?mode=ro",
                                     uri=True)
                rk.row_factory = sqlite3.Row
                setattr(led, "_probe_kb", rk)
            except sqlite3.OperationalError:
                pass
        try:
            groups = _collect_groups(led, args.event, rules)
            if args.limit > 0:
                groups = groups[:args.limit]
            print(f"=== 触发命题清单(共 {len(groups)} 条;fusion_min_members="
                  f"{rules.get('fusion_min_members', 2)}) ===")
            for claim, gmats in groups:
                n_num = sum(1 for m in gmats.values()
                            if cg.fusion_number_set(m["title"]
                                                    + m["content"]))
                n_party = sum(1 for m in gmats.values() if m["party"])
                label = claim["gist"] or claim["text"]
                print(f"- [{claim['claim_id']}] {label}:材料 {len(gmats)} 件"
                      f"(含数字 {n_num}/当事方 {n_party})")
                for eid, m in sorted(gmats.items()):
                    print(f"    {eid}: {m['title']}"
                          f"{'; 含当事方自述' if m['party'] else ''}")
            # 闸自校验(阈值边界样例,零 LLM)
            print("=== 闸自校验样例 ===")
            sample_mats = {f"E{i}": {"title": "公告", "content":
                                     "公告载明中标金额45232元"}
                           for i in (1, 2)}
            ok = True
            for text, _m, want in _GATE_SAMPLES:
                got = cg.validate_fusion_item(text, ["E1", "E2"],
                                              sample_mats, min_members=2)
                mark = "OK" if got == want else "FAIL"
                if got != want:
                    ok = False
                print(f"- [{mark}] 期望={want!r} 实得={got!r} | {text[:30]}")
            if not ok:
                print("[探针] 闸自校验未过——闸代码与阈值不符,先修再定标")
                return 1

            if not args.llm:
                print("[探针] 干跑结束(--llm 真模型定标;KEY 需在 .env)")
                return 0
            from sense2act.llm import DeepSeekLLM
            llm = DeepSeekLLM()
            rounds_out: list[list[dict]] = []
            for rd in range(max(args.rounds, 1)):
                user = json.dumps(
                    {"命题": [{"claim_id": claim["claim_id"],
                               "gist": claim["gist"], "text": claim["text"],
                               "材料": [{"evidence_id": eid, "root": m["root"],
                                         "title": m["title"],
                                         "content": m["content"]}
                                        for eid, m in sorted(gmats.items())]}
                              for claim, gmats in groups]},
                    ensure_ascii=False)
                out = cg.call_structured(llm, stage="chain_fusion",
                                         system=cg.FUSION_PROMPT, user=user,
                                         model_cls=cg.FusionOut, retry=1)
                rows = []
                for it in out.items:
                    tgt = next(((claim, gmats) for claim, gmats in groups
                                if claim["claim_id"] == it.claim), None)
                    if tgt is None:
                        rows.append({"claim": it.claim, "reason": "命题幻觉",
                                     "text": it.text})
                        continue
                    reason = cg.validate_fusion_item(
                        it.text, it.members, tgt[1], min_members=2)
                    rows.append({"claim": it.claim, "reason": reason,
                                 "text": it.text,
                                 "members": sorted(set(it.members))})
                rounds_out.append(rows)
                print(f"=== 第 {rd + 1} 轮:条目 {len(rows)}"
                      f"/触发组 {len(groups)} ===")
            # 读数汇总
            reasons: dict[str, int] = {}
            for rows in rounds_out:
                for r in rows:
                    reasons[r["reason"]] = reasons.get(r["reason"], 0) + 1
            total = sum(len(r) for r in rounds_out)
            print("=== 拒收原因分布(全轮合计) ===")
            for k in sorted(reasons):
                print(f"- {k or '(写通)'}: {reasons[k]}/{total}")
            if len(rounds_out) >= 2:
                flip = 0
                for i in range(min(len(r) for r in rounds_out)):
                    a = rounds_out[0][i]["reason"]
                    b = rounds_out[1][i]["reason"]
                    if (a == "") != (b == ""):
                        flip += 1
                print(f"=== 两轮通过性翻转:{flip} 条 ===")
            print("=== 逐条判读表(写通文本防概括失真假阴性) ===")
            for rd, rows in enumerate(rounds_out):
                for r in rows:
                    tag = "过" if not r["reason"] else f"拒[{r['reason']}]"
                    print(f"- R{rd + 1} {tag} {r['claim']}: {r['text']}")
            return 0
        finally:
            rk = getattr(led, "_probe_kb", None)
            if rk is not None:
                rk.close()
            close_mains(mains)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
