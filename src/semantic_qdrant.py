"""Semantic retrieval from a vector index in the existing Qdrant database.

The semantic collection contains vectors under the original exact-collection
point IDs. Text and source metadata are retrieved from that original collection;
this module never writes to either collection and never falls back implicitly.
"""
import hashlib
import json
import os
import threading
import time
from functools import lru_cache
from pathlib import Path

import numpy as np
from huggingface_hub import try_to_load_from_cache
from qdrant_client import models

from src.database import COLLECTION_NAME, get_client
from src.semantic_model import EMBEDDING_SIZE, MODEL_NAME, get_semantic_model, semantic_model_cached

ROOT = Path(__file__).resolve().parents[1]
SEMANTIC_DIR = ROOT / "data" / "semantic"
FINGERPRINT_KEY = "asloob_semantic"
_status_cache = {}
_status_lock = threading.Lock()


def semantic_backend():
    backend = os.getenv("ASLOOB_SEMANTIC_BACKEND", "numpy").strip().lower()
    if backend not in {"numpy", "qdrant"}:
        raise ValueError("ASLOOB_SEMANTIC_BACKEND must be numpy or qdrant.")
    return backend


def semantic_collection():
    return os.getenv("ASLOOB_SEMANTIC_COLLECTION", "asloob_semantic_full").strip()


@lru_cache(maxsize=2)
def _local_model_digest(signature):
    digest = hashlib.sha256()
    for name, filename, _size, _mtime in signature:
        digest.update(name.encode("utf-8") + b"\0")
        with Path(filename).open("rb") as stream:
            for chunk in iter(lambda: stream.read(4 * 1024 * 1024), b""):
                digest.update(chunk)
    return "sha256:" + digest.hexdigest()


def model_revision():
    """Identify the actual cached/local model without downloading or loading it."""
    local = os.getenv("ASLOOB_MODEL_PATH")
    if local:
        directory = Path(local)
        required = ("config.json", "model.safetensors")
        if not all((directory / name).is_file() for name in required):
            raise RuntimeError("The configured local embedding model is incomplete.")
        names = [*required, "tokenizer.json", "tokenizer_config.json", "vocab.txt",
                 "special_tokens_map.json", "modules.json", "sentence_bert_config.json",
                 "config_sentence_transformers.json", "1_Pooling/config.json"]
        if not (directory / "tokenizer.json").is_file() and not (directory / "vocab.txt").is_file():
            raise RuntimeError("The configured local embedding model has no tokenizer files.")
        signature = []
        for name in sorted(names):
            path = directory / name
            if path.is_file():
                stat = path.stat()
                signature.append((name, str(path), stat.st_size, stat.st_mtime_ns))
        return _local_model_digest(tuple(signature))
    commits = set()
    for name in ("config.json", "model.safetensors", "tokenizer.json"):
        cached = try_to_load_from_cache(MODEL_NAME, name)
        if not isinstance(cached, str):
            raise RuntimeError("Embedding model cache is incomplete; run scripts/cache_model.py first.")
        parts = Path(cached).parts
        try:
            commit = parts[parts.index("snapshots") + 1]
        except (ValueError, IndexError):
            raise RuntimeError("Cannot determine the cached embedding model revision.") from None
        commits.add(commit)
    if len(commits) != 1:
        raise RuntimeError("The cached embedding model files belong to different revisions.")
    return commits.pop()


def expected_fingerprint(source_collection=None):
    return {
        "version": 1,
        "model_id": MODEL_NAME,
        "model_revision": model_revision(),
        "size": EMBEDDING_SIZE,
        "source_collection": source_collection or COLLECTION_NAME,
        "prefix": "passage: ",
        "query_prefix": "query: ",
        "normalized": True,
    }


def read_expansion_progress():
    """Return operational progress without private paths or process details."""
    path = Path(os.getenv("ASLOOB_SEMANTIC_PROGRESS", str(SEMANTIC_DIR / "qdrant_expansion.json")))
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    allowed = {
        "version", "state", "status", "stage", "phase", "message", "stop_reason",
        "source_collection", "target_collection", "source_points", "source_count", "source_total",
        "source_scanned", "written", "legacy_seeded",
        "target_points", "vector_count", "processed_points", "processed", "scanned_points",
        "embedded_points", "embedded", "upserted_points", "upserted", "committed_points",
        "skipped_points", "skipped", "seeded_points", "seeded_vectors", "seeded",
        "created_at", "started_at", "updated_at", "completed_at", "elapsed_seconds",
        "throughput", "points_per_second", "estimated_seconds_remaining", "remaining_seconds",
        "minimum_free_disk_bytes", "free_disk_bytes", "disk_free_bytes", "disk_reserve_bytes",
        "coverage_percentage", "source_exhausted", "limit", "max_points", "last_error",
    }
    return {key: value for key, value in data.items() if key in allowed and isinstance(value, (str, int, float, bool, type(None)))}


