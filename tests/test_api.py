from io import BytesIO
from unittest.mock import Mock
import pytest
import numpy as np
from fastapi import HTTPException, UploadFile
from fastapi.testclient import TestClient
import app as api

REAL_REQUIRE_SEMANTIC = api.require_semantic_database


def test_nli_missing_cache_blocks_semantic_readiness(monkeypatch, tmp_path):
    monkeypatch.setenv('ASLOOB_SEMANTIC_VERIFIER', 'nli')
    monkeypatch.setenv('ASLOOB_VERIFIER_MODEL_PATH', str(tmp_path))
    monkeypatch.setattr(api, 'semantic_model_cached', lambda: True)
    result = api.semantic_database_status()
    assert result['ok'] is False
    assert 'not cached' in result['message']


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setattr(api, 'UPLOAD_DIR', tmp_path)
    monkeypatch.setattr(api, 'check_qdrant_connection', lambda: {'ok': True, 'points': 3})
    monkeypatch.setattr(api, 'require_semantic_database', lambda: None)
    monkeypatch.setattr(api, 'check_pdf_combined_plagiarism', lambda _: {'success': True, 'summary': {'total_sentences': 1, 'overall_plagiarism_percentage': 0}, 'results': []})
    monkeypatch.setattr(api, 'check_pdf_exact_plagiarism', lambda _: {'summary': {'total_sentences': 1, 'overall_plagiarism_percentage': 0}, 'results': []})
    monkeypatch.setattr(api, 'check_csrf', Mock())
    monkeypatch.setattr(api, 'reserve_usage', Mock())
    monkeypatch.setattr(api, 'finish_usage', Mock())
    identity = {'id': 'owner-1', 'email': 'owner@example.com', 'email_verified': True}
    previous_override = api.app.dependency_overrides.get(api.require_verified_user)
    api.app.dependency_overrides[api.require_verified_user] = lambda: identity
    test_client = TestClient(api.app)
    try:
        yield test_client
    finally:
        test_client.close()
        if previous_override is None:
            api.app.dependency_overrides.pop(api.require_verified_user, None)
        else:
            api.app.dependency_overrides[api.require_verified_user] = previous_override


def test_ut03_pdf_name_validation():
    api.validate_pdf_file(UploadFile(file=BytesIO(b'x'), filename='fixture.PDF'))
    for name in ['', 'fixture.txt']:
        with pytest.raises(HTTPException) as exc:
            api.validate_pdf_file(UploadFile(file=BytesIO(b'x'), filename=name))
        assert exc.value.status_code == 400


@pytest.mark.parametrize('path', ['/', '/combined'])
def test_web_routes_serve_react_build(client, monkeypatch, tmp_path, path):
    index = tmp_path / 'index.html'
    index.write_text('<!doctype html><div id="root"></div><script type="module" src="/assets/index-example.js"></script>', encoding='utf-8')
    monkeypatch.setattr(api, 'COMBINED_HTML_FILE', index)
    response = client.get(path)
    assert response.status_code == 200
    assert 'id="root"' in response.text
    assert 'workspace.js' not in response.text
    assert response.headers['X-Asloob-UI-Version'] == '8.0-react'
    assert 'no-store' in response.headers['Cache-Control']


def test_missing_react_build_has_setup_guidance(client, monkeypatch, tmp_path):
    monkeypatch.setattr(api, 'COMBINED_HTML_FILE', tmp_path / 'missing' / 'index.html')
    response = client.get('/')
    assert response.status_code == 503
    assert 'npm.cmd --prefix frontend run build' in response.json()['detail']


@pytest.mark.parametrize('delta', [-1,0,1])
def test_ut03_actual_upload_size_boundary(monkeypatch, tmp_path, delta):
    monkeypatch.setattr(api, 'UPLOAD_DIR', tmp_path)
    size = api.MAX_FILE_SIZE + delta
    upload = UploadFile(file=BytesIO(b'%PDF-' + b'x' * (size - 5)), filename='fixture.pdf')
    if delta > 0:
        with pytest.raises(HTTPException) as exc:
            api.save_uploaded_pdf(upload)
        assert exc.value.status_code == 400
        assert not list(tmp_path.iterdir())
    else:
        path = api.save_uploaded_pdf(upload)
        assert path.stat().st_size == size
        api.delete_uploaded_pdf(path)
        assert not path.exists()


