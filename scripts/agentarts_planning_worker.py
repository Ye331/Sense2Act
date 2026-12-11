"""AgentArts planning entry point; shared tool loop lives in agent package."""
import argparse
import sys

from agentarts_execution_worker import Api, ROOT, local_settings, session_lock
from agentarts_plan_runtime import invoke_json

sys.path.insert(0, str(ROOT / "agent"))
from sense2act.bridge.planning_core import PROMPT, projection, run_loop, run_task as core_run_task, validate_request


def run_task(api, task):
    return core_run_task(api, task, invoke_json)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    settings = local_settings(ROOT / ".env")
    api = Api("http://127.0.0.1:8080", settings["INTERNAL_API_KEY"])
    with session_lock("planning", ROOT / ".venv"):
        run_loop(api, invoke_json, once=args.once)


if __name__ == "__main__":
    main()
