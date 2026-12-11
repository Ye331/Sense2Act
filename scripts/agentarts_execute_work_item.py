"""One authorized Sense2Act follow-up item through an authenticated cloud browser.

Run only after the owner has submitted and authorized a task in the frontend,
and handed an authenticated AgentArts browser session back to the SDK. The
browser session is managed separately; this script never handles passwords.
"""

from __future__ import annotations

import argparse
import base64
from io import BytesIO
import json
import os
import re
import sys
import time
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from PIL import Image

from agentarts_browser_smoke import load_settings
from agentarts_followup_gate_probe import GATE_QUERY
from demo import Api
from agentarts.sdk.service.tools_http import ToolsAPIError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "agent"))
from sense2act.bridge.agentarts import AgentArtsConfig, AgentArtsRuntime  # noqa: E402


def execution_context(context: dict, grant: dict) -> dict:
    """Use the confirmed task assessment for the final gate, without report duplication."""
    if 'task_verification' in context:
        required=('task_plan','task_verification','approved_draft','original_decision')
        if any(key not in context for key in required):
            raise RuntimeError('Incomplete confirmed task context')
        context={key:context[key] for key in required}
    return {**context,'authorized_action':grant}


def current_url(browser, key: str) -> str:
    result = browser.get_page_info(api_key=key).get("result", {})
    if result.get("is_error"):
        raise RuntimeError("Cloud browser page read failed")
    return str(result.get("structured_content", {}).get("current_url", ""))


def at_authorized_form(actual: str, target: str) -> bool:
    current, expected = urlsplit(actual), urlsplit(target)
    return ((current.scheme, current.netloc, current.path) ==
            (expected.scheme, expected.netloc, expected.path)
            and current.fragment == "/work-items"
            and parse_qs(current.query).get("execution") == parse_qs(expected.query).get("execution"))


