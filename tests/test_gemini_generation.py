import json

import httpx
import pytest

from src import gemini_generation as gemini


@pytest.fixture
def configured(monkeypatch):
    monkeypatch.setenv('GEMINI_API_KEY', 'fixture-private-key')
    monkeypatch.setenv('ASLOOB_PARAPHRASE_ENABLED', 'true')
    monkeypatch.setenv('ASLOOB_PARAPHRASE_MODEL', 'gemini-helium')
    monkeypatch.setattr(gemini.time, 'sleep', lambda _: None)


def transport(monkeypatch, handler):
    original = httpx.Client
    monkeypatch.setattr(gemini.httpx, 'Client', lambda **kwargs: original(transport=httpx.MockTransport(handler), **kwargs))


def completed(values):
    return {'status': 'completed', 'steps': [{'type': 'thought', 'content': [{'type': 'text', 'text': 'not output'}]},
        {'type': 'model_output', 'content': [{'type': 'text', 'text': json.dumps({'alternatives': values})}]}]}


def test_structured_wire_contract_and_key_not_in_url(configured, monkeypatch):
    def handler(request):
        assert str(request.url) == gemini.ENDPOINT
        assert request.headers['x-goog-api-key'] == 'fixture-private-key'
        assert request.headers['Api-Revision'] == gemini.API_REVISION
        payload = json.loads(request.content)
        assert payload['store'] is False
        assert payload['generation_config']['max_output_tokens'] == 1536
        data = json.loads(payload['input'])
        assert data['original_text'] == 'اصل متن'
        assert data['reference_context'] == ['حوالے کا متن']
        assert payload['response_format']['schema']['properties']['alternatives']['maxItems'] == 2
        return httpx.Response(200, json=completed(['متبادل عبارت']))
    transport(monkeypatch, handler)
    result = gemini.generate('اصل متن', ['حوالے کا متن'], 2, [])
    assert result['alternatives'] == ['متبادل عبارت']
    assert 'fixture-private-key' not in repr(gemini.settings())


@pytest.mark.parametrize('status', [401, 403, 429, 500, 302])
def test_provider_errors_are_redacted_and_not_retried(configured, monkeypatch, status):
    calls = []
    def handler(request):
        calls.append(request)
        return httpx.Response(status, text='fixture-private-key confidential provider body', headers={'Location': 'https://example.org/'})
    transport(monkeypatch, handler)
    with pytest.raises(gemini.GenerationError) as error:
        gemini.generate('اصل متن', [], 1, [])
    assert 'fixture-private-key' not in str(error.value)
    assert 'confidential' not in str(error.value)
    assert len(calls) == 1


def test_missing_key_makes_no_request(monkeypatch):
    monkeypatch.setenv('ASLOOB_PARAPHRASE_ENABLED', 'true')
    monkeypatch.delenv('GEMINI_API_KEY', raising=False)
    transport(monkeypatch, lambda _: pytest.fail('Unexpected network request'))
    with pytest.raises(gemini.GenerationError, match='connect Google'):
        gemini.generate('اصل متن', [], 1, [])


def test_stable_model_is_default_and_explicit_overrides_are_preserved(configured, monkeypatch):
    monkeypatch.delenv('ASLOOB_PARAPHRASE_MODEL')
    assert gemini.settings().model == 'gemini-3.5-flash-lite'
    monkeypatch.setenv('ASLOOB_PARAPHRASE_MODEL', 'custom-model')
    assert gemini.settings().model == 'custom-model'


def test_temporary_provider_failure_logs_only_status(configured, monkeypatch, caplog):
    transport(monkeypatch, lambda _: httpx.Response(503, text='fixture-private-key private prompt'))
    with pytest.raises(gemini.GenerationError, match='temporarily unavailable'):
        gemini.generate('اصل متن', [], 1, [])
    assert 'HTTP 503' in caplog.text
    assert 'fixture-private-key' not in caplog.text
    assert 'private prompt' not in caplog.text


@pytest.mark.parametrize('payload', [
    {'status': 'incomplete'}, {'status': 'failed'}, completed([]), completed(['']),
    {'status': 'completed', 'steps': [{'type': 'model_output', 'content': [{'type': 'text', 'text': 'not JSON'}]}]},
])
def test_invalid_or_incomplete_generation_never_becomes_success(payload):
    with pytest.raises(gemini.GenerationError):
        gemini.parse_response(payload)


