import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from register_workspace_evidence import reviewed_documents
from collect_workspace_evidence import text_lines


class EvidenceReviewTest(unittest.TestCase):
    def test_markup_excludes_executable_text(self):
        self.assertEqual(text_lines(b'<p>Actual <b>source</b></p><script>fake</script><p>Next</p>', 'text/html'),
                         ['Actual source', 'Next'])

    def test_review_binds_excerpt_and_rejects_stale_snapshot(self):
        with tempfile.TemporaryDirectory() as directory:
            p = Path(directory)
            raw = b'Heading\nActual evidence\nFooter'
            digest = hashlib.sha256(raw).hexdigest()
            (p / 'sample.txt').write_bytes(raw)
            source = dict(id='sample', status='fetched_not_verified', text_sha256=digest,
                          source_url='https://example.org/source', lineage_root='publisher',
                          retrieved_at='2026-12-09', source_sha256='original', source_role='external', questions=['conditions'])
            (p / 'manifest.json').write_text(json.dumps({'records': [source]}))
            review = [dict(id='sample', text_sha256=digest, title='Sample', line_ranges=[[2, 2]], scope_note='No device test')]
            document = reviewed_documents(p, review)[0][1]
            self.assertEqual(document['located_excerpts'][0]['text'], 'Actual evidence')
            self.assertNotIn('publish_date', document)
            review[0]['line_ranges'] = [[1, 99]]
            with self.assertRaises(ValueError):
                reviewed_documents(p, review)
            review[0]['line_ranges'] = [[2, 2]]
            (p / 'sample.txt').write_bytes(b'Changed content')
            with self.assertRaises(ValueError):
                reviewed_documents(p, review)


if __name__ == '__main__':
    unittest.main()
