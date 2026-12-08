"""Submit one new-case instruction and verify that AgentArts sees its context.

This is planning only. It never marks the task complete or writes a work item.
"""

from __future__ import annotations

import json
import os
import sys
import uuid
from pathlib import Path

from agentarts_browser_smoke import load_settings
from demo import Api

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "agent"))
from sense2act.bridge.agentarts import AgentArtsConfig, AgentArtsRuntime  # noqa: E402

REPORT_ID = "rep_01M9AYXEJF9W4N60X7Y3E4NSFX"
INSTRUCTION = (
    "请为南通 GPU 服务器采购创建内部核查事项：先获取招标文件第四章，再逐项核对 GPU 配置、"
    "数量、投标资质和后续更正公告。不要把合同履行期限当成供货截止期限，不宣称我方已满足资质"
    "或已投标。请说明哪些结论尚未查实；目前只做计划，不调用工具。"
)


def main() -> None:
    settings = load_settings(ROOT / ".env.agentarts")
    api = Api("http://127.0.0.1:8080", os.getenv("INTERNAL_API_KEY", "local-dev-internal-key"))
    api.token = api.call("POST", "/auth/token", {
        "email": "admin@sense2act.local",
        "password": os.getenv("SEED_ADMIN_PASSWORD", "admin123"),
    })["token"]
    task = api.call("POST", "/agent-executions", {
        "report_id": REPORT_ID, "instruction": INSTRUCTION,
        "idempotency_key": uuid.uuid4().hex,
    })
    context = json.loads(task["context_json"])
    runtime = AgentArtsRuntime(AgentArtsConfig(
        settings["AGENTARTS_INVOCATION_URL"], settings["AGENTARTS_RUNTIME_API_KEY"],
        settings["AGENTARTS_RUNTIME_VERSION"],
    ))
    plan = runtime.invoke(session_id="sense2act-plan-" + uuid.uuid4().hex[:20],
                          instruction=INSTRUCTION, context=context)
    print("task_id=" + task["id"])
    print("task_status=" + task["status"])
    print("context_decision=" + str(context.get("decision")))
    print("context_version=" + context["context_version"])
    print("runtime_execution_id=" + str(plan["execution_id"]))
    print("model_plan_excerpt=" + plan["summary"][:1200])
    print("artifact_verified=" + str(plan["artifact_verified"]).lower())


if __name__ == "__main__":
    main()
