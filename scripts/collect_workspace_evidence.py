"""Collect U0 candidate snapshots with explicit lineage and question coverage.

Fetching is not verification or ingestion. Original bytes are kept locally;
locators are exact text lines in the derived snapshot with its own digest.
"""
from __future__ import annotations

import hashlib
import json
import re
import urllib.request
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / ".venv/u0-evidence"
CANDIDATES = [
    ("apple-framework", "https://developer.apple.com/documentation/foundationmodels.md", "Apple", "first_party_documentation", ["model_version", "capability_limits", "trial_conditions"], "Living framework documentation; not a 2025 snapshot or device test."),
    ("apple-support", "https://support.apple.com/en-us/121115", "Apple", "first_party_support", ["trial_conditions"], "Current support page; do not backdate conditions to WWDC25."),
    ("apple-research", "https://machinelearning.apple.com/research/apple-foundation-models-tech-report-2025", "Apple", "first_party_research_abstract", ["model_version", "capability_limits"], "Research landing page only. Server and device results must remain separate; paper-level audit pending."),
    ("apple-bench", "https://github.com/rudrankriyam/FoundationModelsBench", "rudrankriyam/FoundationModelsBench", "external_methodology", ["external_observations"], "Methodology is not a measured result; hardware/build/results audit pending."),
    ("apple-availability", "https://developer.apple.com/documentation/foundationmodels/systemlanguagemodel/availability-swift.property.md", "Apple", "first_party_api_documentation", ["trial_conditions"], "API contract only; actual device availability has not been tested."),
    ("amazon-technology", "https://www.justwalkout.com/how-it-works", "Amazon", "first_party_product", ["technology_scope"], "Vendor description, not independent accuracy or live deployment verification."),
    ("amazon-location", "https://www.mspairport.com/airport/eat-shop-relax/estes-fly", "MSP Airport", "deployment_site_statement", ["deployment_scope"], "Site statement; commercial relationship with vendor, textual reuse unreviewed; not a live visit."),
]


class TextParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.hidden = 0
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style"}:
            self.hidden += 1
        if tag in {"p", "div", "h1", "h2", "h3", "li", "br"}:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in {"script", "style"}:
            self.hidden = max(0, self.hidden - 1)
        if tag in {"p", "div", "h1", "h2", "h3", "li"}:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def text_lines(raw, content_type):
    text = raw.decode("utf-8", "replace")
    if "html" in content_type:
        parser = TextParser()
        parser.feed(text)
        text = "".join(parser.parts)
    return [re.sub(r"\s+", " ", line).strip() for line in text.splitlines() if line.strip()]


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    if (OUT / "ingestion.json").exists():
        raise RuntimeError("This snapshot packet has been ingested; use a new version directory before refreshing")
    records = []
    for name, url, lineage, role, questions, limitation in CANDIDATES:
        row = dict(id=name, source_url=url, lineage_root=lineage, source_role=role,
                   questions=questions, limitations=[limitation], status="unfetched",
                   published_at=None, updated_at=None,
                   retrieved_at=datetime.now(timezone.utc).isoformat(), review_status="pending")
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "Sense2Act evidence collector/1.0"})
            with urllib.request.urlopen(request, timeout=30) as response:
                raw = response.read(4_000_001)
                if len(raw) > 4_000_000:
                    raise ValueError("Snapshot budget exceeded")
                row.update(http_status=response.status, resolved_url=response.url,
                           http_last_modified=response.headers.get("Last-Modified"))
                lines = text_lines(raw, response.headers.get("Content-Type", ""))
            if len(" ".join(lines)) < 100:
                raise ValueError("Insufficient readable text")
            derived = "\n".join(lines).encode("utf-8")
            (OUT / f"{name}.raw").write_bytes(raw)
            (OUT / f"{name}.txt").write_bytes(derived)
            row.update(status="fetched_not_verified", source_sha256=hashlib.sha256(raw).hexdigest(),
                       text_sha256=hashlib.sha256(derived).hexdigest(), line_count=len(lines),
                       locator_method="1-based lines in hashed derived text snapshot")
        except Exception as exc:
            row.update(status="fetch_failed", error_type=type(exc).__name__)
        records.append(row)
        print(name + ": " + row["status"], flush=True)
    (OUT / "manifest.json").write_text(json.dumps({"schema_version": "u0.sources.v1", "records": records},
                                                  ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
