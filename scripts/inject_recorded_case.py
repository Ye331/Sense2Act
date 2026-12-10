"""把已终审真实案例注入 Backend，并手动发起一次全新的前端调查。

只消费配置、信封与原始采集录制；不读取旧报告，不伪造检测分。
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from demo import Api, wait_for

ROOT = Path(__file__).resolve().parents[1]


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def resolve(value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else ROOT / path


def recorded_html(collection: dict, url: str) -> str:
    for record in (collection.get("records") or {}).values():
        if record.get("url") == url and record.get("status_code") == 200:
            return str(record.get("text") or "")
    raise ValueError(f"采集录制中没有目标公告的 200 快照: {url}")


def main() -> None:
    parser = argparse.ArgumentParser(description="注入已终审真实案例并在前端重新调查")
    parser.add_argument("--case", default="scripts/cases/xinzhou_college.json")
    parser.add_argument("--base", default=os.getenv("BASE", "http://127.0.0.1:8080"))
    parser.add_argument("--internal-key", default=os.getenv("INTERNAL_API_KEY", "local-dev-internal-key"))
    parser.add_argument("--admin-password", default=os.getenv("SEED_ADMIN_PASSWORD", "admin123"))
    parser.add_argument("--dry-run", action="store_true", help="只验配置和录制件，不写 Backend")
    parser.add_argument("--run-label", default="",
                        help="人工复测运行标识；缺省自动生成，确保新建 signal/investigation")
    args = parser.parse_args()
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")

    cfg = load_json(resolve(args.case))
    envelope = load_json(resolve(cfg["envelope"]))
    tender = envelope.get("tender") or {}
    if envelope.get("kind") != "tender" or not tender.get("sourceUrl"):
        raise SystemExit("当前注入器只接受带 sourceUrl 的 tender 信封")
    raw_html = recorded_html(load_json(resolve(cfg["collection"])), tender["sourceUrl"])
    item = {
        "url": tender["sourceUrl"],
        "doc_type": "announcement",
        "title": tender["projectName"],
        "org_name": tender["purchaser"],
        "amount": str(tender.get("amountYuan") or ""),
        "publish_date": tender.get("publishedDate") or "",
        "region": cfg.get("region") or "",
        "category": cfg.get("category") or "",
        "content_text": tender.get("projectSummary") or "",
        "raw_html": raw_html,
    }
    if args.dry_run:
        print(f"✓ 配置有效:{cfg['title']}")
        print(f"  公告:{item['title']}")
        print(f"  采购人:{item['org_name']} | 预算:{item['amount']} | 快照:{len(raw_html)} 字符")
        print("  信号为人工复测触发，检测分不重算；运行时将手动发起调查。")
        return

    api = Api(args.base, args.internal_key)
    wait_for("等待后端就绪", lambda: urllib.request.urlopen(
        args.base.rstrip("/") + "/actuator/health", timeout=5).status == 200, 180)
    api.token = api.call("POST", "/auth/token", {
        "email": "admin@sense2act.local", "password": args.admin_password})["token"]
    source = api.source(cfg["source"]["name"], cfg["source"]["url"])
    pushed = api.ingest(source, [item])
    rows = api.call(
        "GET", "/documents?keyword=代州黄酒产业学院建设物资采购&page_size=20")["items"]
    document = next((row for row in rows if row["url"] == item["url"]), None)
    if not document:
        raise SystemExit("公告入库后未能按项目编号回读")

    signal_cfg = cfg["signal"]
    run_label = args.run_label or datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    hits = json.loads(json.dumps(signal_cfg["hits"], ensure_ascii=False))
    if hits:
        hits[0].setdefault("detail", {})["project_id"] = tender.get("projectId") or ""
    pushed_signal = api.call("POST", "/internal/signals", {
        "document": {"id": document["id"]},
        "hits": hits,
        "score": signal_cfg["score"],
        "detector": f"{signal_cfg['detector']}/{run_label}",
    }, internal=True)
    signal_id = pushed_signal["signal_id"]
    signal = api.call("GET", f"/signals/{signal_id}")
    if not signal.get("investigation_id"):
        api.call("POST", f"/signals/{signal_id}/investigate")
        signal = api.call("GET", f"/signals/{signal_id}")
    inv_id = signal["investigation_id"]
    print(f"✓ 公告入库:新增 {pushed['accepted']}，重复 {pushed['duplicates']}")
    print(f"✓ 人工复测信号:{signal_id}（检测分未重算）")
    print(f"✓ 调查已创建:{inv_id}")
    print(f"  前端任务:http://127.0.0.1:5190/#/tasks/{inv_id}")
    print(f"  完成后报告:http://127.0.0.1:5190/#/reports/{inv_id}")


if __name__ == "__main__":
    main()
