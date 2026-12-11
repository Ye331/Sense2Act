"""Start the third real user-request case from the collected Amazon article."""
from __future__ import annotations

from pathlib import Path
from agentarts_login_test_session import local_value
from demo import Api

ROOT = Path(__file__).resolve().parents[1]
SOURCE_URL = "https://www.aboutamazon.com/news/company-news/amazon-fresh-go-stores-closing-expanding-whole-foods"

def main() -> None:
    password = local_value(ROOT / ".env", "SEED_ANALYST_PASSWORD")
    api = Api("http://127.0.0.1:8080", "")
    api.token = api.call("POST", "/auth/token", {
        "email": "analyst@sense2act.local", "password": password,
    })["token"]
    documents = api.call("GET", "/documents?keyword=Amazon&page_size=100")["items"]
    document = next((row for row in documents if str(row.get("url") or "").rstrip("/") == SOURCE_URL), None)
    if document is None: raise RuntimeError("Amazon official document not found")
    result = api.call("POST", "/investigations", {
        "subject": "Amazon Go / Fresh 与 Just Walk Out",
        "question": "关闭 Amazon Go 与 Fresh 自营实体店是否意味着 Just Walk Out 整体停止提供？区分自营门店、线上 Fresh 与第三方场所，并标明这份 2026 年公告对当前状态的时效边界。",
        "domain": "竞品业务动态", "document_id": document["id"],
    })
    print("investigation_id=" + result["id"])
    print("origin=" + result["origin"])

if __name__ == "__main__":
    try: main()
    except Exception as exc:
        print("amazon_investigation_start_failed=" + type(exc).__name__ + ": " + str(exc)[:160])
        raise SystemExit(1)
