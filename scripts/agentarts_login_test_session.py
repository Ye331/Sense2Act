"""Log a dedicated cloud browser session into the local preview and seed analyst account.

Secrets are read from ignored local env files and never printed or stored in code.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from agentarts_browser_smoke import load_settings


def local_value(path: Path, name: str) -> str:
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        if line.strip().startswith(name + "="):
            value = line.split("=", 1)[1].strip()
            return value.strip('"\'')
    return ""


def main() -> None:
    if len(sys.argv) != 3 or sys.argv[2] not in {"gate", "app"}:
        raise RuntimeError("Usage: python scripts/agentarts_login_test_session.py <session-id> gate|app")
    root = Path.cwd()
    settings = load_settings(root / ".env.agentarts")
    password = local_value(root / ".env.preview-gate", "S2A_PREVIEW_PASSWORD")
    analyst_password = local_value(root / ".env", "SEED_ANALYST_PASSWORD")
    if not password or not analyst_password:
        raise RuntimeError("Local preview or analyst test password missing")
    os.environ["AGENTARTS_BROWSER_DATA_ENDPOINT"] = settings["AGENTARTS_BROWSER_DATA_ENDPOINT"]
    from agentarts.sdk.tools import Browser

    browser = Browser(region=settings["AGENTARTS_REGION"], auth_type="API_KEY", verify_ssl=False)
    browser.browser_name = settings["AGENTARTS_BROWSER_NAME"]
    browser.session_id = sys.argv[1]
    key = settings["HUAWEICLOUD_SDK_BROWSER_API_KEY"]
    if sys.argv[2] == "gate":
        browser.mouse_click(555, 275, api_key=key)
        browser.key_type(password, api_key=key)
        browser.mouse_click(650, 342, api_key=key)
        print("preview_gate_submitted=true", flush=True)
    else:
        browser.mouse_click(532, 425, api_key=key)
        browser.key_type(analyst_password, api_key=key)
        browser.mouse_click(868, 505, api_key=key)
        print("seed_analyst_login_submitted=true", flush=True)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print("login_step_failed=" + type(exc).__name__, file=sys.stderr)
        raise SystemExit(1)
