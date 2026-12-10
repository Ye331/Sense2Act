import unittest
from types import SimpleNamespace
from sense2act.bridge.reporter import StepReporter


class CollectedEvidenceRegistrationTest(unittest.TestCase):
    def test_exact_snapshot_keeps_document_identity_without_inventing_date(self):
        calls = []
        def register(inv, **fields):
            calls.append(fields)
            return {"id": "ev_saved"}
        row = dict(platform="collected_web", url="https://example.org/doc", title="Conditions",
                   content="Exact snapshot", published_at="")
        doc = dict(id="doc_extra", url=row['url'], content_text=row['content'])
        reporter = StepReporter(SimpleNamespace(register_evidence=register), "inv",
                                SimpleNamespace(evidence_row=lambda _: row), "event", "doc_primary",
                                collected_documents=[doc])
        self.assertEqual(reporter.register("E1"), "ev_saved")
        self.assertEqual(calls[0]['doc_id'], "doc_extra")
        self.assertNotIn('published_at', calls[0])
        row['content'] = 'Changed page at same URL'
        self.assertIsNone(reporter.register("E2"))
        self.assertEqual(len(calls), 1)
        self.assertEqual(reporter.skipped['E2']['reason_code'], 'missing_published_at')


if __name__ == '__main__':
    unittest.main()
