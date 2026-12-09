"""Verify the temporary HTTPS gate without printing secrets or cookies."""

from __future__ import annotations

from pathlib import Path

import requests

from agentarts_browser_smoke import load_settings
from agentarts_execution_worker import local_settings


def main() -> None:
    root = load_settings(Path(".env.agentarts"))["SENSE2ACT_PUBLIC_BASE_URL"].rstrip("/")
    password = next(line.split("=", 1)[1] for line in Path(".env.preview-gate").read_text().splitlines()
                    if line.startswith("S2A_PREVIEW_PASSWORD="))
    client = requests.Session()
    client.headers["ngrok-skip-browser-warning"] = "1"
    blocked = client.get(root + "/", allow_redirects=False, timeout=20)
    assert blocked.status_code == 303 and blocked.headers.get("Location") == "/__gate/login"
    api_blocked = client.get(root + "/api/v1/users/me", allow_redirects=False, timeout=20)
    assert api_blocked.status_code == 401 and "preview authentication required" in api_blocked.text
    login = client.post(root + "/__gate/login", data={"password": password},
                        allow_redirects=False, timeout=20)
    assert login.status_code == 303 and "__Host-s2a-preview" in client.cookies
    frontend = client.get(root + "/", timeout=20)
    assert frontend.status_code == 200 and "<html" in frontend.text.lower()
    api = client.get(root + "/api/v1/users/me", timeout=20)
    assert api.status_code == 401 and "preview authentication required" not in api.text
    local=local_settings(Path('.env'))
    auth=client.post(root+'/api/v1/auth/token',json={'email':'analyst@sense2act.local','password':local['SEED_ANALYST_PASSWORD']},timeout=20)
    assert auth.status_code==200
    token=auth.json()['data']['token']
    for _ in range(2):
        current=client.get(root+'/api/v1/users/me',headers={'Authorization':'Bearer '+token},timeout=20)
        assert current.status_code==200 and current.json().get('code')==0
    print('public_application_login_and_reload_api_ok=true')
    print("public_gate_auth_and_same_origin_proxy_ok=true")


if __name__ == "__main__":
    main()
