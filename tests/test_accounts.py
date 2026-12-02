import hashlib
import json
import re
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi import Depends, FastAPI, HTTPException
from fastapi.testclient import TestClient

from src import accounts

PASSWORD = 'A long test password 2026'
EMAIL = 'asloob.fixture@gmail.com'


@pytest.fixture
def account_site(monkeypatch, tmp_path):
    monkeypatch.setenv('ASLOOB_WORKSPACE', str(tmp_path))
    monkeypatch.setenv('ASLOOB_ENV', 'development')
    monkeypatch.setenv('ASLOOB_PUBLIC_URL', 'http://testserver')
    monkeypatch.setenv('SMTP_HOST', '127.0.0.1')
    monkeypatch.delenv('GOOGLE_CLIENT_ID', raising=False)
    monkeypatch.delenv('GOOGLE_CLIENT_SECRET', raising=False)
    monkeypatch.delenv('ASLOOB_GMAIL_ONLY', raising=False)
    monkeypatch.delenv('ASLOOB_AUTH_SECRET', raising=False)
    outbox = []
    monkeypatch.setattr(accounts, 'send_email', lambda recipient, subject, body: outbox.append({'to': recipient, 'subject': subject, 'body': body}))
    app = FastAPI()
    accounts.register_accounts(app)

    @app.get('/private')
    def private(user=Depends(accounts.require_verified_user)):
        return {'user_id': user['id']}

    client = TestClient(app)
    yield {'client': client, 'app': app, 'outbox': outbox, 'monkeypatch': monkeypatch}
    client.close()


def csrf(client):
    response = client.get('/api/auth/csrf')
    assert response.status_code == 200
    return {'X-CSRF-Token': response.json()['csrf_token']}


def post(client, path, body=None):
    return client.post(path, json=body or {}, headers=csrf(client))


def signup(client, email=EMAIL):
    return post(client, '/api/auth/signup', {'name': 'Test Reader', 'email': email, 'password': PASSWORD})


def mail_token(site):
    return re.search(r'token=([^\s]+)', site['outbox'][-1]['body']).group(1)


def verified_user(site, email=EMAIL):
    response = signup(site['client'], email)
    assert response.status_code == 201
    token = mail_token(site)
    assert post(site['client'], '/api/auth/verify-email', {'token': token}).status_code == 200
    return response.json()['user']['id']


def test_signup_csrf_origin_and_verified_access(account_site):
    client = account_site['client']
    body = {'name': 'Reader', 'email': EMAIL, 'password': PASSWORD}
    assert client.post('/api/auth/signup', json=body).status_code == 403
    headers = csrf(client)
    headers['Origin'] = 'https://attacker.example'
    assert client.post('/api/auth/signup', json=body, headers=headers).status_code == 403
    response = signup(client)
    assert response.status_code == 201
    assert response.json()['user']['email_verified'] is False
    assert client.get('/private').status_code == 403
    assert client.get('/api/auth/me').json()['user']['email'] == EMAIL


@pytest.mark.parametrize('origin', ['http://127.0.0.1:5173', 'http://localhost:5173'])
@pytest.mark.parametrize('environment', ['development', 'production'])
def test_vite_origin_allowed_only_for_development(account_site, origin, environment):
    monkeypatch = account_site['monkeypatch']
    public_origin = 'https://asloob.example.com' if environment == 'production' else 'http://testserver'
    monkeypatch.setenv('ASLOOB_ENV', environment)
    monkeypatch.setenv('ASLOOB_PUBLIC_URL', public_origin)
    monkeypatch.setenv('ASLOOB_AUTH_SECRET', 'fixture-' + 'x' * 40)
    app = FastAPI()
    accounts.register_accounts(app)
    with TestClient(app, base_url=public_origin) as client:
        headers = {**csrf(client), 'Origin': public_origin}
        body = {'email': 'unknown@example.com'}
        assert client.post('/api/auth/forgot-password', json=body, headers=headers).status_code == 200
        response = client.post('/api/auth/forgot-password', json=body, headers={**headers, 'Origin': origin})
        assert response.status_code == (200 if environment == 'development' else 403)
        if environment == 'production':
            assert 'did not originate' in response.json()['detail']


