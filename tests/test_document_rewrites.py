from datetime import datetime, timezone
from io import BytesIO
import json
from unittest.mock import Mock
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from src import document_rewrites as module, document_store, workspace_api
from src.accounts import require_verified_user
from src.local_generation import Settings

REPORT_ID = 'a' * 32
A = 'یہ ایک اہم اردو جملہ ہے۔'
B = 'یہ دوسری اصل عبارت محفوظ رہے گی۔'
REWRITE = 'یہ اردو کا ایک اہم جملہ ہے۔'


@pytest.fixture
def site(monkeypatch, tmp_path):
    monkeypatch.setattr(workspace_api, 'STORE', tmp_path)
    monkeypatch.setenv('ASLOOB_WORKSPACE', str(tmp_path))
    monkeypatch.setattr(module, 'check_csrf', Mock())
    monkeypatch.setattr(module.generation, 'ensure_ready', lambda: Settings('fixture', 'private-fixture'))
    monkeypatch.setattr(module.paraphraser, 'validate_model_files', lambda: None)
    generate = Mock(side_effect=lambda text, **kwargs: {'original_text': text, 'alternatives': [
        {'id': 1, 'text': REWRITE, 'status': 'checks_passed', 'warnings': []}]})
    monkeypatch.setattr(module.paraphraser, 'paraphrase', generate)
    report = {'summary': {'total_sentences': 3}, 'results': [
        {'page_number': 1, 'uploaded_sentence': A, 'classification': 'exact'},
        {'page_number': 1, 'uploaded_sentence': B, 'classification': 'original'},
        {'page_number': 1, 'uploaded_sentence': A, 'classification': 'semantic'}]}
    with workspace_api.connection() as db:
        db.execute('INSERT INTO reports VALUES (?,?,?,?,?,?,?)', (REPORT_ID, 'fixture.pdf', '2026-12-20', 'completed', None, json.dumps(report), 'owner'))
    manifest = document_store.build_manifest([{'page_number': 1, 'text': f'Header\n{A}\n{B}\n{A}\nFooter'}], report['results'])
    path = document_store.directory(tmp_path, REPORT_ID)
    path.mkdir(parents=True)
    (path / 'original.pdf').write_bytes(b'private PDF fixture')
    (path / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False), encoding='utf-8')
    _, digest = document_store.load(tmp_path, REPORT_ID)
    with module.connection() as db:
        db.execute('INSERT INTO inspections VALUES(?,?,?,?,?,?,?,?,?)', (REPORT_ID, 'owner', '2026-12-20', 'completed', module.document_inspection.cache_key(digest),
                   json.dumps([{'sentence_id': i, 'reason': 'Consider clearer wording.', 'category': 'wording'} for i in [0, 2]]), 3, None, 1))
    user = {'id': 'owner', 'email_verified': True}
    app = FastAPI()
    module.register_document_rewrites(app, Mock(), Mock())
    app.dependency_overrides[require_verified_user] = lambda: user
    with TestClient(app) as client:
        yield {'client': client, 'user': user, 'generate': generate, 'path': path, 'app': app}


def base():
    return '/api/reports/' + REPORT_ID


def test_document_preview_groups_adjacent_suggestions_in_context():
    report = {'results': [{'page_number': 1, 'uploaded_sentence': s} for s in [A, B]]}
    manifest = document_store.build_manifest([{'page_number': 1, 'text': f'Heading\n{A}\n{B}\nFooter'}], report['results'])
    preview = module.document_preview(manifest, [{'sentence_id': i, 'reason': 'Improve clarity'} for i in [0, 1]])
    assert len(preview['parts']) == 1
    marks = [s for s in preview['pages'][0]['segments'] if s['highlighted']]
    assert marks[0]['text'] == f'{A}\n{B}'
    assert ''.join(s['text'] for s in preview['pages'][0]['segments']) == manifest['pages'][0]['text']


