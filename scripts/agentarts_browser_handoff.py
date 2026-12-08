"""Keep one AgentArts browser session open for human login, then SDK actions.

Commands are JSON lines on stdin. Never type credentials into this process;
complete identity and application login in the AgentArts live session instead.
"""

from __future__ import annotations

import json
import os
import sys
import uuid
from pathlib import Path
from urllib.parse import urlsplit

from agentarts_browser_smoke import load_settings


def main() -> int:
    if len(sys.argv) != 2 or urlsplit(sys.argv[1]).scheme != "https":
        raise RuntimeError("Usage: python scripts/agentarts_browser_handoff.py <https-root>")
    root = sys.argv[1].rstrip("/")
    settings = load_settings(Path.cwd() / ".env.agentarts")
    os.environ["AGENTARTS_BROWSER_DATA_ENDPOINT"] = settings["AGENTARTS_BROWSER_DATA_ENDPOINT"]
    from agentarts.sdk.tools import Browser
    from agentarts.sdk.service.tools_http import ToolsAPIError

    key = settings["HUAWEICLOUD_SDK_BROWSER_API_KEY"]
    browser = Browser(region=settings["AGENTARTS_REGION"], auth_type="API_KEY", verify_ssl=False)
    name = "sense2act-p0-" + uuid.uuid4().hex[:12]
    started = False
    try:
        metadata = browser.start_session(browser_name=settings["AGENTARTS_BROWSER_NAME"],
                                         session_name=name, session_timeout=3600, api_key=key)
        started = True
        browser.navigate(url=root, api_key=key)
        print("session_name=" + name, flush=True)
        print("session_id=" + str(metadata.get("session_id", "")), flush=True)
        print("ready_for_human_login=true", flush=True)
        for line in sys.stdin:
            try:
                command = json.loads(line)
                op = command.get("op")
                if op == "stop":
                    break
                if op == "release":
                    browser.release_control(api_key=key)
                elif op == "info":
                    info = browser.get_page_info(api_key=key)
                    print("page_info=" + json.dumps(info, ensure_ascii=False, default=str)[:7000], flush=True)
                    continue
                elif op == "navigate":
                    target = command["url"]
                    if urlsplit(target).netloc != urlsplit(root).netloc:
                        raise ValueError("Navigation outside the approved target is disabled")
                    browser.navigate(url=target, api_key=key)
                elif op == "click":
                    browser.mouse_click(int(command["x"]), int(command["y"]), api_key=key)
                elif op == "type":
                    browser.key_type(str(command["text"]), api_key=key)
                elif op == "key":
                    browser.key_press(str(command["key"]), presses=int(command.get("presses", 1)), api_key=key)
                elif op == "refresh":
                    browser.refresh(api_key=key)
                elif op == "scroll":
                    browser.mouse_scroll(int(command["x"]), int(command["y"]), 0,
                                         int(command["delta_y"]), api_key=key)
                else:
                    raise ValueError("Unknown operation")
                print("ok=" + str(op), flush=True)
            except (Exception, ToolsAPIError) as exc:
                print("operation_error=" + type(exc).__name__, flush=True)
    finally:
        if started:
            try:
                browser.stop_session(api_key=key)
                print("session_stopped=true", flush=True)
            except (Exception, ToolsAPIError) as exc:
                print("session_stop_error=" + type(exc).__name__, flush=True)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print("handoff_failed=" + type(exc).__name__, file=sys.stderr)
        raise SystemExit(1)