def test_password_and_bearer_tokens_are_hashed(account_site):
    client = account_site['client']
    response = signup(client)
    assert response.status_code == 201
    token = mail_token(account_site)
    raw_session = client.cookies.get(accounts.cookie_name('session'))
    with accounts.account_db() as db:
        user = db.execute('SELECT * FROM users').fetchone()
        stored_token = db.execute('SELECT token_hash FROM one_time_tokens').fetchone()[0]
        stored_session = db.execute('SELECT token_hash FROM sessions').fetchone()[0]
    assert user['password_hash'].startswith('$argon2id$')
    assert PASSWORD not in user['password_hash']
    assert accounts.HASHER.verify(user['password_hash'], PASSWORD)
    assert stored_token == accounts.digest(token) and stored_token != token
    assert stored_session == accounts.digest(raw_session) and stored_session != raw_session
    assert token not in response.text
    assert 'password_hash' not in response.text
    assert 'HttpOnly' in response.headers.get('set-cookie')


def test_verification_is_single_use_and_expires(account_site):
    client = account_site['client']
    signup(client)
    token = mail_token(account_site)
    assert post(client, '/api/auth/verify-email', {'token': token}).status_code == 200
    assert client.get('/private').status_code == 200
    assert post(client, '/api/auth/verify-email', {'token': token}).status_code == 400
    post(client, '/api/auth/logout')
    signup(client, 'another.fixture@gmail.com')
    expired = mail_token(account_site)
    with accounts.account_db() as db:
        db.execute('UPDATE one_time_tokens SET expires=0 WHERE token_hash=?', (accounts.digest(expired),))
    assert post(client, '/api/auth/verify-email', {'token': expired}).status_code == 400


def test_signup_validation_and_no_client_plan_assignment(account_site):
    client = account_site['client']
    valid = {'name': 'Reader', 'email': EMAIL, 'password': PASSWORD}
    for update in ({'email': 'not-an-address'}, {'password': 'short'}, {'name': '\n\t'}, {'plan_id': 'pro'}, {'email_verified': True}):
        assert post(client, '/api/auth/signup', {**valid, **update}).status_code == 422
    assert signup(client).status_code == 201
    assert signup(client).status_code == 409
    with accounts.account_db() as db:
        assert db.execute('SELECT count(*) FROM users').fetchone()[0] == 1


def test_login_rotates_session_and_csrf_and_logout_revokes(account_site):
    client = account_site['client']
    verified_user(account_site)
    old_session = client.cookies.get(accounts.cookie_name('session'))
    old_csrf = csrf(client)
    invalid = post(client, '/api/auth/login', {'email': EMAIL, 'password': 'incorrect'})
    unknown = post(client, '/api/auth/login', {'email': 'unknown.fixture@gmail.com', 'password': 'incorrect'})
    assert invalid.status_code == unknown.status_code == 401
    assert invalid.json() == unknown.json()
    response = post(client, '/api/auth/login', {'email': EMAIL.upper(), 'password': PASSWORD})
    assert response.status_code == 200
    assert client.cookies.get(accounts.cookie_name('session')) != old_session
    assert client.post('/api/auth/logout', json={}, headers=old_csrf).status_code == 403
    other = TestClient(account_site['app'])
    other.cookies.set(accounts.cookie_name('session'), old_session)
    assert other.get('/api/auth/me').status_code == 401
    other.close()
    assert post(client, '/api/auth/logout').status_code == 200
    assert client.get('/api/auth/me').status_code == 401


