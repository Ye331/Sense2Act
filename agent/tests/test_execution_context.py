import unittest
from copy import deepcopy
from sense2act.bridge.execution_context import build_execution_context, DIMENSIONS


class ExecutionContextTest(unittest.TestCase):
    def setUp(self):
        self.report = {"id": "r", "investigation_id": "i", "claims": [
            {"source_claim_id": "c", "text": "历史发布时可申请浏览器预览", "evidence_ids": ["e"]}]}
        self.ev = [{"id": "e", "investigation_id": "i", "source_root_id": "google-release",
                    "locator": {"kind": "web", "quote": "Available in preview via the API"}}]
        self.kw = dict(intended_use="历史功能对比", action_type="create_test_task",
                       scope={"as_of": "2025-10-07"}, authorized_actions=("create_test_task",))
        self.checks = [{"id": d, "claim_id": "c", "dimension": d, "scope": self.kw["scope"],
                        "intended_use": self.kw["intended_use"], "action_type": self.kw["action_type"],
                        "status": "supported", "method": "manual_source_review", "reason": "固定契约测试，非真实调查",
                        "checked_at": "2026-12-07T00:00:00Z", "evidence_ids": ["e"]} for d in DIMENSIONS[1:]]

    def run_context(self, checks=None):
        return build_execution_context(self.report, self.ev, checks=checks, **self.kw)

    def test_old_verified_is_not_action_permission(self):
        self.report["claims"][0]["status"] = "verified"
        self.assertEqual(self.run_context()["decision"], "unknown")

    def test_eligible_without_claiming_forensics(self):
        result = self.run_context(self.checks)
        self.assertEqual(result["decision"], "eligible")
        self.assertEqual(result["claims"][0]["assessment"]["dimensions"]["content_authenticity"]["status"], "not_checked")

    def test_wrong_context_refused(self):
        self.checks[1]["status"] = "refuted"
        self.assertEqual(self.run_context(self.checks)["decision"], "condition_not_met")

    def test_historical_is_not_current(self):
        self.kw["scope"] = {"as_of": "2026-12-07"}
        self.assertEqual(self.run_context(self.checks)["decision"], "unknown")

    def test_authorization_intersection(self):
        self.kw["authorized_actions"] = ()
        self.assertEqual(self.run_context(self.checks)["decision"], "unauthorized")

    def test_scope_changes_version(self):
        first = self.run_context()
        self.assertEqual(first, self.run_context())
        self.kw["intended_use"] = "对客户承诺性能"
        self.assertNotEqual(first["context_version"], self.run_context()["context_version"])

    def test_foreign_evidence(self):
        self.ev[0]["investigation_id"] = "other"
        with self.assertRaises(ValueError): self.run_context()

    def test_invalid_video_locator(self):
        self.ev[0]["locator"] = {"kind": "video", "start_ms": 10, "end_ms": 5}
        with self.assertRaises(ValueError): self.run_context()

    def test_conflicting_checks_unknown(self):
        conflicting = deepcopy(self.checks[0])
        conflicting.update(id="conflict", status="refuted")
        self.assertEqual(self.run_context(self.checks + [conflicting])["decision"], "unknown")

    def test_input_not_mutated(self):
        before = deepcopy(self.report)
        self.run_context(self.checks)
        self.assertEqual(before, self.report)

    def test_unlocated_check_rejected(self):
        self.ev[0]["locator"] = {}
        with self.assertRaises(ValueError): self.run_context(self.checks)
