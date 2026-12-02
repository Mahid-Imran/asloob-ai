# Asloob

An Urdu PDF originality workspace built with FastAPI, Qdrant, and multilingual E5 embeddings.

The frontend includes an overview dashboard, a document analysis screen, searchable report history, and live system diagnostics. Each completed report has sentence filters, source comparisons, and a JSON download. Analysis runs in the background, so navigation does not interrupt a submitted document. Reports persist in SQLite across container restarts.

## Fresh clone

```powershell
git clone https://github.com/Mahid-Imran/asloob-ai.git
cd asloob-ai
Copy-Item .env.example .env
```

The default `main` branch contains the application source, frontend, tests, and deployment configuration. The `frontend` branch is also retained. Edit the copied configuration for your machine; never replace an existing private `.env` without checking its settings.

Before starting analysis, provide the existing full Qdrant database volume and the two semantic reference files listed below, and cache the embedding model. These are external runtime assets, not application source. A source clone does not contain the 45-million-record database. Review the database and model setup sections before running the launcher.

## Start on Windows

Start Docker Desktop with its Linux engine, then run from the project directory:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/Start-Asloob.ps1
```

Open **http://127.0.0.1:8000**. The first build installs the CPU Python dependencies. An existing Hugging Face model cache is mounted automatically by the launcher.

To use an existing local Python environment with Qdrant in Docker, avoiding an application image download:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/Start-Asloob.ps1 -LocalApi
```

This starts Qdrant with the existing full database volume and the same FastAPI application on port 8000. The API connects to `http://127.0.0.1:6333` and the `asloob_exact_full` collection. No sample collection is imported or selected automatically.

The application-image build downloads CPU dependencies and can take time. The Dockerfile uses longer timeouts and resumable-download retries; local API startup is available without that application image.

## Docker Compose

```sh
docker compose up -d --build
docker compose logs -f app qdrant
```

Compose uses the existing external Docker volume `asloob_qdrant_storage` and exposes Qdrant on localhost port 6333. It connects the app to `asloob_exact_full`. The import checkpoint records 45,579,828 sentence records; live verification on 2026-12-01 returned **45,595,328 records** after recovery. System status reports the live count returned by Qdrant. Startup does not import data, create a replacement collection, or fall back to the 100,000-record sample.

Keep the original `asloob-qdrant` container stopped while the Compose-managed Qdrant service uses its volume. The launcher refuses to continue if that original container is running. Direct `docker compose` commands bypass this check, so verify the original container is stopped first. Never run two Qdrant processes against the same database volume. Its existing data is preserved; the volume must already exist.

Qdrant starts with `low_memory_mode=no_populate` and one concurrent segment load to reduce startup memory pressure. The successful cold start on this machine took about 11 minutes. Loading the full collection may take time. If Qdrant is still loading or unavailable, the app reports that condition and does not substitute a sample database.

The container is limited to 9 GB RAM with up to 21 GB combined RAM and swap. Its existing mutable indexes may still need substantial swap during startup. The verified Windows setup used a 10 GB WSL memory allocation and 12 GB swap on a drive with sufficient free space. Configure WSL resources for your machine before starting the full collection; the launcher does not change host settings. Keep sufficient free space on both the database and swap drives. The raw dataset, model cache, database volume, local reports, and generated test artifacts are not included in this repository update.

## Reference coverage

The main **similarity percentage uses exact matches only**: exact-matched words divided by all checked words. Semantic match coverage is reported separately and is never added to the main percentage. Per-sentence semantic confidence remains available for review. Unmatched counts still mean no match in either check. Saved reports use this scoring rule when displayed or downloaded, including reports created under the previous combined-score rule.

- **Exact matching:** the full `asloob_exact_full` Qdrant collection, 45,595,328 sentence records at the last live verification.
- **Semantic matching:** the existing local index of 100,000 multilingual E5 embeddings. The Qdrant switch does not generate embeddings for the remaining exact-reference records.