def test_interrupted_document_counts_unfinished_text_as_retained():
    row = dict(id='job', report_id=REPORT_ID, created_at='2026-12-26', status='interrupted', error='Restarted',
               items=json.dumps([{'sentence_id': 0, 'status': 'queued'}, {'sentence_id': 1, 'status': 'running'}]))
    assert module.public_job(row)['document_summary']['retained'] == 2


def test_whole_document_approval_and_safe_download(site):
    site['generate'].side_effect = [
        {'alternatives': [{'id': 1, 'text': 'Uncertain wording', 'status': 'needs_review', 'warnings': ['Check meaning']},
                          {'id': 2, 'text': REWRITE, 'status': 'checks_passed', 'warnings': []}]},
        {'alternatives': [{'id': 1, 'text': 'Unsafe changed fact', 'status': 'needs_review', 'warnings': ['Check facts']}]}]
    client = site['client']
    response = client.post(base() + '/rewrites', json={'whole_document': True})
    assert response.status_code == 202
    endpoint = base() + '/rewrites/' + response.json()['id']
    job = client.get(endpoint).json()
    assert job['document_summary'] == {'suggested': 2, 'updated': 1, 'retained': 1, 'processed': 2}
    assert REWRITE in ''.join(s['text'] for p in job['document']['pages'] for s in p['segments'])
    exported = client.post(endpoint + '/document')
    assert exported.status_code == 200
    with ZipFile(BytesIO(exported.content)) as archive:
        root = ET.fromstring(archive.read('word/document.xml'))
    texts = [node.text for node in root.findall('.//{http://schemas.openxmlformats.org/wordprocessingml/2006/main}t')]
    assert texts == ['Header', REWRITE, B, A, 'Footer']
    site['user']['id'] = 'other'
    assert client.post(endpoint + '/document').status_code == 404


def test_no_checked_changes_cannot_claim_updated_download(site):
    site['generate'].side_effect = lambda *a, **k: {'alternatives': [{'id': 1, 'text': 'Uncertain', 'status': 'needs_review', 'warnings': ['Check meaning']}]}
    client = site['client']
    response = client.post(base() + '/rewrites', json={'whole_document': True})
    assert client.post(base() + '/rewrites/' + response.json()['id'] + '/document').status_code == 422


def test_whole_document_approval_handles_more_than_five_recommendations(site):
    report = {'results': [{'page_number': 1, 'uploaded_sentence': A, 'classification': 'original'} for _ in range(8)]}
    with workspace_api.connection() as db:
        db.execute('UPDATE reports SET report=? WHERE id=?', (json.dumps(report), REPORT_ID))
    manifest = document_store.build_manifest([{'page_number': 1, 'text': '\n'.join([A] * 8)}], report['results'])
    (site['path'] / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False), encoding='utf-8')
    digest = document_store.load(workspace_api.STORE, REPORT_ID)[1]
    with module.connection() as db:
        db.execute('UPDATE inspections SET manifest_hash=?,recommendations=? WHERE report_id=?',
                   (module.document_inspection.cache_key(digest), json.dumps([{'sentence_id': i, 'reason': 'Improve wording', 'category': 'wording'} for i in range(8)]), REPORT_ID))
    response = site['client'].post(base() + '/rewrites', json={'whole_document': True})
    assert response.status_code == 202
    assert site['generate'].call_count == 8
    assert site['client'].post(base() + '/rewrites/' + response.json()['id'] + '/document').status_code == 200


def test_legacy_review_requires_fresh_local_inspection(site):
    with module.connection() as db:
        db.execute("UPDATE inspections SET manifest_hash='legacy-cloud-digest'")
    response = site['client'].get(base() + '/improvements')
    assert response.json()['inspection']['status'] == 'not_started'
    assert response.json()['suggestions'] == []
    assert site['client'].post(base() + '/rewrites', json={'sentence_ids': [0]}).status_code == 409
    site['generate'].assert_not_called()


