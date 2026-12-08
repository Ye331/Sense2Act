"""Import a newly recorded tender case and create a fresh manual investigation.

The recorded HTTP snapshot is source material; the supplied zero detector
score is explicitly not a recomputed relevance or anomaly assessment.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from demo import Api, wait_for

ROOT = Path(__file__).resolve().parents[1]


def read_json(path: str) -> dict:
    target = Path(path)
    if not target.is_absolute():
        target = ROOT / target
    return json.loads(target.read_text(encoding="utf-8-sig"))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--case", required=True)
    parser.add_argument("--base", default=os.getenv("BASE", "http://127.0.0.1:8080"))
    parser.add_argument("--internal-key", default=os.getenv("INTERNAL_API_KEY", "local-dev-internal-key"))
    parser.add_argument("--admin-password", default=os.getenv("SEED_ADMIN_PASSWORD", "admin123"))
    parser.add_argument("--run-label", default="")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    config = read_json(args.case)
    envelope = read_json(config["envelope"])
    tender = envelope.get("tender") or {}
    if envelope.get("kind") != "tender" or not tender.get("sourceUrl"):
        raise SystemExit("Only a tender envelope with sourceUrl is supported")
    records = read_json(config["collection"]).get("records", {}).values()
    source = next((record for record in records if record.get("url") == tender["sourceUrl"]
                   and record.get("status_code") == 200), None)
    if not source or not source.get("text"):
        raise SystemExit("Official source did not have a recorded HTTP 200 response")
    item = {
        "url": tender["sourceUrl"], "doc_type": "announcement",
        "title": tender["projectName"], "org_name": tender["purchaser"],
        "amount": str(tender.get("amountYuan") or ""),
        "publish_date": tender.get("publishedDate") or "",
        "region": config.get("region") or "", "category": config.get("category") or "",
        "content_text": tender.get("projectSummary") or "", "raw_html": source["text"],
    }
    if args.dry_run:
        print(f"case_valid=true source_chars={len(source['text'])}")
        return

    wait_for("backend", lambda: urllib.request.urlopen(
        args.base.rstrip("/") + "/actuator/health", timeout=5).status == 200, 180)
    api = Api(args.base, args.internal_key)
    api.token = api.call("POST", "/auth/token", {
        "email": "admin@sense2act.local", "password": args.admin_password})["token"]
    feed = api.source(config["source"]["name"], config["source"]["url"])
    imported = api.ingest(feed, [item])
    document = None
    search_terms = [tender["projectName"], *re.findall(r"[A-Za-z]{3,}", tender["projectName"])]
    for term in dict.fromkeys(search_terms):
        query = urllib.parse.urlencode({"keyword": term, "page_size": 100})
        rows = api.call("GET", "/documents?" + query)["items"]
        document = next((row for row in rows if row.get("url") == item["url"]), None)
        if document:
            break
    if not document:
        raise SystemExit("Imported document could not be read back by exact source URL")

    hits = json.loads(json.dumps(config["signal"]["hits"], ensure_ascii=False))
    if hits:
        hits[0].setdefault("detail", {})["project_id"] = tender.get("projectId") or ""
    label = args.run_label or datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    pushed = api.call("POST", "/internal/signals", {
        "document": {"id": document["id"]}, "hits": hits,
        "score": config["signal"]["score"],
        "detector": f"{config['signal']['detector']}/{label}",
    }, internal=True)
    signal = api.call("GET", f"/signals/{pushed['signal_id']}")
    if not signal.get("investigation_id"):
        api.call("POST", f"/signals/{pushed['signal_id']}/investigate")
        signal = api.call("GET", f"/signals/{pushed['signal_id']}")
    print(f"ingested={imported['accepted']} duplicates={imported['duplicates']}")
    print(f"signal_id={pushed['signal_id']}")
    print(f"investigation_id={signal['investigation_id']}")


if __name__ == "__main__":
    main()
