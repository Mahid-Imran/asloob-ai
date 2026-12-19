import json

import pytest

from scripts.benchmark_semantic import ROOT, load_pairs, metrics, summarize


def test_fixture_has_disjoint_topics_and_hard_negatives():
    pairs = load_pairs(ROOT / 'tests/fixtures/semantic_benchmark.json')
    assert len(pairs) == 64
    assert {'negation', 'number', 'role_reversal', 'entity'} <= {p['category'] for p in pairs}
    assert all(any('\u0600' <= c <= '\u06ff' for c in p['query']) for p in pairs)


def test_metrics_count_false_alarms_and_misses():
    result = metrics([{'label': 1, 'score': .9}, {'label': 0, 'score': .85},
                      {'label': 1, 'score': .7}, {'label': 0, 'score': .6}], .83)
    assert (result['tp'], result['fp'], result['fn'], result['tn']) == (1, 1, 1, 1)
    assert result['precision'] == result['recall'] == result['f1'] == .5


def test_held_out_scores_cannot_change_selected_threshold():
    rows = [dict(label=1, score=.9, split='calibration', category='positive'),
            dict(label=0, score=.8, split='calibration', category='negative'),
            dict(label=0, score=.99, split='test', category='negative')]
    before = summarize(rows, .83)
    rows[-1]['score'] = .1
    after = summarize(rows, .83)
    assert before['candidate_threshold'] == after['candidate_threshold']
    assert before['splits']['test']['current']['fp'] == 1
    assert after['splits']['test']['current']['fp'] == 0
    assert after['threshold_applied'] is False


def test_rejects_topic_leakage(tmp_path):
    path = tmp_path / 'pairs.json'
    path.write_text(json.dumps([dict(id=str(i), group='shared', query='q', passage='p',
                                    label=i, split=split) for i, split in enumerate(['calibration', 'test'])]))
    with pytest.raises(ValueError, match='leaks'):
        load_pairs(path)