def test_ut23_valid_response_and_cleanup(client, tmp_path):
    r = client.post('/api/check-plagiarism', files={'file': ('fixture.pdf', b'%PDF-fixture', 'application/pdf')})
    assert r.status_code == 200
    data = r.json()
    assert data['mode'] == 'exact_plus_semantic'
    assert data['file_name'] == 'fixture.pdf'
    assert data['summary']['overall_plagiarism_percentage'] == 0
    assert not list(tmp_path.iterdir())


def test_ut23_missing_file(client):
    assert client.post('/api/check-plagiarism').status_code == 422


def test_ut23_unsupported_file(client):
    assert client.post('/api/check-plagiarism', files={'file': ('fixture.txt', b'x', 'text/plain')}).status_code == 400


def test_ut23_database_unavailable(client, monkeypatch):
    monkeypatch.setattr(api, 'check_qdrant_connection', lambda: {'ok': False, 'message': 'fixture offline'})
    r = client.post('/api/check-plagiarism', files={'file': ('fixture.pdf', b'%PDF-fixture', 'application/pdf')})
    assert r.status_code == 503
    assert 'database' in r.json()['detail'].lower()


def test_ut23_processing_failure_cleanup(client, monkeypatch, tmp_path):
    monkeypatch.setattr(api, 'check_pdf_combined_plagiarism', Mock(side_effect=RuntimeError('fixture error')))
    r = client.post('/api/check-plagiarism', files={'file': ('fixture.pdf', b'%PDF-fixture', 'application/pdf')})
    assert r.status_code == 500
    assert 'checker error' in r.json()['detail'].lower()
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize('endpoint', ['/api/check-exact', '/api/check-plagiarism'])
def test_legacy_analysis_requires_verified_session(client, endpoint, tmp_path):
    api.app.dependency_overrides.pop(api.require_verified_user)
    response = client.post(endpoint, files={'file': ('fixture.pdf', b'%PDF-fixture', 'application/pdf')})
    assert response.status_code == 401
    api.check_csrf.assert_not_called()
    api.reserve_usage.assert_not_called()
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize('endpoint', ['/api/check-exact', '/api/check-plagiarism'])
def test_legacy_analysis_reserves_and_completes_usage(client, endpoint, tmp_path):
    response = client.post(endpoint, files={'file': ('fixture.pdf', b'%PDF-fixture', 'application/pdf')})
    assert response.status_code == 200
    api.check_csrf.assert_called_once()
    api.reserve_usage.assert_called_once()
    owner_id, job_id, size = api.reserve_usage.call_args.args
    assert owner_id == 'owner-1'
    assert size == len(b'%PDF-fixture')
    api.finish_usage.assert_called_once_with(job_id, succeeded=True)
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize(('endpoint', 'checker'), [
    ('/api/check-exact', 'check_pdf_exact_plagiarism'),
    ('/api/check-plagiarism', 'check_pdf_combined_plagiarism'),
])
def test_legacy_analysis_failure_releases_usage(client, monkeypatch, endpoint, checker, tmp_path):
    monkeypatch.setattr(api, checker, Mock(side_effect=RuntimeError('fixture error')))
    response = client.post(endpoint, files={'file': ('fixture.pdf', b'%PDF-fixture', 'application/pdf')})
    assert response.status_code == 500
    api.reserve_usage.assert_called_once()
    job_id = api.reserve_usage.call_args.args[1]
    api.finish_usage.assert_called_once_with(job_id, succeeded=False)
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize(('endpoint', 'checker'), [
    ('/api/check-exact', 'check_pdf_exact_plagiarism'),
    ('/api/check-plagiarism', 'check_pdf_combined_plagiarism'),
])
def test_empty_legacy_analysis_releases_usage(client, monkeypatch, endpoint, checker, tmp_path):
    monkeypatch.setattr(api, checker, lambda _: {'summary': {'total_sentences': 0}, 'results': []})
    response = client.post(endpoint, files={'file': ('empty.pdf', b'%PDF-fixture', 'application/pdf')})
    assert response.status_code == 400
    assert 'Urdu sentences' in response.json()['detail']
    api.reserve_usage.assert_called_once()
    job_id = api.reserve_usage.call_args.args[1]
    api.finish_usage.assert_called_once_with(job_id, succeeded=False)
    assert not list(tmp_path.iterdir())


