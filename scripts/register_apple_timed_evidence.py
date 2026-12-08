"""Register official timed transcript observations for one live investigation."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from demo import Api

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "agent/eval/bench_staging/apple_wwdc25_foundation_models/source.json"

def evidence_id(investigation_id: str, start_ms: int) -> str:
    return f"tev_apple_{investigation_id[-8:]}_{start_ms // 1000}s"

def main() -> None:
    if len(sys.argv) != 2: raise RuntimeError("Usage: register_apple_timed_evidence.py <investigation-id>")
    investigation_id = sys.argv[1]
    source = json.loads(SOURCE.read_text(encoding="utf-8"))
    api = Api("http://127.0.0.1:8080", os.getenv("INTERNAL_API_KEY", "local-dev-internal-key"))
    for segment in source["segments"]:
        start = segment["start_ms"]
        result = api.call("POST", "/internal/trust/evidences", {
            "id": evidence_id(investigation_id, start), "investigation_id": investigation_id,
            "source_url": source["source_url"] + f"?time={start // 1000}",
            "source_role": source["source_role"], "lineage_root": "developer.apple.com",
            "locator": {"kind": "video", "start_ms": start, "end_ms": start + 5000,
                        "transcript_text": segment["text"], "method": source["locator_method"]},
            "excerpt": segment["text"], "source_sha256": source["html_sha256"],
            "retrieved_at": source["fetched_at"],
        }, internal=True)
        print("registered=" + result["id"])

if __name__ == "__main__":
    try: main()
    except Exception as exc:
        print("apple_trust_evidence_failed=" + type(exc).__name__ + ": " + str(exc)[:150])
        raise SystemExit(1)
