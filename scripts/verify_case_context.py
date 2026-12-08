"""Check that a queued AgentArts task contains scoped trust records before invocation."""
from __future__ import annotations

import json
import os
import sys
from demo import Api

def main() -> None:
    if len(sys.argv) != 2: raise RuntimeError("Usage: verify_case_context.py <task-id>")
    api = Api("http://127.0.0.1:8080", os.getenv("INTERNAL_API_KEY", "local-dev-internal-key"))
    queued = api.call("GET", "/internal/agent-executions?limit=20", internal=True)
    task = next((item for item in queued if item["id"] == sys.argv[1]), None)
    if task is None: raise RuntimeError("Task not queued")
    context = json.loads(task["context_json"])
    entries = context.get("task_trust_assessments") or []
    decisions = sorted(entry["assessment"]["usage_policy"]["decision"] for entry in entries)
    if decisions != ["condition_not_met", "eligible", "unknown"]:
        raise AssertionError("Expected scoped positive/refuted/unknown checks")
    if not any(ev.get("locator_json") for entry in entries for ev in entry.get("evidences", [])):
        raise AssertionError("Located evidence missing from AgentArts context")
    print("task_trust_assessments=3")
    print("decisions=" + ",".join(decisions))
    print("context_version=" + context["context_version"])

if __name__ == "__main__":
    try: main()
    except Exception as exc:
        print("context_check_failed=" + type(exc).__name__ + ": " + str(exc)[:160])
        raise SystemExit(1)
