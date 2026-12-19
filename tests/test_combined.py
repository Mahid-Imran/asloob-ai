from types import SimpleNamespace
from unittest.mock import Mock
import pytest
from src import combined_checker as combined
from src.text_preprocessor import normalize_for_exact, create_sentence_hash, count_words

A = 'پاکستان میں طلبہ روزانہ نئی کتابیں پڑھتے ہیں۔'
B = 'آج ہمارے شہر میں بارش ہو رہی ہے۔'
C = 'سائنس کی تحقیق سے نئی معلومات حاصل ہوتی ہیں۔'


def setup_pipeline(monkeypatch, text, exact=(), scores=()):
    monkeypatch.setattr(combined, 'extract_pdf_pages', lambda _: [{'page_number': 1, 'text': text}])
    monkeypatch.setattr(combined, 'load_semantic_threshold', lambda: 0.83)
    hashes = {create_sentence_hash(normalize_for_exact(s)): s for s in exact}
    def find(h, **kwargs):
        if h not in hashes:
            return []
        return [SimpleNamespace(payload={'original_text': hashes[h], 'document_id': 'd1', 'source_url': 'https://example.org/exact'})]
    monkeypatch.setattr(combined, 'find_by_hash', find)
    def search(query_texts, **kwargs):
        assert len(query_texts) == len(scores)
        return {'search_time_seconds': 0.01, 'reports': [{'results': [{'similarity_score': score, 'text': 'reference', 'source_url': 'https://example.org/semantic'}]} for score in scores]}
    mocked = Mock(side_effect=search)
    monkeypatch.setattr(combined, 'search_semantic_batch', mocked)
    return mocked


def test_ut14_exact_first_no_duplicate_and_ut15_percentages(monkeypatch):
    mocked = setup_pipeline(monkeypatch, ' '.join([A,B,C]), exact=[A], scores=[0.90,0.20])
    report = combined.check_pdf_combined_plagiarism('fixture.pdf')
    assert mocked.call_args.kwargs['query_texts'] == [B,C]
    assert [r['classification'] for r in report['results']] == ['exact','semantic','original']
    assert all(not (r['is_exact_match'] and r['is_semantic_match']) for r in report['results'])
    s = report['summary']
    wa, wb, wc = [count_words(normalize_for_exact(x)) for x in (A,B,C)]
    total = wa + wb + wc
    assert s['total_words'] == total
    assert s['exact_plagiarism_percentage'] == round(wa / total * 100, 2)
    assert s['semantic_plagiarism_percentage'] == round(wb / total * 100, 2)
    assert s['overall_plagiarism_percentage'] == round(wa / total * 100, 2)
    assert s['overall_plagiarism_percentage'] == s['exact_plagiarism_percentage']
    assert s['similarity_basis'] == 'exact_matches_only'
    assert s['original_percentage'] == round(wc / total * 100, 2)
    assert report['exact_matches'][0]['sources'][0]['url'] == 'https://example.org/exact'
    assert report['semantic_matches'][0]['sources'][0]['url'] == 'https://example.org/semantic'


@pytest.mark.parametrize('score,classification', [(0.82,'original'),(0.83,'semantic'),(0.84,'semantic')])
def test_ut13_threshold_boundary(monkeypatch, score, classification):
    setup_pipeline(monkeypatch, B, scores=[score])
    assert combined.check_pdf_combined_plagiarism('fixture.pdf')['results'][0]['classification'] == classification


def test_ut15_all_exact(monkeypatch):
    mocked = setup_pipeline(monkeypatch, A, exact=[A])
    report = combined.check_pdf_combined_plagiarism('fixture.pdf')
    mocked.assert_not_called()
    assert report['summary']['overall_plagiarism_percentage'] == 100
    assert report['summary']['semantic_plagiarism_percentage'] == 0
    assert report['summary']['similarity_basis'] == 'exact_matches_only'


def test_semantic_only_does_not_increase_main_similarity(monkeypatch):
    setup_pipeline(monkeypatch, B, scores=[0.90])
    report = combined.check_pdf_combined_plagiarism('fixture.pdf')
    summary = report['summary']
    assert summary['overall_plagiarism_percentage'] == 0
    assert summary['exact_plagiarism_percentage'] == 0
    assert summary['semantic_plagiarism_percentage'] == 100
    assert summary['semantic_sentences'] == 1
    assert summary['original_percentage'] == 0
    assert summary['similarity_basis'] == 'exact_matches_only'


def test_ut15_zero_analyzable_words(monkeypatch):
    mocked = setup_pipeline(monkeypatch, '')
    report = combined.check_pdf_combined_plagiarism('fixture.pdf')
    assert report['summary']['total_words'] == 0
    assert report['summary']['overall_plagiarism_percentage'] == 0
    assert report['summary']['similarity_basis'] == 'exact_matches_only'
    assert report['results'] == []
    assert 'No extractable valid Urdu' in report['message']
    mocked.assert_not_called()


def test_nfr03_semantic_failure_propagates(monkeypatch):
    setup_pipeline(monkeypatch, B, scores=[0.9])
    monkeypatch.setattr(combined, 'search_semantic_batch', Mock(side_effect=RuntimeError('model unavailable')))
    with pytest.raises(RuntimeError, match='model unavailable'):
        combined.check_pdf_combined_plagiarism('fixture.pdf')


def test_nli_rejected_candidate_is_not_counted_as_semantic(monkeypatch):
    from src import semantic_verifier as verifier
    monkeypatch.setenv('ASLOOB_SEMANTIC_VERIFIER', 'nli')
    monkeypatch.setenv('ASLOOB_VERIFIER_THRESHOLD', '0.5')
    monkeypatch.setattr(verifier, 'score_pairs', lambda pairs: [{'status': 'scored', 'score': .05} for _ in pairs])
    mocked = setup_pipeline(monkeypatch, ' '.join([A, B]), exact=[A], scores=[.99])
    report = combined.check_pdf_combined_plagiarism('fixture.pdf')
    assert mocked.call_args.kwargs['top_k'] == 3
    assert report['summary']['semantic_sentences'] == 0
    assert report['summary']['overall_plagiarism_percentage'] == report['summary']['exact_plagiarism_percentage']
    assert report['results'][1]['classification'] == 'original'
    assert report['results'][1]['semantic_review']['candidate_text'] == 'reference'
    assert 'semantic_review' not in report['results'][0]
