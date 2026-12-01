from io import BytesIO
from unittest.mock import Mock
import pytest
from fastapi import HTTPException, UploadFile
from fastapi.testclient import TestClient
import app as api


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setattr(api, 'UPLOAD_DIR', tmp_path)
    monkeypatch.setattr(api, 'check_qdrant_connection', lambda: {'ok': True, 'points': 3})
    monkeypatch.setattr(api, 'require_semantic_database', lambda: None)
    monkeypatch.setattr(api, 'check_pdf_combined_plagiarism', lambda _: {'success': True, 'summary': {'overall_plagiarism_percentage': 0}, 'results': []})
    return TestClient(api.app)


def test_ut03_pdf_name_validation():
    api.validate_pdf_file(UploadFile(file=BytesIO(b'x'), filename='fixture.PDF'))
    for name in ['', 'fixture.txt']:
        with pytest.raises(HTTPException) as exc:
            api.validate_pdf_file(UploadFile(file=BytesIO(b'x'), filename=name))
        assert exc.value.status_code == 400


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