def test_password_reset_is_generic_single_use_and_revokes_sessions(account_site):
    client = account_site['client']
    verified_user(account_site)
    unknown = post(client, '/api/auth/forgot-password', {'email': 'unknown.fixture@gmail.com'})
    known = post(client, '/api/auth/forgot-password', {'email': EMAIL})
    assert unknown.json() == known.json()
    token = mail_token(account_site)
    old_session = client.cookies.get(accounts.cookie_name('session'))
    new_password = 'A replacement test password 2026'
    response = post(client, '/api/auth/reset-password', {'token': token, 'password': new_password})
    assert response.status_code == 200
    assert client.get('/api/auth/me').status_code == 401
    assert post(client, '/api/auth/reset-password', {'token': token, 'password': new_password}).status_code == 400
    assert post(client, '/api/auth/login', {'email': EMAIL, 'password': PASSWORD}).status_code == 401
    assert post(client, '/api/auth/login', {'email': EMAIL, 'password': new_password}).status_code == 200
    with accounts.account_db() as db:
        assert db.execute('SELECT count(*) FROM sessions WHERE token_hash=?', (accounts.digest(old_session),)).fetchone()[0] == 0


def test_login_rate_limit(account_site):
    client = account_site['client']
    for _ in range(10):
        assert post(client, '/api/auth/login', {'email': EMAIL, 'password': 'incorrect'}).status_code == 401
    response = post(client, '/api/auth/login', {'email': EMAIL, 'password': 'incorrect'})
    assert response.status_code == 429
    assert 'Retry-After' in response.headers


def test_profile_changes_name_not_email_or_plan(account_site):
    client = account_site['client']
    verified_user(account_site)
    response = client.patch('/api/account/profile', json={'name': 'Updated Reader'}, headers=csrf(client))
    assert response.status_code == 200 and response.json()['user']['name'] == 'Updated Reader'
    assert client.patch('/api/account/profile', json={'name': 'Reader', 'plan_id': 'team'}, headers=csrf(client)).status_code == 422


def test_usage_is_atomic_idempotent_and_failed_jobs_are_refunded(account_site):
    user_id = verified_user(account_site)
    for i in range(5):
        accounts.reserve_usage(user_id, str(i), 1024)
    accounts.reserve_usage(user_id, '0', 1024)
    assert accounts.billing_for_user(user_id)['usage']['used'] == 5
    with pytest.raises(HTTPException) as error:
        accounts.reserve_usage(user_id, 'overflow', 1024)
    assert error.value.status_code == 429
    accounts.finish_usage('0', False)
    accounts.finish_usage('0', False)
    accounts.reserve_usage(user_id, 'replacement', 1024)
    accounts.finish_usage('replacement', True)
    accounts.finish_usage('replacement', True)
    assert accounts.billing_for_user(user_id)['usage']['used'] == 5
    with pytest.raises(HTTPException) as error:
        accounts.reserve_usage(user_id, 'replacement', 26 * 1024 * 1024)
    assert error.value.status_code == 413


def test_unverified_usage_and_other_period_do_not_grant_or_consume_allowance(account_site):
    response = signup(account_site['client'])
    user_id = response.json()['user']['id']
    with pytest.raises(HTTPException) as error:
        accounts.reserve_usage(user_id, 'unverified', 1024)
    assert error.value.status_code == 403
    post(account_site['client'], '/api/auth/verify-email', {'token': mail_token(account_site)})
    with accounts.account_db() as db:
        db.execute('INSERT INTO usage_events VALUES (?,?,?,?,?,?)', ('old', user_id, '2001-01', 'completed', 1024, 0))
    assert accounts.billing_for_user(user_id)['usage']['used'] == 0


def test_restart_reconciles_committed_reports_and_releases_orphaned_reservations(account_site):
    user_id = verified_user(account_site)
    for job_id in ('saved-report', 'interrupted', 'legacy-orphan', 'already-counted', 'already-released'):
        accounts.reserve_usage(user_id, job_id, 1024)
    accounts.finish_usage('already-counted', True)
    accounts.finish_usage('already-released', False)
    assert accounts.reconcile_usage({'saved-report', 'already-counted'}) == {'completed': 1, 'released': 2}
    with accounts.account_db() as db:
        states = {row['id']: row['status'] for row in db.execute('SELECT id,status FROM usage_events')}
    assert states == {'saved-report': 'completed', 'interrupted': 'released', 'legacy-orphan': 'released',
                      'already-counted': 'completed', 'already-released': 'released'}
    assert accounts.billing_for_user(user_id)['usage']['used'] == 2
    assert accounts.reconcile_usage(set()) == {'completed': 0, 'released': 0}
    assert accounts.billing_for_user(user_id)['usage']['used'] == 2


