"""The external write must be singular and require a matching remote readback."""
import json
import unittest
from unittest.mock import patch

from sense2act.bridge.local_feishu_task_worker import FeishuClient, FeishuError, run_once


GRANT = {'summary': '核查 Apple 试用条件', 'description': '依据已保存说明文档，核对账号、地区、版本和设备条件。',
         'assignee_open_id': 'ou_12345678', 'tasklist_guid': ''}
GUID = 'c214e3d5-11aa-4a6b-8e2f-02c80a2cd166'


class FakeApi:
    def __init__(self, status='queued'):
        self.status, self.calls = status, []

    def _call(self, method, path, body=None):
        self.calls.append((method, path, body))
        if path.endswith('/next'):
            if self.status in {'queued', 'running'}:
                return [{'id': 'fex_test', 'status': self.status, 'client_token': 'fex_test',
                         'task_guid': GUID if self.status == 'running' else None,
                         'authorization_json': json.dumps(GRANT)}]
            return []
        if path.endswith('/claim'):
            self.status = 'running'
            return {'id': 'fex_test', 'authorization': GRANT, 'client_token': 'fex_test'}
        if path.endswith('/receipt'):
            self.receipt = body['task_guid']
            return {'task_guid': self.receipt}
        if path.endswith('/verify'):
            if body != {'task_guid': GUID, **GRANT}:
                raise ValueError('readback mismatch')
            self.status = 'verified'
            return {'status': 'verified'}
        if path.endswith('/needs-review'):
            self.status = 'needs_review'
            return {'status': self.status}
        raise AssertionError(path)


class FakeFeishu:
    def __init__(self, create_error=False, read_error=False):
        self.create_error, self.read_error, self.creates, self.reads = create_error, read_error, [], []

    def create(self, grant, token):
        self.creates.append((grant, token))
        if self.create_error:
            raise FeishuError('network_unavailable')
        return GUID

    def readback(self, guid, tasklist_guid):
        self.reads.append((guid, tasklist_guid))
        if self.read_error:
            raise FeishuError('network_unavailable')
        return {'task_guid': GUID, **GRANT}


class FeishuTaskWorkerTest(unittest.TestCase):
    def test_http_contract_uses_app_token_and_reads_same_task(self):
        requests = []
        class Reply:
            status = 200
            def __init__(self, value):
                self.value = value
            def __enter__(self):
                return self
            def __exit__(self, *_):
                return False
            def read(self, *_):
                return json.dumps(self.value).encode()
        def urlopen(request, timeout):
            requests.append(request)
            if len(requests) == 1:
                return Reply({'code': 0, 'access_token': 'token_test', 'expires_in': 7200})
            if len(requests) == 2:
                return Reply({'code': 0, 'data': {'task': {'guid': GUID}}})
            return Reply({'code': 0, 'data': {'task': {'guid': GUID, 'summary': GRANT['summary'],
                'description': GRANT['description'], 'members': [{'id': GRANT['assignee_open_id'],
                'type': 'user', 'role': 'assignee'}]}}})
        with patch('urllib.request.urlopen', side_effect=urlopen):
            feishu = FeishuClient('cli_test', 'secret_test')
            self.assertEqual(feishu.create(GRANT, 'fex_test'), GUID)
            self.assertEqual(feishu.readback(GUID, ''), {'task_guid': GUID, **GRANT})
        self.assertIn('/oauth/v3/token', requests[0].full_url)
        self.assertEqual(json.loads(requests[1].data)['client_token'], 'fex_test')
        self.assertEqual(json.loads(requests[1].data)['members'][0]['role'], 'assignee')
        self.assertTrue(requests[1].get_header('Authorization').startswith('Bearer '))
        self.assertIn('/task/v2/tasks/' + GUID, requests[2].full_url)

    def test_optional_tasklist_is_written_and_read_back(self):
        grant = {**GRANT, 'tasklist_guid': 'list_12345678'}
        feishu = FeishuClient('cli_test', 'secret_test')
        requests = []
        def fake_request(method, url, *, body=None, token=''):
            requests.append((method, url, body))
            if method == 'POST':
                return {'data': {'task': {'guid': GUID}}}
            if url.endswith('/tasklists'):
                return {'data': {'tasklists': [{'tasklist_guid': 'list_12345678'}]}}
            return {'data': {'task': {'guid': GUID, 'summary': grant['summary'],
                'description': grant['description'], 'members': [{'id': grant['assignee_open_id'],
                'type': 'user', 'role': 'assignee'}]}}}
        feishu.token = lambda: 'token_test'
        feishu._request = fake_request
        self.assertEqual(feishu.create(grant, 'fex_test'), GUID)
        self.assertEqual(feishu.readback(GUID, 'list_12345678'), {'task_guid': GUID, **grant})
        self.assertEqual(requests[0][2]['tasklists'], [{'tasklist_guid': 'list_12345678'}])
        self.assertTrue(requests[-1][1].endswith('/tasklists'))

    def test_create_once_then_independent_readback(self):
        api, feishu = FakeApi(), FakeFeishu()
        self.assertTrue(run_once(api, feishu))
        self.assertEqual(api.status, 'verified')
        self.assertEqual(len(feishu.creates), 1)
        self.assertEqual(feishu.reads, [(GUID, '')])
        self.assertFalse(run_once(api, feishu))
        self.assertEqual(len(feishu.creates), 1)

    def test_ambiguous_create_stops_without_retry(self):
        api, feishu = FakeApi(), FakeFeishu(create_error=True)
        self.assertTrue(run_once(api, feishu))
        self.assertEqual(api.status, 'needs_review')
        self.assertFalse(run_once(api, feishu))
        self.assertEqual(len(feishu.creates), 1)

    def test_receipted_write_recovers_by_readback_only(self):
        api, feishu = FakeApi(status='running'), FakeFeishu()
        self.assertTrue(run_once(api, feishu))
        self.assertEqual(api.status, 'verified')
        self.assertEqual(feishu.creates, [])
        self.assertEqual(feishu.reads, [(GUID, '')])

    def test_readback_failure_never_claims_success(self):
        api, feishu = FakeApi(), FakeFeishu(read_error=True)
        self.assertTrue(run_once(api, feishu))
        self.assertEqual(api.status, 'needs_review')
        self.assertEqual(len(feishu.creates), 1)


if __name__ == '__main__':
    unittest.main()
