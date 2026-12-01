"""Read-only proof that exact searches use the full existing Qdrant collection."""
import argparse
import json
import time
from pathlib import Path

from src.database import COLLECTION_NAME, find_by_hash, get_client


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--wait-seconds", type=int, default=0)
    options = parser.parse_args()
    if COLLECTION_NAME != "asloob_exact_full":
        raise RuntimeError(f"Expected asloob_exact_full, configured {COLLECTION_NAME}")
    client = get_client()
    deadline = time.monotonic() + options.wait_seconds
    attempt = 0
    while True:
        try:
            info = client.get_collection(COLLECTION_NAME)
            break
        except Exception:
            if time.monotonic() >= deadline:
                raise
            attempt += 1
            if attempt % 6 == 1:
                print("Waiting for the full collection to finish loading...", flush=True)
            time.sleep(5)
    # Use Qdrant's collection statistics. An unfiltered exact count traverses
    # the full corpus and can exceed the service timeout on a cold, swapped index.
    count = info.points_count
    if count < 45_000_000:
        raise RuntimeError(f"Full reference collection was expected, found only {count:,} records")
    source = Path(__file__).resolve().parents[1] / "data/semantic/semantic_sample_100k.jsonl"
    with source.open(encoding="utf-8") as file:
        sample_hashes = {json.loads(line)["sentence_hash"] for line in file if line.strip()}
    points, _ = client.scroll(COLLECTION_NAME, limit=64, with_payload=["sentence_hash"], with_vectors=False)
    outside_sample = next((p for p in points if p.payload.get("sentence_hash") and p.payload["sentence_hash"] not in sample_hashes), None)
    if outside_sample is None:
        raise RuntimeError("Could not find an outside-sample reference to verify")
    matches = find_by_hash(outside_sample.payload["sentence_hash"])
    if not any(point.id == outside_sample.id for point in matches):
        raise RuntimeError("Exact lookup did not return the selected full-corpus record")
    print(json.dumps({"collection": COLLECTION_NAME, "reported_point_count": count, "collection_status": str(info.status), "hash_lookup_outside_100k_sample": "passed", "semantic_index_records": len(sample_hashes)}, indent=2), flush=True)


if __name__ == "__main__":
    main()
