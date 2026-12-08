"""Offline checks of the queue dispatch boundary, including uncertain writes."""
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from agentarts_execution_worker import dispatch, next_task, run_one, session_lock

OWNER = "usr_" + "A" * 26
TASK = "exe_" + "B" * 26
SESSION = "00000000-0000-0000-0000-000000000001"


class WorkerTest(unittest.TestCase):
    def api(self, rows):
        api = Mock()
        api.call.return_value = rows
        return api

    def test_dry_run_does_not_execute_or_write(self):
        api = self.api([{"id": TASK, "requested_by": OWNER}])
        execute = Mock()
        self.assertEqual(0, dispatch(api, OWNER, execute, dry_run=True))
        execute.assert_not_called()
        self.assertEqual("GET", api.call.call_args.args[0])

    def test_empty_queue_never_executes(self):
        execute = Mock()
        self.assertEqual(0, dispatch(self.api([]), OWNER, execute, once=True))
        execute.assert_not_called()

    def test_foreign_owner_rejected_before_execution(self):
        execute = Mock()
        with self.assertRaises(RuntimeError):
            dispatch(self.api([{"id": TASK, "requested_by": "another-user"}]), OWNER, execute, once=True)
        execute.assert_not_called()

    def test_invalid_identifier_rejected(self):
        with self.assertRaises(RuntimeError):
            next_task(self.api([{"id": "../start", "requested_by": OWNER}]), OWNER)

    def test_success_is_sequential_and_bounded(self):
        second = "exe_" + "C" * 26
        api = Mock()
        api.call.side_effect = [[{"id": TASK, "requested_by": OWNER}], [{"id": second, "requested_by": OWNER}]]
        execute = Mock(return_value=True)
        self.assertEqual(0, dispatch(api, OWNER, execute, max_tasks=2))
        self.assertEqual([TASK, second], [call.args[0] for call in execute.call_args_list])

    def test_uncertain_result_stops_without_retry_or_next_task(self):
        api = self.api([{"id": TASK, "requested_by": OWNER}])
        execute = Mock(return_value=False)
        self.assertEqual(1, dispatch(api, OWNER, execute))
        execute.assert_called_once_with(TASK)
        api.call.assert_called_once()

    @patch("agentarts_execution_worker.subprocess.run")
    def test_timeout_defers_instead_of_assuming_success(self, run):
        run.side_effect = subprocess.TimeoutExpired("child", 30)
        api = Mock()
        self.assertFalse(run_one(api, TASK, SESSION, 30, {}))
        self.assertEqual("POST", api.call.call_args.args[0])
        self.assertTrue(api.call.call_args.args[1].endswith("/defer"))

    @patch("agentarts_execution_worker.subprocess.run")
    def test_child_failure_does_not_defer_a_task_it_may_not_own(self, run):
        run.return_value.returncode = 1
        api = Mock()
        self.assertFalse(run_one(api, TASK, SESSION, 30, {}))
        api.call.assert_not_called()

    def test_same_session_excludes_second_worker_and_unlocks_on_exit(self):
        with tempfile.TemporaryDirectory() as temp:
            with session_lock(SESSION, Path(temp)):
                with self.assertRaises(RuntimeError):
                    with session_lock(SESSION, Path(temp)):
                        self.fail("Second worker acquired the same session")
            with session_lock(SESSION, Path(temp)):
                pass


if __name__ == "__main__":
    unittest.main()
