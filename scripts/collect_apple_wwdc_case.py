"""Record short timestamped excerpts from Apple's official WWDC25 video page.

The video itself is not downloaded. The public page supplies transcript segments
with data-start seconds; this collector preserves their exact locator and hash.
"""

from __future__ import annotations

import hashlib
import html
import json
import re
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

URL = "https://developer.apple.com/videos/play/wwdc2025/286/"
OUTPUT = Path("agent/eval/bench_staging/apple_wwdc25_foundation_models/source.json")
TERMS = ("All of this runs on-device", "so all data going", "it can run offline",
         "availability property", "If it’s unavailable", "world knowledge or advanced reasoning")


def main() -> None:
    request = urllib.request.Request(URL, headers={"User-Agent": "Sense2Act evidence collector/1.0"})
    with urllib.request.urlopen(request, timeout=30) as response:
        raw = response.read()
        status = response.status
    if status != 200:
        raise RuntimeError("Official page unavailable")
    page = raw.decode("utf-8", "replace")
    rows = []
    for start, fragment in re.findall(r'<span data-start="([0-9.]+)">(.*?)</span>', page, re.S):
        sentence = html.unescape(re.sub(r"<[^>]+>", "", fragment)).strip()
        if any(term.casefold() in sentence.casefold() for term in TERMS):
            rows.append({"start_ms": round(float(start) * 1000), "text": sentence[:230]})
    if len(rows) < 3:
        raise RuntimeError("Official timestamped transcript was not found")
    result = {"case_id": "apple_wwdc25_foundation_models", "source_url": URL,
              "source_role": "official_publisher_transcript", "fetched_at": datetime.now(timezone.utc).isoformat(),
              "http_status": status, "html_sha256": hashlib.sha256(raw).hexdigest(),
              "locator_method": "official HTML span[data-start] transcript",
              "segments": rows}
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("official_transcript_segments=" + str(len(rows)))
    print("source_file=" + str(OUTPUT))
    print("html_sha256=" + result["html_sha256"])


if __name__ == "__main__":
    main()