def clear_semantic_status_cache():
    with _status_lock:
        _status_cache.clear()


def _validate_collection(info):
    vector = info.config.params.vectors
    if isinstance(vector, dict) or getattr(vector, "size", None) != EMBEDDING_SIZE:
        raise RuntimeError("Semantic collection must have one unnamed 384-dimensional dense vector.")
    distance = getattr(vector.distance, "value", vector.distance)
    if str(distance).lower() != "cosine":
        raise RuntimeError("Semantic collection must use cosine distance.")
    metadata = info.config.metadata or {}
    actual = metadata.get(FINGERPRINT_KEY)
    expected = expected_fingerprint()
    if not isinstance(actual, dict):
        raise RuntimeError("Semantic collection has no bound model/source fingerprint; use the expansion builder.")
    for key, value in expected.items():
        if type(actual.get(key)) is not type(value) or actual.get(key) != value:
            raise RuntimeError(f"Semantic collection fingerprint mismatch: {key}. Use its matching model/source or a new target collection.")
    return expected


def get_semantic_status(refresh=False):
    backend = semantic_backend()
    collection = semantic_collection() if backend == "qdrant" else None
    key = (backend, collection, COLLECTION_NAME, os.getenv("ASLOOB_MODEL_PATH"))
    now = time.monotonic()
    with _status_lock:
        cached = _status_cache.get(key)
        if cached and not refresh and now - cached[0] < 15:
            return {**cached[1], "expansion": read_expansion_progress()}
    status = {
        "ok": False, "backend": backend, "collection": collection,
        "source_collection": COLLECTION_NAME, "vector_count": 0, "indexed_vectors": 0,
        "model": MODEL_NAME, "dimension": EMBEDDING_SIZE, "metadata_ready": False,
        "threshold_ready": (SEMANTIC_DIR / "semantic_threshold.json").is_file(),
        "vectors_ready": False, "model_ready": False, "expansion": read_expansion_progress(),
    }
    try:
        status["model_ready"] = semantic_model_cached()
        if backend == "numpy":
            path = SEMANTIC_DIR / "semantic_vectors_100k.npy"
            status["metadata_ready"] = (SEMANTIC_DIR / "semantic_sample_100k.jsonl").is_file()
            if path.is_file():
                vectors = np.load(path, mmap_mode="r")
                if vectors.ndim != 2 or vectors.shape[1] != EMBEDDING_SIZE:
                    raise RuntimeError("Local semantic vector dimensions do not match the model.")
                status["vector_count"] = int(vectors.shape[0])
                status["vectors_ready"] = vectors.shape[0] > 0
        else:
            if not collection or collection == COLLECTION_NAME:
                raise RuntimeError("Use a separate semantic vector collection; the exact collection must remain unchanged.")
            client = get_client()
            info = client.get_collection(collection)
            fingerprint = _validate_collection(info)
            source = client.get_collection(COLLECTION_NAME)
            collection_state = str(getattr(info.status, "value", info.status)).lower()
            if collection_state == "red":
                raise RuntimeError("The semantic collection is reporting an error. Check Qdrant before analyzing documents.")
            status.update(
                vector_count=int(info.points_count or 0),
                indexed_vectors=int(info.indexed_vectors_count or 0),
                source_points=int(source.points_count or 0),
                model_revision=fingerprint["model_revision"],
                metadata_ready=True,
            )
            if not status["source_points"]:
                raise RuntimeError("The bound exact source collection is empty; semantic results have no retrievable source records.")
            if status["vector_count"] > status["source_points"]:
                raise RuntimeError("The semantic index contains more points than its bound source collection. Reconcile the index before checking documents.")
            status["vectors_ready"] = status["vector_count"] > 0
            status["coverage_percentage"] = round(status["vector_count"] / status["source_points"] * 100, 4) if status["source_points"] else 0
        status["ok"] = all(status[name] for name in ("vectors_ready", "metadata_ready", "threshold_ready", "model_ready"))
        status["message"] = "Semantic reference index is available." if status["ok"] else "Semantic index, metadata, threshold, or cached model is not ready."
    except Exception as error:
        status["message"] = str(error)
    with _status_lock:
        _status_cache[key] = (now, dict(status))
    return status


