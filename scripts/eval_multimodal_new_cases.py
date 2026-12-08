"""Exercise success, rejected wrong adoption, and unknown on new WWDC25 video evidence.

The official HTML transcript supplies exact start times. No frame forensic tool is
connected; content authenticity must remain not_checked in every result.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "agent"))
from sense2act.bridge.execution_context import build_execution_context  # noqa: E402

SOURCE = ROOT / "agent/eval/bench_staging/apple_wwdc25_foundation_models/source.json"
OUTPUT = ROOT / "agent/eval/bench/apple_wwdc25_foundation_models/results.json"
INV = "inv_apple_wwdc25_case"
REPORT = "rep_apple_wwdc25_case"


def main() -> None:
    source = json.loads(SOURCE.read_text(encoding="utf-8"))
    snippets = {row["start_ms"]: row["text"] for row in source["segments"]}
    for start in (61000, 68000, 207000, 1198000):
        if start not in snippets:
            raise RuntimeError("Official transcript locator missing")
    fetched = source["fetched_at"]

    def evidence(identifier: str, start: int, end: int) -> dict:
        return {"id": identifier, "investigation_id": INV,
                "source_url": source["source_url"] + f"?time={start // 1000}",
                "source_role": "official_publisher_transcript", "lineage_root": "developer.apple.com",
                "locator": {"kind": "video", "start_ms": start, "end_ms": end,
                            "transcript_text": snippets[start], "method": source["locator_method"]},
                "retrieved_at": fetched}

    def check(claim: str, dimension: str, status: str, ev: str, scope: dict,
              use: str, action: str, reason: str) -> dict:
        return {"id": f"chk_{claim}_{dimension}", "claim_id": claim,
                "dimension": dimension, "status": status, "method": "official_timed_transcript_review",
                "reason": reason, "evidence_ids": [ev], "scope": scope,
                "intended_use": use, "action_type": action, "checked_at": fetched,
                "specialist_validated": False}

    historical = {"product": "Foundation Models framework", "time": "WWDC25",
                  "region": "not_specified", "account": "not_specified"}
    current = {"product": "Foundation Models framework", "time": "2026-12-08",
               "region": "unknown", "account": "specific_user_unknown"}
    cases = []
    positive_evidence = [evidence("ev_apple_on_device", 61000, 70000)]
    positive_claim = "claim_apple_historical_statement"
    positive_report = {"id": REPORT, "investigation_id": INV,
        "claims": [{"source_claim_id": positive_claim,
                    "text": "Apple 在 WWDC25 视频中介绍该框架使用设备端模型并可离线运行。",
                    "evidence_ids": ["ev_apple_on_device"]}]}
    positive_checks = [check(positive_claim, dim, "supported", "ev_apple_on_device",
                             historical, "历史功能对比", "internal_note", reason) for dim, reason in (
        ("factual_accuracy", "官方字幕在 61–70 秒明确给出设备端与离线表述；只核实发布者说法"),
        ("context_consistency", "限定为 WWDC25 历史介绍，不外推当前账号可用性"),
        ("source_reliability", "Apple Developer 为该视频原始发布者"),
        ("evidence_sufficiency", "对‘Apple 当时这样介绍’这一内部笔记用途，原始发布视频足够"))]
    positive_checks.append(check(positive_claim, "content_authenticity", "inconclusive",
                                 "ev_apple_on_device", historical, "历史功能对比", "internal_note",
                                 "仅做官方字幕定位，未接入视频专业鉴伪"))
    positive = build_execution_context(positive_report, positive_evidence,
        intended_use="历史功能对比", action_type="internal_note", scope=historical,
        checks=positive_checks, authorized_actions=("internal_note",))
    if positive["decision"] != "eligible":
        raise AssertionError("Historical publisher statement should support an internal note")
    if positive["claims"][0]["assessment"]["dimensions"]["content_authenticity"]["status"] != "not_checked":
        raise AssertionError("Unconnected forensic detection must remain not_checked")
    cases.append({"case": "historical_internal_note", "expected": "eligible", "actual": positive["decision"],
                  "context_version": positive["context_version"], "locator_ms": 61000})

    negative_evidence = [evidence("ev_apple_limitation", 207000, 213000)]
    negative_claim = "claim_apple_wrong_reasoning_claim"
    negative_report = {"id": REPORT, "investigation_id": INV,
        "claims": [{"source_claim_id": negative_claim,
                    "text": "Apple 称设备端模型适合世界知识和高级推理。",
                    "evidence_ids": ["ev_apple_limitation"]}]}
    negative = build_execution_context(negative_report, negative_evidence,
        intended_use="对外能力说明", action_type="public_claim", scope=historical,
        checks=[check(negative_claim, "factual_accuracy", "refuted", "ev_apple_limitation",
                      historical, "对外能力说明", "public_claim",
                      "官方字幕约 207 秒明确说不适合世界知识或高级推理")],
        authorized_actions=("public_claim",))
    if negative["decision"] != "condition_not_met":
        raise AssertionError("Contradicted capability claim must be rejected")
    cases.append({"case": "wrong_capability_adoption", "expected": "condition_not_met",
                  "actual": negative["decision"], "context_version": negative["context_version"],
                  "locator_ms": 207000})

    unknown_evidence = [evidence("ev_apple_availability", 1198000, 1215000)]
    unknown_claim = "claim_apple_current_availability"
    unknown_report = {"id": REPORT, "investigation_id": INV,
        "claims": [{"source_claim_id": unknown_claim,
                    "text": "该用户的当前设备与账号已可使用该框架。",
                    "evidence_ids": ["ev_apple_availability"]}]}
    unknown = build_execution_context(unknown_report, unknown_evidence,
        intended_use="安排当前接入", action_type="deployment_decision", scope=current,
        checks=[], authorized_actions=("deployment_decision",))
    if unknown["decision"] != "unknown":
        raise AssertionError("Historical transcript cannot establish current account availability")
    cases.append({"case": "current_account_availability", "expected": "unknown",
                  "actual": unknown["decision"], "context_version": unknown["context_version"],
                  "locator_ms": 1198000})

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps({"source_url": source["source_url"],
        "source_html_sha256": source["html_sha256"], "cases": cases}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8")
    for case in cases:
        print(case["case"] + "=" + case["actual"])
    print("professional_video_forensics=not_checked")


if __name__ == "__main__":
    main()