def local_semantic_fixture(monkeypatch, tmp_path, count=7):
    vectors, metadata, threshold = tmp_path / 'vectors.npy', tmp_path / 'metadata.jsonl', tmp_path / 'threshold.json'
    np.save(vectors, np.zeros((count, 384), dtype=np.float32))
    metadata.write_text('{}\n' * count, encoding='utf-8')
    threshold.write_text('{"semantic_threshold": 0.83}', encoding='utf-8')
    monkeypatch.setattr(api, 'SEMANTIC_VECTOR_FILE', vectors)
    monkeypatch.setattr(api, 'SEMANTIC_METADATA_FILE', metadata)
    monkeypatch.setattr(api, 'SEMANTIC_THRESHOLD_FILE', threshold)
    monkeypatch.setattr(api, 'semantic_model_cached', lambda: True)
    monkeypatch.setattr(api, 'read_expansion_progress', lambda: {})


def test_health_reports_actual_numpy_rows(client, monkeypatch, tmp_path):
    local_semantic_fixture(monkeypatch, tmp_path, count=7)
    monkeypatch.setattr(api, 'semantic_backend', lambda: 'numpy')
    response = client.get('/api/health')
    assert response.status_code == 200
    semantic = response.json()['semantic_database']
    assert semantic['vector_count'] == 7
    assert semantic['dimension'] == 384
    assert semantic['backend'] == 'numpy'


def test_qdrant_health_uses_expanding_coverage(client, monkeypatch, tmp_path):
    local_semantic_fixture(monkeypatch, tmp_path)
    monkeypatch.setattr(api, 'semantic_backend', lambda: 'qdrant')
    status = {'ok': True, 'backend': 'qdrant', 'collection': 'asloob_semantic_full',
              'source_collection': 'asloob_exact_full', 'vector_count': 245678,
              'indexed_vectors': 230000, 'dimension': 384, 'metadata_ready': True,
              'expansion': {'status': 'running', 'source_total': 45595328, 'vector_count': 245678}}
    monkeypatch.setattr(api, 'get_semantic_status', lambda: status)
    response = client.get('/api/health')
    assert response.status_code == 200
    actual = response.json()['semantic_database']
    assert actual['vector_count'] == 245678
    assert actual['collection'] == 'asloob_semantic_full'
    assert actual['expansion']['source_total'] == 45595328


def test_unavailable_qdrant_backend_never_falls_back_to_local_vectors(client, monkeypatch, tmp_path):
    local_semantic_fixture(monkeypatch, tmp_path, count=7)
    monkeypatch.setattr(api, 'semantic_backend', lambda: 'qdrant')
    monkeypatch.setattr(api, 'get_semantic_status', lambda: {
        'ok': False, 'backend': 'qdrant', 'vector_count': 0, 'message': 'The expansion index is unavailable.'})
    response = client.get('/api/health')
    assert response.status_code == 503
    assert response.json()['semantic_database']['vector_count'] == 0
    assert response.json()['semantic_database']['backend'] == 'qdrant'
    with pytest.raises(HTTPException, match='expansion index'):
        REAL_REQUIRE_SEMANTIC()


def test_combined_api_keeps_actual_search_coverage(client, monkeypatch):
    monkeypatch.setattr(api, 'require_semantic_database', lambda: {
        'vector_count': 123000, 'backend': 'qdrant', 'collection': 'asloob_semantic_full',
        'source_collection': 'asloob_exact_full'})
    monkeypatch.setattr(api, 'check_pdf_combined_plagiarism', lambda _: {
        'summary': {'total_sentences': 1}, 'semantic_database_vectors': 123456})
    response = client.post('/api/check-plagiarism', files={'file': ('fixture.pdf', b'%PDF-fixture', 'application/pdf')})
    assert response.status_code == 200
    assert response.json()['semantic_database_vectors'] == 123456
    assert response.json()['semantic_database_collection'] == 'asloob_semantic_full'
