"""Capture a screenshot from an existing AgentArts browser session to .venv."""

from __future__ import annotations

import base64
import os
import sys
import time
from pathlib import Path

from agentarts_browser_smoke import load_settings


def main() -> None:
    if len(sys.argv) != 2:
        raise RuntimeError("Usage: python scripts/agentarts_browser_capture.py <session-id>")
    settings = load_settings(Path.cwd() / ".env.agentarts")
    os.environ["AGENTARTS_BROWSER_DATA_ENDPOINT"] = settings["AGENTARTS_BROWSER_DATA_ENDPOINT"]
    from agentarts.sdk.tools import Browser
    from agentarts.sdk.service.tools_http import ToolsAPIError

    browser = Browser(region=settings["AGENTARTS_REGION"], auth_type="API_KEY", verify_ssl=False)
    browser.browser_name = settings["AGENTARTS_BROWSER_NAME"]
    browser.session_id = sys.argv[1]
    for attempt in range(2):
        try:
            response = browser.screenshot(format="jpeg", quality=45,
                                          api_key=settings["HUAWEICLOUD_SDK_BROWSER_API_KEY"])
            break
        except ToolsAPIError as exc:
            if attempt:
                raise RuntimeError("Cloud browser screenshot timed out twice") from exc
            time.sleep(1)
    result = response.get("result", {})
    if result.get("is_error"):
        raise RuntimeError("Cloud browser screenshot failed")
    for block in result.get("content", []):
        if block.get("type") == "image" and block.get("data"):
            target = Path.cwd() / ".venv" / "sense2act-browser-current.jpg"
            target.write_bytes(base64.b64decode(block["data"], validate=True))
            print("screenshot_saved=" + str(target))
            return
    print("screenshot_content_types=" + ",".join(str(block.get("type")) for block in result.get("content", [])))
    print("structured_content_keys=" + ",".join(result.get("structured_content", {}).keys()))
    raise RuntimeError("Screenshot result did not include image bytes")


if __name__ == "__main__":
    main()
