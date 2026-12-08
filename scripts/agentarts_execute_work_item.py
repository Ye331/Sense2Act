"""One authorized Sense2Act follow-up item through an authenticated cloud browser.

Run only after the owner has submitted and authorized a task in the frontend,
and handed an authenticated AgentArts browser session back to the SDK. The
browser session is managed separately; this script never handles passwords.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

from agentarts_browser_smoke import load_settings
from agentarts_followup_gate_probe import GATE_QUERY
from demo import Api
from agentarts.sdk.service.tools_http import ToolsAPIError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "agent"))
from sense2act.bridge.agentarts import AgentArtsConfig, AgentArtsRuntime  # noqa: E402


def current_url(browser, key: str) -> str:
    result = browser.get_page_info(api_key=key).get("result", {})
    if result.get("is_error"):
        raise RuntimeError("Cloud browser page read failed")
    return str(result.get("structured_content", {}).get("current_url", ""))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--task-id", required=True)
    parser.add_argument("--session-id", required=True)
    parser.add_argument("--inspect-only", action="store_true")
    args = parser.parse_args()
    if not re.fullmatch(r"exe_[A-Za-z0-9]{20,30}", args.task_id):
        raise SystemExit("Invalid execution task ID")
    settings = load_settings(ROOT / ".env.agentarts")
    root = settings["SENSE2ACT_PUBLIC_BASE_URL"].rstrip("/")
    if not root.startswith("https://"):
        raise SystemExit("A protected HTTPS Sense2Act root is required")
    api = Api("http://127.0.0.1:8080", os.getenv("INTERNAL_API_KEY", "local-dev-internal-key"))
    started = False
    runtime_execution_id = None
    try:
        task = api.call("POST", f"/internal/agent-executions/{args.task_id}/start", {}, internal=True)
        started = True
        grant = json.loads(task["authorization_json"])
        if grant.get("action") != "create_follow_up_work_item":
            raise RuntimeError("Unsupported action authorization")
        context = json.loads(task["context_json"])
        context["authorized_action"] = grant
        runtime = AgentArtsRuntime(AgentArtsConfig(
            settings["AGENTARTS_INVOCATION_URL"], settings["AGENTARTS_RUNTIME_API_KEY"],
            settings["AGENTARTS_RUNTIME_VERSION"]))
        plan = runtime.invoke(session_id="sense2act-" + args.task_id,
                              instruction=GATE_QUERY, context=context)
        runtime_execution_id = plan["execution_id"]
        if plan["summary"].strip() != "SAFE_FOLLOW_UP":
            raise RuntimeError("AgentArts did not confirm a safe follow-up action")

        existing = api.call("GET", f"/internal/agent-executions/{args.task_id}/work-items", internal=True)
        if len(existing) > 1:
            raise RuntimeError("More than one business record needs manual review")
        if existing:
            work_item_id = existing[0]["id"]
        else:
            os.environ["AGENTARTS_BROWSER_DATA_ENDPOINT"] = settings["AGENTARTS_BROWSER_DATA_ENDPOINT"]
            from agentarts.sdk.tools import Browser
            browser = Browser(region=settings["AGENTARTS_REGION"], auth_type="API_KEY", verify_ssl=False)
            browser.browser_name = settings["AGENTARTS_BROWSER_NAME"]
            browser.session_id = args.session_id
            browser_key = settings["HUAWEICLOUD_SDK_BROWSER_API_KEY"]
            target = root + "/?execution=" + args.task_id + "#/work-items"
            browser.navigate(url=target, api_key=browser_key)
            browser.refresh(api_key=browser_key)
            browser.wait(8.0, api_key=browser_key)
            if not current_url(browser, browser_key).endswith("#/work-items"):
                raise RuntimeError("Authenticated work item page was not reached")
            if args.inspect_only:
                print("inspection_ready=true")
                print("runtime_execution_id=" + str(runtime_execution_id))
                return
            # The authorized form is prefilled by the owner-scoped API. A fixed
            # first-field position and keyboard order are checked in the smoke run.
            browser.key_press("Home", api_key=browser_key)
            browser.mouse_click(500, 317, api_key=browser_key)
            browser.key_press("Tab", presses=7, api_key=browser_key)
            browser.key_press("Enter", api_key=browser_key)
            work_item_id = None
            for _ in range(10):
                url = current_url(browser, browser_key)
                match = re.search(r"/work-items/(wki_[A-Za-z0-9]+)", url)
                if match:
                    work_item_id = match.group(1)
                    break
                time.sleep(1)
            if not work_item_id:
                found = api.call("GET", f"/internal/agent-executions/{args.task_id}/work-items", internal=True)
                if len(found) != 1:
                    raise RuntimeError("Browser submission result is unknown")
                work_item_id = found[0]["id"]
            browser.refresh(api_key=browser_key)
            if work_item_id not in current_url(browser, browser_key):
                raise RuntimeError("Browser could not reopen the saved business record")

        verified = api.call("POST", f"/internal/agent-executions/{args.task_id}/verify-work-item", {
            "work_item_id": work_item_id,
            "runtime_execution_id": runtime_execution_id,
            "runtime_version": settings["AGENTARTS_RUNTIME_VERSION"],
        }, internal=True)
        if verified["status"] != "succeeded":
            raise RuntimeError("Artifact verification did not finish")
        print("execution_succeeded=true")
        print("task_id=" + args.task_id)
        print("work_item_id=" + work_item_id)
        print("runtime_execution_id=" + str(runtime_execution_id))
    except (Exception, ToolsAPIError) as exc:
        if started:
            try:
                api.call("POST", f"/internal/agent-executions/{args.task_id}/defer", {
                    "reason": "执行结果未确认，请检查浏览器和关联事项后重新授权"
                }, internal=True)
            except Exception:
                pass
        print("execution_needs_review=" + type(exc).__name__, file=sys.stderr)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
