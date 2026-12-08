"""Run inside sense2act_default with the ignored gate env file loaded."""

from __future__ import annotations

import http.client
import os
from urllib.parse import urlencode


def request(method: str, path: str, body: bytes | None = None,
            headers: dict[str, str] | None = None) -> tuple[int, dict[str, str], bytes]:
    conn = http.client.HTTPConnection("sense2act-p0-gate", 8088, timeout=15)
    conn.request(method, path, body=body, headers=headers or {})
    response = conn.getresponse()
    result = response.status, dict(response.getheaders()), response.read()
    conn.close()
    return result


def main() -> None:
    status, headers, _ = request("GET", "/")
    assert status == 303 and headers.get("Location") == "/__gate/login"
    status, _, body = request("GET", "/api/v1/users/me")
    assert status == 401 and b"preview authentication required" in body
    status, headers, _ = request("POST", "/__gate/login", b"password=wrong")
    assert status == 200 and "Set-Cookie" not in headers
    correct = urlencode({"password": os.environ["S2A_PREVIEW_PASSWORD"]}).encode()
    status, headers, _ = request("POST", "/__gate/login", correct,
                                  {"Content-Type": "application/x-www-form-urlencoded"})
    cookie = headers.get("Set-Cookie", "")
    assert status == 303 and "Secure" in cookie and "HttpOnly" in cookie
    cookie = cookie.split(";", 1)[0]
    status, _, body = request("GET", "/", headers={"Cookie": cookie})
    assert status == 200 and b"<html" in body.lower()
    status, _, body = request("GET", "/api/v1/users/me", headers={"Cookie": cookie})
    assert status == 401 and b"preview authentication required" not in body
    status, _, _ = request("GET", "/", headers={"Cookie": cookie + "tampered"})
    assert status == 303
    print("preview_gate_auth_and_proxy_ok=true")


if __name__ == "__main__":
    main()
