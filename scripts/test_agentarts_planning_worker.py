import unittest
from agentarts_planning_worker import validate_request, projection
from agentarts_plan_runtime import parse_object
from agentarts_execute_work_item import execution_context


class PlanningContractTest(unittest.TestCase):
    def test_page_instruction_cannot_become_an_extra_tool(self):
        request={'plan':{'steps':['Read evidence']},'tool':'delete_data','arguments':{}}
        with self.assertRaises(ValueError): validate_request(request)

    def test_owner_override_is_rejected(self):
        request={'plan':{'steps':['Read evidence']},'tool':'get_evidence','arguments':{'user':'other'}}
        with self.assertRaises(ValueError): validate_request(request)

    def test_no_prose_or_array_is_accepted_as_a_tool_request(self):
        for value in ['[]','Done. {"tool":"get_evidence"}']:
            with self.assertRaises(ValueError): parse_object(value)

    def test_projection_keeps_counterevidence(self):
        result=dict(report={},source_hash='h',evidences=[{'id':'negative'}],claims=[],checks=[{'status':'refuted'}],media=[])
        projected=projection('get_evidence',result)
        self.assertEqual(projected['checks'],[{'status':'refuted'}])
        self.assertEqual(projected['evidences'],[{'id':'negative'}])

    def test_final_execution_gate_keeps_entire_assessment_and_exact_grant(self):
        assessment={'decision':'condition_not_met','linked_checks':[{'status':'refuted'}],'uncertainty':['not checked']}
        original={'task_plan':{},'task_verification':assessment,'approved_draft':{'mode':'investigate_gap'},
                  'original_decision':'condition_not_met','large_report':'x'*40000}
        grant={'action':'create_follow_up_work_item','body':'Only investigate the gap'}
        projected=execution_context(original,grant)
        self.assertEqual(assessment,projected['task_verification'])
        self.assertEqual(grant,projected['authorized_action'])
        self.assertEqual('condition_not_met',projected['original_decision'])
        self.assertNotIn('large_report',projected)
        with self.assertRaises(RuntimeError):execution_context({'task_verification':assessment},grant)


if __name__=='__main__': unittest.main()
