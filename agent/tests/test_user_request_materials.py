import unittest

from sense2act.bridge.envelope import build_envelope


class UserRequestMaterialsTest(unittest.TestCase):
    def test_preserves_separate_origins_dates_and_unknown_authorship(self):
        original = dict(id="original", doc_type="news", title="Historical announcement",
                        url="https://publisher.example/video", content_text="Historical claim", publish_date="2025-06-09")
        extra = dict(id="extra", title="Current conditions", url="https://external.example/test",
                     content_text="Limited observation", publish_date=None)
        context = dict(signal={"document": original}, user_request={
            "source_role": "user_selected_document_not_a_signal", "question": "Can we trial this?",
            "supporting_documents": [extra, original]})
        result = build_envelope(context, "event")
        self.assertEqual(len(result.rumor.clues), 2)
        self.assertEqual(result.rumor.clues[1].url, extra["url"])
        self.assertEqual(result.rumor.clues[1].published_at, "")
        self.assertEqual(result.rumor.clues[1].author_type, "未核验")
        self.assertEqual(result.rumor.clues[0].published_at, "2025-06-09")

    def test_legacy_request_keeps_single_material(self):
        result = build_envelope({"signal": {"document": {
            "id": "original", "doc_type": "news", "url": "https://example.org", "title": "Source"}},
            "user_request": {"source_role": "user_selected_document_not_a_signal"}}, "event")
        self.assertEqual(len(result.rumor.clues), 1)


if __name__ == "__main__":
    unittest.main()
