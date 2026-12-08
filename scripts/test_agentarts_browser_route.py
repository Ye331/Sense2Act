import unittest
from agentarts_execute_work_item import at_authorized_form


class BrowserRouteTest(unittest.TestCase):
    target = "https://preview.example/?execution=exe_123#/work-items"

    def test_exact_authorized_form(self):
        self.assertTrue(at_authorized_form(self.target, self.target))

    def test_gate_login_retaining_fragment_is_not_business_form(self):
        self.assertFalse(at_authorized_form("https://preview.example/__gate/login#/work-items", self.target))

    def test_wrong_origin_or_task_is_rejected(self):
        self.assertFalse(at_authorized_form(self.target.replace("preview.example", "other.example"), self.target))
        self.assertFalse(at_authorized_form(self.target.replace("exe_123", "exe_other"), self.target))


if __name__ == "__main__":
    unittest.main()