The full collection is the previous imported corpus, not the entire downloaded CulturaX Urdu dataset: its saved import checkpoint is incomplete. Exact and semantic coverage are reported separately in the interface.

Required local files:

- `data/semantic/semantic_sample_100k.jsonl`
- `data/semantic/semantic_vectors_100k.npy`
- `data/semantic/semantic_threshold.json`

If no model is cached, download it once into the model volume:

```sh
docker compose run --rm --no-deps app python scripts/cache_model.py
```

For local Python, after installing dependencies, use `python scripts/cache_model.py`.

### Rebuild reference data when no backup is available

The import and preparation source is included. Supply the CulturaX Urdu Parquet files under `data/raw/CulturaX_Urdu/ur` before running it. The full import requires all four `ur_part_00000.parquet` through `ur_part_00003.parquet` files and an initialized Qdrant collection; review `scripts/create_full_collection.py` before creating a new collection. Importing the corpus is a long-running data operation and is not performed at application startup.

For an empty database, set `FULL_IMPORT_CHECKPOINT` to a new checkpoint path. The example configuration uses `data/checkpoints/new_full_import_checkpoint.json`. The progress files committed under `data/checkpoints/` describe an earlier partial import and must not be used to skip rows in a new empty database. Resume a checkpoint only with the matching database.

From the repository root, the relevant commands are:

```powershell
python -m scripts.import_full_culturax
python -m scripts.prepare_semantic_sample
python scripts/cache_model.py
python -m scripts.generate_semantic_embeddings
```

The semantic preparation step creates `semantic_sample_100k.jsonl`; embedding generation creates the corresponding `semantic_vectors_100k.npy`. Keep the metadata and vector files together. `semantic_threshold.json` is included in the source.

`scripts/seed_workspace.py` is an optional utility for a separate 100,000-record test collection on port 6335. It is included for completeness and is not used by the normal application or full-database startup. It does not replace the full collection.

For a host cache, set `ASLOOB_MODEL_CACHE` to its absolute directory before starting Compose. To connect the application container to a separately managed Qdrant service, set `ASLOOB_QDRANT_URL` (for example, `http://host.docker.internal:6333` to reach a host port). `ASLOOB_COLLECTION` can explicitly override the collection name; its default is `asloob_exact_full`. There is no automatic corpus import or sample fallback.

The external named volume preserves the full Qdrant database; other named volumes store temporary uploads and the model cache. Reports live in the bind-mounted `data/workspace` directory, shared by local and container startup modes. Stop the local API before starting the application container; both use port 8000. `docker compose stop` stops the containers without removing data. Bindings expose the application and Qdrant only on localhost. This is a local workspace without user authentication; add authentication before remote hosting.

## Local Python alternative

With Python 3.12 installed:

```sh
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt
.venv/Scripts/python -m uvicorn app:app --host 127.0.0.1 --port 8000
```

Set `QDRANT_URL` and `QDRANT_COLLECTION` for the desired database. Local Python loads existing `.env` configuration; Compose passes configuration explicitly. `node scripts/preview.cjs` optionally serves the same UI on port 8765 and proxies every API request to the real application on port 8000.

## Verification

```sh
node --check web/workspace.js
node scripts/test_workspace.cjs
python -m pip install -r requirements-test.txt
python -m pytest tests
python scripts/verify_full_collection.py --wait-seconds 900
node scripts/smoke_workspace.cjs
```

`GET /api/live` checks application liveness. `GET /api/health` checks the indexed Qdrant collection, semantic files, and locally cached model. `POST /api/analyses` accepts a PDF and returns a job ID; `GET /api/reports/{id}` exposes progress and the completed report. Jobs interrupted by a restart are marked failed with a retry message.

Uploads must be valid PDFs up to 25 MB. Scanned PDFs need OCR first. Similarity is evidence for human review, not a determination of misconduct.
