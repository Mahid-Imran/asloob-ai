"""Live report-to-DOCX check using a public PDF and local test accounts."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import re
import secrets
import sqlite3
import time
from xml.etree import ElementTree as ET
import zipfile

import httpx


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live', action='store_true', help='Allow Local Qwen3 document inspection and one selected-sentence rewrite using a public fixture')
    parser.add_argument('--reuse-test-accounts', action='store_true', help='Reset two existing local document test accounts through Mailpit, avoiding repeated signup requests')
    parser.add_argument('--test-account-offset', type=int, choices=range(0, 20), default=0, help='Choose a different pair of existing local test accounts while preserving auth limits')
    parser.add_argument('--pdf', type=Path, default=Path('test_pdfs/asloob_combined_web_test.pdf'), help='Public test PDF to inspect and rewrite')
    parser.add_argument('--require-replacement', action='store_true', help='Require at least one eligible Local Qwen3 recommendation for the positive export check')
    args = parser.parse_args()
    if not args.live:
        parser.error('Pass --live to authorize the public-fixture provider call.')
    base = 'http://127.0.0.1:8000'
    first = httpx.Client(base_url=base, timeout=120, trust_env=False, headers={'Origin': base})
    other = httpx.Client(base_url=base, timeout=60, trust_env=False, headers={'Origin': base})
    mail = httpx.Client(base_url='http://127.0.0.1:8025', timeout=15, trust_env=False)
    for attempt in range(90):
        try:
            if first.get('/api/live').status_code == 200:
                break
        except httpx.ConnectError:
            pass
        if attempt == 89:
            raise AssertionError('Local website did not become ready.')
        time.sleep(1)

    if args.reuse_test_accounts:
        with sqlite3.connect('data/workspace/accounts.sqlite3') as db:
            existing = [row[0] for row in db.execute("SELECT email FROM users WHERE name=? ORDER BY created_at DESC", ('Document integration test',))
                        if re.fullmatch(r'document-[0-9a-f]{12}@gmail.com', row[0])][args.test_account_offset:args.test_account_offset + 2]
        assert len(existing) == 2, 'Two local document test accounts are required.'

    def signup(client):
        address = existing.pop(0) if args.reuse_test_accounts else f'document-{secrets.token_hex(6)}@gmail.com'
        password = secrets.token_urlsafe(24)
        client.headers['X-CSRF-Token'] = client.get('/api/auth/csrf').json()['csrf_token']
        if args.reuse_test_accounts:
            response = client.post('/api/auth/forgot-password', json={'email': address})
            assert response.status_code == 200, f'Test account recovery HTTP {response.status_code}'
        else:
            response = client.post('/api/auth/signup', json={'name': 'Document integration test', 'email': address, 'password': password})
            assert response.status_code == 201, f'Signup HTTP {response.status_code}'
            client.headers['X-CSRF-Token'] = response.json()['csrf_token']
        subject = 'Reset your Asloob password' if args.reuse_test_accounts else 'Verify your Asloob email'
        route = 'reset-password' if args.reuse_test_accounts else 'verify-email'
        token = None
        for _ in range(15):
            for message in mail.get('/api/v1/messages', params={'limit': 100}).json()['messages']:
                if message['Subject'] != subject or not any(item['Address'].lower() == address for item in message.get('To', [])):
                    continue
                detail = mail.get('/api/v1/message/' + message['ID']).json()
                match = re.search(r'/#' + route + r'\?token=([A-Za-z0-9_-]+)', detail.get('Text', ''))
                if match:
                    token = match.group(1)
                    break
            if token:
                break
            time.sleep(1)
        assert token, 'Development verification email missing.'
        if args.reuse_test_accounts:
            assert client.post('/api/auth/reset-password', json={'token': token, 'password': password}).status_code == 200
            client.headers['X-CSRF-Token'] = client.get('/api/auth/csrf').json()['csrf_token']
            response = client.post('/api/auth/login', json={'email': address, 'password': password})
            assert response.status_code == 200, f'Test account login HTTP {response.status_code}'
        else:
            assert client.post('/api/auth/verify-email', json={'token': token}).status_code == 200
        client.headers['X-CSRF-Token'] = client.get('/api/auth/csrf').json()['csrf_token']

    def wait(path):
        for _ in range(600):
            response = first.get(path)
            response.raise_for_status()
            data = response.json()
            if data['status'] not in {'queued', 'running'}:
                return data
            time.sleep(2)
        raise AssertionError('Background work exceeded twenty minutes.')

    signup(first)
    signup(other)
    usage_before = first.get('/api/billing').json()['usage']['used']
    fixture = args.pdf
    started = time.perf_counter()
    with fixture.open('rb') as source:
        response = first.post('/api/analyses', files={'file': (fixture.name, source, 'application/pdf')})
    assert response.status_code == 202, f'Analysis HTTP {response.status_code}: {response.text}'
    report_id = response.json()['id']
    base_report = '/api/reports/' + report_id
    analysis = wait(base_report)
    assert analysis['status'] == 'completed', analysis.get('error')
    assert analysis['document_available'], 'Sentence mapping/source retention failed.'
    for _ in range(600):
        review = first.get(base_report + '/improvements').json()
        if review['inspection']['status'] not in {'not_started', 'queued', 'running'}:
            break
        time.sleep(2)
    assert review['inspection']['status'] == 'completed', review['inspection'].get('error')
    assert review['inspection']['reviewed_sentences'] == len(analysis['report']['results'])
    assert review['document_available'] and review['generation_configured']
    assert review['jobs'] == []  # Reading a report never generates alternatives.
    assert other.get(base_report + '/improvements').status_code == 404
    assert other.post(base_report + '/inspection').status_code == 404
    eligible = [item['sentence_id'] for item in review['suggestions'] if item['eligible']]
    if not eligible:
        assert not args.require_replacement, 'No eligible changes recommended; use a fixture with a known writing problem.'
        assert first.get('/api/billing').json()['usage']['used'] == usage_before + 1
        print('PASS: similarity and automatic Local Qwen3 review completed; no eligible changes recommended, so no rewrite or export was attempted.', flush=True)
        return
    selected = eligible[0]
    response = first.post(base_report + '/rewrites', json={'whole_document': True})
    assert response.status_code == 202, f'Rewrite HTTP {response.status_code}: {response.text}'
    job_id = response.json()['id']
    job_path = base_report + '/rewrites/' + job_id
    assert other.get(job_path).status_code == 404
    job = wait(job_path)
    assert job['status'] == 'completed', job.get('error')
    accepted = {item['sentence_id']: alternative for item in job['items'] if item['status'] == 'ready'
                for alternative in [next((a for a in item['result']['alternatives']
                                           if a['status'] == 'checks_passed' and not a.get('warnings')), None)]
                if alternative is not None}
    if not accepted:
        assert first.post(job_path + '/document').status_code == 422
        assert not args.require_replacement, 'No checked rewrite available. Original text was safely retained.'
        print('PASS: whole-document approval completed; uncertain replacements excluded and original retained.', flush=True)
        return
    selected, alternative = next(iter(accepted.items()))
    approval = {'approved': True, 'replacements': [{'sentence_id': selected, 'alternative_id': alternative['id']}]}
    assert first.post(job_path + '/export', json={**approval, 'approved': False}).status_code == 422
    assert other.post(job_path + '/export', json=approval).status_code == 404
    assert other.post(job_path + '/document').status_code == 404
    response = first.post(job_path + '/document')
    assert response.status_code == 200
    assert response.headers['cache-control'] == 'no-store'
    from src import document_store
    manifest, _ = document_store.load(Path('data/workspace'), report_id)
    original = Path('data/workspace/source_documents') / report_id / 'original.pdf'
    assert hashlib.sha256(original.read_bytes()).digest() == hashlib.sha256(fixture.read_bytes()).digest()
    pages = document_store.apply_replacements(manifest, {key: value['text'] for key, value in accepted.items()})
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        root = ET.fromstring(archive.read('word/document.xml'))
    ns = {'w': 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}
    paragraphs = [''.join(p.itertext()) for p in root.findall('.//w:p', ns)]
    expected = []
    for index, page in enumerate(pages):
        if index:
            expected.append('')  # Explicit source page break paragraph.
        expected.extend(page['text'].split('\n'))
    assert paragraphs == expected, 'The DOCX must preserve all unselected extracted text.'
    assert first.get('/api/billing').json()['usage']['used'] == usage_before + 1
    output = Path('output/document_rewrite_live.docx')
    output.parent.mkdir(exist_ok=True)
    output.write_bytes(response.content)
    evidence = {'report_id': report_id, 'rewrite_id': job_id, 'selected_sentence_id': selected,
                'inspection': review['inspection'], 'recommendations': review['suggestions'],
                'status': job['status'], 'alternative_status': alternative['status'],
                'exact_summary': analysis['report']['summary'], 'elapsed_seconds': round(time.perf_counter() - started, 2),
                'checks': ['owner isolation', 'single whole-document approval', 'uncertain alternatives excluded', 'original PDF unchanged', 'all unselected extracted text retained', 'single PDF quota unit']}
    Path('output/document_rewrite_live_check.json').write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding='utf-8')
    print('PASS: PDF similarity -> automatic Local Qwen3 inspection -> optional rewrite -> approved DOCX; owner isolation, unchanged text and quota verified.', flush=True)
    print('DOCX:', output, '; elapsed:', evidence['elapsed_seconds'], 'seconds.', flush=True)


if __name__ == '__main__':
    main()
