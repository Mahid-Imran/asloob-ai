from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from src import paraphraser as module
from src.local_generation import GenerationError

ORIGINAL = 'پاکستان میں آج موسم خوشگوار ہے۔'
REWRITE = 'آج پاکستان کا موسم خوشگوار ہے۔'


@pytest.fixture
def pipeline(monkeypatch):
    monkeypatch.setattr(module.generation, 'settings', lambda: None)
    monkeypatch.setattr(module, 'validate_model_files', lambda: None)
    monkeypatch.setattr(module, 'retrieve_context', lambda _: ([{'text': 'حوالے کا متن', 'source_url': 'https://example.org/'}],
                                                              {'vector_count': 1000000, 'context_count': 1}))
    generator = Mock(return_value={'alternatives': [REWRITE], 'provider': 'Local Qwen3', 'model': 'fixture'})
    monkeypatch.setattr(module.generation, 'generate', generator)
    monkeypatch.setattr(module, 'score_pairs', lambda pairs: [{'status': 'scored', 'score': .99} for _ in pairs])
    monkeypatch.setattr(module, 'find_by_hash', lambda *a, **k: [])
    return generator


@pytest.mark.parametrize('text', ['', 'hello world today', 'پاکستان', 'پاکستان ' * 81])
def test_invalid_input_is_rejected(text):
    with pytest.raises(ValueError):
        module.validate_input(text)


def test_protected_term_must_come_from_input():
    with pytest.raises(ValueError, match='present'):
        module.validate_input(ORIGINAL, ['کراچی'])


def test_new_future_tense_cannot_pass_even_with_high_nli_score(pipeline):
    pipeline.return_value['alternatives'] = ['لاہور میں 2026 کے دوران 12 نئے اسکول کھولے جائیں گے۔']
    result = module.paraphrase('لاہور میں 2026 کے دوران 12 نئے اسکول کھولے گئے۔')
    choice = result['alternatives'][0]
    assert choice['status'] == 'needs_review'
    assert choice['future_cues_preserved'] is False
    assert any('Future-tense' in warning for warning in choice['warnings'])


def test_chinese_stop_is_normalized_to_urdu_punctuation(pipeline):
    pipeline.return_value['alternatives'] = [REWRITE.replace('۔', '。')]
    result = module.paraphrase(ORIGINAL)
    assert result['alternatives'][0]['text'] == REWRITE


def test_changed_time_relationship_cannot_pass_on_nli_alone(pipeline):
    pipeline.return_value['alternatives'] = ['لاہور میں 2026 تک 12 نئے اسکول کھولے گئے۔']
    result = module.paraphrase('لاہور میں 2026 کے دوران 12 نئے اسکول کھولے گئے۔')
    assert result['alternatives'][0]['status'] == 'needs_review'
    assert result['alternatives'][0]['temporal_cues_preserved'] is False


def test_rag_generation_and_meaning_check_preserve_original(pipeline):
    result = module.paraphrase(ORIGINAL, protected_terms=['پاکستان'])
    pipeline.assert_called_once_with(ORIGINAL, ['حوالے کا متن'], 2, ['پاکستان'])
    assert result['original_text'] == ORIGINAL
    assert result['retrieval']['vector_count'] == 1000000
    assert result['alternatives'][0]['status'] == 'checks_passed'


def test_context_is_relevant_deduplicated_and_bounded(monkeypatch):
    monkeypatch.setattr(module, 'load_semantic_threshold', lambda: .83)
    monkeypatch.setattr(module, 'search_semantic_batch', lambda *a, **k: {
        'searched_vectors': 1000000, 'backend': 'qdrant', 'collection': 'full',
        'reports': [{'results': [{'text': ORIGINAL, 'similarity_score': .95},
                                 {'text': ORIGINAL, 'similarity_score': .94},
                                 {'text': 'کم متعلق متن', 'similarity_score': .2},
                                 {'text': REWRITE, 'similarity_score': .9}]}]})
    context, coverage = module.retrieve_context(ORIGINAL)
    assert [item['text'] for item in context] == [ORIGINAL, REWRITE]
    assert coverage['context_count'] == 2


def test_changed_digits_require_review_even_when_nli_passes(pipeline):
    pipeline.return_value['alternatives'] = ['پاکستان میں ۲۰ افراد نے شرکت کی۔']
    result = module.paraphrase('پاکستان میں ۱۰ افراد نے شرکت کی۔')
    alternative = result['alternatives'][0]
    assert alternative['status'] == 'needs_review'
    assert alternative['digit_tokens_preserved'] is False
    assert module.number_tokens('سال ۲۰۲۶') == module.number_tokens('سال 2026')


def test_missing_protected_term_requires_review(pipeline):
    pipeline.return_value['alternatives'] = ['آج لاہور کا موسم خوشگوار ہے۔']
    result = module.paraphrase(ORIGINAL, protected_terms=['پاکستان'])
    assert result['alternatives'][0]['missing_terms'] == ['پاکستان']
    assert result['alternatives'][0]['status'] == 'needs_review'


def test_unchanged_and_non_urdu_output_does_not_claim_success(pipeline):
    pipeline.return_value['alternatives'] = [ORIGINAL, 'English rewrite']
    with pytest.raises(GenerationError, match='no distinct'):
        module.paraphrase(ORIGINAL)


def test_uncertain_meaning_retains_candidate_with_warning(pipeline, monkeypatch):
    monkeypatch.setattr(module, 'score_pairs', lambda _: [{'status': 'needs_review', 'score': None}])
    result = module.paraphrase(ORIGINAL)
    assert result['alternatives'][0]['text'] == REWRITE
    assert result['alternatives'][0]['status'] == 'needs_review'


def test_exact_corpus_matches_remain_visible_for_review(pipeline, monkeypatch):
    monkeypatch.setattr(module, 'find_by_hash', lambda *a, **k: [SimpleNamespace(payload={
        'original_text': REWRITE, 'source_url': 'https://example.org/source'})])
    alternative = module.paraphrase(ORIGINAL)['alternatives'][0]
    assert alternative['status'] == 'needs_review'
    assert alternative['reference_matches'][0]['source_url'] == 'https://example.org/source'


def test_retrieval_failure_does_not_call_paid_generation(pipeline, monkeypatch):
    monkeypatch.setattr(module, 'retrieve_context', Mock(side_effect=RuntimeError('index unavailable')))
    with pytest.raises(RuntimeError, match='index unavailable'):
        module.paraphrase(ORIGINAL)
    pipeline.assert_not_called()


def test_exact_references_support_source_list_metadata(monkeypatch):
    monkeypatch.setattr(module, 'find_by_hash', lambda *a, **k: [SimpleNamespace(payload={
        'original_text': REWRITE, 'sources': [{'url': 'https://example.org/nested-source'}]})])
    assert module.exact_references(REWRITE)[0]['source_url'] == 'https://example.org/nested-source'
