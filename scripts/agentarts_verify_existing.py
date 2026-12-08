"""Verify a cloud-browser-created business record against its locked grant."""

from __future__ import annotations

import argparse
import os
from pathlib import Path

from agentarts_browser_smoke import load_settings
from demo import Api


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--task-id", required=True)
    parser.add_argument("--work-item-id", required=True)
    parser.add_argument("--runtime-execution-id", required=True)
    args = parser.parse_args()
    version = load_settings(Path.cwd() / ".env.agentarts")["AGENTARTS_RUNTIME_VERSION"]
    api = Api("http://127.0.0.1:8080", os.getenv("INTERNAL_API_KEY", "local-dev-internal-key"))
    matches = api.call("GET", f"/internal/agent-executions/{args.task_id}/work-items", internal=True)
    if len(matches) != 1 or matches[0]["id"] != args.work_item_id:
        raise RuntimeError("Exactly one linked browser-created item is required")
    verified = api.call("POST", f"/internal/agent-executions/{args.task_id}/verify-work-item", {
        "work_item_id": args.work_item_id,
        "runtime_execution_id": args.runtime_execution_id,
        "runtime_version": version,
    }, internal=True)
    if verified["status"] != "succeeded":
        raise RuntimeError("Artifact verification did not succeed")
    print("execution_succeeded=true")
    print("task_id=" + args.task_id)
    print("work_item_id=" + args.work_item_id)


if __name__ == "__main__":
    main()
