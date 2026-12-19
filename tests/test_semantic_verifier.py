import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from src import semantic_verifier as verifier


@pytest.fixture
def enabled(monkeypatch):
    monkeypatch.setenv('ASLOOB_SEMANTIC_VERIFIER', 'nli')
    monkeypatch.setenv('ASLOOB_VERIFIER_THRESHOLD', '0.5')


def test_off_mode_does_not_load_model(monkeypatch):
    monkeypatch.setenv('ASLOOB_SEMANTIC_VERIFIER', 'off')
    loader = Mock(side_effect=AssertionError('Unexpected model load'))
    monkeypatch.setattr(verifier, 'get_runtime', loader)
    report = {'reports': []}
    assert verifier.verify_search_report(report, [], .83) is report
    assert verifier.candidate_limit() == 1
    loader.assert_not_called()


@pytest.mark.parametrize('value', ['nan', 'inf', '-0.1', '1.1', 'invalid'])
def test_rejects_invalid_threshold(monkeypatch, value):
    monkeypatch.setenv('ASLOOB_VERIFIER_THRESHOLD', value)
    with pytest.raises(ValueError):
        verifier.verifier_threshold()


def test_missing_or_mismatched_model_fails_closed(monkeypatch, tmp_path):
    monkeypatch.setenv('ASLOOB_VERIFIER_MODEL_PATH', str(tmp_path))
    with pytest.raises(RuntimeError, match='not cached'):
        verifier.validate_model_files()
    for name in ('config.json', 'model.safetensors', 'tokenizer.json', 'asloob_verifier.json'):
        (tmp_path / name).write_text('{}')
    with pytest.raises(RuntimeError, match='revision'):
        verifier.validate_model_files()
    (tmp_path / 'asloob_verifier.json').write_text(json.dumps({'model': verifier.MODEL_ID, 'revision': verifier.MODEL_REVISION}))
    assert verifier.validate_model_files() == tmp_path


def test_rejected_top_candidate_does_not_hide_valid_second_candidate(enabled, monkeypatch):
    scores = Mock(return_value=[{'status': 'scored', 'score': .02}, {'status': 'scored', 'score': .9}])
    monkeypatch.setattr(verifier, 'score_pairs', scores)
    report = {'searched_vectors': 1000000, 'reports': [{'results': [
        {'text': 'opposite', 'similarity_score': .99}, {'text': 'equivalent', 'similarity_score': .88},
        {'text': 'unrelated', 'similarity_score': .2}]}]}
    result = verifier.verify_search_report(report, ['query'], .83)
    assert scores.call_args.args[0] == [('query', 'opposite'), ('query', 'equivalent')]
    assert [m['text'] for m in result['reports'][0]['results']] == ['equivalent']
    assert result['reports'][0]['verification_review'] is None
    assert result['searched_vectors'] == 1000000
    assert len(report['reports'][0]['results']) == 3  # no mutation


def test_uncertain_candidate_preserves_source_for_review(enabled, monkeypatch):
    monkeypatch.setattr(verifier, 'score_pairs', lambda _: [{'status': 'scored', 'score': .1}])
    report = {'reports': [{'results': [{'text': 'candidate', 'similarity_score': .95, 'source_url': 'https://example.org/source'}]}]}
    result = verifier.verify_search_report(report, ['query'], .83)['reports'][0]
    assert result['results'] == []
    assert result['verification_review']['candidate_text'] == 'candidate'
    assert result['verification_review']['source_url'] == 'https://example.org/source'


def test_missing_source_is_never_accepted(enabled, monkeypatch):
    monkeypatch.setattr(verifier, 'score_pairs', lambda _: [])
    report = {'reports': [{'results': [{'text': None, 'similarity_score': .99}]}]}
    result = verifier.verify_search_report(report, ['query'], .83)['reports'][0]
    assert result['results'] == []
    assert result['verification_review']['verification']['reason'] == 'missing_source_text'


def test_model_failure_and_count_mismatch_propagate(enabled, monkeypatch):
    monkeypatch.setattr(verifier, 'score_pairs', Mock(side_effect=RuntimeError('model failed')))
    report = {'reports': [{'results': [{'text': 'source', 'similarity_score': .9}]}]}
    with pytest.raises(RuntimeError, match='model failed'):
        verifier.verify_search_report(report, ['query'], .83)
    with pytest.raises(RuntimeError, match='count'):
        verifier.verify_search_report(report, [], .83)


def test_bidirectional_scoring_respects_label_mapping(monkeypatch):
    import torch
    tokenizer = Mock(return_value={'input_ids': torch.ones((2, 4), dtype=torch.long)})
    tokenizer.model_max_length = 512
    # Label order is intentionally not the model's default order.
    model = Mock(return_value=SimpleNamespace(logits=torch.tensor([[0., 4., 0.], [0., 0., 4.]])))
    monkeypatch.setattr(verifier, 'get_runtime', lambda: (tokenizer, model, {'neutral': 0, 'entailment': 1, 'contradiction': 2}))
    result = verifier.score_pairs([('query', 'source')])[0]
    assert tokenizer.call_args.args == (['query', 'source'], ['source', 'query'])
    assert tokenizer.call_args.kwargs['truncation'] is False
    assert result['score'] < .1  # one-way entailment is insufficient
    assert result['contradiction_score'] > .9


def test_long_input_requires_review_without_inference(monkeypatch):
    import torch
    tokenizer = Mock(return_value={'input_ids': torch.ones((2, 513), dtype=torch.long)})
    tokenizer.model_max_length = 512
    model = Mock(side_effect=AssertionError('Long input must not reach model'))
    monkeypatch.setattr(verifier, 'get_runtime', lambda: (tokenizer, model, {}))
    assert verifier.score_pairs([('query', 'source')])[0]['reason'] == 'input_too_long'
    model.assert_not_called()


def test_verifier_threshold_selection_does_not_use_test_scores():
    from scripts.evaluate_semantic_verifier import evaluate
    rows = [dict(id='p', label=1, cosine=.9, split='calibration', verification={'score': .9}),
            dict(id='n', label=0, cosine=.9, split='calibration', verification={'score': .2}),
            dict(id='test', label=0, cosine=.9, split='test', verification={'score': .99})]
    initial = evaluate(rows, .83)
    rows[-1]['verification']['score'] = .01
    changed = evaluate(rows, .83)
    assert initial['candidate_threshold'] == changed['candidate_threshold']
    assert initial['splits']['test']['e5_plus_verifier']['fp'] == 1
    assert changed['splits']['test']['e5_plus_verifier']['fp'] == 0