def test_restart_refunds_unstarted_local_inspection_batches(site):
    from src import paraphrase_api
    paraphrase_api.reserve_provider_requests('owner', 4, 'interrupted-inspection')
    with module.connection() as db:
        db.execute("UPDATE inspections SET status='running'")
        db.execute('INSERT INTO inspection_reservations VALUES(?,?,?,?,?)',
                   (REPORT_ID, 'interrupted-inspection', 'owner', 4, 1))
    with TestClient(site['app']) as restarted:
        review = restarted.get(base() + '/improvements').json()
    assert review['inspection']['status'] == 'interrupted'
    with paraphrase_api.connection() as db:
        assert db.execute('SELECT count(*) FROM paraphrase_requests').fetchone()[0] == 1
    with module.connection() as db:
        assert db.execute('SELECT count(*) FROM inspection_reservations').fetchone()[0] == 0


def test_review_is_opt_in_and_does_not_call_generator(site):
    response = site['client'].get(base() + '/improvements')
    assert response.status_code == 200
    assert [item['sentence_id'] for item in response.json()['suggestions']] == [0, 2]
    site['generate'].assert_not_called()


def test_only_approved_occurrence_is_exported_and_other_text_survives(site):
    client = site['client']
    created = client.post(base() + '/rewrites', json={'sentence_ids': [2]})
    assert created.status_code == 202
    job_id = created.json()['id']
    site['generate'].assert_called_once_with(A, alternatives=2)
    assert client.get(base() + '/improvements').json()['generated_sentence_ids'] == [2]
    endpoint = base() + '/rewrites/' + job_id + '/export'
    assert client.post(endpoint, json={'replacements': [{'sentence_id': 2, 'alternative_id': 1}]}).status_code == 422
    exported = client.post(endpoint, json={'approved': True, 'replacements': [{'sentence_id': 2, 'alternative_id': 1}]})
    assert exported.status_code == 200
    assert exported.headers['content-type'].endswith('wordprocessingml.document')
    with ZipFile(BytesIO(exported.content)) as archive:
        root = ET.fromstring(archive.read('word/document.xml'))
    texts = [node.text for node in root.findall('.//{http://schemas.openxmlformats.org/wordprocessingml/2006/main}t')]
    assert texts == ['Header', A, B, REWRITE, 'Footer']
    assert (site['path'] / 'original.pdf').read_bytes() == b'private PDF fixture'


def test_old_report_requires_reupload_before_generation(site):
    (site['path'] / 'manifest.json').unlink()
    assert site['client'].get(base() + '/improvements').json()['document_available'] is False
    assert site['client'].post(base() + '/rewrites', json={'sentence_ids': [0]}).status_code == 409
    site['generate'].assert_not_called()


def test_owner_checks_cover_review_generation_and_export(site):
    client = site['client']
    job_id = client.post(base() + '/rewrites', json={'sentence_ids': [0]}).json()['id']
    site['user']['id'] = 'other'
    assert client.get(base() + '/improvements').status_code == 404
    assert client.get(base() + '/rewrites/' + job_id).status_code == 404
    assert client.post(base() + '/rewrites', json={'sentence_ids': [0]}).status_code == 404
    assert client.post(base() + '/rewrites/' + job_id + '/export', json={'approved': True, 'replacements': [{'sentence_id': 0, 'alternative_id': 1}]}).status_code == 404


def test_unselected_unknown_duplicate_and_changed_source_are_rejected(site):
    client = site['client']
    assert client.post(base() + '/rewrites', json={'sentence_ids': [0, 0]}).status_code == 422
    assert client.post(base() + '/rewrites', json={'sentence_ids': [1]}).status_code == 422
    job_id = client.post(base() + '/rewrites', json={'sentence_ids': [0]}).json()['id']
    endpoint = base() + '/rewrites/' + job_id + '/export'
    assert client.post(endpoint, json={'approved': True, 'replacements': [{'sentence_id': 2, 'alternative_id': 1}]}).status_code == 422
    with (site['path'] / 'manifest.json').open('a') as file:
        file.write(' ')
    assert client.post(endpoint, json={'approved': True, 'replacements': [{'sentence_id': 0, 'alternative_id': 1}]}).status_code == 409


