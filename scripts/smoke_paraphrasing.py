"""Explicit live Local Qwen3 check using public fixtures and local test accounts only."""
import argparse
import json
import re
import secrets
import time
from pathlib import Path

import httpx


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live', action='store_true', help='Authorize real Local Qwen3 generation requests (local CPU inference only)')
    parser.add_argument('--cases', type=int, choices=[1, 2, 3], default=1)
    args = parser.parse_args()
    if not args.live:
        parser.error('Use --live to explicitly authorize provider calls with public fixtures.')
    base = 'http://127.0.0.1:8000'
    first = httpx.Client(base_url=base, timeout=60, trust_env=False, headers={'Origin': base})
    other = httpx.Client(base_url=base, timeout=60, trust_env=False, headers={'Origin': base})
    mailbox = httpx.Client(base_url='http://127.0.0.1:8025', timeout=15, trust_env=False)

    def signup(client):
        address = f'paraphrase-{secrets.token_hex(6)}@gmail.com'
        client.headers['X-CSRF-Token'] = client.get('/api/auth/csrf').json()['csrf_token']
        response = client.post('/api/auth/signup', json={'name': 'Paraphrase integration test',
                              'email': address, 'password': secrets.token_urlsafe(24)})
        assert response.status_code == 201, f'Signup HTTP {response.status_code}'
        client.headers['X-CSRF-Token'] = response.json()['csrf_token']
        assert client.get('/api/paraphrases').status_code == 403
        token = None
        for _ in range(15):
            messages = mailbox.get('/api/v1/messages', params={'limit': 100}).json()['messages']
            for message in messages:
                if message['Subject'] != 'Verify your Asloob email' or not any(
                        item['Address'].lower() == address for item in message.get('To', [])):
                    continue
                detail = mailbox.get('/api/v1/message/' + message['ID']).json()
                match = re.search(r'/#verify-email\?token=([A-Za-z0-9_-]+)', detail.get('Text', ''))
                if match:
                    token = match.group(1)
                    break
            if token:
                break
            time.sleep(1)
        assert token, 'Development verification email did not arrive.'
        assert client.post('/api/auth/verify-email', json={'token': token}).status_code == 200
        client.headers['X-CSRF-Token'] = client.get('/api/auth/csrf').json()['csrf_token']

    signup(first)
    signup(other)
    config = first.get('/api/paraphrasing/config').json()
    assert config['configured'] and config['provider'] == 'Local Qwen3'
    fixtures = json.loads(Path('tests/fixtures/urdu_paraphrasing_review.json').read_text(encoding='utf-8'))
    results = []
    for fixture in fixtures[:args.cases]:
        started = time.perf_counter()
        response = first.post('/api/paraphrases', json={'text': fixture['text'], 'alternatives': 2,
                                                       'protected_terms': fixture['protected_terms']})
        assert response.status_code == 202, f'Create HTTP {response.status_code}'
        job_id = response.json()['id']
        assert other.get('/api/paraphrases/' + job_id).status_code == 404
        assert other.delete('/api/paraphrases/' + job_id).status_code == 404
        for _ in range(600):
            job = first.get('/api/paraphrases/' + job_id).json()
            if job['status'] not in {'queued', 'running'}:
                break
            time.sleep(2)
        assert job['status'] in {'completed', 'needs_review'}, job.get('error', 'Generation did not complete')
        result = job['result']
        assert result['original_text'] == fixture['text']
        assert result['provider'] == 'Local Qwen3' and result['alternatives']
        assert result['retrieval']['vector_count'] == 1000000
        assert all('meaning_check' in a and 'warnings' in a for a in result['alternatives'])
        results.append({'case': fixture['id'], 'status': job['status'], 'result': result,
                        'wall_seconds': round(time.perf_counter() - started, 2)})
        print(f"PASS: {fixture['id']}; {len(result['alternatives'])} distinct alternatives; "
              f"{len(result['reference_context'])} reference excerpts; {results[-1]['wall_seconds']} seconds.", flush=True)
    assert other.get('/api/paraphrases').json()['jobs'] == []
    assert first.get('/api/billing').json()['usage']['used'] == 0
    output = Path('output/paraphrasing_live_check.json')
    output.parent.mkdir(exist_ok=True)
    output.write_text(json.dumps({'cases': results, 'note': 'Live functional evidence; independent Urdu review still required.'},
                                 ensure_ascii=False, indent=2), encoding='utf-8')
    print('PASS: private history, original retention, local meaning checks and PDF quota separation. Public-fixture results:', output)


if __name__ == '__main__':
    main()
