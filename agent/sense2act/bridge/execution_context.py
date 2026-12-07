"""Task-specific trust projection. Pure data contract; never grants tool permission.

Checks must come from the investigation's trusted check registry, not webpage text
or an executor's success response. Missing checks remain explicitly unchecked.
"""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json

DIMENSIONS = ("content_authenticity", "factual_accuracy", "context_consistency",
              "source_reliability", "evidence_sufficiency")
STATES = {"supported", "refuted", "inconclusive", "not_checked"}


def digest(value: object) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                    separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def build_execution_context(report: dict, evidences: list[dict], *, intended_use: str,
                            action_type: str, scope: dict, checks: list[dict] | None = None,
                            authorized_actions: tuple[str, ...] = ()) -> dict:
    """Build a versioned snapshot and conservative action decision.

    Exact scope match is intentional: historical disclosure cannot establish current
    availability. Evidence IDs must belong to this report's investigation. Independent
    roots are retained, never inferred from the number of URLs or modalities.
    """
    inv = report["investigation_id"]
    evidence_map = {}
    for ev in evidences:
        if ev.get("investigation_id") != inv or ev["id"] in evidence_map:
            raise ValueError("foreign or duplicate evidence")
        locator = ev.get("locator") or {}
        if locator.get("kind") == "video":
            start, end = locator.get("start_ms"), locator.get("end_ms")
            if type(start) is not int or type(end) is not int or not 0 <= start < end:
                raise ValueError("invalid video interval")
        if locator.get("kind") == "pdf" and (type(locator.get("page")) is not int or locator["page"] < 1):
            raise ValueError("invalid PDF page")
        evidence_map[ev["id"]] = deepcopy(ev)
    checked = checks or []
    if len({c["id"] for c in checked}) != len(checked):
        raise ValueError("duplicate check")
    claims = []
    for raw in report.get("claims", []):
        claim = deepcopy(raw)
        refs = claim.get("evidence_ids", [])
        if any(e not in evidence_map for e in refs):
            raise ValueError("dangling claim evidence")
        dimensions = {}
        used = []
        for dimension in DIMENSIONS:
            relevant = [c for c in checked if c.get("claim_id") == claim["source_claim_id"]
                        and c.get("dimension") == dimension and c.get("scope") == scope
                        and c.get("intended_use") == intended_use
                        and c.get("action_type") == action_type]
            for c in relevant:
                if (c.get("status") not in STATES or not c.get("method")
                        or not c.get("checked_at") or not c.get("reason")
                        or not c.get("evidence_ids")
                        or any(e not in refs for e in c["evidence_ids"])
                        or any(not evidence_map[e].get("locator") for e in c["evidence_ids"])):
                    raise ValueError("invalid or unlocated check")
            used.extend(relevant)
            states = {c["status"] for c in relevant}
            status = next(iter(states)) if len(states) == 1 else "inconclusive" if states else "not_checked"
            # A general multimodal model observation is not forensic verification.
            if dimension == "content_authenticity" and not all(
                    c.get("specialist_validated") is True for c in relevant):
                status = "not_checked"
            dimensions[dimension] = {
                "status": status,
                "reason": "; ".join(c["reason"] for c in relevant) or "未运行任务相关检查",
                "evidence_ids": sorted({e for c in relevant for e in c["evidence_ids"]}),
                "check_ids": sorted(c["id"] for c in relevant),
            }
        claim["assessment"] = {"dimensions": dimensions, "scope": deepcopy(scope),
                               "checked_at": max((c["checked_at"] for c in used), default=None)}
        claim["uncertainty"] = [d for d in DIMENSIONS if dimensions[d]["status"] in {"not_checked", "inconclusive"}]
        required = DIMENSIONS if action_type == "authenticity_claim" else DIMENSIONS[1:]
        statuses = [dimensions[d]["status"] for d in required]
        decision = ("condition_not_met" if "refuted" in statuses else
                    "eligible" if all(s == "supported" for s in statuses) else "unknown")
        claim["usage_policy"] = {"intended_use": intended_use, "action_types": [action_type],
                                  "decision": decision, "requires_authorization": True,
                                  "recheck_when": "任务用途、时间、版本、地区或账号范围变化"}
        claims.append(claim)
    decisions = [c["usage_policy"]["decision"] for c in claims]
    decision = ("unauthorized" if action_type not in authorized_actions else
                "condition_not_met" if "condition_not_met" in decisions else
                "eligible" if decisions and all(d == "eligible" for d in decisions) else "unknown")
    result = {"schema_version": "execution_context.v1", "investigation_id": inv,
              "report_id": report["id"], "intended_use": intended_use, "action_type": action_type,
              "scope": deepcopy(scope), "claims": claims,
              "evidences": sorted(evidence_map.values(), key=lambda e: e["id"]),
              "pending_findings": deepcopy(report.get("pending_findings", [])),
              "action_suggestions": deepcopy(report.get("action_suggestions", [])),
              "decision": decision}
    result["context_version"] = digest(result)
    return result