def test_concurrent_reservations_cannot_exceed_monthly_quota(account_site):
    from concurrent.futures import ThreadPoolExecutor
    user_id = verified_user(account_site)

    def reserve(index):
        try:
            accounts.reserve_usage(user_id, 'parallel-' + str(index), 1024)
            return 200
        except HTTPException as error:
            return error.status_code

    with ThreadPoolExecutor(max_workers=8) as executor:
        results = list(executor.map(reserve, range(12)))
    assert results.count(200) == 5
    assert results.count(429) == 7
    assert accounts.billing_for_user(user_id)['usage']['used'] == 5


def test_paid_plan_requests_do_not_activate_or_reset_quota(account_site):
    client = account_site['client']
    user_id = verified_user(account_site)
    accounts.reserve_usage(user_id, 'used', 1024)
    data = client.get('/api/plans').json()
    assert data['payments_enabled'] is False
    assert {p['id'] for p in data['plans']} == {'free', 'pro', 'team'}
    response = post(client, '/api/billing/checkout', {'plan_id': 'pro'})
    assert response.status_code == 200 and response.json()['status'] == 'pending'
    bill = client.get('/api/billing').json()
    assert bill['plan']['id'] == 'free' and bill['usage']['used'] == 1
    assert bill['pending_request']['plan_id'] == 'pro'
    assert post(client, '/api/billing/checkout', {'plan_id': 'team'}).json()['request_id'] == response.json()['request_id']
    assert client.get('/api/auth/me').json()['user']['plan_id'] == 'free'
    assert post(client, '/api/billing/checkout', {'plan_id': 'admin'}).status_code == 422


def test_google_is_unavailable_without_credentials(account_site):
    client = account_site['client']
    assert client.get('/api/auth/config').json()['google_enabled'] is False
    assert client.get('/api/auth/google/start').status_code == 503
    response = client.get('/api/auth/google/callback?state=invalid&code=invalid', follow_redirects=False)
    assert response.status_code == 303 and 'google_signin_failed' in response.headers['location']


def setup_google(site, email=EMAIL, **overrides):
    monkeypatch = site['monkeypatch']
    monkeypatch.setenv('GOOGLE_CLIENT_ID', 'fixture-client')
    monkeypatch.setenv('GOOGLE_CLIENT_SECRET', 'fixture-client-secret')
    response = site['client'].get('/api/auth/google/start', follow_redirects=False)
    assert response.status_code == 302
    query = {key: value[0] for key, value in parse_qs(urlsplit(response.headers['location']).query).items()}

    async def exchange(code, verifier):
        assert code == 'fixture-code'
        challenge = accounts.base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip('=')
        assert challenge == query['code_challenge']
        return {'id_token': 'fixture-id-token'}

    claims = {'iss': 'https://accounts.google.com', 'aud': 'fixture-client', 'exp': accounts.now() + 600,
              'nonce': query['nonce'], 'sub': 'google-fixture-subject', 'email': email,
              'email_verified': True, 'name': 'Google Reader', **overrides}
    monkeypatch.setattr(accounts, '_exchange_google_code', exchange)
    monkeypatch.setattr(accounts, '_verify_google_identity_token', lambda token: claims)
    return query


def test_google_uses_pkce_state_nonce_and_one_time_browser_binding(account_site):
    client = account_site['client']
    query = setup_google(account_site)
    wrong_browser = TestClient(account_site['app'])
    url = '/api/auth/google/callback?state=' + query['state'] + '&code=fixture-code'
    assert 'google_signin_failed' in wrong_browser.get(url, follow_redirects=False).headers['location']
    wrong_browser.close()
    response = client.get(url, follow_redirects=False)
    assert response.status_code == 303 and response.headers['location'].endswith('/#dashboard')
    user = client.get('/api/auth/me').json()['user']
    assert user['email_verified'] is True and user['has_password'] is False
    assert 'google_signin_failed' in client.get(url, follow_redirects=False).headers['location']


