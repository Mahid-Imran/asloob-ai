import hashlib
import pytest
from src import text_preprocessor as p

URDU = 'پاکستان میں طلبہ روزانہ نئی کتابیں پڑھتے ہیں۔'


@pytest.mark.parametrize('text,expected', [
    ('يہ  كتاب، ۱۲۳۔', 'یہ کتاب 123'),
    ('کِتاب\u200f  پڑھیں۔', 'کتاب پڑھیں'),
    ('  ', ''),
    ('', ''),
])
def test_ut05_normalization(text, expected):
    assert p.normalize_for_exact(text) == expected


def test_ut05_normalization_idempotent():
    normalized = p.normalize_for_exact(URDU)
    assert p.normalize_for_exact(normalized) == normalized


@pytest.mark.parametrize('text,expected', [
    ('یہ ایک جملہ ہے۔ دوسرا جملہ ہے؟', ['یہ ایک جملہ ہے۔', 'دوسرا جملہ ہے؟']),
    ('یہ ایک\n جملہ ہے۔', ['یہ ایک جملہ ہے۔']),
    ('  ', []),
])
def test_ut06_sentence_segmentation(text, expected):
    assert p.split_urdu_sentences(text) == expected


@pytest.mark.parametrize('text,expected', [(URDU, True), ('', False), ('   ', False), ('short English sentence with several words', False), ('مختصر', False)])
def test_ut02_sentence_validation(text, expected):
    assert p.is_valid_sentence(text) is expected


def test_ut07_corpus_metadata():
    records = p.process_document(URDU, url='https://example.org/ref', source='fixture', timestamp='2026-01-01', document_id='doc-1')
    assert len(records) == 1
    row = records[0]
    assert row['original_text'] == URDU
    assert row['source_url'] == 'https://example.org/ref'
    assert row['source_dataset'] == 'fixture'
    assert row['document_id'] == 'doc-1'
    assert row['timestamp'] == '2026-01-01'
    assert row['sentence_number'] == 1
    assert row['sentence_hash'] == hashlib.sha256(row['normalized_text'].encode('utf-8')).hexdigest()


def test_ut07_missing_url_and_invalid_text():
    assert p.process_document(None) == []
    assert p.process_document('مختصر') == []
    assert p.process_document(URDU)[0]['source_url'] is None


def test_ut08_known_sha256_vector():
    assert p.create_sentence_hash('abc') == 'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad'


def test_ut08_normalized_hash_equality():
    a = p.normalize_for_exact('يہ كتاب  اچھی ہے۔')
    b = p.normalize_for_exact('یہ کتاب اچھی ہے')
    c = p.normalize_for_exact('یہ کتاب نئی ہے')
    assert a == b
    assert p.create_sentence_hash(a) == p.create_sentence_hash(b)
    assert p.create_sentence_hash(a) != p.create_sentence_hash(c)
    assert len(p.create_sentence_hash(a)) == 64


def test_ut08_empty_hash():
    assert p.create_sentence_hash('') == hashlib.sha256(b'').hexdigest()
