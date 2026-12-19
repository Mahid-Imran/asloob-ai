"""Resumable semantic expansion from existing exact records in the same Qdrant DB.

The source collection is read only. A vector-only collection uses the same point
IDs, so search results can retrieve the original evidence without copying text.
"""
import argparse
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import time

import numpy as np
from qdrant_client import QdrantClient, models

ROOT = Path(__file__).resolve().parents[1]


def timestamp():
    return datetime.now(timezone.utc).isoformat()


def atomic_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + f".{os.getpid()}.tmp")
    with temporary.open("w", encoding="utf-8") as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)


@contextmanager
def exclusive_job(path):
    """OS-held lock is released even when the worker is killed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as stream:
        if not path.stat().st_size:
            stream.write(b"0")
            stream.flush()
        stream.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise RuntimeError("Another semantic expansion worker holds this checkpoint lock.") from None
        try:
            yield
        finally:
            stream.seek(0)
            if os.name == "nt":
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(stream.fileno(), fcntl.LOCK_UN)


class PauseExpansion(Exception):
    def __init__(self, status, reason):
        super().__init__(reason)
        self.status = status


@dataclass
class Options:
    source: str = "asloob_exact_full"
    target: str = "asloob_semantic_full"
    progress: Path = ROOT / "data/semantic/qdrant_expansion.json"
    stop_file: Path = ROOT / "data/semantic/STOP_EXPANSION"
    legacy_metadata: Path = ROOT / "data/semantic/semantic_sample_100k.jsonl"
    legacy_vectors: Path = ROOT / "data/semantic/semantic_vectors_100k.npy"
    max_points: int = 1_000_000
    batch_size: int = 256
    bootstrap_batch_size: int = 512
    encode_batch_size: int = 32
    min_free_gb: float = 4
    disk_paths: list = field(default_factory=lambda: [ROOT])
    bootstrap_legacy: bool = False


def passage(payload):
    for name in ("original_text", "text", "normalized_text"):
        value = payload.get(name)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


class Expansion:
    def __init__(self, client, encoder, options, fingerprint):
        self.client, self.encoder, self.options = client, encoder, options
        self.fingerprint = fingerprint
        if options.source == options.target:
            raise ValueError("Source and semantic target must differ; the exact collection is read only.")
        if min(options.batch_size, options.bootstrap_batch_size, options.encode_batch_size) < 1 or options.max_points < 0:
            raise ValueError("Batch sizes must be positive and max-points must be non-negative.")
        self.state = json.loads(options.progress.read_text(encoding="utf-8")) if options.progress.exists() else {
            "version": 1, "fingerprint": fingerprint, "source_collection": options.source,
            "collection": options.target, "created_at": timestamp(), "source_offset": None,
            "source_exhausted": False, "source_scanned": 0, "written": 0,
            "legacy_seeded": 0, "legacy_row": 0, "legacy_byte_offset": 0,
            "legacy_complete": not options.bootstrap_legacy, "skipped_empty": 0,
        }
        if self.state.get("fingerprint") != fingerprint or self.state.get("collection") != options.target:
            raise ValueError("Checkpoint model/source/target does not match this job. Preserve the old checkpoint and use a matching job.")
        self.started = time.monotonic()
        self.start_count = 0

    def persist(self, **changes):
        self.state.update(changes, updated_at=timestamp())
        self.state["points_per_second"] = round(max(0, self.state.get("vector_count", 0) - self.start_count) / max(0.001, time.monotonic() - self.started), 2)
        atomic_json(self.options.progress, self.state)

    def guard(self):
        if self.options.stop_file.exists():
            raise PauseExpansion("paused_stop", "Stop file found. Remove it before resuming this job.")
        for path in self.options.disk_paths:
            free = shutil.disk_usage(path).free / 1024**3
            if free < self.options.min_free_gb:
                raise PauseExpansion("paused_disk", f"Free disk space is below the {self.options.min_free_gb:g} GiB reserve; add space before resuming.")
        if self.options.max_points and self.state.get("vector_count", 0) >= self.options.max_points:
            raise PauseExpansion("paused_stage_limit", "This stage reached its semantic-record limit. Increase --max-points to continue toward the full corpus.")

    def retry(self, method, **kwargs):
        for attempt in range(3):
            try:
                return method(**kwargs)
            except Exception:
                if attempt == 2:
                    raise
                time.sleep(2 ** attempt)

    def initialize(self):
        self.guard()
        source = self.client.get_collection(self.options.source)
        total = int(source.points_count or 0)
        if not total:
            raise ValueError("The exact source collection is empty.")
        if self.state.get("source_total", total) != total:
            raise ValueError("The source record count changed. Review the matching database/checkpoint before resuming.")
        if self.client.collection_exists(self.options.target):
            info = self.client.get_collection(self.options.target)
            metadata = info.config.metadata or {}
            params = info.config.params.vectors
            if metadata.get("asloob_semantic") != self.fingerprint or isinstance(params, dict) or params.size != self.fingerprint["size"] or params.distance != models.Distance.COSINE:
                raise ValueError("Existing target is not the matching Asloob semantic index; it will not be changed.")
        else:
            if self.state.get("source_scanned", 0) or self.state.get("legacy_row", 0) or self.state.get("written", 0):
                raise ValueError("Target index is missing but checkpoint contains progress; refusing an incomplete resume.")
            self.client.create_collection(
                collection_name=self.options.target,
                vectors_config=models.VectorParams(size=self.fingerprint["size"], distance=models.Distance.COSINE, datatype=models.Datatype.FLOAT16, on_disk=True),
                hnsw_config=models.HnswConfigDiff(m=16, ef_construct=100, on_disk=True, max_indexing_threads=1),
                optimizers_config=models.OptimizersConfigDiff(max_optimization_threads=1),
                shard_number=1, on_disk_payload=True,
                metadata={"asloob_semantic": self.fingerprint},
            )
        count = self.client.count(self.options.target, exact=True).count
        self.start_count = count
        self.persist(status="running", source_total=total, vector_count=count, stage_limit=self.options.max_points or total, max_points=self.options.max_points or total, last_error=None)

    def add(self, pairs):
        """Acknowledge stable target IDs before moving any durable source cursor."""
        if not pairs:
            return True
        self.guard()
        existing = {str(record.id) for record in self.client.retrieve(self.options.target, ids=[point_id for point_id, _ in pairs], with_payload=False, with_vectors=False)}
        fresh = [(point_id, vector) for point_id, vector in pairs if str(point_id) not in existing]
        unique = {str(point_id): (point_id, vector) for point_id, vector in fresh}
        fresh = list(unique.values())
        if not fresh:
            return True
        complete = True
        if self.options.max_points and len(fresh) > self.options.max_points - self.state["vector_count"]:
            # Do not advance the caller's cursor on a partial seed batch.
            complete = False
            fresh = fresh[:max(0, self.options.max_points - self.state["vector_count"])]
        points = []
        for point_id, vector in fresh:
            array = np.asarray(vector, dtype=np.float32)
            if array.shape != (self.fingerprint["size"],) or not np.isfinite(array).all() or not np.isclose(np.linalg.norm(array), 1, atol=0.003):
                raise ValueError("Refusing an invalid/non-normalized semantic embedding.")
            points.append(models.PointStruct(id=point_id, vector=array.tolist()))
        if points:
            result = self.retry(self.client.upsert, collection_name=self.options.target, points=points, wait=True)
            if str(getattr(result.status, "value", result.status)).lower() != "completed":
                raise RuntimeError("Semantic write was not confirmed completed; its source cursor will be replayed.")
            self.state["written"] += len(points)
            self.state["vector_count"] += len(points)
        return complete

    def seed_legacy(self):
        if self.state["legacy_complete"]:
            return
        self.persist(phase="legacy_seed")
        vectors = np.load(self.options.legacy_vectors, mmap_mode="r")
        if vectors.ndim != 2 or vectors.shape[1] != self.fingerprint["size"]:
            raise ValueError("Legacy vector dimensions do not match the current encoder.")
        signatures = {}
        for path in (self.options.legacy_metadata, self.options.legacy_vectors):
            digest = hashlib.sha256()
            with path.open("rb") as stream:
                for chunk in iter(lambda: stream.read(4 * 1024 * 1024), b""):
                    digest.update(chunk)
            signatures[path.name] = digest.hexdigest()
        if self.state.get("legacy_files", signatures) != signatures:
            raise ValueError("Legacy metadata/vectors changed since this seed checkpoint.")
        with self.options.legacy_metadata.open("rb") as stream:
            samples = [json.loads(stream.readline()) for _ in range(min(8, vectors.shape[0]))]
            encoded = np.asarray(self.encoder.encode(["passage: " + row["text"].strip() for row in samples], batch_size=self.options.encode_batch_size, normalize_embeddings=True, convert_to_numpy=True, show_progress_bar=False))
            if not np.isfinite(encoded).all() or not np.isfinite(vectors[:len(samples)]).all() or encoded.shape != vectors[:len(samples)].shape or np.min(np.sum(encoded * vectors[:len(samples)], axis=1)) < 0.9999:
                raise ValueError("Existing embeddings do not match this model/prefix; cannot reuse them safely.")
            stream.seek(self.state["legacy_byte_offset"])
            while True:
                self.guard()
                rows = []
                for _ in range(self.options.bootstrap_batch_size):
                    line = stream.readline()
                    if not line:
                        break
                    rows.append(json.loads(line))
                if not rows:
                    break
                begin = self.state["legacy_row"]
                if begin + len(rows) > vectors.shape[0]:
                    raise ValueError("Legacy metadata has more rows than the vector matrix.")
                lookup = {row["sentence_hash"]: (row, vectors[begin + index]) for index, row in enumerate(rows)}
                offset = None
                while True:
                    records, following = self.retry(self.client.scroll, collection_name=self.options.source,
                        scroll_filter=models.Filter(must=[models.FieldCondition(key="sentence_hash", match=models.MatchAny(any=list(lookup)))]),
                        limit=self.options.bootstrap_batch_size, offset=offset, with_payload=["sentence_hash", "original_text", "text", "normalized_text"], with_vectors=False)
                    pairs = []
                    for record in records:
                        row, vector = lookup[record.payload["sentence_hash"]]
                        if passage(record.payload) == row["text"].strip():
                            pairs.append((record.id, vector))
                    before = self.state["vector_count"]
                    complete = self.add(pairs)
                    self.state["legacy_seeded"] += self.state["vector_count"] - before
                    if not complete:
                        raise PauseExpansion("paused_stage_limit", "Stage limit reached inside a seed batch; its remaining IDs will be replayed safely on resume.")
                    if following is None:
                        break
                    if following == offset:
                        raise RuntimeError("Qdrant seed scroll cursor did not advance.")
                    offset = following
                self.persist(legacy_row=begin + len(rows), legacy_byte_offset=stream.tell(), legacy_files=signatures)
                if self.state["legacy_row"] % (self.options.bootstrap_batch_size * 10) == 0:
                    print(f"Seeded {self.state['vector_count']:,} source-aligned vectors; legacy rows {self.state['legacy_row']:,}.", flush=True)
        if self.state["legacy_row"] != vectors.shape[0]:
            raise ValueError("Legacy metadata/vector row counts do not match.")
        self.persist(legacy_complete=True)

    def backfill(self):
        self.persist(phase="backfill")
        while not self.state["source_exhausted"]:
            self.guard()
            records, following = self.retry(self.client.scroll, collection_name=self.options.source, limit=self.options.batch_size,
                offset=self.state["source_offset"], with_payload=["original_text", "text", "normalized_text"], with_vectors=False)
            if not records:
                self.persist(source_exhausted=True)
                break
            existing = {str(row.id) for row in self.client.retrieve(self.options.target, ids=[row.id for row in records], with_payload=False, with_vectors=False)}
            candidates = [row for row in records if str(row.id) not in existing and passage(row.payload or {})]
            if self.options.max_points:
                candidates = candidates[:max(0, self.options.max_points - self.state["vector_count"])]
            if candidates:
                vectors = self.encoder.encode(["passage: " + passage(row.payload) for row in candidates], batch_size=self.options.encode_batch_size,
                    normalize_embeddings=True, convert_to_numpy=True, show_progress_bar=False)
                vectors = np.asarray(vectors)
                if vectors.shape != (len(candidates), self.fingerprint["size"]):
                    raise ValueError("Encoder returned an incomplete batch; source cursor is unchanged.")
                self.add(list(zip([row.id for row in candidates], vectors)))
            # A stage boundary may split this page; replaying its remainder is safe.
            capped = self.options.max_points and self.state["vector_count"] >= self.options.max_points
            consumed = records[:next(index + 1 for index, row in enumerate(records) if row.id == candidates[-1].id)] if capped and candidates else records
            offset = consumed[-1].id if capped and candidates else following
            if offset is not None and offset == self.state["source_offset"]:
                raise RuntimeError("Qdrant source scroll cursor did not advance.")
            self.state["source_scanned"] += len(consumed)
            self.state["skipped_empty"] += sum(not passage(row.payload or {}) for row in consumed)
            self.persist(source_offset=offset, source_exhausted=following is None and len(consumed) == len(records))
            print(f"Semantic vectors {self.state['vector_count']:,}; source scanned {self.state['source_scanned']:,}/{self.state['source_total']:,}; {self.state['points_per_second']:.1f} new vectors/s.", flush=True)

    def run(self):
        try:
            self.initialize()
            self.seed_legacy()
            self.backfill()
            self.persist(status="complete", phase="complete", last_error=None)
        except (PauseExpansion, KeyboardInterrupt) as error:
            self.persist(status=getattr(error, "status", "paused_interrupt"), last_error=str(error) or "Interrupted; resume from this checkpoint.")
        except Exception as error:
            self.persist(status="failed", last_error=str(error))
            raise
        return self.state


def main():
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", default=os.getenv("QDRANT_COLLECTION", "asloob_exact_full"))
    parser.add_argument("--target", default=os.getenv("ASLOOB_SEMANTIC_COLLECTION", "asloob_semantic_full"))
    parser.add_argument("--max-points", type=int, default=1_000_000, help="Stage limit including reused embeddings; 0 continues to source exhaustion.")
    parser.add_argument("--batch-size", type=int, default=256)
    parser.add_argument("--bootstrap-batch-size", type=int, default=512)
    parser.add_argument("--encode-batch-size", type=int, default=32)
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--min-free-gb", type=float, default=4)
    parser.add_argument("--disk-path", action="append", default=[])
    parser.add_argument("--progress", type=Path, default=Path(os.getenv("ASLOOB_SEMANTIC_PROGRESS", ROOT / "data/semantic/qdrant_expansion.json")))
    parser.add_argument("--stop-file", type=Path, default=ROOT / "data/semantic/STOP_EXPANSION")
    parser.add_argument("--bootstrap-legacy", action="store_true")
    args = parser.parse_args()
    if args.threads < 1 or args.min_free_gb < 1:
        parser.error("Use at least one CPU thread and a disk reserve of at least 1 GiB.")
    import torch
    torch.set_num_threads(args.threads)
    from src.semantic_model import get_semantic_model
    from src.semantic_qdrant import expected_fingerprint
    paths = args.disk_path or [str(ROOT)]
    if os.name == "nt" and not args.disk_path:
        paths.append(os.getenv("SystemDrive", "C:") + "/")
    options = Options(source=args.source, target=args.target, max_points=args.max_points,
        batch_size=args.batch_size, bootstrap_batch_size=args.bootstrap_batch_size, encode_batch_size=args.encode_batch_size,
        min_free_gb=args.min_free_gb, disk_paths=paths, progress=args.progress, stop_file=args.stop_file, bootstrap_legacy=args.bootstrap_legacy)
    with exclusive_job(args.progress.with_suffix(".lock")):
        fingerprint = expected_fingerprint(args.source)
        client = QdrantClient(url=os.getenv("QDRANT_URL", "http://127.0.0.1:6333"), timeout=120)
        try:
            runner = Expansion(client, get_semantic_model(), options, fingerprint)
            result = runner.run()
            print(json.dumps({key: result.get(key) for key in ("status", "phase", "vector_count", "source_scanned", "source_total", "legacy_seeded", "last_error")}), flush=True)
        finally:
            client.close()


if __name__ == "__main__":
    main()
