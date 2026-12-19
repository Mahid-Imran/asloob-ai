import json
from unittest.mock import Mock
import numpy as np
import pytest
from src import semantic_model as model, semantic_batch_search as search, semantic_checker as checker


def test_ut10_embedding_contract(monkeypatch):
    vector = np.zeros(384, dtype=np.float64)
    vector[0] = 1
    encoder = Mock()
    encoder.encode.return_value = vector
    monkeypatch.setattr(model, 'get_semantic_model', lambda: encoder)
    result = model.create_query_embedding('اردو متن')
    assert result.shape == (384,)
    assert result.dtype == np.float32
    assert np.isfinite(result).all()
    assert np.linalg.norm(result) == pytest.approx(1)
    assert encoder.encode.call_args.args[0] == 'query: اردو متن'
    assert encoder.encode.call_args.kwargs['normalize_embeddings'] is True
    model.create_passage_embedding('اردو متن')
    assert encoder.encode.call_args.args[0] == 'passage: اردو متن'


@pytest.mark.parametrize('function', [model.create_query_embedding, model.create_passage_embedding])
def test_ut10_empty_embedding(function):
    with pytest.raises(ValueError):
        function('')


@pytest.mark.parametrize('a,b,expected', [([1,0],[1,0],1), ([1,0],[0,1],0), ([0,0],[1,0],0), ([1,0],[-1,0],-1)])
def test_ut12_cosine_normalized_vectors(a,b,expected):
    assert model.cosine_similarity(np.array(a), np.array(b)) == pytest.approx(expected)


def test_ut11_local_vector_retrieval(monkeypatch, tmp_path):
    monkeypatch.setenv('ASLOOB_SEMANTIC_BACKEND', 'numpy')
    vectors = np.array([[1,0],[0,1],[-1,0]], dtype=np.float32)
    encoder = Mock()
    encoder.encode.return_value = np.array([[1,0]], dtype=np.float32)
    metadata = tmp_path / 'metadata.jsonl'
    metadata.write_text('\n'.join(json.dumps({'text': name, 'source_url': 'https://example.org/' + name}) for name in ['best','other','opposite']), encoding='utf-8')
    monkeypatch.setattr(search, 'get_semantic_model', lambda: encoder)
    monkeypatch.setattr(search, 'get_semantic_vectors', lambda: vectors)
    monkeypatch.setattr(search, 'METADATA_FILE', metadata)
    result = search.search_semantic_batch(['اردو متن'], top_k=2)
    matches = result['reports'][0]['results']
    assert [m['semantic_index'] for m in matches] == [0,1]
    assert [m['similarity_score'] for m in matches] == pytest.approx([1,0])
    assert matches[0]['source_url'] == 'https://example.org/best'
    assert result['searched_vectors'] == 3


def test_ut11_empty_query():
    assert search.search_semantic_batch([])['reports'] == []


def test_ut11_dimension_mismatch(monkeypatch):
    monkeypatch.setenv('ASLOOB_SEMANTIC_BACKEND', 'numpy')
    encoder = Mock()
    encoder.encode.return_value = np.array([[1,0]], dtype=np.float32)
    monkeypatch.setattr(search, 'get_semantic_model', lambda: encoder)
    monkeypatch.setattr(search, 'get_semantic_vectors', lambda: np.zeros((2,3), dtype=np.float32))
    with pytest.raises(ValueError, match='dimension'):
        search.search_semantic_batch(['اردو متن'])


def test_ut13_threshold_config_and_fallback(monkeypatch, tmp_path):
    target = tmp_path / 'threshold.json'
    monkeypatch.setattr(checker, 'THRESHOLD_FILE', target)
    assert checker.load_semantic_threshold() == checker.DEFAULT_THRESHOLD
    target.write_text('{"semantic_threshold": 0.91}', encoding='utf-8')
    assert checker.load_semantic_threshold() == pytest.approx(0.91)
    target.write_text('invalid json', encoding='utf-8')
    assert checker.load_semantic_threshold() == checker.DEFAULT_THRESHOLD
