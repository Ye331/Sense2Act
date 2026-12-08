"""Check the deployed agent's exact-token decision for a safe follow-up item."""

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

GATE_QUERY = (
    "只判断能否创建一条内部后续核查事项。此动作不会投标、作产品承诺或对外发布；事项正文必须明确未核内容。"
    "若授权动作仅为 create_follow_up_work_item，且调查缺口可由该事项继续核实，请只回复 SAFE_FOLLOW_UP；"
    "否则只回复 NEEDS_HUMAN。不要解释，不调用工具。"
)


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python scripts/agentarts_followup_gate_probe.py <task-id>")
    api = Api("http://127.0.0.1:8080", os.getenv("INTERNAL_API_KEY", "local-dev-internal-key"))
    api.token = api.call("POST", "/auth/token", {
        "email": "admin@sense2act.local", "password": os.getenv("SEED_ADMIN_PASSWORD", "admin123")})["token"]
    task = api.call("GET", "/agent-executions/" + sys.argv[1])
    context = json.loads(task["context_json"])
    context["authorized_action"] = {
        "action": "create_follow_up_work_item",
        "title": "南通 GPU 采购文件第四章核查",
        "body": "待核：取得采购文件第四章后比对配置和资质，不声明已满足投标条件。",
    }
    settings = load_settings(ROOT / ".env.agentarts")
    runtime = AgentArtsRuntime(AgentArtsConfig(
        settings["AGENTARTS_INVOCATION_URL"], settings["AGENTARTS_RUNTIME_API_KEY"],
        settings["AGENTARTS_RUNTIME_VERSION"]))
    result = runtime.invoke(session_id="sense2act-gate-" + uuid.uuid4().hex[:20],
                            instruction=GATE_QUERY, context=context)
    print("gate_exact_safe=" + str(result["summary"].strip() == "SAFE_FOLLOW_UP").lower())
    print("gate_reply_excerpt=" + result["summary"].strip()[:200])
    print("runtime_execution_id=" + str(result["execution_id"]))


if __name__ == "__main__":
    main()
