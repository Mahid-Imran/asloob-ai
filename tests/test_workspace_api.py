import json
import tempfile
import unittest
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from src import workspace_api


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.old_store = workspace_api.STORE
        workspace_api.STORE = Path(self.directory.name)
        self.saved = []
        self.failure = None
        self.available = True

        def save(file):
            path = workspace_api.STORE / 'upload.pdf'
            path.write_bytes(b'%PDF-test')
            self.saved.append(path)
            return path

        def ready():
            if not self.available:
                raise HTTPException(503, 'Database unavailable')
            return {'collection': 'asloob_exact_full', 'points': 45579828}

        def check(path):
            if self.failure:
                raise ValueError(self.failure)
            return {'summary': {'total_sentences': 1, 'overall_plagiarism_percentage': 0}, 'exact_matches': [], 'semantic_matches': [], 'original': []}

        self.args = (lambda file: None, save, lambda path: path.unlink(missing_ok=True), ready, ready, check)
        app = FastAPI()
        workspace_api.register_workspace(app, *self.args)
        self.client = TestClient(app)

    def tearDown(self):
        self.client.close()
        workspace_api.STORE = self.old_store
        self.directory.cleanup()

    def upload(self):
        return self.client.post('/api/analyses', files={'file': ('urdu.pdf', b'%PDF-test', 'application/pdf')})

    def test_report_is_saved_and_upload_removed(self):
        response = self.upload()
        self.assertEqual(response.status_code, 202)
        job = self.client.get('/api/reports/' + response.json()['id']).json()
        self.assertEqual(job['status'], 'completed')
        self.assertEqual(job['report']['file_name'], 'urdu.pdf')
        self.assertEqual(job['report']['exact_database_collection'], 'asloob_exact_full')
        self.assertEqual(job['report']['exact_database_points'], 45579828)
        self.assertEqual(len(self.client.get('/api/reports').json()['reports']), 1)
        self.assertFalse(self.saved[0].exists())

    def test_failed_job_is_visible_and_upload_removed(self):
        self.failure = 'Unreadable document'
        response = self.upload()
        job = self.client.get('/api/reports/' + response.json()['id']).json()
        self.assertEqual(job['status'], 'failed')
        self.assertEqual(job['error'], self.failure)
        self.assertFalse(self.saved[0].exists())

    def test_unavailable_service_does_not_save_upload(self):
        self.available = False
        self.assertEqual(self.upload().status_code, 503)
        self.assertFalse(self.saved)

    def test_unknown_report_is_404(self):
        self.assertEqual(self.client.get('/api/reports/missing').status_code, 404)

    def test_legacy_report_uses_exact_only_similarity_without_rewriting_history(self):
        summary = {
            'total_sentences': 9,
            'total_words': 153,
            'exact_words': 47,
            'semantic_words': 106,
            'original_words': 0,
            'overall_plagiarism_percentage': 100,
            'exact_plagiarism_percentage': 30.72,
            'semantic_plagiarism_percentage': 69.28,
            'original_percentage': 0,
        }
        stored = json.dumps({'summary': summary, 'exact_matches': [], 'semantic_matches': [], 'original': []})
        with workspace_api.connection() as db:
            db.execute('INSERT INTO reports VALUES (?,?,?,?,?,?)', ('legacy', 'mixed.pdf', '2026-12-01', 'completed', None, stored))

        detail = self.client.get('/api/reports/legacy')
        self.assertEqual(detail.status_code, 200)
        detail_summary = detail.json()['report']['summary']
        list_summary = self.client.get('/api/reports').json()['reports'][0]['summary']
        for exposed in (detail_summary, list_summary):
            self.assertEqual(exposed['overall_plagiarism_percentage'], 30.72)
            self.assertEqual(exposed['exact_plagiarism_percentage'], 30.72)
            self.assertEqual(exposed['semantic_plagiarism_percentage'], 69.28)
            self.assertEqual(exposed['original_percentage'], 0)
            self.assertEqual(exposed['similarity_basis'], 'exact_matches_only')
        with workspace_api.connection() as db:
            self.assertEqual(db.execute("SELECT report FROM reports WHERE id='legacy'").fetchone()[0], stored)

    def test_legacy_zero_exact_does_not_fall_back_to_old_combined_score(self):
        report = {'summary': {
            'total_sentences': 1,
            'total_words': 10,
            'exact_words': 0,
            'semantic_words': 10,
            'overall_plagiarism_percentage': 100,
            'exact_plagiarism_percentage': 0,
            'semantic_plagiarism_percentage': 100,
            'original_percentage': 0,
        }}
        with workspace_api.connection() as db:
            db.execute('INSERT INTO reports VALUES (?,?,?,?,?,?)', ('semantic-only', 'semantic.pdf', '2026-12-01', 'completed', None, json.dumps(report)))
        detail = self.client.get('/api/reports/semantic-only').json()['report']['summary']
        listed = self.client.get('/api/reports').json()['reports'][0]['summary']
        for summary in (detail, listed):
            self.assertEqual(summary['overall_plagiarism_percentage'], 0)
            self.assertEqual(summary['semantic_plagiarism_percentage'], 100)
            self.assertEqual(summary['similarity_basis'], 'exact_matches_only')

    def test_restart_marks_interrupted_job_failed(self):
        with workspace_api.connection() as db:
            db.execute("INSERT INTO reports VALUES ('interrupted','test.pdf','2026-12-01','running',NULL,NULL)")
        workspace_api.register_workspace(FastAPI(), *self.args)
        job = self.client.get('/api/reports/interrupted').json()
        self.assertEqual(job['status'], 'failed')
        self.assertIn('restarted', job['error'])

    def test_queue_limit_rejects_new_upload(self):
        with workspace_api.connection() as db:
            db.executemany('INSERT INTO reports VALUES (?,?,?,?,?,?)', [(str(i), 'test.pdf', '2026-12-01', 'queued', None, None) for i in range(5)])
        self.assertEqual(self.upload().status_code, 429)
        self.assertFalse(self.saved)


if __name__ == '__main__':
    unittest.main()
