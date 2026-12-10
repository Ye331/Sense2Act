import unittest
from agentarts_execute_document import document_execution_context

class DocumentContextTest(unittest.TestCase):
    def test_exact_grant_and_negative_findings_survive_without_duplicate_bodies(self):
        assessment={'decision':'unknown','reasons':['No device test'],'citations':[{'excerpt':'Counterevidence'}]}
        draft={'title':'Explanation','body':'Full body','citations':assessment['citations'],'mode':'investigate_gap'}
        grant={'action':'create_business_document','document':{**draft,'assessment':assessment}}
        context={'approved_draft':draft,'task_verification':assessment,'original_decision':'unknown'}
        result=document_execution_context(context,grant)
        self.assertEqual(grant,result['authorized_action'])
        self.assertEqual('unknown',result['original_decision'])
        self.assertNotIn('body',result['draft_action'])
        context['approved_draft']={**draft,'body':'Tampered body'}
        with self.assertRaises(RuntimeError):document_execution_context(context,grant)

if __name__=='__main__':unittest.main()
