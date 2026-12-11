"""Start the WWDC25 user-request investigation from the collected source document."""
from __future__ import annotations

from pathlib import Path
from agentarts_login_test_session import local_value
from demo import Api

ROOT = Path(__file__).resolve().parents[1]
SOURCE_URL = "https://developer.apple.com/videos/play/wwdc2025/286/"

def main() -> None:
    password = local_value(ROOT / ".env", "SEED_ANALYST_PASSWORD")
    if not password:
        raise RuntimeError("Seed analyst password missing")
    api = Api("http://127.0.0.1:8080", "")
    api.token = api.call("POST", "/auth/token", {
        "email": "analyst@sense2act.local", "password": password,
    })["token"]
    documents = api.call("GET", "/documents?keyword=WWDC25&page_size=100")["items"]
    document = next((row for row in documents if str(row.get("url") or "").rstrip("/") == SOURCE_URL.rstrip("/")), None)
    if document is None:
        raise RuntimeError("WWDC25 document not found; run register_apple_wwdc_case.py")
    result = api.call("POST", "/investigations", {
        "subject": "Apple Foundation Models framework",
        "question": "核对 WWDC25 官方视频中的设备端、离线和能力边界；区分 2025 年发布说法与当前设备账号可用性。",
        "domain": "竞品模型能力", "document_id": document["id"],
    })
    print("investigation_id=" + result["id"])
    print("origin=" + result["origin"])

if __name__ == "__main__":
    try: main()
    except Exception as exc:
        print("apple_investigation_start_failed=" + type(exc).__name__ + ": " + str(exc)[:200])
        raise SystemExit(1)