def save_button_center(browser, key: str, *, minimum_blue=60, minimum_rows=20, document_mode=False) -> tuple[int, int] | None:
    """Find the single blue Save button in the 1280x720 authorized form.

    A visual locator fails closed when login pages, layout changes, or an
    unexpected blue control occupy this region. The server still verifies every
    saved field against the exact user grant after browser readback.
    """
    for attempt in range(2):
        try:
            response = browser.screenshot(format="jpeg", quality=45, api_key=key)
            break
        except ToolsAPIError:
            if attempt:
                raise
            time.sleep(1)
    result = response.get("result", {})
    if result.get("is_error"):
        raise RuntimeError("Cloud browser screenshot failed")
    block = next((item for item in result.get("content", [])
                  if item.get("type") == "image" and item.get("data")), None)
    if block is None:
        raise RuntimeError("Cloud browser screenshot has no image")
    image = Image.open(BytesIO(base64.b64decode(block["data"], validate=True))).convert("RGB")
    if image.size != (1280, 720):
        raise RuntimeError("Unexpected cloud browser viewport")
    bands: list[int] = []
    for y in range(200, 650):
        blue = 0
        for x in range(285, 375):
            red, green, channel_blue = image.getpixel((x, y))
            if red < 85 and 65 < green < 170 and 90 < channel_blue < 210 and channel_blue > red + 45:
                blue += 1
        if blue > minimum_blue:
            bands.append(y)
    if document_mode:
        groups=[]
        for y in bands:
            if not groups or y-groups[-1][-1]>3:groups.append([])
            groups[-1].append(y)
        candidates=[group for group in groups if len(group)>=20 and 28<=group[-1]-group[0]<=60]
        if len(candidates)!=1:return None
        bands=candidates[0]
    if len(bands) < minimum_rows or bands[-1] - bands[0] > 70:
        return None
    return (330, (bands[0] + bands[-1]) // 2)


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
    stage = "start"
    defer_reason = "执行结果未确认，请检查浏览器和关联事项后重新授权"
    try:
        task = api.call("POST", f"/internal/agent-executions/{args.task_id}/start", {}, internal=True)
        started = True
        grant = json.loads(task["authorization_json"])
        if grant.get("action") == "create_business_document":
            stage = "document_execution"
            defer_reason = "说明文档执行尚未确认；请核对已有文档与授权，重新确认同一版本后再执行。"
            from agentarts_execute_document import execute_document
            execute_document(api,task,grant,settings,args.session_id,args.inspect_only)
            return
        if grant.get("action") != "create_follow_up_work_item":
            raise RuntimeError("Unsupported action authorization")
        context = execution_context(json.loads(task["context_json"]),grant)
        runtime = AgentArtsRuntime(AgentArtsConfig(
            settings["AGENTARTS_INVOCATION_URL"], settings["AGENTARTS_RUNTIME_API_KEY"],
            settings["AGENTARTS_RUNTIME_VERSION"]))
        stage = "agentarts_plan"
        defer_reason = "执行前模型检查未完成，尚未开始网页操作。请查看记录并重新确认草稿。"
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
            defer_reason = "执行结果未确认，请检查浏览器和关联事项后重新授权"
            os.environ["AGENTARTS_BROWSER_DATA_ENDPOINT"] = settings["AGENTARTS_BROWSER_DATA_ENDPOINT"]
            from agentarts.sdk.tools import Browser
            browser = Browser(region=settings["AGENTARTS_REGION"], auth_type="API_KEY", verify_ssl=False)
            browser.browser_name = settings["AGENTARTS_BROWSER_NAME"]
            browser.session_id = args.session_id
            browser_key = settings["HUAWEICLOUD_SDK_BROWSER_API_KEY"]
            browser.release_control(api_key=browser_key)
            target = root + "/?execution=" + args.task_id + "#/work-items"
            stage = "browser_navigation"
            browser.navigate(url=target, api_key=browser_key)
            browser.wait(8.0, api_key=browser_key)
            if not at_authorized_form(current_url(browser, browser_key), target):
                defer_reason = "云浏览器未到达已授权事项页；请检查预览入口或应用登录，当前未确认产物"
                raise RuntimeError("Authenticated work item page was not reached")
            if args.inspect_only:
                print("inspection_ready=true")
                print("runtime_execution_id=" + str(runtime_execution_id))
                return
            # The owner-scoped form is prefilled. Scroll to the action, locate
            # its visible blue control, then independently read the saved row.
            button = save_button_center(browser, browser_key)
            # After refresh the browser may still focus an input. PageDown would
            # scroll that input instead of the document until focus is cleared.
            browser.mouse_click(1000, 200, api_key=browser_key)
            for _ in range(6):
                if button is not None:
                    break
                browser.key_press("PageDown", presses=1, api_key=browser_key)
                browser.wait(2.0, api_key=browser_key)
                button = save_button_center(browser, browser_key)
                if button is not None:
                    break
            if button is None:
                browser.wait(2.0, api_key=browser_key)
                button = save_button_center(browser, browser_key)
            if button is None:
                raise RuntimeError("Authorized Save button not visible; login or layout needs review")
            stage = "browser_submit"
            work_item_id = None
            for attempt in range(3):
                print("save_button=" + str(button) + " attempt=" + str(attempt + 1), flush=True)
                browser.mouse_click(*button, api_key=browser_key)
                for _ in range(5):
                    url = current_url(browser, browser_key)
                    match = re.search(r"/work-items/(wki_[A-Za-z0-9]+)", url)
                    if match:
                        work_item_id = match.group(1)
                        break
                    time.sleep(1)
                if work_item_id:
                    break
                found = api.call("GET", f"/internal/agent-executions/{args.task_id}/work-items", internal=True)
                if len(found) == 1:
                    work_item_id = found[0]["id"]
                    break
                if len(found) > 1:
                    raise RuntimeError("Browser created multiple records; manual review required")
                browser.wait(1.0, api_key=browser_key)
                button = save_button_center(browser, browser_key)
                if button is None:
                    raise RuntimeError("Save button disappeared without a verified record")
            if not work_item_id:
                raise RuntimeError("Browser submission result is unknown")
            stage = "browser_readback"
            browser.refresh(api_key=browser_key)
            if work_item_id not in current_url(browser, browser_key):
                raise RuntimeError("Browser could not reopen the saved business record")

        stage = "server_verification"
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
                    "reason": defer_reason
                }, internal=True)
            except Exception:
                pass
        print("execution_needs_review=" + type(exc).__name__ + " stage=" + stage, file=sys.stderr)
        if isinstance(exc,RuntimeError) and str(exc).startswith(('POST /internal/agent-executions/','Document execution gate','Authorized document','Document save result','Multiple documents')):
            print('execution_validation='+str(exc)[:300],file=sys.stderr)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
