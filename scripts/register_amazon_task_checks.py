"""Task-specific trust checks for Amazon's dated store strategy article."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from agentarts_login_test_session import local_value
from demo import Api

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "agent/eval/bench_staging/amazon_fresh_go_2026/source.json"

def main() -> None:
    if len(sys.argv) != 3:
        raise RuntimeError("Usage: register_amazon_task_checks.py <investigation-id> <report-id>")
    investigation_id, report_id = sys.argv[1:]
    source = json.loads(SOURCE.read_text(encoding="utf-8"))
    api = Api("http://127.0.0.1:8080", os.getenv("INTERNAL_API_KEY", "local-dev-internal-key"))
    suffix = investigation_id[-8:]
    evidence_ids = []
    for index, row in enumerate(source["passages"]):
        identifier = f"tev_amazon_{suffix}_{index}"
        api.call("POST", "/internal/trust/evidences", {
            "id": identifier, "investigation_id": investigation_id,
            "source_url": source["source_url"], "source_role": source["source_role"],
            "lineage_root": "aboutamazon.com", "locator": row["locator"],
            "excerpt": row["text"], "source_sha256": source["html_sha256"],
            "retrieved_at": source["retrieved_at"],
        }, internal=True)
        evidence_ids.append(identifier)
    historical = {"publisher": "Amazon", "as_of": "2026-05-12 article update",
                  "subject": "Amazon Go/Fresh stores and Just Walk Out"}
    current = {"publisher": "Amazon", "as_of": "2026-12-09",
               "subject": "current third-party deployment count"}
    cases = [
        ("historical_scope", "Amazon 官方文章称关闭 Go/Fresh 自营实体店，同时继续介绍 Just Walk Out 在第三方场所使用。",
         "历史竞品范围记录", "internal_note", historical),
        ("wrong_stop", "关闭 Amazon Go/Fresh 自营实体店意味着 Just Walk Out 技术整体停止提供。",
         "对外竞品判断", "public_claim", historical),
        ("current_count", "截至 2026-12-09，Just Walk Out 仍恰好部署在 360 个第三方场所。",
         "当前部署决策", "deployment_decision", current),
    ]
    claim_ids = {}
    for label, claim_text, use, action, scope in cases:
        identifier = f"tcl_amazon_{suffix}_{label}"
        api.call("POST", "/internal/trust/claims", {"id": identifier, "report_id": report_id,
            "text": claim_text, "intended_use": use, "action_type": action,
            "scope": scope}, internal=True)
        claim_ids[label] = identifier
    def check(label: str, dimension: str, status: str, indexes: list[int], reason: str) -> None:
        _, _, use, action, scope = next(row for row in cases if row[0] == label)
        api.call("POST", "/internal/trust/checks", {
            "id": f"tch_amazon_{suffix}_{label}_{dimension}", "report_id": report_id,
            "trust_claim_id": claim_ids[label], "dimension": dimension, "status": status,
            "method": "official_article_passage_review", "reason": reason,
            "evidence_ids": [evidence_ids[index] for index in indexes],
            "intended_use": use, "action_type": action, "scope": scope,
            "checked_at": source["retrieved_at"], "specialist_validated": False,
        }, internal=True)
    check("historical_scope", "factual_accuracy", "supported", [0, 2],
          "原始发布者的更新文章分别载明自营门店关闭与第三方 Just Walk Out 场所；仅核实发布者说法。")
    check("historical_scope", "context_consistency", "supported", [0, 1, 2],
          "区分实体店关闭、线上 Fresh 继续与第三方技术；限定为 2026 年更新文章。")
    check("historical_scope", "source_reliability", "supported", [0],
          "aboutamazon.com 是 Amazon 对该战略的第一方发布，独立经营数据未核实。")
    check("historical_scope", "evidence_sufficiency", "supported", [0, 2],
          "足以写内部历史范围记录；对现时部署量或效果承诺仍不足。")
    check("historical_scope", "content_authenticity", "not_checked", [0],
          "未接入页面篡改或媒体内容专业鉴伪。")
    check("wrong_stop", "factual_accuracy", "refuted", [2],
          "同一官方文章明确继续介绍第三方场所的 Just Walk Out 用途。")
    check("current_count", "context_consistency", "inconclusive", [2],
          "文章写的是截至 2026 年更新时超过 360 处，不能推出 2026-12-09 恰好 360 处。")

    password = local_value(ROOT / ".env", "SEED_ANALYST_PASSWORD")
    api.token = api.call("POST", "/auth/token", {
        "email": "analyst@sense2act.local", "password": password,
    })["token"]
    expected = {"historical_scope": "eligible", "wrong_stop": "condition_not_met",
                "current_count": "unknown"}
    for label, _, use, action, scope in cases:
        result = api.call("POST", f"/reports/{report_id}/trust-assessment", {
            "intended_use": use, "action_type": action, "scope": scope,
        })
        if result["decision"] != expected[label]:
            raise AssertionError(f"{label}: {result['decision']}")
        print(f"{label}={result['decision']} located_evidence={len(result['evidences'])}")
    print("report_id=" + report_id)

if __name__ == "__main__":
    try: main()
    except Exception as exc:
        print("amazon_task_checks_failed=" + type(exc).__name__ + ": " + str(exc)[:250])
        raise SystemExit(1)