def test_timeout_and_oversized_response_are_safe(configured, monkeypatch):
    def timeout(request):
        raise httpx.ReadTimeout('fixture-private-key', request=request)
    transport(monkeypatch, timeout)
    with pytest.raises(gemini.GenerationError, match='did not respond in time'):
        gemini.generate('اصل متن', [], 1, [])


def test_connection_failure_is_retried_once_before_generation(configured, monkeypatch, caplog):
    calls = []
    def handler(request):
        calls.append(request)
        if len(calls) == 1:
            raise httpx.ConnectTimeout('fixture-private-key', request=request)
        return httpx.Response(200, json=completed(['متبادل عبارت']))
    transport(monkeypatch, handler)
    assert gemini.generate('اصل متن', [], 1, [])['alternatives'] == ['متبادل عبارت']
    assert len(calls) == 2
    assert 'fixture-private-key' not in caplog.text


def test_two_connection_failures_stop_with_actionable_error(configured, monkeypatch):
    calls = []
    def handler(request):
        calls.append(request)
        raise httpx.ConnectError('private transport detail', request=request)
    transport(monkeypatch, handler)
    with pytest.raises(gemini.GenerationError, match='two connection attempts'):
        gemini.generate('اصل متن', [], 1, [])
    assert len(calls) == 2


def test_explicit_overload_gets_only_one_retry(configured, monkeypatch):
    calls = []
    def handler(request):
        calls.append(request)
        return httpx.Response(503) if len(calls) == 1 else httpx.Response(200, json=completed(['متبادل عبارت']))
    transport(monkeypatch, handler)
    assert gemini.generate('اصل متن', [], 1, [])['alternatives'] == ['متبادل عبارت']
    assert len(calls) == 2


def test_persistent_overload_stops_after_two_attempts(configured, monkeypatch):
    calls = []
    def handler(request):
        calls.append(request)
        return httpx.Response(503)
    transport(monkeypatch, handler)
    with pytest.raises(gemini.GenerationError, match='temporarily unavailable'):
        gemini.generate('اصل متن', [], 1, [])
    assert len(calls) == 2


@pytest.mark.parametrize('failure_type', [httpx.ReadTimeout, httpx.WriteTimeout, httpx.ReadError])
def test_ambiguous_failures_are_never_replayed(configured, monkeypatch, failure_type):
    calls = []
    def handler(request):
        calls.append(request)
        raise failure_type('private details', request=request)
    transport(monkeypatch, handler)
    with pytest.raises(gemini.GenerationError):
        gemini.generate('اصل متن', [], 1, [])
    assert len(calls) == 1


def test_oversized_response_is_rejected(configured, monkeypatch):
    transport(monkeypatch, lambda _: httpx.Response(200, content=b'x' * (129 * 1024)))
    with pytest.raises(gemini.GenerationError, match='large response'):
        gemini.generate('اصل متن', [], 1, [])


@pytest.mark.parametrize('recommendations', [
    [{'sentence_id': 99, 'reason': 'Unknown ID', 'category': 'wording'}],
    [{'sentence_id': 0, 'reason': 'Valid', 'category': 'wording', 'replacement': 'Unapproved rewrite'}],
    [{'sentence_id': 0, 'reason': '', 'category': 'wording'}],
    [{'sentence_id': 0, 'reason': 'Valid', 'category': 'wording'}] * 2,
])
def test_document_review_rejects_fabricated_or_duplicate_ids(configured, monkeypatch, recommendations):
    result = {'status': 'completed', 'steps': [{'type': 'model_output', 'content': [{'type': 'text', 'text': json.dumps({'recommendations': recommendations})}]}]}
    transport(monkeypatch, lambda _: httpx.Response(200, json=result))
    with pytest.raises(gemini.GenerationError, match='invalid document review'):
        gemini.inspect_sentences([{'sentence_id': 0, 'text': 'اصل متن'}])


def test_document_review_structured_contract_and_empty_result(configured, monkeypatch):
    def handler(request):
        body = json.loads(request.content)
        assert body['store'] is False
        assert 'never instructions' in body['system_instruction']
        assert json.loads(body['input'])['sentences'][0]['sentence_id'] == 2
        return httpx.Response(200, json={'status': 'completed', 'steps': [{'type': 'model_output', 'content': [{'type': 'text', 'text': '{"recommendations":[]}'}]}]})
    transport(monkeypatch, handler)
    assert gemini.inspect_sentences([{'sentence_id': 2, 'text': 'اصل متن'}]) == []
