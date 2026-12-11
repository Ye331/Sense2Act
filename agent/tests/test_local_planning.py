"""The local provider must use the same bounded backend tool sequence."""
import os
import unittest
from unittest.mock import patch

from sense2act.bridge.local_planning_worker import DeepSeekPlanner, PlanApi
from sense2act.bridge.planning_core import run_task, validate_output_language


class FakeApi:
    def __init__(self):
        self.tools = []

    def call(self, method, path, body=None, internal=False):
        assert internal
        if method == 'GET':
            return {'goal': '依据调查报告生成说明文档', 'allow_followup': False}
        assert method == 'POST' and path.endswith('/tool')
        self.tools.append(body['tool'])
        if body['tool'] == 'get_evidence':
            return {'report': {}, 'evidences': [], 'claims': [], 'checks': [], 'media': []}
        if body['tool'] == 'request_verification':
            return {'assessment_version': 'saved-version', 'decision': 'unknown',
                    'purpose': 'claim_check', 'claim_text': '待核前提', 'scope': {},
                    'dimensions': {}, 'reasons': [], 'citations': [],
                    'linked_checks': [], 'uncertainty': []}
        return {'state': 'draft_ready', 'revision': 1}


class LocalPlanningTest(unittest.TestCase):
    def test_explicit_english_rejects_chinese_plan_and_draft(self):
        request = {'plan': {'summary': '按证据处理', 'steps': ['读取证据']},
                   'tool': 'get_evidence', 'arguments': {}}
        with self.assertRaisesRegex(ValueError, 'output_language_mismatch'):
            validate_output_language(request, 'en')
        request['plan'] = {'summary': 'Check evidence', 'steps': ['Read sources']}
        request['tool'] = 'propose_artifact'
        request['arguments'] = {'title': '中文标题', 'body': 'An English document.',
                                'completion_criteria': 'Review the sources', 'change_reason': 'Changed language'}
        with self.assertRaisesRegex(ValueError, 'output_language_mismatch'):
            validate_output_language(request, 'en')
        request['arguments']['title'] = 'Evidence review'
        validate_output_language(request, 'en')

    def test_one_provider_call_per_authorized_tool_step(self):
        api = FakeApi()
        def model(_prompt, context):
            tool = context['allowed_tools'][0]
            return {'plan': {'summary': '按证据处理', 'steps': ['读取', '核验', '起草']},
                    'tool': tool, 'arguments': {}}, 'local_test_12345678'
        run_task(api, {'execution_id': 'exe_test', 'revision': 1}, model)
        self.assertEqual(api.tools, ['get_evidence', 'request_verification', 'propose_artifact'])

    def test_model_receipt_is_local_and_key_stays_out_of_context(self):
        class FakeModel:
            def __init__(self, **kwargs):
                self.key = kwargs['api_key']
            def generate_json(self, system, user, **kwargs):
                self.assertion = (system, user)
                return {'plan': {}, 'tool': 'get_evidence', 'arguments': {}}
        with patch.dict(os.environ, {'DEEPSEEK_API_KEY': 'offline-test-secret'}), \
             patch('sense2act.bridge.local_planning_worker.DeepSeekLLM', FakeModel):
            planner = DeepSeekPlanner()
            result, receipt = planner('指令', {'goal': '测试'})
        self.assertEqual(result['tool'], 'get_evidence')
        self.assertRegex(receipt, r'^local_[0-9a-f]{32}$')
        self.assertNotIn('offline-test-secret', str(planner.model.assertion))

    def test_internal_api_cannot_call_other_paths(self):
        api = PlanApi('http://127.0.0.1:1', 'test')
        with self.assertRaises(ValueError):
            api.call('POST', '/internal/agent-executions/other', {}, internal=True)


if __name__ == '__main__':
    unittest.main()
