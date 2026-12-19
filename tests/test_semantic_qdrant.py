"""Contracts for the expandable Qdrant semantic backend; no live database writes."""
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pytest
from qdrant_client import models

from src import semantic_batch_search as batch_search
from src import semantic_qdrant as semantic


@pytest.fixture
def index(monkeypatch, tmp_path):
    monkeypatch.setenv("ASLOOB_SEMANTIC_BACKEND", "qdrant")
    monkeypatch.setenv("ASLOOB_SEMANTIC_COLLECTION", "asloob_semantic_full")
    monkeypatch.delenv("ASLOOB_SEMANTIC_PROGRESS", raising=False)
    monkeypatch.setattr(semantic, "SEMANTIC_DIR", tmp_path)
    monkeypatch.setattr(semantic, "semantic_model_cached", lambda: True)
    monkeypatch.setattr(semantic, "model_revision", lambda: "model-commit")
    (tmp_path / "semantic_threshold.json").write_text('{"semantic_threshold":0.83}')
    info = SimpleNamespace(
        points_count=250001, indexed_vectors_count=240000, status="green",
        config=SimpleNamespace(
            params=SimpleNamespace(vectors=models.VectorParams(size=384, distance=models.Distance.COSINE, on_disk=True)),
            metadata={semantic.FINGERPRINT_KEY: semantic.expected_fingerprint()},
        ),
    )
    client = Mock()
    client.get_collection.side_effect = lambda name: info if name == "asloob_semantic_full" else SimpleNamespace(points_count=45595328)
    monkeypatch.setattr(semantic, "get_client", lambda: client)
    encoder = Mock()
    encoder.encode.side_effect = lambda texts, **kwargs: np.tile(np.eye(1, 384, dtype=np.float32), (len(texts), 1))
    monkeypatch.setattr(semantic, "get_semantic_model", lambda: encoder)
    client.query_batch_points.side_effect = lambda **kwargs: [SimpleNamespace(points=[SimpleNamespace(id="point-a", score=0.91, payload={"text": "Wrong target payload"})]) for _ in kwargs["requests"]]
    client.retrieve.return_value = [SimpleNamespace(id="point-a", payload={
        "original_text": "اصل حوالہ عبارت", "normalized_text": "حوالہ عبارت",
        "sentence_hash": "abc", "source_url": "https://example.org/original",
        "source_dataset": "CulturaX", "document_id": "document-a", "row_group": 0,
    })]
    semantic.clear_semantic_status_cache()
    yield SimpleNamespace(client=client, info=info, encoder=encoder, directory=tmp_path)
    semantic.clear_semantic_status_cache()


def test_live_coverage_uses_bound_collection_count_and_source(index):
    status = semantic.get_semantic_status()
    assert status["ok"]
    assert status["backend"] == "qdrant"
    assert status["vector_count"] == 250001
    assert status["indexed_vectors"] == 240000
    assert status["source_points"] == 45595328
    assert status["model_revision"] == "model-commit"
    assert status["metadata_ready"] and status["threshold_ready"]
    assert status["source_collection"] == semantic.COLLECTION_NAME
    assert not (index.directory / "semantic_vectors_100k.npy").exists()


@pytest.mark.parametrize("field,value", [
    ("model_id", "a-different-model"), ("model_revision", "wrong-commit"),
    ("source_collection", "another-corpus"), ("size", 768),
    ("prefix", "query: "), ("query_prefix", "passage: "),
    ("normalized", False), ("version", True),
])
def test_incompatible_fingerprint_prevents_queries(index, field, value):
    index.info.config.metadata[semantic.FINGERPRINT_KEY][field] = value
    status = semantic.get_semantic_status(refresh=True)
    assert not status["ok"] and status["vector_count"] == 0
    assert "fingerprint mismatch" in status["message"]
    with pytest.raises(RuntimeError, match="fingerprint mismatch"):
        semantic.search_semantic_qdrant_batch(["اردو سوال"])
    index.encoder.encode.assert_not_called()
    index.client.query_batch_points.assert_not_called()


@pytest.mark.parametrize("vectors", [models.VectorParams(size=768, distance="Cosine"), models.VectorParams(size=384, distance="Dot"), {"named": models.VectorParams(size=384, distance="Cosine")}])
def test_wrong_vector_schema_is_not_ready(index, vectors):
    index.info.config.params.vectors = vectors
    assert not semantic.get_semantic_status(refresh=True)["ok"]


def test_unbound_collection_is_not_reused(index):
    index.info.config.metadata = None
    status = semantic.get_semantic_status(refresh=True)
    assert not status["ok"] and "no bound" in status["message"]


def test_red_or_empty_collection_is_not_ready(index):
    index.info.status = "red"
    assert not semantic.get_semantic_status(refresh=True)["ok"]
    index.info.status = "green"
    index.info.points_count = 0
    assert not semantic.get_semantic_status(refresh=True)["ok"]


