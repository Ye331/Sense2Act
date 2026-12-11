"""Ingest reviewed U0 snapshots without creating signals or claiming verification.

Review JSON must bind each excerpt to the exact snapshot digest and line range.
Only explicit --apply writes to the local API. Receipts stay in ignored staging.
"""
import argparse
import hashlib
import json
from pathlib import Path

from agentarts_execution_worker import local_settings
from demo import Api

ROOT = Path(__file__).resolve().parents[1]
PACKET = ROOT / ".venv/u0-evidence"


def reviewed_documents(packet, review):
    sources = {r["id"]: r for r in json.loads((packet / "manifest.json").read_text(encoding="utf-8"))["records"]}
    result = []
    for item in review:
        source = sources[item["id"]]
        raw = (packet / (item["id"] + ".txt")).read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        if source["status"] != "fetched_not_verified" or digest != item["text_sha256"] or digest != source["text_sha256"]:
            raise ValueError("Review does not match snapshot")
        lines = raw.decode("utf-8").splitlines()
        excerpts = []
        for start, end in item["line_ranges"]:
            if not 1 <= start <= end <= len(lines):
                raise ValueError("Invalid line locator")
            excerpts.append({"start_line": start, "end_line": end, "text": "\n".join(lines[start-1:end])})
        if not excerpts or not item.get("scope_note"):
            raise ValueError("Review requires excerpts and scope")
        result.append((source, {
            "doc_type": "news", "title": item["title"], "url": source["source_url"],
            "org_name": source["lineage_root"], "category": "U0 范围与条件材料",
            "content_text": "\n\n".join(f"[Snapshot lines {e['start_line']}-{e['end_line']}]\n{e['text']}" for e in excerpts)
                + "\n\n[Collector scope note; not source quotation]\n" + item["scope_note"],
            "retrieved_at": source["retrieved_at"], "source_sha256": source["source_sha256"],
            "text_sha256": digest, "source_role": source["source_role"],
            "lineage_root": source["lineage_root"], "question_coverage": source["questions"],
            "located_excerpts": excerpts, "source_date_label": item.get("source_date_label", "unknown"),
            "scope_note": item["scope_note"],
        }))
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    review = json.loads((PACKET / "review.json").read_text(encoding="utf-8"))
    documents = reviewed_documents(PACKET, review)
    if not args.apply:
        print("validated_documents=" + str(len(documents)))
        return
    config = local_settings(ROOT / ".env")
    api = Api("http://127.0.0.1:8080", config["INTERNAL_API_KEY"])
    api.token = api.call("POST", "/auth/token", {"email": "admin@sense2act.local", "password": config["SEED_ADMIN_PASSWORD"]})["token"]
    receipts = []
    for source, document in documents:
        name = "U0 reviewed source: " + source["id"]
        existing = api.call("GET", "/sources?page_size=100")["items"]
        feed = next((s for s in existing if s["name"] == name), None)
        if feed is None:
            feed = api.call("POST", "/sources", {"name": name, "type": "web_page", "url": source["source_url"],
                "adapter": "demo", "enabled": False, "config": {"lineage_root": source["lineage_root"]}})
        receipt = api.call("POST", "/internal/documents", {"source_id": feed["id"], "items": [document]}, internal=True)
        if receipt["failed"]:
            raise RuntimeError("Document ingestion failed")
        receipts.append({"id": source["id"], "receipt": receipt})
        (PACKET / "ingestion.json").write_text(json.dumps(receipts, indent=2), encoding="utf-8")
        print(source["id"] + ": accepted=" + str(receipt["accepted"]) + " duplicates=" + str(receipt["duplicates"]))


if __name__ == "__main__":
    main()
