"""Temporary, cookie protected reverse proxy for the cloud-browser smoke test.

The ngrok endpoint must target this process, never the frontend container.
Secrets come from an ignored local env file and are not printed.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import html
import http.client
import os
import secrets
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit


PASSWORD = os.environ.get("S2A_PREVIEW_PASSWORD", "")
SIGNING_KEY = os.environ.get("S2A_PREVIEW_SIGNING_KEY", "").encode()
UPSTREAM_HOST = os.environ.get("S2A_PREVIEW_UPSTREAM_HOST", "frontend")
UPSTREAM_PORT = int(os.environ.get("S2A_PREVIEW_UPSTREAM_PORT", "80"))
COOKIE_NAME = "__Host-s2a-preview"
SESSION_SECONDS = 3600
MAX_BODY = 10 * 1024 * 1024
HOP_HEADERS = {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization",
               "te", "trailer", "transfer-encoding", "upgrade", "content-length"}


def cookie_value(now: int | None = None) -> str:
    expiry = (int(time.time()) if now is None else now) + SESSION_SECONDS
    payload = f"{expiry}.{secrets.token_urlsafe(16)}"
    signature = hmac.new(SIGNING_KEY, payload.encode(), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(payload.encode() + b"." + signature).decode().rstrip("=")


def valid_cookie(value: str, now: int | None = None) -> bool:
    try:
        raw = base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))
        if len(raw) < 34 or raw[-33:-32] != b".":
            return False
        payload, signature = raw[:-33], raw[-32:]
        expected = hmac.new(SIGNING_KEY, payload, hashlib.sha256).digest()
        expiry = int(payload.split(b".", 1)[0])
        current = int(time.time()) if now is None else now
        return expiry >= current and hmac.compare_digest(signature, expected)
    except (ValueError, TypeError):
        return False


class Gate(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def _send(self, status: int, body: bytes, content_type: str = "text/plain; charset=utf-8",
              headers: dict[str, str] | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _authenticated(self) -> bool:
        for part in self.headers.get("Cookie", "").split(";"):
            name, sep, value = part.strip().partition("=")
            if sep and name == COOKIE_NAME:
                return valid_cookie(value)
        return False

    def _login_page(self, error: str = "") -> None:
        message = f"<p role='alert'>{html.escape(error)}</p>" if error else ""
        page = ("<!doctype html><html lang='zh-CN'><meta charset='utf-8'>"
                "<meta name='viewport' content='width=device-width,initial-scale=1'>"
                "<title>Sense2Act 临时预览入口</title>"
                "<style>body{font:16px system-ui;max-width:28rem;margin:12vh auto;padding:1rem}"
                "input,button{box-sizing:border-box;width:100%;padding:.8rem;margin:.5rem 0}"
                "p[role=alert]{color:#a00}</style>"
                "<h1>Sense2Act 临时预览入口</h1><p>请输入本机生成的临时访问口令。</p>"
                + message + "<form method='post' action='/__gate/login'>"
                "<label for='password'>访问口令</label><input id='password' name='password' "
                "type='password' autocomplete='off' required><button>进入</button></form></html>")
        self._send(200, page.encode(), "text/html; charset=utf-8",
                   {"Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'"})

    def _login(self) -> None:
        length = self.headers.get("Content-Length", "")
        if not length.isdigit() or int(length) > 4096:
            self._send(400, b"Invalid login request")
            return
        form = parse_qs(self.rfile.read(int(length)).decode("utf-8", "replace"))
        supplied = form.get("password", [""])[0]
        if not hmac.compare_digest(supplied.encode(), PASSWORD.encode()):
            self._login_page("访问口令不正确")
            return
        self._send(303, b"", headers={
            "Location": "/",
            "Set-Cookie": f"{COOKIE_NAME}={cookie_value()}; Path=/; Max-Age={SESSION_SECONDS}; Secure; HttpOnly; SameSite=Lax",
        })

    def _proxy(self) -> None:
        raw_length = self.headers.get("Content-Length", "0")
        if not raw_length.isdigit() or int(raw_length) > MAX_BODY or self.headers.get("Transfer-Encoding"):
            self._send(413, b"Unsupported request body")
            return
        body = self.rfile.read(int(raw_length)) if int(raw_length) else None
        headers = {name: value for name, value in self.headers.items()
                   if name.lower() not in HOP_HEADERS | {"host", "cookie"}}
        app_cookies = [part.strip() for part in self.headers.get("Cookie", "").split(";")
                       if part.strip() and not part.strip().startswith(COOKIE_NAME + "=")]
        if app_cookies:
            headers["Cookie"] = "; ".join(app_cookies)
        headers["Host"] = UPSTREAM_HOST
        headers_sent = False
        try:
            conn = http.client.HTTPConnection(UPSTREAM_HOST, UPSTREAM_PORT, timeout=60)
            conn.request(self.command, self.path, body=body, headers=headers)
            response = conn.getresponse()
            self.send_response(response.status)
            for name, value in response.getheaders():
                if name.lower() not in HOP_HEADERS:
                    self.send_header(name, value)
            self.send_header("Connection", "close")
            self.end_headers()
            headers_sent = True
            if self.command != "HEAD":
                while chunk := response.read1(8192):
                    self.wfile.write(chunk)
                    self.wfile.flush()
            self.close_connection = True
            conn.close()
        except (OSError, http.client.HTTPException, TimeoutError):
            if not headers_sent:
                self._send(502, b"Preview upstream unavailable")
            self.close_connection = True

    def _handle(self) -> None:
        path = urlsplit(self.path).path
        if path == "/__gate/login" and self.command in {"GET", "HEAD"}:
            self._login_page()
        elif path == "/__gate/login" and self.command == "POST":
            self._login()
        elif not self._authenticated():
            if path.startswith("/api/") or self.command not in {"GET", "HEAD"}:
                self._send(401, b'{"error":"preview authentication required"}', "application/json")
            else:
                self._send(303, b"", headers={"Location": "/__gate/login"})
        else:
            self._proxy()

    do_GET = do_HEAD = do_POST = do_PUT = do_PATCH = do_DELETE = do_OPTIONS = _handle

    def log_message(self, format: str, *args: object) -> None:
        # Do not log request paths: OAuth callbacks and app links may carry secrets.
        pass


def main() -> None:
    if len(PASSWORD) < 24 or len(SIGNING_KEY) < 32:
        raise SystemExit("Preview gate requires a random password and signing key")
    server = ThreadingHTTPServer(("0.0.0.0", 8088), Gate)
    print("preview_gate_ready=true", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
