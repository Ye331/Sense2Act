"""Capture short passages and hash from Amazon's dated store strategy update."""
from __future__ import annotations

import hashlib
import json
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from bs4 import BeautifulSoup

URL = "https://www.aboutamazon.com/news/company-news/amazon-fresh-go-stores-closing-expanding-whole-foods"
OUTPUT = Path("agent/eval/bench_staging/amazon_fresh_go_2026/source.json")
NEEDLES = ("close our Amazon Go",
           "continue to shop Amazon Fresh online",
           "Just Walk Out technology")


def main() -> None:
    request = urllib.request.Request(URL, headers={"User-Agent": "Sense2Act evidence collector/1.0"})
    with urllib.request.urlopen(request, timeout=30) as response:
        raw = response.read()
        if response.status != 200: raise RuntimeError("Amazon official page unavailable")
    soup = BeautifulSoup(raw, "html.parser")
    page_text = soup.get_text(" ", strip=True)
    rows = []
    for needle in NEEDLES:
        pos = page_text.casefold().find(needle.casefold())
        if pos < 0: raise RuntimeError("Expected official passage missing: " + needle)
        text = page_text[max(0, pos - 60):pos + 220]
        rows.append({"anchor": needle, "text": text,
                     "locator": {"kind": "web", "selector": "text:" + needle}})
    result = {"case_id": "amazon_fresh_go_2026", "source_url": URL,
              "source_role": "company_original_statement", "published_date": "2026-01-27",
              "page_updated_date": "2026-05-12", "retrieved_at": datetime.now(timezone.utc).isoformat(),
              "http_status": 200, "html_sha256": hashlib.sha256(raw).hexdigest(),
              "passages": rows}
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("official_passages=" + str(len(rows)))
    print("source_file=" + str(OUTPUT))
    print("html_sha256=" + result["html_sha256"])


if __name__ == "__main__":
    main()
