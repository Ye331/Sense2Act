"""统一重录波 Phase 0d:ccgp sweep 转储(挑案用,不进 S3 回执)。

用法: PYTHONUTF8=1 python tests/_rerecord_sweep.py [输出.json] [max_pages]
产出:地方+中央公开招标最新页全量清单(地域/采购人/标题/日期/URL),
供跨行业跨省人工挑选 5 条;详情补抓与 v2 提单装配在挑选后另行执行。
纪律:走 EgressHttpClient(唯一出网点+录制),detail_cap=0(挑选阶段
不抓详情,对源礼貌);429/拦截页如实停,不对抗。
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.stdout.reconfigure(encoding="utf-8")

from sense2act.crawler.egress import EgressHttpClient
from sense2act.crawler.adapters.ccgp import CcgpAdapter


def main() -> None:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else \
        Path("runs/assembled/_rerecord_ccgp_sweep.json")
    max_pages = int(sys.argv[2]) if len(sys.argv) > 2 else 4
    http = EgressHttpClient(record_path=str(out) + ".egress.json")
    ad = CcgpAdapter(http.get, detail_cap=0, max_pages=max_pages)
    items = ad.sweep()
    out.write_text(json.dumps(items, ensure_ascii=False, indent=1),
                   encoding="utf-8")
    print(f"sweep {len(items)} 条 -> {out} (egress calls={http.calls})")
    for it in items:
        keys = {k: it.get(k) for k in it if k not in ("content",)}
        print(json.dumps(keys, ensure_ascii=False)[:200])


if __name__ == "__main__":
    main()
