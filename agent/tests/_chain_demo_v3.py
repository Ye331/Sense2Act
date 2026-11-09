# -*- coding: utf-8 -*-
"""批2 全形态 demo 台账(2026-11-07;施工单 §三 14 项链形态覆盖清单)——
离线零 LLM 建库:一个案例覆盖全部链形态,验收逐项点名。信封=仿上游格式
合成件(如实标注,非上游真实产出)。chain-gen(真模型)与 chain-graph
(html/svg/png/md-chain)目检。

14 项落位表:
  1  多材料≥3 件+同根多件注记      C2(rootA×2 同根+ccgp)「互不为独立佐证」
  2  权威+普通根三档边              C1 直接证明(ccgp)/C2 印证(双根)/C3 佐证(孤证)
  3  反证红边                       C8 破产重整(gsxt 权威矛盾)
  4  时效更新边                     C2 时效刷新裁定(rootF)
  5  极性正+反两档                  C9 人工 seeds 反向+C4 旁车正向(--put-sidecars)
  6  解读桥                         信封解读段+chain-gen interpretation(机器闸)
  7  转生命题                       chain-gen 后 --register-reborn(RB 徽章)
  8  同文撞号家族                   C2 两代 add_claim 同 draft_id(归并卡+史行)
  9  汇流触发                       C10-12 同事实组同挂 e9(佐证 ×3)
  10 缺口四型                       C9 未触及/C13 查证排除(无关票)/C3 孤证/
                                    C14 谓词不足(双根待证实)
  11 竞争假设 runner-up             H1 居次(R3 结论卡披露+票型)
  12 融合触发                       top 组材料≥2(chain-gen ev_fusion;当事方
                                    自述件在 C3 组=「含当事方自述」注记)
  13 sensitive 件                   C3 sensitive 证据(只出定位符)
  14 gist 有无混合                  C1/C2/C3 短名态;C4/C10-14 无 gist=全文态

用法:
  PYTHONUTF8=1 python tests/_chain_demo_v3.py          # 建 runs/chain_demo_v3.db
  python -m sense2act chain-gen --event evt_demo_v3 \
      --db runs/chain_demo_v3.db --kb runs/chain_demo_v3_kb.db \
      --seeds runs/chain_demo_v3_seeds.json                     # 真模型(需 key)
  PYTHONUTF8=1 python tests/_chain_demo_v3.py --put-sidecars    # 极性旁车(机械)
  PYTHONUTF8=1 python tests/_chain_demo_v3.py --register-reborn  # 转生注册(机械)
  python -m sense2act chain-graph --event evt_demo_v3 \
      --db runs/chain_demo_v3.db --kb runs/chain_demo_v3_kb.db --format html \
      --out runs/chain_demo_v3.html                              # 出图
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sense2act.chain_graph import load_present_rules   # noqa: E402
from sense2act.models.base import ClaimCategory   # noqa: E402
from sense2act.models.intel import AnalysisBlueprint, ClaimDraft   # noqa: E402
from sense2act.store.db import connect   # noqa: E402
from sense2act.store.ledger import LedgerRepository   # noqa: E402

RUNS = Path(__file__).resolve().parents[1] / "runs"

# 仿上游 tender 信封(projectSummary 尾部带解读段=上游信号层的解读输出形态;
# 本信封为演示合成件,非上游真实产出——如实标注,失败不伪装)
ENVELOPE = {
    "kind": "tender",
    "tender": {
        "projectId": "DEMO-V3-2026-001",
        "projectName": "B新能源科技有限公司园区充电桩采购项目公开招标公告",
        "purchaser": "B新能源科技有限公司",
        "amountYuan": 1890000.0,
        "publishedDate": "2026-11-01",
        "projectSummary": (
            "B新能源科技有限公司园区充电桩采购项目公开招标公告;采购单位:"
            "B新能源科技有限公司;代理机构:C招标代理有限公司;正文摘要:"
            "潜在投标人应于2026年11月20日10时前递交投标文件,预算189万元。"
            "解读将本信号定性为商机,依据是公开招标公告构成潜在投标/供货"
            "合作机会。解读登记了三条基础缺口:该采购人历史采购记录与金额"
            "基线缺失、信号与本企业业务相关性未评估、domain 字段为空。"
            "解读自述:信封中 amountHistory 与 noveltyHistory 均为 null。"),
        "sourceUrl": "https://example.com/demo-v3",
    },
}

# 人工极性 seeds(demo 合成件,如实标注):C9 对 H0 反向=拆台证据
# (若近两年有重大违约,「商机」假设存疑);chain-gen --seeds 消费。
SEEDS = [
    {"label": "商机", "polarity": {"C9": "反向"},
     "rationale": "人工标注:违约记录与商机假设语义相斥(demo 合成)"},
]

BP = AnalysisBlueprint(
    claims=[
        ClaimDraft(id="C1", text="信封载明：项目编号 DEMO-V3-2026-001，采购方为"
                   "B新能源科技有限公司，预算金额 1890000 元，发布日期 2026-11-01",
                   category=ClaimCategory.FACT, section_index=2, priority=5,
                   entity_names=["B新能源科技有限公司"],
                   gist="信封载明：充电桩采购 项目编号/预算 189 万"),
        ClaimDraft(id="C2", text="B新能源科技有限公司近两年有同等金额级(约百万元)"
                   "的公开采购记录", category=ClaimCategory.FACT,
                   section_index=2, priority=4, entity_names=["B新能源科技有限公司"],
                   gist="B新能源近两年有同级采购记录"),
        ClaimDraft(id="C3", text="B新能源科技有限公司存在供应商欠薪纠纷",
                   category=ClaimCategory.FACT, section_index=2, priority=4,
                   entity_names=["B新能源科技有限公司"],
                   gist="B新能源存在欠薪纠纷"),
        ClaimDraft(id="C5", text="解读将本信号定性为“商机”，依据是信封 kind 为 "
                   "tender 且为公开可参与的投标机会", category=ClaimCategory.FACT,
                   section_index=2, priority=3),
        ClaimDraft(id="C6", text="解读自述：信封中 amountHistory 与 noveltyHistory "
                   "均为 null", category=ClaimCategory.FACT, section_index=2,
                   priority=3),
        ClaimDraft(id="C7", text="解读登记了三条基础缺口：该采购人历史采购记录与"
                   "金额基线缺失、信号与本企业业务相关性未评估、domain 字段为空",
                   category=ClaimCategory.FACT, section_index=2, priority=3),
        ClaimDraft(id="C8", text="B新能源科技有限公司已进入破产重整程序",
                   category=ClaimCategory.FACT, section_index=2, priority=5,
                   entity_names=["B新能源科技有限公司"],
                   gist="B新能源已进入破产重整"),
        ClaimDraft(id="C9", text="B新能源科技有限公司近两年存在重大合同违约记录",
                   category=ClaimCategory.FACT, section_index=2, priority=4,
                   entity_names=["B新能源科技有限公司"],
                   gist="B新能源近两年有重大违约"),
        ClaimDraft(id="C10", text="B新能源科技有限公司具备充电桩生产相关资质",
                   category=ClaimCategory.FACT, section_index=2, priority=3,
                   entity_names=["B新能源科技有限公司"]),
        ClaimDraft(id="C11", text="B新能源科技有限公司有园区供电配套项目经验",
                   category=ClaimCategory.FACT, section_index=2, priority=3,
                   entity_names=["B新能源科技有限公司"]),
        ClaimDraft(id="C12", text="B新能源科技有限公司本地仓储能力覆盖项目所在区",
                   category=ClaimCategory.FACT, section_index=2, priority=3,
                   entity_names=["B新能源科技有限公司"]),
        ClaimDraft(id="C13", text="B新能源科技有限公司曾参与境外同类建设项目",
                   category=ClaimCategory.FACT, section_index=2, priority=2,
                   entity_names=["B新能源科技有限公司"]),
        ClaimDraft(id="C14", text="B新能源科技有限公司具备投标所需的双甲级资质",
                   category=ClaimCategory.FACT, section_index=2, priority=3,
                   entity_names=["B新能源科技有限公司"]),
    ],
    hypotheses=[], gaps=[])


def build(db_path: str | Path) -> LedgerRepository:
    db_path = Path(db_path)
    if db_path.exists():
        db_path.unlink()
    led = LedgerRepository(connect(db_path), Path("data/config"))
    led.register_event(_envelope_model(), "", "evt_demo_v3")
    led.install_blueprint("evt_demo_v3", BP, aliases={})
    for cid in ("C5", "C6", "C7"):   # 解读三支(S1b 存量形态;其余蓝图口)
        text = next(c.text for c in BP.claims if c.id == cid)
        led.add_claim("evt_demo_v3", {"id": cid, "text": text,
                                      "category": "事实", "section_index": 2,
                                      "priority": 3}, 2)
    # C4 派生自 C1(前提边;无 gist=全文态)
    led.add_claim("evt_demo_v3", {"id": "C4",
                                  "text": "本项目预算 1890000 元已列入 B新能源科技"
                                  "有限公司 2026 年度采购计划",
                                  "category": "事实", "section_index": 2,
                                  "priority": 4, "parent": "C1"}, 2)
    for hid, label, desc, cids in (
            ("H0", "商机", "可参与的合作机会", ("C1", "C2", "C4", "C9")),
            ("H1", "风险", "供应商履约风险", ("C3", "C8"))):
        led.conn.execute(
            "INSERT INTO hypotheses(hypothesis_id,event_id,label,description,"
            "registered_round,updated_round) VALUES(?,?,?,?,0,0)",
            (f"evt_demo_v3:{hid}", "evt_demo_v3", label, desc))
        for cid in cids:
            led.conn.execute(
                "INSERT OR IGNORE INTO hypothesis_claims(hypothesis_id,claim_id,op)"
                " VALUES(?,?,'AND')", (f"evt_demo_v3:{hid}", f"evt_v3:{cid}"
                                       .replace("evt_v3", "evt_demo_v3")))
    # ---- C1 权威根直接证明(ccgp;gist 短名态)
    e1 = _ev(led, "ccgp", "政采公告:充电桩采购项目招标公告", "C1",
             platform="ccgp", title="中国政府采购网招标公告")
    led.set_ruling("evt_demo_v3:C1", e1, "支持", 1)
    led.update_claim_status("evt_demo_v3:C1", "已证实", None, 1, e1)
    # ---- C2 双根印证(rootA+ccgp)+同根多件(rootA 第二件=「互不为独立
    #      佐证」注记)+撞号家族两代(round3 同 draft_id 异文)+时效更新
    e2 = _ev(led, "rootA", "政采转载稿:充电桩采购招标", "C2", title="政采转载稿")
    e2b = _ev(led, "rootA", "政采转载稿另一稿:充电桩采购招标(同根)", "C2",
              title="政采转载稿另一稿")
    e3 = _ev(led, "ccgp", "政采网公示:采购人历史项目", "C2", platform="ccgp",
             title="采购人历史公示")
    led.set_ruling("evt_demo_v3:C2", e2, "支持", 1)
    led.set_ruling("evt_demo_v3:C2", e2b, "支持", 1)
    led.set_ruling("evt_demo_v3:C2", e3, "支持", 1)
    led.update_claim_status("evt_demo_v3:C2", "已证实", None, 1, e3)
    d2 = led.add_claim("evt_demo_v3", {"id": "C2",
                                       "text": "B新能源科技有限公司近两年有同等"
                                               "金额级公开采购记录(复核)",
                                       "category": "事实", "section_index": 2,
                                       "priority": 4,
                                       "entity_names": ["B新能源科技有限公司"]},
                       3, aliases={})
    led.associate(d2, e2, 3)
    led.set_ruling(d2, e2, "支持", 3)
    e12 = _ev(led, "rootF", "行业快讯:采购记录复核信息更新", "C2",
              title="行业快讯")
    led.set_ruling("evt_demo_v3:C2", e12, "时效刷新", 3)
    # ---- C3 孤证佐证+sensitive 件+当事方自述件(gist 短名态;三异根
    #      已核实=已证实→H1 挣到资格=runner-up 形态[验收项 11])
    e4 = _ev(led, "rootC", "论坛帖称B新能源供应商讨薪", "C3", title="行业论坛帖")
    led.set_ruling("evt_demo_v3:C3", e4, "支持", 1)
    e13 = _ev(led, "rootC2", "涉薪敏感材料(合规脱敏)", "C3", title="涉薪材料",
              sensitive=True)
    led.set_ruling("evt_demo_v3:C3", e13, "支持", 2)
    e14 = _ev(led, "rootC3", "供应商自述:与B新能源存在付款周期争议", "C3",
              author_type="当事方", title="供应商来函")
    led.set_ruling("evt_demo_v3:C3", e14, "支持", 2)
    led.update_claim_status("evt_demo_v3:C3", "已证实", None, 2, e14)
    # ---- C4 派生命题:预算计划证据(无 gist=全文态)
    e5 = _ev(led, "rootD", "园区公示:2026 年度采购计划含充电桩", "C4", title="年度计划")
    led.set_ruling("evt_demo_v3:C4", e5, "支持", 2)
    led.update_claim_status("evt_demo_v3:C4", "已证实", None, 2, e5)
    # ---- C5 解读定性:种子单根自证
    e6 = _ev(led, "signal_layer", "信号解读字段陈述", "C5",
             platform="signal_layer", title="信号层")
    led.set_ruling("evt_demo_v3:C5", e6, "支持", 2)
    led.update_claim_status("evt_demo_v3:C5", "已证实", None, 2, e6)
    # ---- C8 矛盾红线(登记核查反证=权威矛盾)
    e7 = _ev(led, "gsxt", "登记核查:无破产重整记录", "C8", platform="gsxt",
             title="登记系统核查")
    led.set_ruling("evt_demo_v3:C8", e7, "矛盾", 2)
    led.update_claim_status("evt_demo_v3:C8", "矛盾", None, 2, e7)
    # ---- C10-12 同事实组三命题同挂一件证据(rootE)=汇流触发(佐证 ×3)
    e9 = _ev(led, "rootE", "行业报告:B新能源能力概况(资质/供电配套/仓储)",
             "C10", title="行业报告")
    for cid in ("C10", "C11", "C12"):
        led.associate(f"evt_demo_v3:{cid}", e9, 2)
        led.set_ruling(f"evt_demo_v3:{cid}", e9, "支持", 2)
    # ---- C13 查证排除:查过没有(无关票=tried)
    e10 = _ev(led, "rootG", "境外项目库检索:无匹配记录", "C13", title="境外检索")
    led.associate("evt_demo_v3:C13", e10, 2)
    led.set_ruling("evt_demo_v3:C13", e10, "无关", 2)
    # ---- C14 谓词不足:双根支持在案但 S6 未判已证实(维持待证实)
    e15 = _ev(led, "rootH", "信用公示:建筑业资质甲级记录", "C14", title="信用公示")
    e16 = _ev(led, "rootI", "行业协会名录:乙级资质待核", "C14", title="协会名录")
    for e in (e15, e16):
        led.associate("evt_demo_v3:C14", e, 2)
        led.set_ruling("evt_demo_v3:C14", e, "支持", 2)
    led.conn.commit()
    return led


def write_seeds(path: str | Path) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(SEEDS, ensure_ascii=False, indent=1),
                 encoding="utf-8")
    return p


def put_sidecars(db: str | Path, kb: str | Path) -> None:
    """极性旁车(机械零 LLM,等效 chain-gen 产物,如实标注):C4→H0 正向
    (与人工 seeds 的 C9 反向=两档消费同图;人工优先纪律由装配侧锁)。"""
    from sense2act import chain_gen as cg
    led = LedgerRepository(connect(db), Path("data/config"))
    c = dict(led.claim_row("evt_demo_v3:C4"))
    conn = cg.open_insights_rw(kb)
    try:
        cg._put(conn, event_id="evt_demo_v3", kind="polarity",
                claim_id="evt_demo_v3:C4", hypothesis_id="evt_demo_v3:H0",
                value="正向", rationale="预算计划与商机语义相容(demo 旁车)",
                fingerprint=cgr_polarity_fp(led, c), model="demo-mechanical")
    finally:
        conn.close()
    led.conn.close()


def cgr_polarity_fp(led, c: dict) -> str:
    from sense2act import chain_graph as cgr
    return cgr.polarity_fp(c["text"], c["status"], c.get("gist") or "", "商机")


def _envelope_model():
    from sense2act.models.envelope import InvestigationEnvelope, TenderSignal
    t = ENVELOPE["tender"]
    return InvestigationEnvelope(
        kind="tender", event_id="evt_demo_v3",
        tender=TenderSignal(
            project_id=t["projectId"], project_name=t["projectName"],
            purchaser=t["purchaser"], amount_yuan=t["amountYuan"],
            published_date=t["publishedDate"],
            project_summary=t["projectSummary"], source_url=t["sourceUrl"]))


def _ev(led: LedgerRepository, root: str, content: str, claim_draft: str,
        round_no: int = 1, **kw) -> str:
    item = {"platform": kw.get("platform", "official_website"),
            "source": kw.get("source", root), "title": kw.get("title", root),
            "content": content, "lineage_root": root,
            "author_type": kw.get("author_type", "官方"),
            "sensitive": bool(kw.get("sensitive")),
            "credibility": kw.get("credibility", "高")}
    eid = led.insert_evidence("evt_demo_v3", item, round_no)
    led.associate(f"evt_demo_v3:{claim_draft}", eid, round_no)
    return eid


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--register-reborn", action="store_true",
                    help="转生注册(机械;chain-gen 之后跑)")
    ap.add_argument("--put-sidecars", action="store_true",
                    help="极性旁车直写(机械;与人工 seeds=两档消费)")
    ap.add_argument("--db", default="runs/chain_demo_v3.db")
    ap.add_argument("--kb", default="runs/chain_demo_v3_kb.db")
    args = ap.parse_args()
    led = build(args.db)
    seeds = write_seeds(RUNS / "chain_demo_v3_seeds.json")
    print(f"[demo-v3] 台账已建 {args.db}(零 LLM;信封=仿上游格式合成件;"
          f"人工极性 seeds={seeds})")
    if args.put_sidecars:
        put_sidecars(args.db, args.kb)
        print("[demo-v3] 极性旁车已写(C4→H0 正向;机械等效产物)")
    if args.register_reborn:
        from sense2act import chain_gen as cg
        rules = load_present_rules("data/config")
        registered = cg.register_reborn(args.kb, led, "evt_demo_v3", rules, 3)
        print(f"[demo-v3] 转生注册 {len(registered)} 条: "
              f"{', '.join(registered) or '(无在案缺口建议)'}")
        for cid in registered:
            row = led.claim_row(cid)
            print(f"  {cid} ← {row['reborn_from']}「{row['text'][:40]}」")
    led.conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
