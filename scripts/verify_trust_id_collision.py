"""Verify a stable trust evidence ID cannot silently accept different content."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from demo import Api
from register_apple_timed_evidence import evidence_id

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("Usage: verify_trust_id_collision.py <Apple-investigation-id>")
    investigation = sys.argv[1]
    source = json.loads((ROOT / "agent/eval/bench_staging/apple_wwdc25_foundation_models/source.json")
                        .read_text(encoding="utf-8"))
    segment = next(row for row in source["segments"] if row["start_ms"] == 61000)
    api = Api("http://127.0.0.1:8080", os.getenv("INTERNAL_API_KEY", "local-dev-internal-key"))
    try:
        api.call("POST", "/internal/trust/evidences", {
            "id": evidence_id(investigation, 61000), "investigation_id": investigation,
            "source_url": source["source_url"] + "?time=61",
            "source_role": source["source_role"], "lineage_root": "developer.apple.com",
            "locator": {"kind": "video", "start_ms": 61000, "end_ms": 66000,
                        "transcript_text": segment["text"], "method": source["locator_method"]},
            "excerpt": segment["text"] + " [deliberately changed]",
            "source_sha256": source["html_sha256"], "retrieved_at": source["fetched_at"],
        }, internal=True)
    except RuntimeError as error:
        if "证据编号已用于不同内容" in str(error):
            print("changed_evidence_id_rejected=true")
            return
        raise
    raise AssertionError("Conflicting evidence content was silently accepted")


if __name__ == "__main__":
    main()
