# -*- coding: utf-8 -*-
"""渲染层批次真实数据演示(2026-10-27):K5 资质核对 + delta 修正条件句。

对 B 线演示真实台账(data/dalian_shot_demo.db 副本)连续三次结算:
  #1 首跑:K5 门控命中→kb_check.json+report.md/brief.md 双挂+html K5 节;
      结算锚首写(无锚=delta 零痕迹);
  #2 次跑:锚在→delta 出"无状态变化"形态;
  #3 制造一条锚后状态变化(update_claim_status,ts 自然>锚)→修正条件句
     出(html 修正卡+brief 一行)。
K5 演示库=kb-import 上传件(准入规则+自我卡)经 kb-derive 单库模式落
临时 kb_demo.db(--kb on 的 K2 检索零命中面;回放配对闸不涉——本演示走
ReportBuilder 结算序列,不重跑 S1-S6,管道内路径由 23 项新测覆盖)。
零碰正本:台账用副本,kb.db 独立,产物落 runs/evt_render_batch_demo/。

用法:PYTHONUTF8=1 python tests/_render_batch_demo.py
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from helpers import make_domain  # noqa: E402
from sense2act.config import InvestigationConfig  # noqa: E402
from sense2act.kb_import import import_ledger, import_rules, load_uploads  # noqa: E402
from sense2act.kb_derive import derive_event, load_rules, write_kb  # noqa: E402
from sense2act.store import LedgerRepository, connect  # noqa: E402
from sense2act.stages.s7_report import ReportBuilder  # noqa: E402

_REPO = Path(__file__).resolve().parents[1]
_SRC_DB = _REPO / "data" / "dalian_shot_demo.db"
_EVENT = "evt_dalian_shot_demo"
_OUT = _REPO / "runs" / "evt_render_batch_demo"

# 演示规则卡(供应商准入;红线/准入/加分三 kind 全形态)+自我卡(其一红线
# 载明不符=硬伤演示,一加分未载明=OQ 指引演示)
_RULES = {
    "name": "演示供应商准入规则",
    "items": [
        {"rid": "r001", "kind": "准入", "field": "注册资本",
         "predicate": "gte", "value": "500万元",
         "text": "注册资本不低于人民币500万元"},
        {"rid": "r002", "kind": "准入", "field": "质量体系",
         "predicate": "holds", "value": "ISO9001",
         "text": "具备 ISO9001 质量体系认证"},
        {"rid": "r003", "kind": "红线", "field": "违法记录",
         "predicate": "holds", "value": "无重大违法",
         "text": "近三年无重大违法记录"},
        {"rid": "r004", "kind": "加分", "field": "类似项目经验",
         "predicate": "exists", "value": "有", "text": "有类似项目经验"},
    ],
}
_SELF_CSV = (
    "canonical,aliases,注册资本,质量体系,违法记录\n"
    "示例精密制造有限公司,示例精密,800万元,ISO9001:2015 认证,"
    "2024 年有一起行政处罚记录\n")


def _main() -> int:
    work = Path(tempfile.mkdtemp(prefix="render_demo_"))
    db = work / "demo.db"
    shutil.copy(_SRC_DB, db)                       # 台账副本,零碰正本
    updir = work / "uploads"
    rules_src = work / "rules.json"
    rules_src.write_text(json.dumps(_RULES, ensure_ascii=False),
                         encoding="utf-8")
    csv = work / "self.csv"
    csv.write_text(_SELF_CSV, encoding="utf-8")
    import_rules(rules_src, updir, config_dir=_REPO / "data" / "config")
    import_ledger(csv, updir)
    self_up = updir / "self.json"                  # 台账转卡无 self 标,注入
    doc = json.loads(self_up.read_text("utf-8"))
    doc["entities"][0]["self"] = True
    self_up.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")

    kbr = load_rules(_REPO / "data" / "config" / "kb_rules.json",
                     _REPO / "data" / "config")
    kb_path = work / "kb_demo.db"
    from sense2act.kb_derive import open_main_ro
    conn = open_main_ro(str(db))
    try:
        res = derive_event(conn, _EVENT, kbr)
    finally:
        conn.close()
    write_kb(kb_path, [res], [], kbr["version"],
             uploads=load_uploads(updir),
             rule_params=kbr.get("rule_check"))
    print(f"[demo] kb_demo.db={kb_path}(上传件规则卡+自我卡+真实派生)")

    def settle(tag: str) -> dict:
        from sense2act.stages.d_hooks import TemplateSectionWriter
        led = LedgerRepository(connect(str(db)), _REPO / "data" / "config")
        builder = ReportBuilder(
            led, make_domain(),
            InvestigationConfig(ess_enabled=True, kb_enabled=True,
                                kb_path=str(kb_path)),
            writer=TemplateSectionWriter(), runs_dir=str(_OUT))
        out_dir = _OUT / _EVENT
        summary = builder.finalize(_EVENT, 9, "演示结算", costs={},
                                   envelope_label="大连市公安局…D包公开招标公告")
        led.conn.close()
        print(f"[demo#{tag}] ess={'on' if summary.get('ess') else 'off'} "
              f"k5={summary.get('k5')}")
        return summary

    print("== 结算#1:首跑(K5 挂载+锚首写;delta 零痕迹) ==")
    s1 = settle("1")
    assert s1["k5"] and s1["k5"]["written"] and s1["k5"]["n_cells"] == 4
    print("== 结算#2:次跑(锚在→delta 无状态变化形态) ==")
    s2 = settle("2")
    assert s2["k5"]["written"]
    print("== 制造锚后修正:一条已证实 claim 翻矛盾 ==")
    import time
    time.sleep(1.1)     # 台账 ts=秒级,快连跑会与 #2 锚同秒→演示推进一秒
    led = LedgerRepository(connect(str(db)), _REPO / "data" / "config")
    claims = [dict(r) for r in led.all_claims(_EVENT)]
    target = next(c for c in claims if c["status"] == "已证实")
    ev = led.conn.execute(
        "SELECT evidence_id FROM evidence WHERE event_id=? ORDER BY rowid"
        " LIMIT 1", (_EVENT,)).fetchone()
    led.update_claim_status(target["claim_id"], "矛盾", "矛盾翻转", 9,
                            ev["evidence_id"])
    led.conn.commit()
    led.conn.close()
    print(f"[demo] 翻转 {target['claim_id']}:{target['text'][:30]}…")
    print("== 结算#3:delta 修正条件句+K5 照常 ==")
    s3 = settle("3")

    out_dir = _OUT / _EVENT
    md = (out_dir / "report.md").read_text(encoding="utf-8")
    brief = (out_dir / "brief.md").read_text(encoding="utf-8")
    html = (out_dir / "report.html").read_text(encoding="utf-8")
    print("\n---- 读数 ----")
    print(f"[K5] kb_check.json={json.loads((out_dir / 'kb_check.json').read_text('utf-8')).__len__()}"
          f" 格;md 双挂={'附录·资质核对' in md and '附录·资质核对' in brief}"
          f";html 节={'资质核对(K5 规则卡比对)' in html}")
    print(f"[K5] 红线硬伤点名={'红线硬伤' in md};OQ 指引={'Open Questions:' in md}")
    print(f"[delta] md 条件句={'较上次报告的修正' in md and '已证实 → 矛盾' in md}"
          f";brief 一行={'较上次:修正 1 条' in brief}"
          f";html 卡={'较上次报告的修正' in html}")
    print(f"[delta] 首跑零痕迹已由结算#1 前 md 无'较上次'隐含"
          f"(结算序列覆盖);锚文件={(_OUT / _EVENT / 'last_finalize.json').exists()}")
    print(f"\n产物=runs/evt_render_batch_demo/{_EVENT}/(report.md|brief.md|"
          f"report.html|kb_check.json|ess.json|last_finalize.json)")
    print(f"工作目录={work}(临时,可删)")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(_main())
