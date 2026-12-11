"""Register short, located WWDC25 transcript excerpts as a real collected document.

This script uses local seed admin and internal keys. It never prints credentials.
The document records the official page and its page hash, not a downloaded video.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from agentarts_login_test_session import local_value
from demo import Api

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "agent/eval/bench_staging/apple_wwdc25_foundation_models/source.json"


def main() -> None:
    data = json.loads(SOURCE.read_text(encoding="utf-8"))
    password = local_value(ROOT / ".env", "SEED_ADMIN_PASSWORD")
    if not password:
        raise RuntimeError("Seed admin password not configured")
    api = Api("http://127.0.0.1:8080", os.getenv("INTERNAL_API_KEY", "local-dev-internal-key"))
    api.token = api.call("POST", "/auth/token", {
        "email": "admin@sense2act.local", "password": password,
    })["token"]
    name = "Apple WWDC25 Foundation Models official transcript case"
    sources = api.call("GET", "/sources?page_size=100")["items"]
    source = next((item for item in sources if item["name"] == name), None)
    if source is None:
        source = api.call("POST", "/sources", {
            "name": name, "type": "web_page", "url": data["source_url"],
            "adapter": "demo", "enabled": False,
            "config": {"case_id": data["case_id"], "method": data["locator_method"]},
        })
    transcript = "\n".join(f"[{row['start_ms'] // 1000}s] {row['text']}" for row in data["segments"])
    # Apple's official YouTube listing dates the same WWDC25 session 2025-06-09.
    result = api.call("POST", "/internal/documents", {
        "source_id": source["id"], "items": [{
            "doc_type": "news", "title": "WWDC25: Meet the Foundation Models framework — timed official transcript excerpts",
            "url": data["source_url"], "publish_date": "2025-06-09",
            "org_name": "Apple", "category": "竞品模型能力", "content_text": transcript,
            "source_role": data["source_role"], "source_html_sha256": data["html_sha256"],
            "retrieved_at": data["fetched_at"], "locator_method": data["locator_method"],
            "publication_date_basis": "Apple official YouTube listing",
        }],
    }, internal=True)
    if result["failed"]:
        raise RuntimeError("WWDC25 document ingestion failed")
    if result["document_ids"]:
        document_id = result["document_ids"][0]
    else:
        rows = api.call("GET", "/documents?keyword=Foundation%20Models&page_size=100")["items"]
        match = next((row for row in rows if row.get("url") == data["source_url"]), None)
        if match is None:
            raise RuntimeError("Duplicate document could not be found")
        document_id = match["id"]
    print("source_id=" + source["id"])
    print("document_id=" + document_id)
    print("timed_segments=" + str(len(data["segments"])))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print("apple_case_registration_failed=" + type(exc).__name__)
        raise SystemExit(1)
