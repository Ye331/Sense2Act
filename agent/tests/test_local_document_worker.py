"""The local executor must save only a granted document and read it back."""
import unittest

from sense2act.bridge.local_document_worker import run_once


class FakeApi:
    def __init__(self, recover=False, saved=True):
        self.calls = []
        self.recover = recover
        self.saved = saved
    def _call(self, method, path, body=None):
        self.calls.append((method, path, body))
        if path.endswith('/recoverable'):
            return [{'id': 'exe_test', 'document_id': 'bdc_test' if self.saved else None}] if self.recover else []
        if path.endswith('/queued'):
            return [{'id': 'exe_test'}]
        if path.endswith('/start-local-document'):
            return {'status': 'running'}
        if path.endswith('/save-local-document'):
            return {'id': 'bdc_test'}
        if path.endswith('/documents'):
            return [{'id': 'bdc_test'}]
        if path.endswith('/verify-document'):
            return {'status': 'succeeded'}
        raise AssertionError(path)


class LocalDocumentWorkerTest(unittest.TestCase):
    def test_new_document_start_save_readback_verify(self):
        api = FakeApi()
        self.assertTrue(run_once(api))
        paths = [path for _, path, _ in api.calls]
        self.assertEqual(paths[-4:], [
            '/internal/agent-executions/exe_test/start-local-document',
            '/internal/agent-executions/exe_test/save-local-document',
            '/internal/agent-executions/exe_test/documents',
            '/internal/agent-executions/exe_test/verify-document'])
        self.assertRegex(api.calls[-1][2]['runtime_execution_id'], r'^localdoc_[0-9a-f]{32}$')

    def test_saved_document_recovery_only_reads_and_verifies(self):
        api = FakeApi(recover=True)
        self.assertTrue(run_once(api))
        paths = [path for _, path, _ in api.calls]
        self.assertNotIn('/internal/agent-executions/exe_test/save-local-document', paths)
        self.assertNotIn('/internal/agent-executions/exe_test/start-local-document', paths)

    def test_started_task_without_document_can_save_exact_grant(self):
        api = FakeApi(recover=True, saved=False)
        self.assertTrue(run_once(api))
        paths = [path for _, path, _ in api.calls]
        self.assertIn('/internal/agent-executions/exe_test/save-local-document', paths)
        self.assertNotIn('/internal/agent-executions/exe_test/start-local-document', paths)


if __name__ == '__main__':
    unittest.main()
