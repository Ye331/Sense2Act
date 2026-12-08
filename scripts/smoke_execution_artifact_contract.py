"""Exercise authorization and artifact readback with clearly marked test data.

This uses the API directly. It is not a cloud-browser execution acceptance test.
"""

from __future__ import annotations

import os
import sys
import uuid

import requests
from demo import Api

BASE = "http://127.0.0.1:8080"
REPORT_ID = "rep_01M9AYXEJF9W4N60X7Y3E4NSFX"
INVESTIGATION_ID = "inv_01M9AYKMB1Y2A7V4R9Q14T0WX8"


def main() -> None:
    api = Api(BASE, os.getenv("INTERNAL_API_KEY", "local-dev-internal-key"))
    api.token = api.call("POST", "/auth/token", {
        "email": "admin@sense2act.local",
        "password": os.getenv("SEED_ADMIN_PASSWORD", "admin123"),
    })["token"]
    me = api.call("GET", "/users/me")
    marker = uuid.uuid4().hex[:10]
    title = "CONTRACT TEST ONLY - new Nantong case " + marker
    body = "Verify the fourth chapter; this API test does not prove a browser action."
    criteria = "Read back the exact title, body, assignee, report and task ID."
    task = api.call("POST", "/agent-executions", {
        "report_id": REPORT_ID,
        "instruction": "CONTRACT TEST ONLY: create one follow-up item for missing procurement file",
        "idempotency_key": uuid.uuid4().hex,
    })
    task_id = task["id"]
    assert task["status"] == "waiting_user"
    grant = {"title": title, "body": body, "completion_criteria": criteria,
             "assignee_id": me["id"], "evidence_ids": []}
    authorized = api.call("POST", f"/agent-executions/{task_id}/authorize-work-item", grant)
    assert authorized["status"] == "queued"
    draft = {**grant, "investigation_id": INVESTIGATION_ID, "report_id": REPORT_ID,
             "execution_id": task_id, "idempotency_key": uuid.uuid4().hex}
    headers = {"Authorization": "Bearer " + api.token, "Content-Type": "application/json"}
    before_start = requests.post(BASE + "/api/v1/work-items", headers=headers, json=draft, timeout=15)
    assert before_start.status_code == 409, before_start.status_code
    started = api.call("POST", f"/internal/agent-executions/{task_id}/start", {}, internal=True)
    assert started["status"] == "running"
    mismatch = requests.post(BASE + "/api/v1/work-items", headers=headers,
                             json={**draft, "body": "changed", "idempotency_key": uuid.uuid4().hex}, timeout=15)
    assert mismatch.status_code == 409, mismatch.status_code
    saved = api.call("POST", "/work-items", draft)
    assert saved["execution_id"] == task_id
    readback = api.call("GET", "/work-items/" + saved["id"])
    assert all(readback[key] == draft[key] for key in
               ("title", "body", "completion_criteria", "assignee_id", "report_id", "investigation_id"))
    verified = api.call("POST", f"/internal/agent-executions/{task_id}/verify-work-item", {
        "work_item_id": saved["id"], "runtime_execution_id": "contract-smoke-not-cloud",
        "runtime_version": "contract-test",
    }, internal=True)
    assert verified["status"] == "succeeded" and verified["outcome"] == "artifact_created"
    artifacts = api.call("GET", f"/agent-executions/{task_id}/artifacts")
    assert len(artifacts) == 1 and artifacts[0]["business_record_id"] == saved["id"]
    print("authorization_and_artifact_contract_ok=true")
    print("test_task_id=" + task_id)
    print("test_work_item_id=" + saved["id"])


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