def test_provider_failure_keeps_completed_items_and_stops_further_calls(site):
    site['generate'].side_effect = [ {'alternatives': [{'id': 1, 'text': REWRITE, 'status': 'checks_passed'}]}, RuntimeError('private secret') ]
    created = site['client'].post(base() + '/rewrites', json={'sentence_ids': [0, 2]})
    job = site['client'].get(base() + '/rewrites/' + created.json()['id']).json()
    assert job['status'] == 'partial'
    assert job['items'][0]['status'] == 'ready'
    assert job['items'][1]['status'] == 'failed'
    assert 'private secret' not in json.dumps(job)


def test_report_deletion_is_blocked_during_generation(site):
    with module.connection() as db:
        db.execute('INSERT INTO rewrites VALUES(?,?,?,?,?,?,?,?)', ('b' * 32, REPORT_ID, 'owner', datetime.now(timezone.utc).isoformat(), 'queued', 'hash', '[]', None))
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as failure:
        module.ensure_deletable(REPORT_ID, 'owner')
    assert failure.value.status_code == 409


def test_total_failure_does_not_claim_completed_suggestions(site):
    site['generate'].side_effect = module.generation.GenerationError('Local Qwen3 is temporarily unavailable.')
    created = site['client'].post(base() + '/rewrites', json={'sentence_ids': [0, 2]})
    job = site['client'].get(base() + '/rewrites/' + created.json()['id']).json()
    assert job['status'] == 'failed'
    assert 'No replacements were generated' in job['error']
    assert job['items'][1]['status'] == 'skipped'
    assert 'Not attempted' in job['items'][1]['error']
    assert site['generate'].call_count == 1
    from src.paraphrase_api import connection as request_connection
    with request_connection() as db:
        assert db.execute('SELECT count(*) FROM paraphrase_requests WHERE user_id=?', ('owner',)).fetchone()[0] == 1


def test_startup_returns_only_never_attempted_legacy_slots(site):
    from src.paraphrase_api import reserve_provider_requests, connection as request_connection
    job_id = 'c' * 32
    reserve_provider_requests('owner', 3, job_id)
    reserve_provider_requests('other', 1, 'other-job')
    items = [{'status': status} for status in ['ready', 'failed', 'skipped']]
    with module.connection() as db:
        db.execute('INSERT INTO rewrites VALUES(?,?,?,?,?,?,?,?)', (job_id, REPORT_ID, 'owner', '2026-12-20', 'partial', 'digest', json.dumps(items), 'Failure'))
    for _ in range(2):
        for handler in site['app'].router.on_startup:
            handler()
    with request_connection() as db:
        assert db.execute('SELECT count(*) FROM paraphrase_requests WHERE user_id=?', ('owner',)).fetchone()[0] == 2
        assert db.execute('SELECT count(*) FROM paraphrase_requests WHERE user_id=?', ('other',)).fetchone()[0] == 1


def test_generated_sentence_ids_include_history_outside_recent_ten_runs(site):
    with module.connection() as db:
        for index in range(11):
            items = [{'sentence_id': 0 if index == 0 else 2, 'status': 'ready'}]
            db.execute('INSERT INTO rewrites VALUES(?,?,?,?,?,?,?,?)', (str(index), REPORT_ID, 'owner', f'2026-12-{index + 1:02d}', 'completed', 'digest', json.dumps(items), None))
        db.execute('INSERT INTO rewrites VALUES(?,?,?,?,?,?,?,?)', ('other', REPORT_ID, 'other', '2026-12-20', 'completed', 'digest', json.dumps([{'sentence_id': 99, 'status': 'ready'}]), None))
    response = site['client'].get(base() + '/improvements').json()
    assert len(response['jobs']) == 10
    assert response['generated_sentence_ids'] == [0, 2]
