# -*- coding: utf-8 -*-
"""链卷面浏览器视图(2026-10-31 建;2026-11-05 挂链形态图;2026-11-06 卷面
改造二阶段;2026-11-09 行式链与缺口退场)——总览+主图(行式贴身链:论证区+
机械事实组圆角框+材料层)→ runs/chain_view.html,双击即看。

三链人看退役(卷面改造 §四-5):话题/结论/时序链 md 投影不再是人看产物
(kb-chain CLI 保留=K2/机器对账);mermaid/CDN/fonts.ready 全部退役=
自研确定性 SVG(chain_svg.py)零外部依赖,离线双击即看。

用法:PYTHONUTF8=1 python tests/_chain_view.py [--event <id>] [--db <主库...>]
[--kb <kb.db>] [--out <路径>];默认靶=bench 忻州职院 r1。
渲染期零 LLM 零网络(图=chain_graph 查询时现算,旁车只读消费)。
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sense2act.chain_graph import build_chain_graph  # noqa: E402
from sense2act.chain_svg import main_view_html  # noqa: E402
from sense2act.kb_chain import (close_mains, load_context,  # noqa: E402
                                open_kb_ro, open_mains)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--event", default="evt_tender_xinzhou_college_r1",
                    help="事件 id(默认=bench 忻州职院 r1)")
    ap.add_argument("--db", nargs="+",
                    default=["data/rerecord/tender_xinzhou_college_r1.db"])
    ap.add_argument("--kb", default="data/kb.db")
    ap.add_argument("--out", default="runs/chain_view.html")
    args = ap.parse_args()

    mains = open_mains(args.db, "data/config")
    kb = open_kb_ro(args.kb) if Path(args.kb).exists() else None
    try:
        ctx = load_context("data/config")
        seeds = Path("data/config/hypothesis_seeds.json")
        graph = build_chain_graph(mains, kb, args.event,
                                  ess_rules=ctx["ess_rules"],
                                  auth_roots=ctx["auth_roots"],
                                  seeds_path=(str(seeds) if seeds.exists()
                                              else None))
    finally:
        if kb is not None:
            kb.close()
        close_mains(mains)

    html = main_view_html(graph)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    m = graph["meta"]
    print(f"[chain-view] 已生成 {out}(双击或浏览器打开;零外部依赖)")
    print(f"  命题 {m['n_claims']}(待证实 {m['n_pending']})/"
          f"材料 {m['n_evidence_drawn']}/无边 {m['n_no_edge_claims']}"
          f"(论证区={'无' if not graph['argument'] else graph['argument']['label']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
