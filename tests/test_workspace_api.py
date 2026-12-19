import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from src import workspace_api


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.old_store = workspace_api.STORE
        self.addCleanup(setattr, workspace_api, 'STORE', self.old_store)
        workspace_api.STORE = Path(self.directory.name)
        self.saved = []
        self.failure = None
        self.available = True
        self.checker_vector_count = None
        self.semantic_coverage = {'vector_count': 234567, 'backend': 'qdrant',
                                  'collection': 'asloob_semantic_full', 'source_collection': 'asloob_exact_full'}
        self.user = {'id': 'owner-1', 'email': 'owner@example.com', 'email_verified': True}
        self.check_csrf = Mock()
        self.reserve_usage = Mock()
        self.finish_usage = Mock()
        self.reconcile_usage = Mock()
        for name in ('check_csrf', 'reserve_usage', 'finish_usage', 'reconcile_usage'):
            replacement = patch.object(workspace_api, name, getattr(self, name))
            replacement.start()
            self.addCleanup(replacement.stop)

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
            report = {'summary': {'total_sentences': 1, 'overall_plagiarism_percentage': 0}, 'exact_matches': [], 'semantic_matches': [], 'original': []}
            if self.checker_vector_count is not None:
                report['semantic_database_vectors'] = self.checker_vector_count
            return report

        self.args = (lambda file: None, save, lambda path: path.unlink(missing_ok=True), ready, lambda: dict(self.semantic_coverage), check)
        self.app = FastAPI()
        self.app.dependency_overrides[workspace_api.require_verified_user] = lambda: self.user
        workspace_api.register_workspace(self.app, *self.args)
        self.client = TestClient(self.app)
        self.addCleanup(self.client.close)

    def upload(self):
        return self.client.post('/api/analyses', files={'file': ('urdu.pdf', b'%PDF-test', 'application/pdf')})

    def insert_report(self, report_id, *, user_id='owner-1', status='completed', report=None):
        with workspace_api.connection() as db:
            db.execute(
                'INSERT INTO reports (id,file_name,created_at,status,error,report,user_id) VALUES (?,?,?,?,?,?,?)',
                (report_id, 'test.pdf', '2026-12-01', status, None, report, user_id),
            )

    def test_report_is_saved_and_upload_removed(self):
        response = self.upload()
        self.assertEqual(response.status_code, 202)
        job = self.client.get('/api/reports/' + response.json()['id']).json()
        self.assertEqual(job['status'], 'completed')
        self.assertEqual(job['report']['file_name'], 'urdu.pdf')
        self.assertEqual(job['report']['exact_database_collection'], 'asloob_exact_full')
        self.assertEqual(job['report']['exact_database_points'], 45579828)
        self.assertEqual(job['report']['semantic_database_vectors'], 234567)
        self.assertEqual(job['report']['semantic_database_collection'], 'asloob_semantic_full')
        self.assertEqual(len(self.client.get('/api/reports').json()['reports']), 1)
        self.assertFalse(self.saved[0].exists())
        self.reserve_usage.assert_called_once_with('owner-1', job['id'], len(b'%PDF-test'))
        self.finish_usage.assert_called_once_with(job['id'], succeeded=True)
        self.check_csrf.assert_called_once()

    def test_report_uses_actual_checker_coverage_when_index_grows(self):
        self.checker_vector_count = 250000
        created = self.upload().json()
        job = self.client.get('/api/reports/' + created['id']).json()
        self.assertEqual(job['report']['semantic_database_vectors'], 250000)

    def test_missing_semantic_coverage_is_not_invented(self):
        self.semantic_coverage = {}
        created = self.upload().json()
        job = self.client.get('/api/reports/' + created['id']).json()
        self.assertIsNone(job['report']['semantic_database_vectors'])

    def test_failed_job_is_visible_and_upload_removed(self):
        self.failure = 'Unreadable document'
        response = self.upload()
        job = self.client.get('/api/reports/' + response.json()['id']).json()
        self.assertEqual(job['status'], 'failed')
        self.assertEqual(job['error'], self.failure)
        self.assertFalse(self.saved[0].exists())
        self.finish_usage.assert_called_once_with(job['id'], succeeded=False)

    def test_unavailable_service_does_not_save_upload(self):
        self.available = False
        self.assertEqual(self.upload().status_code, 503)
        self.assertFalse(self.saved)
        self.reserve_usage.assert_not_called()

    def test_unknown_report_is_404(self):
        self.assertEqual(self.client.get('/api/reports/missing').status_code, 404)

    def test_report_list_only_contains_owned_reports(self):
        self.insert_report('mine')
        self.insert_report('someone-elses', user_id='owner-2')
        self.insert_report('legacy-without-owner', user_id=None)
        response = self.client.get('/api/reports')
        self.assertEqual(response.status_code, 200)
        self.assertEqual([report['id'] for report in response.json()['reports']], ['mine'])

    def test_other_users_report_detail_is_404(self):
        self.insert_report('private', user_id='owner-2')
        self.assertEqual(self.client.get('/api/reports/private').status_code, 404)

    def test_other_users_report_cannot_be_deleted(self):
        self.insert_report('private', user_id='owner-2')
        self.assertEqual(self.client.delete('/api/reports/private').status_code, 404)
        with workspace_api.connection() as db:
            self.assertEqual(db.execute('SELECT user_id FROM reports WHERE id=?', ('private',)).fetchone()[0], 'owner-2')

    def test_anonymous_users_cannot_access_reports_or_create_analysis(self):
        self.insert_report('mine')
        self.app.dependency_overrides.pop(workspace_api.require_verified_user)
        for method, path in (('get', '/api/reports'), ('get', '/api/reports/mine'), ('delete', '/api/reports/mine')):
            with self.subTest(method=method, path=path):
                self.assertEqual(getattr(self.client, method)(path).status_code, 401)
        self.assertEqual(self.upload().status_code, 401)
        self.assertFalse(self.saved)
        self.reserve_usage.assert_not_called()

    def test_delete_owned_finished_report_retains_other_reports(self):
        self.insert_report('mine')
        self.insert_report('someone-elses', user_id='owner-2')
        response = self.client.delete('/api/reports/mine')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {'deleted': True})
        self.assertEqual(self.client.get('/api/reports/mine').status_code, 404)
        with workspace_api.connection() as db:
            self.assertEqual([row['id'] for row in db.execute('SELECT id FROM reports')], ['someone-elses'])
        self.check_csrf.assert_called_once()

    def test_delete_owned_in_progress_report_is_rejected(self):
        for status in ('queued', 'running'):
            with self.subTest(status=status):
                self.insert_report(status, status=status)
                self.assertEqual(self.client.delete('/api/reports/' + status).status_code, 409)
                self.assertEqual(self.client.get('/api/reports/' + status).json()['status'], status)

    def test_quota_rejection_removes_upload_without_creating_report(self):
        self.reserve_usage.side_effect = HTTPException(429, 'Monthly limit reached')
        self.assertEqual(self.upload().status_code, 429)
        self.assertFalse(self.saved[0].exists())
        self.assertEqual(self.client.get('/api/reports').json()['reports'], [])
        job_id = self.reserve_usage.call_args.args[1]
        self.finish_usage.assert_called_once_with(job_id, succeeded=False)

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
            db.execute('INSERT INTO reports (id,file_name,created_at,status,error,report,user_id) VALUES (?,?,?,?,?,?,?)', ('legacy', 'mixed.pdf', '2026-12-01', 'completed', None, stored, 'owner-1'))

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
            db.execute('INSERT INTO reports (id,file_name,created_at,status,error,report,user_id) VALUES (?,?,?,?,?,?,?)', ('semantic-only', 'semantic.pdf', '2026-12-01', 'completed', None, json.dumps(report), 'owner-1'))
        detail = self.client.get('/api/reports/semantic-only').json()['report']['summary']
        listed = self.client.get('/api/reports').json()['reports'][0]['summary']
        for summary in (detail, listed):
            self.assertEqual(summary['overall_plagiarism_percentage'], 0)
            self.assertEqual(summary['semantic_plagiarism_percentage'], 100)
            self.assertEqual(summary['similarity_basis'], 'exact_matches_only')

    def test_restart_marks_interrupted_job_failed(self):
        self.insert_report('interrupted', status='running')
        self.insert_report('finished', status='completed')
        self.insert_report('old-failure', status='failed')
        restart_app = FastAPI()
        workspace_api.register_workspace(restart_app, *self.args)
        self.assertEqual(self.client.get('/api/reports/interrupted').json()['status'], 'running')
        with TestClient(restart_app):
            pass
        job = self.client.get('/api/reports/interrupted').json()
        self.assertEqual(job['status'], 'failed')
        self.assertIn('restarted', job['error'])
        self.finish_usage.assert_called_once_with('interrupted', succeeded=False)
        self.reconcile_usage.assert_called_once_with(['finished'])

    def test_queue_limit_rejects_new_upload(self):
        for i in range(5):
            self.insert_report(str(i), user_id='owner-' + str(i + 2), status='queued')
        self.assertEqual(self.upload().status_code, 429)
        self.assertFalse(self.saved)

    def test_per_user_queue_limit_rejects_new_upload(self):
        for i in range(3):
            self.insert_report(str(i), status='queued')
        self.assertEqual(self.upload().status_code, 429)
        self.assertFalse(self.saved)


if __name__ == '__main__':
    unittest.main()
