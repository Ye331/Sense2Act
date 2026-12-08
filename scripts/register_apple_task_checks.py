"""Register task-specific positive, refuted, and unknown claims from WWDC25.

Claims describe what the official video says, except the intentionally false
and current-account probes. The latter two are explicitly test assertions,
not statements adopted by the product. No forensic detector is connected.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from agentarts_login_test_session import local_value
from demo import Api
from register_apple_timed_evidence import evidence_id

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "agent/eval/bench_staging/apple_wwdc25_foundation_models/source.json"

def main() -> None:
    if len(sys.argv) != 3:
        raise RuntimeError("Usage: register_apple_task_checks.py <investigation-id> <report-id>")
    investigation_id, report_id = sys.argv[1:]
    source = json.loads(SOURCE.read_text(encoding="utf-8"))
    api = Api("http://127.0.0.1:8080", os.getenv("INTERNAL_API_KEY", "local-dev-internal-key"))
    suffix = investigation_id[-8:]
    historical = {"product": "Foundation Models framework", "time": "WWDC25",
                  "region": "not_specified", "account": "not_specified"}
    current = {"product": "Foundation Models framework", "time": "2026-12-09",
               "region": "unknown", "account": "specific_user_unknown"}
    cases = [
        ("historical", "Apple 在 WWDC25 视频中介绍 Foundation Models framework 使用设备端模型并可离线运行。",
         "历史功能对比", "internal_note", historical),
        ("wrong_reasoning", "Apple 在 WWDC25 称该设备端模型适合世界知识和高级推理。",
         "对外能力说明", "public_claim", historical),
        ("current_availability", "当前该用户的设备和账号已可使用 Foundation Models framework。",
         "安排当前接入", "deployment_decision", current),
    ]
    claim_ids = {}
    for label, text, use, action, scope in cases:
        claim_id = f"tcl_apple_{suffix}_{label}"
        api.call("POST", "/internal/trust/claims", {"id": claim_id, "report_id": report_id,
            "text": text, "intended_use": use, "action_type": action, "scope": scope}, internal=True)
        claim_ids[label] = claim_id

    def check(label: str, dimension: str, status: str, seconds: list[int], reason: str) -> None:
        _, _, use, action, scope = next(row for row in cases if row[0] == label)
        api.call("POST", "/internal/trust/checks", {
            "id": f"tch_apple_{suffix}_{label}_{dimension}", "report_id": report_id,
            "trust_claim_id": claim_ids[label], "dimension": dimension, "status": status,
            "method": "official_timed_transcript_review", "reason": reason,
            "evidence_ids": [evidence_id(investigation_id, second * 1000) for second in seconds],
            "intended_use": use, "action_type": action, "scope": scope,
            "checked_at": source["fetched_at"], "specialist_validated": False,
        }, internal=True)

    check("historical", "factual_accuracy", "supported", [61, 68],
          "官方带时间字幕支持‘Apple 当时这样介绍’，不等于当前实际可用。")
    check("historical", "context_consistency", "supported", [61, 68],
          "结论仅限 WWDC25 的历史发布内容，不外推设备、地区或账号。")
    check("historical", "source_reliability", "supported", [61],
          "developer.apple.com 为这段视频的原始发布页面；独立效果测试未进行。")
    check("historical", "evidence_sufficiency", "supported", [61, 68],
          "对内部记录发布者当时的表述已足够；对外效果承诺仍需测试。")
    check("historical", "content_authenticity", "inconclusive", [61],
          "未接入视频专业鉴伪；官方页面的字幕定位不能替代内容鉴伪。")
    check("wrong_reasoning", "factual_accuracy", "refuted", [207],
          "官方字幕明确说明该模型并非为世界知识或高级推理设计。")
    check("current_availability", "context_consistency", "inconclusive", [1198, 1209],
          "历史视频要求运行时检查可用性，未给出当前用户设备和账号的检查结果。")

    password = local_value(ROOT / ".env", "SEED_ANALYST_PASSWORD")
    api.token = api.call("POST", "/auth/token", {
        "email": "analyst@sense2act.local", "password": password,
    })["token"]
    expected = {"historical": "eligible", "wrong_reasoning": "condition_not_met",
                "current_availability": "unknown"}
    for label, _, use, action, scope in cases:
        assessed = api.call("POST", f"/reports/{report_id}/trust-assessment", {
            "intended_use": use, "action_type": action, "scope": scope,
        })
        decision = assessed["decision"]
        if decision != expected[label]:
            raise AssertionError(f"{label}: expected {expected[label]}, got {decision}")
        claim = assessed["claims"][claim_ids[label]]
        if claim["assessment"]["dimensions"]["content_authenticity"]["status"] != "not_checked":
            raise AssertionError("Unconnected video forensics was incorrectly marked checked")
        print(f"{label}={decision} located_evidence={len(assessed['evidences'])}")
    print("report_id=" + report_id)

if __name__ == "__main__":
    try: main()
    except Exception as exc:
        print("apple_task_checks_failed=" + type(exc).__name__ + ": " + str(exc)[:250])
        raise SystemExit(1)
