"""Live published-runtime check; validates terminal SSE instead of HTTP 200 alone."""

from __future__ import annotations

import sys
import uuid
from pathlib import Path

from agentarts_browser_smoke import load_settings

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "agent"))
from sense2act.bridge.agentarts import AgentArtsConfig, AgentArtsRuntime  # noqa: E402


def main() -> None:
    settings = load_settings(ROOT / ".env.agentarts")
    runtime = AgentArtsRuntime(AgentArtsConfig(
        settings["AGENTARTS_INVOCATION_URL"],
        settings["AGENTARTS_RUNTIME_API_KEY"],
        settings["AGENTARTS_RUNTIME_VERSION"],
    ))
    session_id = "sense2act-p1-" + uuid.uuid4().hex[:20]
    result = runtime.invoke(
        session_id=session_id,
        instruction="Reply exactly: AgentArts invocation OK. Do not call external tools.",
        context={"schema_version": "execution_context.v1", "claims": []},
    )
    print("runtime_terminal_summary_received=true")
    print("session_id=" + session_id)
    print("execution_id=" + str(result["execution_id"]))
    print("summary=" + result["summary"][:200])
    print("artifact_verified=" + str(result["artifact_verified"]).lower())


if __name__ == "__main__":
    main()
