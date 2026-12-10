"""Drafting must not contact Feishu or accept an invented assignee."""
import unittest

from sense2act.bridge.local_feishu_draft_worker import run_once


class FakeApi:
    def __init__(self):
        self.calls = []
        self.status = 'queued'
    def _call(self, method, path, body=None):
        self.calls.append((method, path, body))
        if path.endswith('/next'):
            return [{'document_id': 'bdc_test', 'revision': 1}] if self.status == 'queued' else []
        if path.endswith('/claim'):
            self.status = 'running'
            return {'document_id': 'bdc_test', 'revision': 1, 'instruction': '创建飞书跟进任务',
                    'title': 'Apple 能力评估说明', 'body': '请核查试用条件。',
                    'assignees': [{'name': '本人', 'open_id': 'ou_12345678'}]}
        if path.endswith('/complete'):
            self.status = 'ready'
            return {'status': 'ready'}
        if path.endswith('/needs-review'):
            self.status = 'needs_review'
            return {'status': 'needs_review'}
        raise AssertionError(path)


class FakeModel:
    def __init__(self, invalid=False):
        self.invalid = invalid
    def generate_json(self, prompt, context, *, stage):
        if self.invalid:
            raise RuntimeError('model_unavailable')
        return {'summary_options': ['Apple 试用前核查', '安排 Apple 能力试用'],
                'description': '请依据说明文档核查地区、账号、设备和版本条件；未知条件保持待核。',
                'suggested_assignee_open_id': 'ou_invented99', 'question': ''}


class DraftWorkerTest(unittest.TestCase):
    def test_model_suggestion_is_bounded_to_configured_assignees(self):
        api = FakeApi()
        self.assertTrue(run_once(api, FakeModel()))
        self.assertEqual(api.status, 'ready')
        proposal = next(body for _, path, body in api.calls if path.endswith('/complete'))
        self.assertEqual(proposal['suggested_assignee_open_id'], '')
        self.assertIn('由谁负责', proposal['question'])
        self.assertFalse(any('task-exports' in path for _, path, _ in api.calls))

    def test_model_failure_keeps_external_action_unstarted(self):
        api = FakeApi()
        self.assertTrue(run_once(api, FakeModel(invalid=True)))
        self.assertEqual(api.status, 'needs_review')
        self.assertFalse(any(path.endswith('/complete') for _, path, _ in api.calls))


if __name__ == '__main__':
    unittest.main()
