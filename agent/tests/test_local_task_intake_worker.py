import unittest

from sense2act.bridge.local_task_intake_worker import bare_request, initial_question, run_once


class FakeApi:
    def __init__(self, context):
        self.context = context
        self.calls = []

    def _call(self, method, path, body=None):
        self.calls.append((method, path, body))
        if path == '/internal/task-intakes/next':
            return [{'id': 'tin_test', 'revision': 1}]
        if path.endswith('/claim'):
            return self.context
        return {'status': 'ready'}


class FakeModel:
    def __init__(self, result):
        self.result = result
        self.calls = 0

    def generate_json(self, *args, **kwargs):
        self.calls += 1
        self.context = args[1]
        return self.result


class TaskIntakeWorkerTest(unittest.TestCase):
    def context(self, instruction, kind='feishu', answers=None):
        return {'kind': kind, 'instruction': instruction, 'answers': answers or [],
                'report_title': 'Apple 能力调查', 'report_summary': '现有材料只能支持历史描述。',
                'report_suggestions': ['核查地区、账户与设备条件'],
                'assignees': [{'name': '本人', 'open_id': 'ou_12345678'}]}

    def test_bare_request_asks_before_model_or_external_write(self):
        self.assertTrue(bare_request('创建一个飞书跟进任务'))
        self.assertTrue(bare_request('请帮我生成一份文档'))
        self.assertFalse(bare_request('请创建 Apple 试用前核查飞书任务'))
        api, model = FakeApi(self.context('创建一个飞书跟进任务')), FakeModel({})
        self.assertTrue(run_once(api, model))
        self.assertEqual(0, model.calls)
        completion = api.calls[-1][2]
        self.assertEqual('awaiting_input', completion['status'])
        self.assertTrue(completion['proposal']['options'])
        self.assertFalse(any('/feishu-task' in call[1] for call in api.calls))

    def test_answered_document_can_become_refined_instruction(self):
        api = FakeApi(self.context('生成一份文档', 'document', [{'question': '用途？', 'answer': '试用前核查'}]))
        model = FakeModel({'status': 'ready', 'proposal': {'refined_instruction':
            '依据 Apple 调查材料生成试用前核查说明书，区分历史描述与当前条件。'}})
        self.assertTrue(run_once(api, model))
        self.assertEqual(1, model.calls)
        self.assertEqual('ready', api.calls[-1][2]['status'])

    def test_document_request_keeps_follow_on_feishu_intent(self):
        api = FakeApi(self.context('请生成 Apple 试用前说明书，完成后创建飞书任务', 'document'))
        model = FakeModel({'status': 'ready', 'proposal': {'refined_instruction':
            '依据 Apple 调查报告形成试用前条件核查说明书，列明历史依据和待核步骤。'}})
        self.assertTrue(run_once(api, model))
        self.assertIn('飞书', api.calls[-1][2]['proposal']['refined_instruction'])

    def test_rewrite_receives_user_change_and_previous_proposal(self):
        context = self.context('生成 Apple 核查说明书', 'document')
        context['previous_proposal'] = {'refined_instruction': '旧版中文说明书要求'}
        context['revision_request'] = '请用英语写，并保留未知条件'
        api = FakeApi(context)
        model = FakeModel({'status': 'ready', 'proposal': {'refined_instruction':
            'Write an English Apple review and retain unknown conditions.'}})
        self.assertTrue(run_once(api, model))
        import json
        sent = json.loads(model.context)
        self.assertEqual(context['revision_request'], sent['revision_request'])
        self.assertEqual(context['previous_proposal'], sent['previous_proposal'])


if __name__ == '__main__':
    unittest.main()
