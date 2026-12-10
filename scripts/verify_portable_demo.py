"""Read-only acceptance check for a started isolated portable demo."""
from __future__ import annotations

import json
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
settings = dict(line.split("=", 1) for line in (ROOT / ".env.portable").read_text(encoding="utf-8").splitlines()
                if line and not line.startswith("#") and "=" in line)
base = f"http://127.0.0.1:{settings['PORTABLE_API_PORT']}/api/v1"


def request(path: str, token: str = "", data: dict | None = None) -> tuple[dict | bytes, int]:
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(base + path, headers=headers,
                                 data=json.dumps(data).encode() if data is not None else None)
    with urllib.request.urlopen(req, timeout=15) as response:
        payload = response.read()
        return (json.loads(payload) if response.headers.get_content_type() == "application/json" else payload,
                response.status)


def main() -> None:
    auth, _ = request("/auth/token", data={"email": "analyst@sense2act.local",
                                               "password": settings["SEED_ANALYST_PASSWORD"]})
    token = auth["data"]["token"]
    cases = {
        "Apple": ("rep_01M9D85EYB42G3R8Y45RBB4BSF", "bdc_01M9DAEE3M2P87ZB9V16JGHKT5"),
        "Amazon": ("rep_01M9D8A1ZQAKC56HSK0JBS3T2R", "bdc_01M9D9Z0Q6R8KAMBHAVGTBK6NE"),
        "Nantong": ("rep_01M9B3R5A2Q9EZHHRPYRFPM0WW", "bdc_01M9DA31FKW649T46TNFEX32NV"),
    }
    listing, _ = request("/reports?page_size=100", token)
    assert {report for report, _ in cases.values()} <= {row["id"] for row in listing["data"]["items"]}
    results = {}
    for name, (report, document) in cases.items():
        detail, _ = request(f"/reports/{report}", token)
        saved, _ = request(f"/business-documents/{document}", token)
        markdown, status = request(f"/business-documents/{document}/export", token)
        media, _ = request(f"/reports/{report}/media-reviews", token)
        assert detail["data"]["id"] == report
        assert saved["data"]["document"]["body"].encode() in markdown and status == 200
        results[name] = {"report": True, "document_export": True, "media_reviews": len(media["data"])}
    evidence, _ = request("/evidences/ev_01M9D8815P74GWCACA7J40MCR4", token)
    snapshot, status = request("/evidences/ev_01M9D8815P74GWCACA7J40MCR4/snapshot", token)
    assert evidence["data"]["id"] and status == 200 and len(snapshot) > 0
    print(json.dumps({"cases": results, "evidence_snapshot_bytes": len(snapshot)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
