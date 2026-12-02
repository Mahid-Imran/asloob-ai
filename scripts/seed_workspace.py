"""Optional test utility: seed an isolated 100k-sentence sample collection.

Never replaces or deletes a collection. Other Qdrant databases are untouched.
This utility is not called by the application, launcher, or Docker Compose.
Normal application startup uses the full asloob_exact_full collection.
"""
import json
import os
import time
import uuid
from pathlib import Path

from qdrant_client import QdrantClient, models


def main():
    source = Path(__file__).resolve().parents[1] / "data/semantic/semantic_sample_100k.jsonl"
    if not source.exists():
        raise FileNotFoundError(f"Required reference corpus is missing: {source}")
    client = QdrantClient(url=os.getenv("QDRANT_URL", "http://localhost:6335"), timeout=60)
    collection = os.getenv("QDRANT_COLLECTION", "asloob_workspace_100k")
    if collection != "asloob_workspace_100k":
        if client.collection_exists(collection) and client.get_collection(collection).points_count:
            print("Using existing collection:", collection, flush=True)
            return
        raise RuntimeError("Automatic seeding is limited to asloob_workspace_100k. Import other collections explicitly.")
    for attempt in range(60):
        try:
            client.get_collections()
            break
        except Exception:
            if attempt == 59:
                raise
            time.sleep(2)
    if not client.collection_exists(collection):
        client.create_collection(collection, vectors_config={})
    info = client.get_collection(collection)
    if info.points_count == 100000 and "sentence_hash" in info.payload_schema:
        print("Workspace reference collection already ready: 100000", flush=True)
        return
    # Deterministic IDs allow a safe retry after an interrupted import.
    batch, total = [], 0
    with source.open(encoding="utf-8") as file:
        for line in file:
            if not line.strip():
                continue
            record = json.loads(line)
            payload = dict(record, original_text=record["text"])
            batch.append(models.PointStruct(id=str(uuid.uuid5(uuid.NAMESPACE_URL, record["sentence_hash"])), vector={}, payload=payload))
            if len(batch) >= 500:
                client.upsert(collection, batch, wait=True)
                total += len(batch)
                batch = []
                if total % 10000 == 0:
                    print("Imported", total, "reference sentences", flush=True)
        if batch:
            client.upsert(collection, batch, wait=True)
    client.create_payload_index(collection, "sentence_hash", field_schema=models.PayloadSchemaType.KEYWORD, wait=True)
    print("Workspace reference collection ready:", client.get_collection(collection).points_count, flush=True)


if __name__ == "__main__":
    main()
