"""Retry an existing seed-analyst execution with its exact previous authorization.

Only use after inspecting the prior failed browser attempt; no grant fields change.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from agentarts_login_test_session import local_value
from demo import Api


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python scripts/requeue_authorized_execution.py <task-id>")
    password = local_value(Path.cwd() / ".env", "SEED_ANALYST_PASSWORD")
    if not password:
        raise RuntimeError("Seed analyst password missing")
    api = Api("http://127.0.0.1:8080", "")
    api.token = api.call("POST", "/auth/token", {
        "email": "analyst@sense2act.local", "password": password,
    })["token"]
    task = api.call("GET", "/agent-executions/" + sys.argv[1])
    if task["status"] != "waiting_user":
        raise RuntimeError("Task is not awaiting retry authorization")
    grant = json.loads(task["authorization_json"])
    fields = ("title", "body", "completion_criteria", "assignee_id", "evidence_ids")
    payload = {name: grant[name] for name in fields}
    updated = api.call("POST", "/agent-executions/" + sys.argv[1] + "/authorize-work-item", payload)
    if updated["status"] != "queued":
        raise RuntimeError("Task was not queued")
    print("same_grant_requeued=true")
    print("task_id=" + sys.argv[1])


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print("requeue_failed=" + type(exc).__name__, file=sys.stderr)
        raise SystemExit(1)
