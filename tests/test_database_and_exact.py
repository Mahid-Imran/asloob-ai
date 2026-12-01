from types import SimpleNamespace
from unittest.mock import Mock
import pytest
from src import database, exact_checker
from src.text_preprocessor import normalize_for_exact, create_sentence_hash

A = 'پاکستان میں طلبہ روزانہ نئی کتابیں پڑھتے ہیں۔'
B = 'آج ہمارے شہر میں بارش ہو رہی ہے۔'


def point(h, text=A, url='https://example.org/ref', doc='d1'):
    return SimpleNamespace(payload={'sentence_hash': h, 'original_text': text, 'source_url': url, 'document_id': doc, 'source_dataset': 'fixture'})


def test_ut09_known_hash_and_missing(monkeypatch):
    client = Mock()
    p = point('known')
    client.scroll.side_effect = [([p], None), ([], None)]
    monkeypatch.setattr(database, 'get_client', lambda: client)
    assert database.find_by_hash('known') == [p]
    assert database.find_by_hash('absent') == []
    assert database.find_by_hash('') == []
    assert client.scroll.call_count == 2
    condition = client.scroll.call_args_list[0].kwargs['scroll_filter'].must[0]
    assert condition.key == 'sentence_hash'
    assert condition.match.value == 'known'
    assert client.scroll.call_args.kwargs['with_vectors'] is False


def test_ut09_batch_retrieval(monkeypatch):
    client = Mock()
    p = point('a')
    client.scroll.return_value = ([p], None)
    monkeypatch.setattr(database, 'get_client', lambda: client)
    result = database.find_many_by_hashes(['a', 'a', 'b', ''])
    assert result == {'a': [p], 'b': []}
    assert client.scroll.call_count == 1


def test_nfr03_database_failure_is_explicit(monkeypatch):
    client = Mock()
    client.get_collection.side_effect = RuntimeError('fixture connection failed')
    monkeypatch.setattr(database, 'get_client', lambda: client)
    monkeypatch.setattr(database, 'QDRANT_MAX_RETRIES', 1)
    result = database.check_qdrant_connection()
    assert result['ok'] is False
    assert result['status'] == 'unavailable'
    assert 'fixture connection failed' in result['message']


def test_ut09_exact_report_and_sources(monkeypatch):
    h = create_sentence_hash(normalize_for_exact(A))
    monkeypatch.setattr(exact_checker, 'extract_pdf_pages', lambda _: [{'page_number': 1, 'text': A + ' ' + B}])
    monkeypatch.setattr(exact_checker, 'find_many_by_hashes', lambda hashes, **kwargs: {h: [point(h)]})
    result = exact_checker.check_pdf_exact_plagiarism('fixture.pdf')
    assert result['summary']['matched_sentences'] == 1
    assert result['summary']['unmatched_sentences'] == 1
    assert result['matches'][0]['matched_text'] == A
    assert result['matches'][0]['sources'][0]['url'] == 'https://example.org/ref'


def test_ut16_source_deduplication_and_missing_url():
    p = point('a', url=None)
    result = exact_checker.build_sources([p, p])
    assert len(result) == 1
    assert result[0]['url'] is None
    assert result[0]['document_id'] == 'd1'
    assert exact_checker.build_sources([SimpleNamespace(payload={})]) == []