def test_search_reads_text_from_exact_source_and_preserves_query_order(index):
    result = semantic.search_semantic_qdrant_batch(["اردو سوال", "", "دوسرا سوال"], top_k=1)
    assert result["searched_vectors"] == 250001 and result["query_count"] == 3
    assert result["backend"] == "qdrant"
    assert [item["query_index"] for item in result["reports"]] == [0, 1, 2]
    assert result["reports"][1]["results"] == []
    match = result["reports"][0]["results"][0]
    assert match["text"] == "اصل حوالہ عبارت"
    assert match["source_url"] == "https://example.org/original"
    assert match["semantic_index"] == "point-a"
    assert match["similarity_percentage"] == 91
    assert match["row_group"] == 0
    assert index.encoder.encode.call_args.args[0] == ["query: اردو سوال", "query: دوسرا سوال"]
    assert index.encoder.encode.call_args.kwargs["normalize_embeddings"]
    request = index.client.query_batch_points.call_args.kwargs
    assert request["collection_name"] == "asloob_semantic_full"
    assert len(request["requests"]) == 2
    assert request["requests"][0].with_payload is False
    assert request["requests"][0].with_vector is False
    assert index.client.retrieve.call_args.kwargs == {
        "collection_name": semantic.COLLECTION_NAME, "ids": ["point-a"], "with_payload": True, "with_vectors": False,
    }


def test_search_does_not_return_untraceable_results(index):
    index.client.retrieve.return_value = []
    with pytest.raises(RuntimeError, match="missing from its bound exact source"):
        semantic.search_semantic_qdrant_batch(["اردو سوال"])


def test_bad_query_vectors_fail_before_database_query(index):
    index.encoder.encode.side_effect = None
    index.encoder.encode.return_value = np.zeros((1, 2), dtype=np.float32)
    with pytest.raises(ValueError, match="dimensions"):
        semantic.search_semantic_qdrant_batch(["اردو سوال"])
    index.client.query_batch_points.assert_not_called()


def test_legacy_source_payload_maps_nested_sources(index):
    index.client.retrieve.return_value = [SimpleNamespace(id="point-a", payload={"text": "حوالہ", "sources": [{"url": "https://example.org/legacy", "source": "legacy"}]})]
    match = semantic.search_semantic_qdrant_batch(["اردو سوال"])["reports"][0]["results"][0]
    assert match["text"] == "حوالہ" and match["source_url"] == "https://example.org/legacy"
    assert match["source_count"] == 1 and match["sources"][0]["source"] == "legacy"


def test_progress_is_fresh_even_when_collection_status_is_cached(index, monkeypatch):
    first = semantic.get_semantic_status()
    calls = index.client.get_collection.call_count
    progress = index.directory / "different-progress.json"
    progress.write_text('{"phase":"embedding","source_total":45595328,"source_scanned":101000,"written":101000,"legacy_seeded":100000,"pid":123,"workspace_path":"private","secret":"hidden"}')
    monkeypatch.setenv("ASLOOB_SEMANTIC_PROGRESS", str(progress))
    status = semantic.get_semantic_status()
    assert index.client.get_collection.call_count == calls
    assert status["expansion"] == {"phase": "embedding", "source_total": 45595328, "source_scanned": 101000, "written": 101000, "legacy_seeded": 100000}
    assert status["vector_count"] == first["vector_count"]
    index.info.points_count += 10
    assert semantic.get_semantic_status(refresh=True)["vector_count"] == 250011


def test_dispatch_selects_qdrant_explicitly(index, monkeypatch):
    query = Mock(return_value={"reports": [], "searched_vectors": 250001})
    monkeypatch.setattr(batch_search, "search_semantic_qdrant_batch", query)
    result = batch_search.search_semantic_batch(["سوال"], top_k=3)
    assert result["searched_vectors"] == 250001
    query.assert_called_once_with(["سوال"], top_k=3, model_batch_size=32, search_batch_size=16)
    monkeypatch.setenv("ASLOOB_SEMANTIC_BACKEND", "typo")
    with pytest.raises(ValueError, match="must be numpy or qdrant"):
        batch_search.search_semantic_batch(["سوال"])


def test_empty_query_needs_no_services(index):
    assert semantic.search_semantic_qdrant_batch([])["reports"] == []
    index.client.get_collection.assert_not_called()


def test_cached_model_revision_is_actual_snapshot(monkeypatch):
    monkeypatch.delenv("ASLOOB_MODEL_PATH", raising=False)
    monkeypatch.setattr(semantic, "try_to_load_from_cache", lambda model, name: f"/cache/models--e5/snapshots/real-commit/{name}")
    assert semantic.model_revision() == "real-commit"
    monkeypatch.setattr(semantic, "try_to_load_from_cache", lambda model, name: f"/cache/models--e5/snapshots/{'other' if name == 'tokenizer.json' else 'real-commit'}/{name}")
    with pytest.raises(RuntimeError, match="different revisions"):
        semantic.model_revision()


def test_local_model_fingerprint_changes_with_actual_weights(monkeypatch, tmp_path):
    monkeypatch.setenv("ASLOOB_MODEL_PATH", str(tmp_path))
    for name, data in {"config.json": b'{}', "model.safetensors": b'weights-one', "tokenizer.json": b'{}'}.items():
        (tmp_path / name).write_bytes(data)
    first = semantic.model_revision()
    assert first.startswith("sha256:")
    (tmp_path / "model.safetensors").write_bytes(b'weights-two-different')
    assert semantic.model_revision() != first
