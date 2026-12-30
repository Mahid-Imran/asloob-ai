import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from src.public_gateway import PCRelayMiddleware
from src import accounts


def site(monkeypatch, tmp_path, enabled=True):
    if enabled:
        key = tmp_path / 'relay.key'
        key.write_text('a' * 64)
        monkeypatch.setenv('ASLOOB_PC_RELAY_KEY_FILE', str(key))
        monkeypatch.setenv('ASLOOB_ENV', 'production')
        monkeypatch.setenv('ASLOOB_PUBLIC_URL', 'https://asloob-ai.amplify.app')
    else:
        monkeypatch.delenv('ASLOOB_PC_RELAY_KEY_FILE', raising=False)
    app = FastAPI()
    @app.get('/api/test')
    def endpoint(request: Request):
        return {'ok': True, 'relay_header_visible': 'x-asloob-relay-token' in request.headers}
    @app.get('/private-file')
    def private(): return {'private': True}
    app.add_middleware(PCRelayMiddleware)
    return TestClient(app)


def test_local_mode_remains_unchanged(monkeypatch, tmp_path):
    with site(monkeypatch, tmp_path, False) as client:
        assert client.get('/api/test').status_code == 200


def test_public_relay_rejects_missing_wrong_and_duplicate_credentials(monkeypatch, tmp_path):
    with site(monkeypatch, tmp_path) as client:
        for headers in [{}, {'x-asloob-relay-token': 'wrong'},
                        [('x-asloob-relay-token', 'a' * 64), ('x-asloob-relay-token', 'a' * 64)]]:
            assert client.get('/api/test', headers=headers).status_code == 404
        assert client.get('/private-file', headers={'x-asloob-relay-token': 'a' * 64}).status_code == 404
        assert client.get('/docs', headers={'x-asloob-relay-token': 'a' * 64}).status_code == 404


def test_secret_is_consumed_before_application_code(monkeypatch, tmp_path):
    with site(monkeypatch, tmp_path) as client:
        result = client.get('/api/test', headers={'x-asloob-relay-token': 'a' * 64})
        assert result.status_code == 200
        assert result.json() == {'ok': True, 'relay_header_visible': False}


def test_public_mode_requires_https_and_production(monkeypatch, tmp_path):
    key=tmp_path/'key'; key.write_text('a' * 64)
    monkeypatch.setenv('ASLOOB_PC_RELAY_KEY_FILE', str(key))
    monkeypatch.setenv('ASLOOB_ENV', 'development')
    monkeypatch.setenv('ASLOOB_PUBLIC_URL', 'https://asloob-ai.amplify.app')
    with pytest.raises(RuntimeError, match='production'):
        PCRelayMiddleware(None)


def test_public_demo_does_not_claim_test_inbox_can_deliver_email(monkeypatch):
    monkeypatch.setenv('ASLOOB_ENV', 'production')
    monkeypatch.setenv('ASLOOB_PC_RELAY_KEY_FILE', 'private-key-path')
    monkeypatch.setenv('SMTP_HOST', '127.0.0.1')
    assert not accounts.email_enabled()
    monkeypatch.setenv('SMTP_HOST', 'smtp.example.org')
    assert accounts.email_enabled()
