"""Check whether the deployed low-code agent actually receives a non-query input."""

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
    marker = "S2A_CTX_" + uuid.uuid4().hex[:12].upper()
    result = runtime.invoke(
        session_id="sense2act-context-" + uuid.uuid4().hex[:20],
        instruction=("Read the test_marker field from the separate execution_context input. "
                     "Reply only with that exact marker. If unavailable, reply UNAVAILABLE."),
        context={"test_marker": marker},
    )
    print("context_visible=" + str(result["summary"].strip() == marker).lower())
    print("summary_excerpt=" + result["summary"].strip()[:100])


if __name__ == "__main__":
    main()
