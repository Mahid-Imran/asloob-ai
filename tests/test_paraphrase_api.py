from datetime import datetime, timezone
import json
from unittest.mock import Mock

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
import pytest

from src import paraphrase_api as module
from src.accounts import require_verified_user
from src.local_generation import GenerationError, Settings

TEXT = 'پاکستان میں آج موسم خوشگوار ہے۔'
REQUEST = {'text': TEXT, 'alternatives': 2, 'protected_terms': []}


@pytest.fixture
def site(monkeypatch, tmp_path):
    monkeypatch.setenv('ASLOOB_WRITING_REQUESTS_PER_HOUR', '10')
    monkeypatch.setenv('ASLOOB_WORKSPACE', str(tmp_path))
    monkeypatch.setattr(module, 'check_csrf', Mock())
    monkeypatch.setattr(module.generation, 'ensure_ready', lambda: Settings('fixture-model', 'fixture-private-key'))
    monkeypatch.setattr(module.paraphraser, 'validate_model_files', lambda: None)
    rewrite = Mock(return_value={'original_text': TEXT, 'alternatives': [{'id': 1, 'text': 'متبادل اردو عبارت', 'status': 'checks_passed'}]})
    monkeypatch.setattr(module.paraphraser, 'paraphrase', rewrite)
    state = {'id': 'owner-one', 'email_verified': True}
    exact, semantic = Mock(), Mock()
    app = FastAPI()
    module.register_paraphrasing(app, exact, semantic)
    app.dependency_overrides[require_verified_user] = lambda: state
    with TestClient(app) as client:
        yield {'client': client, 'app': app, 'user': state, 'rewrite': rewrite,
               'exact': exact, 'semantic': semantic}


def insert(job_id, user_id, status='completed'):
    with module.connection() as db:
        db.execute('INSERT INTO paraphrases(id,user_id,created_at,status,request) VALUES(?,?,?,?,?)',
                   (job_id, user_id, datetime.now(timezone.utc).isoformat(), status, json.dumps(REQUEST)))
        db.execute('INSERT INTO paraphrase_requests VALUES (?,?,?)', (job_id, user_id, datetime.now(timezone.utc).isoformat()))


def test_job_persists_original_and_private_result(site):
    client = site['client']
    response = client.post('/api/paraphrases', json=REQUEST)
    assert response.status_code == 202
    job_id = response.json()['id']
    saved = client.get('/api/paraphrases/' + job_id).json()
    assert saved['status'] == 'completed'
    assert saved['input']['text'] == TEXT
    assert saved['result']['original_text'] == TEXT
    site['exact'].assert_called_once()
    site['semantic'].assert_called_once()
    site['rewrite'].assert_called_once_with(**REQUEST)
    assert len(client.get('/api/paraphrases').json()['jobs']) == 1


def test_cross_account_read_list_and_delete_are_blocked(site):
    client = site['client']
    job_id = client.post('/api/paraphrases', json=REQUEST).json()['id']
    site['user']['id'] = 'other-owner'
    assert client.get('/api/paraphrases/' + job_id).status_code == 404
    assert client.delete('/api/paraphrases/' + job_id).status_code == 404
    assert client.get('/api/paraphrases').json()['jobs'] == []
    site['user']['id'] = 'owner-one'
    assert client.delete('/api/paraphrases/' + job_id).json()['deleted']
    assert client.get('/api/paraphrases/' + job_id).status_code == 404


def test_configuration_never_exposes_key(site):
    data = site['client'].get('/api/paraphrasing/config').json()
    assert data['configured'] is True
    assert data['external_processing'] is False
    assert data['provider'] == 'Local Qwen3'
    assert 'fixture-private-key' not in json.dumps(data)


def test_missing_configuration_cannot_queue_generation(site, monkeypatch):
    monkeypatch.setattr(module.generation, 'ensure_ready', Mock(side_effect=GenerationError('Not configured')))
    assert site['client'].get('/api/paraphrasing/config').json()['configured'] is False
    assert site['client'].post('/api/paraphrases', json=REQUEST).status_code == 503
    site['rewrite'].assert_not_called()


def test_csrf_and_invalid_text_are_rejected_before_generation(site, monkeypatch):
    def reject(_):
        raise HTTPException(403, 'CSRF failed')
    monkeypatch.setattr(module, 'check_csrf', reject)
    assert site['client'].post('/api/paraphrases', json=REQUEST).status_code == 403
    monkeypatch.setattr(module, 'check_csrf', lambda _: None)
    assert site['client'].post('/api/paraphrases', json={**REQUEST, 'text': 'English only input'}).status_code == 422
    assert site['client'].post('/api/paraphrases', json={**REQUEST, 'alternatives': 4}).status_code == 422
    site['rewrite'].assert_not_called()


def test_service_failure_is_not_saved_as_success(site):
    site['rewrite'].side_effect = RuntimeError('fixture-private-key provider details')
    job_id = site['client'].post('/api/paraphrases', json=REQUEST).json()['id']
    saved = site['client'].get('/api/paraphrases/' + job_id).json()
    assert saved['status'] == 'failed'
    assert saved['result'] is None
    assert 'fixture-private-key' not in saved['error']


def test_all_uncertain_alternatives_have_review_status(site):
    site['rewrite'].return_value['alternatives'][0]['status'] = 'needs_review'
    job_id = site['client'].post('/api/paraphrases', json=REQUEST).json()['id']
    assert site['client'].get('/api/paraphrases/' + job_id).json()['status'] == 'needs_review'


def test_queue_and_preview_rate_limits(site):
    insert('active-owner', 'owner-one', 'queued')
    assert site['client'].post('/api/paraphrases', json=REQUEST).status_code == 409
    assert site['client'].delete('/api/paraphrases/active-owner').status_code == 409
    with module.connection() as db:
        db.execute('DELETE FROM paraphrases')
    for i in range(4):
        insert('queue-' + str(i), 'other-' + str(i), 'queued')
    assert site['client'].post('/api/paraphrases', json=REQUEST).status_code == 429
    with module.connection() as db:
        db.execute('DELETE FROM paraphrases')
    for i in range(10):
        insert('recent-' + str(i), 'owner-one')
    assert site['client'].post('/api/paraphrases', json=REQUEST).status_code == 429
    site['rewrite'].assert_not_called()


def test_restart_recovers_interrupted_job_without_retrying_paid_call(site):
    insert('interrupted', 'owner-one', 'running')
    with TestClient(site['app']) as restarted:
        saved = restarted.get('/api/paraphrases/interrupted').json()
    assert saved['status'] == 'failed'
    assert 'restarted' in saved['error']
    site['rewrite'].assert_not_called()


def test_deleting_history_does_not_reset_provider_request_limit(site):
    for index in range(10):
        job_id = 'quota-' + str(index)
        insert(job_id, 'owner-one')
        assert site['client'].delete('/api/paraphrases/' + job_id).status_code == 200
    assert site['client'].get('/api/paraphrases').json()['jobs'] == []
    assert site['client'].post('/api/paraphrases', json=REQUEST).status_code == 429
    site['rewrite'].assert_not_called()


def test_anonymous_requests_cannot_reach_paraphrasing(monkeypatch, tmp_path):
    monkeypatch.setenv('ASLOOB_WORKSPACE', str(tmp_path))
    app = FastAPI()
    module.register_paraphrasing(app, Mock(), Mock())
    with TestClient(app) as client:
        assert client.get('/api/paraphrasing/config').status_code == 401
        assert client.post('/api/paraphrases', json=REQUEST).status_code == 401
