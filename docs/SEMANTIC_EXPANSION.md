# Expand semantic coverage from the existing Qdrant database

The exact reference collection and semantic vector index live in the **same Qdrant instance**. The expansion job reads sentence text from `asloob_exact_full` and writes embeddings to `asloob_semantic_full`. Vector point IDs match their source point IDs. Text and source metadata stay in the exact collection and are retrieved from there when a semantic match is found.

The job never imports a replacement corpus or writes to the exact collection. A separate vector collection avoids rebuilding or changing the storage schema of the existing 45-million-record exact collection.

## Coverage and capacity

The existing NumPy backend has 100,000 embeddings. The Qdrant backend searches only records with completed embeddings in the expansion index. Its vector count is shown independently from the size of the exact source collection. A running job or a first-stage limit is not a claim that the entire corpus has been embedded.

The current first-stage target is **1,000,000 vectors**. Full coverage of approximately 45.6 million records at 384 dimensions requires roughly **35 GB for float16 vector values alone**, before HNSW indexes, point IDs, database overhead, temporary optimization space, and the existing exact data. The initial host had about 10 GB free on C: and 13.5 GB on D:, so full coverage requires additional capacity. The builder checks disk headroom and records progress rather than consuming the remaining disk without a limit.

The embedding model runs on the available CPU. Use measured processing throughput from the job rather than assuming a completion time for the full corpus.

## Prepare and start

Keep the original `asloob-qdrant` container stopped while the Compose service owns its existing database volume. From the repository root, start that service and allow the full collection to load:

```powershell
docker compose up -d qdrant
python scripts/verify_full_collection.py --wait-seconds 900
```

Use the project's Python environment with its dependencies installed and the `intfloat/multilingual-e5-small` model cached locally. The builder uses E5's normalized `passage: ` embeddings, 384 dimensions, cosine distance, float16 storage, and disk-based vector/index storage. The target collection records its model revision and source configuration; an incompatible existing index is rejected rather than overwritten.

Run a first stage:

```powershell
python -m scripts.expand_semantic_qdrant --bootstrap-legacy --max-points 1000000 --batch-size 64 --encode-batch-size 32 --threads 4 --min-free-gb 4
```

On this workstation, `.runtime/python312/python.exe` can be used in place of `python`. The bootstrap option reuses the existing local metadata/vector pair only after checking embedding compatibility and matching sentence hashes/text back to exact source records. It does not label the entire source corpus as embedded. New records receive freshly generated embeddings.

The durable checkpoint/progress file is `data/semantic/qdrant_expansion.json` by default. It is local runtime state excluded from Git. Keep it with its matching target collection and model. Resume with the same command and checkpoint; acknowledged batches are recorded atomically, and retries reuse the same target point IDs.

To ask the running job to pause at a checkpoint boundary, create its stop file:

```powershell
New-Item -ItemType File -Path data/semantic/STOP_EXPANSION -Force
```

Remove that file before resuming. A stage limit or capacity stop preserves the completed target vectors and resume state. Review `python -m scripts.expand_semantic_qdrant --help` for the actual builder options before changing target limits or directories. Do not delete import, embedding, or expansion checkpoints merely to restart a job.

## Select the expanded index for document checking

After validating a non-empty expansion index, set the following in the private `.env` and restart the API:

```dotenv
ASLOOB_SEMANTIC_BACKEND=qdrant
ASLOOB_SEMANTIC_COLLECTION=asloob_semantic_full
```

The API and builder must use the same Qdrant instance, source collection, and cached model revision. In Compose, `ASLOOB_QDRANT_URL` selects the app's Qdrant URL; local Python reads `QDRANT_URL`. The normal local URL is `http://127.0.0.1:6333`.

For the original local index, explicitly select `ASLOOB_SEMANTIC_BACKEND=numpy`. That backend requires `semantic_sample_100k.jsonl` and `semantic_vectors_100k.npy`. Selecting Qdrant does **not** silently fall back to those files when the expansion index is unavailable or incompatible.

Both backends require the local model and `data/semantic/semantic_threshold.json`. The existing threshold is an initial calibration; a larger corpus changes the retrieval population and should receive representative Urdu evaluation before making accuracy claims.

## Monitor and verify

The verified user's **System status** screen shows the selected backend, actual available vector count, target/source collection names, and the local expansion checkpoint. It distinguishes completed embeddings from source records scanned and source corpus size. The interface can display progress while document checking is still using the explicitly selected NumPy backend.

New reports record their actual semantic search coverage and backend/collection details. Growing the index later does not rewrite an older report's reference coverage. Main similarity still counts **exact-matched words only**; semantic coverage and per-sentence confidence remain separate.

Keep the entire Qdrant volume and local progress state backed up consistently. Before increasing a stage limit, review available storage, memory, query latency, and the builder's latest checkpoint. Index expansion can continue after moving to a host with enough capacity; the source corpus does not need to be downloaded or imported again.
