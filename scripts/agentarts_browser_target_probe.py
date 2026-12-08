"""Read-only cloud-browser probe of an HTTPS target before authenticated write tests."""

from __future__ import annotations

import json
import os
import sys
import uuid
from pathlib import Path
from urllib.parse import urlsplit

from agentarts_browser_smoke import load_settings


def main() -> int:
    if len(sys.argv) != 2:
        raise RuntimeError("Usage: python scripts/agentarts_browser_target_probe.py <https-url>")
    target = sys.argv[1]
    parsed = urlsplit(target)
    if parsed.scheme != "https" or not parsed.netloc:
        raise RuntimeError("Target must be a full HTTPS URL")
    settings = load_settings(Path.cwd() / ".env.agentarts")
    os.environ["AGENTARTS_BROWSER_DATA_ENDPOINT"] = settings["AGENTARTS_BROWSER_DATA_ENDPOINT"]
    from agentarts.sdk.tools import browser_session

    key = settings["HUAWEICLOUD_SDK_BROWSER_API_KEY"]
    session_name = "sense2act-target-" + uuid.uuid4().hex[:12]
    print("Starting read-only cloud-browser probe:", session_name)
    with browser_session(settings["AGENTARTS_REGION"], settings["AGENTARTS_BROWSER_NAME"],
                         session_name, api_key=key, verify_ssl=False) as browser:
        navigation = browser.navigate(url=target, api_key=key)
        if isinstance(navigation, dict) and navigation.get("result", {}).get("is_error"):
            raise RuntimeError("Cloud browser navigation reported an error")
        info = browser.get_page_info(api_key=key)
        visible = json.dumps(info, ensure_ascii=False, default=str).lower()
        if not visible or (isinstance(info, dict) and info.get("result", {}).get("is_error")):
            raise RuntimeError("Cloud browser page read failed")
        print("page_info_received=true")
        title = (info.get("result", {}).get("structured_content", {}).get("page_title", "")
                 if isinstance(info, dict) else "")
        print("page_title=" + str(title)[:200])
        print("identity_gate_visible=", any(term in visible for term in ("idp.ngrok.com", "sign in with github", "ngrok")), sep="")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print("Cloud-browser target probe failed:", type(exc).__name__, file=sys.stderr)
        raise SystemExit(1)
