"""离线重渲染运营者报告(报告文风线第一批 P4 验收件,对齐 _render_brief.py
先例;只读,不写台账)。

用法:
    python tests/_render_report.py <db> <event_id> <envelope.json> <run_dir>
        [--out <预览目录>]

从既有台账 db 重渲染**新格式** report.md/report.html 到预览路径
(缺省 runs/_render_preview/<event>/,不覆盖历史 runs 产物——回放基线纪律
精神)。零 LLM 零采集:渲染层改动的天然验证路径——第一批验收=忻州 r1-r3
旧台账重渲染目检(OQ 三层卡/附录 A 折叠/附录 B 全文/头部清扫四形态);
后续任何渲染层改动都可用它做离线回归(与 _chain_view.py 同生态位)。

summary 优先取 run_dir/result.json(交付时读数);缺失时从台账现算
(状态以当前台账为准——resume/复查后重渲染如实反映现状)。
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.stdout.reconfigure(encoding="utf-8")

from sense2act.config import load_domain_config  # noqa: E402
from sense2act.models.envelope import InvestigationEnvelope  # noqa: E402
from sense2act.stages.s7_report import ReportBuilder  # noqa: E402
from sense2act.stages.d_hooks import TemplateSectionWriter  # noqa: E402
from sense2act.store.db import connect  # noqa: E402
from sense2act.store.ledger import LedgerRepository  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("db", help="主库台账 db 路径")
    ap.add_argument("event_id")
    ap.add_argument("envelope", help="信封 json(取报告标题标签)")
    ap.add_argument("run_dir", help="交付 run 目录(取 result.json 交付时读数)")
    ap.add_argument("--out", default="", help="预览输出目录(缺省 runs/_render_preview/<event>)")
    args = ap.parse_args()
    db_path, run_dir = Path(args.db), Path(args.run_dir)

    # 台账零侵入:复制(含 -wal/-shm)到临时目录再打开(与 evaluate 同款读法)
    tmp = Path(tempfile.mkdtemp(prefix="s2a_report_"))
    local = tmp / db_path.name
    shutil.copy2(db_path, local)
    for suffix in ("-wal", "-shm"):
        side = db_path.with_name(db_path.name + suffix)
        if side.exists():
            shutil.copy2(side, tmp / side.name)
    conn = connect(str(local))
    ledger = LedgerRepository(conn, ROOT / "data" / "config")
    try:
        # summary:交付时读数优先;缺失(或非对象)从台账现算
        summary = None
        rj = run_dir / "result.json"
        if rj.exists():
            try:
                summary = json.loads(rj.read_text(encoding="utf-8-sig"))
            except (OSError, json.JSONDecodeError):
                summary = None
        envelope = InvestigationEnvelope.model_validate(
            json.loads(Path(args.envelope).read_text(encoding="utf-8-sig")))
        builder = ReportBuilder(
            ledger, load_domain_config(ROOT / "data" / "config"),
            None, TemplateSectionWriter(), provider=None, runs_dir=ROOT / "runs")
        if not isinstance(summary, dict) or summary.get("event_id") != args.event_id:
            # recommendations=[](None 会让 _summary 列举炸——批2 首跑实抓:
            # 归档 db 无 result.json 的回退路径批1 未踩到)
            summary = builder._summary(args.event_id, "", [], {}, "")
            print(f"[report] result.json 缺失/不配对,summary 从台账现算")
        sections = ledger.get_sections(args.event_id)
        evidence = ledger.conn.execute(
            "SELECT * FROM evidence WHERE event_id=? ORDER BY rowid",
            (args.event_id,)).fetchall()
        verdicts = builder._verdict_notes(args.event_id)
        assets = ledger.evidence_assets(args.event_id)
        gists = ledger.claim_gists(args.event_id)
        label = envelope.signal_label()
        out = Path(args.out) if args.out else ROOT / "runs" / "_render_preview" / args.event_id
        out.mkdir(parents=True, exist_ok=True)
        md = builder._render_markdown(sections, evidence, verdicts, summary,
                                      label, rec_items=[], assets=assets,
                                      delta=None, gists=gists)
        html = builder._render_html(sections, evidence, verdicts, summary,
                                    label, assets=assets, ess_result=None,
                                    delta=None, k5=None, gists=gists,
                                    out_dir=out)
        (out / "report.md").write_text(md, encoding="utf-8")
        (out / "report.html").write_text(html, encoding="utf-8")
        print(f"[report] 已重渲染 -> {out / 'report.md'}"
              f"({len(md)} 字符)与 report.html({len(html)} 字符)")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
