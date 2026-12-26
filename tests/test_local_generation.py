import json

import httpx
import pytest

from src import local_generation as generation


@pytest.fixture
def configured(monkeypatch, tmp_path):
    key = tmp_path / 'local.key'
    key.write_text('fixture_private_token_' * 3, encoding='utf-8')
    monkeypatch.setenv('ASLOOB_LOCAL_LLM_KEY_FILE', str(key))
    monkeypatch.setenv('ASLOOB_PARAPHRASE_ENABLED', 'true')
    monkeypatch.setenv('ASLOOB_PARAPHRASE_MODEL', generation.MODEL)
    monkeypatch.setenv('ASLOOB_LOCAL_LLM_URL', 'http://127.0.0.1:8081')


def transport(monkeypatch, handler):
    original = httpx.Client
    def client(**kwargs):
        assert kwargs['trust_env'] is False
        assert kwargs['follow_redirects'] is False
        return original(transport=httpx.MockTransport(handler), **kwargs)
    monkeypatch.setattr(generation.httpx, 'Client', client)


def completed(value, reason='stop'):
    return {'choices': [{'finish_reason': reason, 'message': {'content': json.dumps(value)}}]}


def test_local_structured_generation_contract(configured, monkeypatch):
    def handler(request):
        assert str(request.url) == 'http://127.0.0.1:8081/v1/chat/completions'
        assert request.headers['authorization'].startswith('Bearer fixture_private_token_')
        body = json.loads(request.content)
        assert body['model'] == generation.MODEL and body['stream'] is False
        assert body['max_tokens'] <= 1024
        assert body['response_format']['json_schema']['strict'] is True
        data = json.loads(body['messages'][1]['content'])
        assert data['protected_terms'] == ['پاکستان']
        assert data['reference_context'] == ['حوالہ']
        return httpx.Response(200, json=completed({'alternatives': ['آج موسم خوشگوار ہے۔']}))
    transport(monkeypatch, handler)
    result = generation.generate('آج کا موسم خوشگوار ہے۔', ['حوالہ'], 1, ['پاکستان'])
    assert result['provider'] == 'Local Qwen3'
    assert result['model_revision'] == generation.MODEL_REVISION
    assert 'fixture_private_token_' not in repr(generation.settings())


@pytest.mark.parametrize('url', ['https://example.com:443', 'http://192.168.1.1:8081',
    'http://127.0.0.1:8081/path', 'http://u:p@127.0.0.1:8081', 'http://localhost:8081?x=1',
    'http://localhost:8081#fragment', 'http://localhost:wrong', 'http://localhost'])
def test_remote_and_ambiguous_urls_rejected_before_network(configured, monkeypatch, url):
    monkeypatch.setenv('ASLOOB_LOCAL_LLM_URL', url)
    transport(monkeypatch, lambda _: pytest.fail('Unexpected network call'))
    with pytest.raises(generation.GenerationError, match='private local'):
        generation.generate('متن', [], 1, [])


def test_missing_private_token_no_network(configured, monkeypatch, tmp_path):
    monkeypatch.setenv('ASLOOB_LOCAL_LLM_KEY_FILE', str(tmp_path / 'absent'))
    transport(monkeypatch, lambda _: pytest.fail('Unexpected network call'))
    with pytest.raises(generation.GenerationError, match='Setup-LocalModel'):
        generation.settings()


@pytest.mark.parametrize('status', [302, 400, 401, 429, 500, 503])
def test_http_failures_redacted_and_not_replayed(configured, monkeypatch, status):
    calls = []
    def handler(request):
        calls.append(request)
        return httpx.Response(status, text='secret private document', headers={'Location': 'https://example.org'})
    transport(monkeypatch, handler)
    with pytest.raises(generation.GenerationError) as error:
        generation.generate('متن', [], 1, [])
    assert len(calls) == 1 and 'secret' not in str(error.value)
    assert 'private document' not in str(error.value)


@pytest.mark.parametrize('failure', [httpx.ReadTimeout, httpx.ConnectError, httpx.WriteError])
def test_connection_failure_does_not_replay_generation(configured, monkeypatch, failure):
    calls = []
    def handler(request):
        calls.append(request)
        raise failure('secret', request=request)
    transport(monkeypatch, handler)
    with pytest.raises(generation.GenerationError) as error:
        generation.generate('متن', [], 1, [])
    assert len(calls) == 1 and 'secret' not in str(error.value)


@pytest.mark.parametrize('data', [{}, {'choices': []}, completed([], 'stop'),
    completed({'alternatives': ['متن']}, 'length'), completed({'alternatives': []}),
    completed({'alternatives': ['متن'], 'extra': 1}), completed({'alternatives': [12]})])
def test_incomplete_or_malformed_output_rejected(data):
    with pytest.raises(generation.GenerationError):
        generation.parse_response(data)


def test_response_size_bounded(configured, monkeypatch):
    transport(monkeypatch, lambda _: httpx.Response(200, content=b'x' * (128 * 1024 + 1)))
    with pytest.raises(generation.GenerationError, match='large'):
        generation.generate('متن', [], 1, [])


@pytest.mark.parametrize('recommendations', [[], [{'sentence_id': 7, 'reason': 'Awkward phrasing.', 'category': 'clarity'}]])
def test_inspection_only_recommends_existing_ids(configured, monkeypatch, recommendations):
    transport(monkeypatch, lambda _: httpx.Response(200, json=completed({'recommendations': recommendations})))
    assert generation.inspect_sentences([{'sentence_id': 7, 'text': 'یہ واضح عبارت ہے۔'}]) == recommendations


@pytest.mark.parametrize('values', [[{'sentence_id': 8, 'reason': 'x', 'category': 'clarity'}],
    [{'sentence_id': True, 'reason': 'x', 'category': 'clarity'}],
    [{'sentence_id': 7, 'reason': '', 'category': 'clarity'}],
    [{'sentence_id': 7, 'reason': 'x', 'category': 'bad'}]])
def test_inspection_invalid_recommendations_rejected(configured, monkeypatch, values):
    transport(monkeypatch, lambda _: httpx.Response(200, json=completed({'recommendations': values})))
    with pytest.raises(generation.GenerationError):
        generation.inspect_sentences([{'sentence_id': 7, 'text': 'متن'}])


def test_ready_checks_expected_model(configured, monkeypatch):
    transport(monkeypatch, lambda _: httpx.Response(200, json={'data': [{'id': generation.MODEL}]}))
    assert generation.ensure_ready().model == generation.MODEL


def test_wrong_loaded_model_not_ready(configured, monkeypatch):
    transport(monkeypatch, lambda _: httpx.Response(200, json={'data': [{'id': 'wrong'}]}))
    with pytest.raises(generation.GenerationError, match='not ready'):
        generation.ensure_ready()
