"""Import the dated Amazon store update as a competitor news document."""
from __future__ import annotations

import json
import os
from pathlib import Path
from agentarts_login_test_session import local_value
from demo import Api

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "agent/eval/bench_staging/amazon_fresh_go_2026/source.json"

def main() -> None:
    source = json.loads(SOURCE.read_text(encoding="utf-8"))
    password = local_value(ROOT / ".env", "SEED_ADMIN_PASSWORD")
    api = Api("http://127.0.0.1:8080", os.getenv("INTERNAL_API_KEY", "local-dev-internal-key"))
    api.token = api.call("POST", "/auth/token", {
        "email": "admin@sense2act.local", "password": password,
    })["token"]
    name = "Amazon Go and Fresh official strategy update case"
    sources = api.call("GET", "/sources?page_size=100")["items"]
    parent = next((row for row in sources if row["name"] == name), None)
    if parent is None:
        parent = api.call("POST", "/sources", {
            "name": name, "type": "web_page", "url": source["source_url"],
            "adapter": "demo", "enabled": False,
            "config": {"case_id": source["case_id"], "page_updated_date": source["page_updated_date"]},
        })
    text = "\n".join(row["text"] for row in source["passages"])
    result = api.call("POST", "/internal/documents", {
        "source_id": parent["id"], "items": [{
            "doc_type": "news", "title": "Amazon Go / Fresh physical stores and Just Walk Out scope — official update",
            "url": source["source_url"], "publish_date": source["published_date"],
            "org_name": "Amazon", "category": "竞品业务动态", "content_text": text,
            "page_updated_date": source["page_updated_date"],
            "source_html_sha256": source["html_sha256"],
            "retrieved_at": source["retrieved_at"],
        }],
    }, internal=True)
    if result["failed"]: raise RuntimeError("Amazon document ingestion failed")
    document_id = result["document_ids"][0] if result["document_ids"] else None
    if document_id is None:
        rows = api.call("GET", "/documents?keyword=Amazon&page_size=100")["items"]
        match = next((row for row in rows if str(row.get("url") or "").rstrip("/") == source["source_url"].rstrip("/")), None)
        if match is None: raise RuntimeError("Existing Amazon document not found")
        document_id = match["id"]
    print("source_id=" + parent["id"])
    print("document_id=" + document_id)
    print("official_passages=" + str(len(source["passages"])))

if __name__ == "__main__":
    try: main()
    except Exception as exc:
        print("amazon_case_registration_failed=" + type(exc).__name__ + ": " + str(exc)[:180])
        raise SystemExit(1)
