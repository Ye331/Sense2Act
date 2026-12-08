"""Read-only AgentArts cloud-browser smoke test against example.com.

Run from the repository root after installing agentarts-sdk. Credentials are
loaded from the ignored .env.agentarts file and are never printed.
"""

from __future__ import annotations

import json
import os
import sys
import uuid
from pathlib import Path


def load_settings(path: Path) -> dict[str, str]:
    if not path.is_file():
        raise RuntimeError(f"Missing local configuration file: {path.name}")
    settings: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        settings[key.strip()] = value
    required = (
        "AGENTARTS_REGION",
        "AGENTARTS_BROWSER_NAME",
        "AGENTARTS_BROWSER_DATA_ENDPOINT",
        "HUAWEICLOUD_SDK_BROWSER_API_KEY",
    )
    missing = [key for key in required if not settings.get(key)]
    if missing:
        raise RuntimeError("Missing .env.agentarts fields: " + ", ".join(missing))
    return settings


def main() -> int:
    settings = load_settings(Path.cwd() / ".env.agentarts")
    os.environ["AGENTARTS_BROWSER_DATA_ENDPOINT"] = settings[
        "AGENTARTS_BROWSER_DATA_ENDPOINT"
    ]
    try:
        from agentarts.sdk.tools import browser_session
    except ImportError as exc:
        raise RuntimeError("Install the AgentArts SDK first: python -m pip install agentarts-sdk") from exc

    key = settings["HUAWEICLOUD_SDK_BROWSER_API_KEY"]
    session_name = "sense2act-smoke-" + uuid.uuid4().hex[:12]
    print("Starting cloud-browser session:", session_name)
    with browser_session(
        settings["AGENTARTS_REGION"],
        settings["AGENTARTS_BROWSER_NAME"],
        session_name,
        api_key=key,
        verify_ssl=False,
    ) as browser:
        browser.navigate(url="https://example.com", api_key=key)
        page = browser.get_page_info(api_key=key)
        visible = json.dumps(page, ensure_ascii=False, default=str)
        print("Page info:", visible[:1500])
        if "Example Domain" not in visible:
            raise RuntimeError("Page content did not confirm Example Domain")
        screenshot = browser.screenshot(api_key=key)
        if not isinstance(screenshot, dict) or screenshot.get("result", {}).get("is_error"):
            raise RuntimeError("Screenshot operation did not report success")
        print("Screenshot captured: yes (not printed or saved)")
    print("Cloud-browser navigation, page read, and screenshot passed")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except RuntimeError as exc:
        print(f"Cloud-browser smoke failed: {exc}", file=sys.stderr)
        raise SystemExit(1)
    except Exception as exc:
        print(f"Cloud-browser SDK failed ({type(exc).__name__}); inspect the browser session in AgentArts", file=sys.stderr)
        raise SystemExit(1)