@pytest.mark.parametrize('overrides', [
    {'nonce': 'wrong'}, {'aud': 'wrong'}, {'iss': 'https://attacker.example'},
    {'email_verified': False}, {'exp': 0}, {'sub': ''},
])
def test_google_rejects_invalid_identity_claims(account_site, overrides):
    query = setup_google(account_site, **overrides)
    response = account_site['client'].get('/api/auth/google/callback?state=' + query['state'] + '&code=fixture-code', follow_redirects=False)
    assert 'google_signin_failed' in response.headers['location']
    assert account_site['client'].get('/api/auth/me').status_code == 401


def test_google_precreated_account_cannot_keep_attackers_password_or_session(account_site):
    client = account_site['client']
    old_id = signup(client).json()['user']['id']
    old_session = client.cookies.get(accounts.cookie_name('session'))
    victim = TestClient(account_site['app'])
    site = {**account_site, 'client': victim}
    query = setup_google(site)
    response = victim.get('/api/auth/google/callback?state=' + query['state'] + '&code=fixture-code', follow_redirects=False)
    assert response.headers['location'].endswith('/#dashboard')
    user = victim.get('/api/auth/me').json()['user']
    assert user['id'] == old_id and not user['has_password']
    assert client.get('/api/auth/me').status_code == 401
    with accounts.account_db() as db:
        assert db.execute('SELECT count(*) FROM sessions WHERE token_hash=?', (accounts.digest(old_session),)).fetchone()[0] == 0
    victim.close()


def test_third_party_google_email_needs_mailbox_verification(account_site):
    client = account_site['client']
    query = setup_google(account_site, email='reader@fixture.example.org')
    response = client.get('/api/auth/google/callback?state=' + query['state'] + '&code=fixture-code', follow_redirects=False)
    assert response.headers['location'].endswith('/#verify-email')
    assert client.get('/private').status_code == 403
    assert post(client, '/api/auth/verify-email', {'token': mail_token(account_site)}).status_code == 200
    assert client.get('/private').status_code == 200


def test_third_party_google_email_cannot_take_over_verified_local_account(account_site):
    client = account_site['client']
    verified_user(account_site, email='reader@fixture.example.org')
    post(client, '/api/auth/logout')
    query = setup_google(account_site, email='reader@fixture.example.org')
    response = client.get('/api/auth/google/callback?state=' + query['state'] + '&code=fixture-code', follow_redirects=False)
    assert 'google_signin_failed' in response.headers['location']
    assert client.get('/api/auth/me').status_code == 401


def test_production_requires_https_and_secret(account_site):
    monkeypatch = account_site['monkeypatch']
    monkeypatch.setenv('ASLOOB_ENV', 'production')
    with pytest.raises(RuntimeError, match='HTTPS'):
        accounts.register_accounts(FastAPI())
    monkeypatch.setenv('ASLOOB_PUBLIC_URL', 'https://testserver')
    with pytest.raises(RuntimeError, match='ASLOOB_AUTH_SECRET'):
        accounts.register_accounts(FastAPI())
    monkeypatch.setenv('ASLOOB_AUTH_SECRET', 'fixture-' + 'x' * 40)
    app = FastAPI()
    accounts.register_accounts(app)
    client = TestClient(app, base_url='https://testserver')
    response = signup(client)
    assert response.status_code == 201
    cookies = response.headers.get('set-cookie')
    assert '__Host-asloob_session' in cookies and 'Secure' in cookies and 'HttpOnly' in cookies
    client.close()


def test_failed_email_delivery_does_not_expose_token_or_mark_verified(account_site):
    def fail(*args):
        raise OSError('fixture SMTP unavailable')
    account_site['monkeypatch'].setattr(accounts, 'send_email', fail)
    response = signup(account_site['client'])
    assert response.status_code == 201 and response.json()['verification_sent'] is False
    assert response.json()['user']['email_verified'] is False
    assert 'fixture SMTP' not in response.text
    with accounts.account_db() as db:
        assert db.execute('SELECT count(*) FROM one_time_tokens').fetchone()[0] == 0