def _source_record(point):
    payload = point.payload or {}
    sources = payload.get("sources") if isinstance(payload.get("sources"), list) else []
    first = next((item for item in sources if isinstance(item, dict)), {})
    text = payload.get("original_text") or payload.get("text") or payload.get("normalized_text")
    if not text:
        raise RuntimeError("A semantic hit has no source text in the exact collection. Reconcile the semantic index before checking documents.")
    return {
        "text": text,
        "normalized_text": payload.get("normalized_text"),
        "sentence_hash": payload.get("sentence_hash"),
        "source_url": payload.get("source_url") or first.get("url"),
        "source_dataset": payload.get("source_dataset") or first.get("source"),
        "timestamp": payload.get("timestamp") or first.get("timestamp"),
        "document_id": payload.get("document_id") or first.get("document_id"),
        "parquet_file": payload.get("parquet_file") or first.get("parquet_file"),
        "row_group": payload.get("row_group", first.get("row_group")),
        "sources": sources,
        "source_count": payload.get("source_count", len(sources)),
    }


def search_semantic_qdrant_batch(query_texts, top_k=1, model_batch_size=32, search_batch_size=16):
    started = time.perf_counter()
    if not query_texts:
        return {"query_count": 0, "searched_vectors": 0, "search_time_seconds": 0.0, "reports": [], "backend": "qdrant"}
    status = get_semantic_status(refresh=True)
    if not status["ok"]:
        raise RuntimeError(status["message"])
    total = status["vector_count"]
    limit = min(max(1, int(top_k)), total)
    clean = [str(text).strip() if text is not None else "" for text in query_texts]
    reports = [{"query_index": index, "query": text, "results": []} for index, text in enumerate(clean)]
    selected = [index for index, text in enumerate(clean) if text]
    if selected:
        model = get_semantic_model()
        embeddings = np.asarray(model.encode(
            ["query: " + clean[index] for index in selected],
            batch_size=model_batch_size, normalize_embeddings=True,
            convert_to_numpy=True, show_progress_bar=False,
        ), dtype=np.float32)
        if embeddings.shape != (len(selected), EMBEDDING_SIZE) or not np.isfinite(embeddings).all():
            raise ValueError("Query embedding dimensions or values do not match the semantic collection.")
        client = get_client()
        batch_size = min(128, max(1, int(search_batch_size)))
        for start in range(0, len(selected), batch_size):
            indices = selected[start:start + batch_size]
            responses = client.query_batch_points(
                collection_name=status["collection"],
                requests=[models.QueryRequest(query=vector.tolist(), limit=limit, with_payload=False, with_vector=False)
                          for vector in embeddings[start:start + batch_size]],
            )
            if len(responses) != len(indices):
                raise RuntimeError("Semantic query response count does not match the submitted sentences.")
            ids = list(dict.fromkeys(point.id for response in responses for point in response.points))
            records = client.retrieve(collection_name=COLLECTION_NAME, ids=ids, with_payload=True, with_vectors=False) if ids else []
            metadata = {str(point.id): _source_record(point) for point in records}
            for index, response in zip(indices, responses):
                for rank, point in enumerate(response.points, start=1):
                    identifier = str(point.id)
                    if identifier not in metadata:
                        raise RuntimeError("A semantic result is missing from its bound exact source collection. Reconcile the index before checking documents.")
                    score = min(1.0, max(-1.0, float(point.score)))
                    reports[index]["results"].append({
                        "rank": rank, "semantic_index": identifier, "point_id": point.id,
                        "similarity_score": round(score, 6), "similarity_percentage": round(score * 100, 2),
                        "source_collection": COLLECTION_NAME, **metadata[identifier],
                    })
    return {
        "query_count": len(clean), "searched_vectors": total, "top_k": limit,
        "backend": "qdrant", "collection": status["collection"],
        "source_collection": COLLECTION_NAME, "model": MODEL_NAME,
        "model_revision": status["model_revision"], "indexed_vectors": status["indexed_vectors"],
        "search_time_seconds": round(time.perf_counter() - started, 4), "reports": reports,
    }
