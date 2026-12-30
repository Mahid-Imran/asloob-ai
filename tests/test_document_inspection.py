import json
from unittest.mock import Mock

import pytest
from fastapi import HTTPException
from src import document_inspection as review, document_rewrites as rewrites, workspace_api, document_store
from src.local_generation import GenerationError

A = 'یہ ایک واضح اردو جملہ ہے۔'


@pytest.fixture
def prepared(monkeypatch, tmp_path):
    monkeypatch.setattr(workspace_api, 'STORE', tmp_path)
    monkeypatch.setenv('ASLOOB_WORKSPACE', str(tmp_path))
    monkeypatch.setattr(review.generation, 'ensure_ready', lambda: None)
    report_id = 'b' * 32
    report = {'results': [{'uploaded_sentence': A, 'page_number': 1, 'classification': 'original'},
                          {'uploaded_sentence': A, 'page_number': 1, 'classification': 'exact'}]}
    with workspace_api.connection() as db:
        db.execute('INSERT INTO reports VALUES(?,?,?,?,?,?,?)', (report_id, 'test.pdf', '2026-12-20', 'completed', None, json.dumps(report), 'owner'))
    path = document_store.directory(tmp_path, report_id)
    path.mkdir(parents=True)
    manifest = document_store.build_manifest([{'page_number': 1, 'text': A + '\n' + A}], report['results'])
    (path / 'manifest.json').write_text(json.dumps(manifest), encoding='utf-8')
    (path / 'original.pdf').write_bytes(b'original fixture')
    provider = Mock(return_value=[{'sentence_id': 0, 'reason': 'Improve the wording.', 'category': 'clarity'}])
    monkeypatch.setattr(review.generation, 'inspect_sentences', provider)
    return report_id, provider, path


def test_reviews_all_sentences_and_can_recommend_original_unmatched_text(prepared):
    report_id, provider, path = prepared
    review.after_analysis(report_id)
    assert [item['sentence_id'] for item in provider.call_args.args[0]] == [0, 1]
    with rewrites.connection() as db:
        row = review.get(report_id, db)
    assert row['status'] == 'completed' and row['reviewed_sentences'] == 2
    suggestions = rewrites.suggestions({'results': [{'uploaded_sentence': A, 'page_number': 1, 'classification': 'original'}]}, json.loads(row['recommendations']))
    assert suggestions[0]['sentence_id'] == 0
    assert (path / 'original.pdf').read_bytes() == b'original fixture'
    review.after_analysis(report_id)
    assert provider.call_count == 1  # Cached completed reviews never repeat on reads/reloads.


def test_failure_does_not_fabricate_recommendations_or_fail_similarity(prepared):
    report_id, provider, _path = prepared
    provider.side_effect = GenerationError('Temporary provider outage.')
    review.after_analysis(report_id)
    with rewrites.connection() as db:
        row = review.get(report_id, db)
    assert row['status'] == 'failed' and row['recommendations'] == '[]'
    with workspace_api.connection() as db:
        assert db.execute('SELECT status FROM reports WHERE id=?', (report_id,)).fetchone()[0] == 'completed'


def test_review_ownership_and_active_deletion_guards(prepared):
    report_id, _provider, _path = prepared
    with pytest.raises(HTTPException) as failure:
        review.queue(report_id, 'other')
    assert failure.value.status_code == 404
    assert review.queue(report_id, 'owner')
    assert review.queue(report_id, 'owner') is False
    with pytest.raises(HTTPException) as failure:
        rewrites.ensure_deletable(report_id, 'owner')
    assert failure.value.status_code == 409


def test_large_document_is_rejected_without_silent_partial_review():
    with pytest.raises(HTTPException, match='200'):
        review.batches({'results': [{'page_number': 1, 'uploaded_sentence': A}] * 201})


def test_empty_recommendations_are_a_successful_review(prepared):
    report_id, provider, _path = prepared
    provider.return_value = []
    review.after_analysis(report_id)
    with rewrites.connection() as db:
        row = review.get(report_id, db)
    assert row['status'] == 'completed' and row['recommendations'] == '[]'


def test_cpu_batches_cover_every_sentence_with_bounded_groups():
    groups = review.batches({'results': [{'uploaded_sentence': A, 'page_number': 1}] * 200})
    assert [s['sentence_id'] for group in groups for s in group] == list(range(200))
    assert all(len(group) <= 6 for group in groups)
    assert all(sum(len(json.dumps(s, ensure_ascii=False)) for s in group) <= 3000 for group in groups)


def test_retired_provider_cache_is_not_reused(prepared):
    report_id, provider, _path = prepared
    review.after_analysis(report_id)
    with rewrites.connection() as db:
        db.execute("UPDATE inspections SET manifest_hash='legacy-cloud-digest' WHERE report_id=?", (report_id,))
    assert review.queue(report_id, 'owner') is True
    review.run(report_id)
    assert provider.call_count == 2


def test_failed_review_returns_only_unattempted_batch_units(prepared):
    from src import paraphrase_api
    report_id, provider, _path = prepared
    with workspace_api.connection() as db:
        report = json.loads(db.execute('SELECT report FROM reports WHERE id=?', (report_id,)).fetchone()[0])
        report['results'] *= 7  # Three CPU-sized batches.
        db.execute('UPDATE reports SET report=? WHERE id=?', (json.dumps(report), report_id))
    provider.side_effect = GenerationError('Local model unavailable.')
    assert review.queue(report_id, 'owner')
    with paraphrase_api.connection() as db:
        assert db.execute('SELECT count(*) FROM paraphrase_requests').fetchone()[0] == 3
    review.run(report_id)
    with paraphrase_api.connection() as db:
        assert db.execute('SELECT count(*) FROM paraphrase_requests').fetchone()[0] == 1
    with rewrites.connection() as db:
        assert db.execute('SELECT count(*) FROM inspection_reservations').fetchone()[0] == 0
