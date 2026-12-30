# Project tools

Run Python modules from the repository root, for example `python -m scripts.prepare_semantic_sample`. These tools are separate from application startup; dataset preparation and imports run only when explicitly requested.

| Tool | Purpose |
| --- | --- |
| `Start-Asloob.ps1` | Build the React frontend and launch the local API or Docker application. Use `-LocalApi -DevEmail` for the local Python API with Docker Qdrant and Mailpit. |
| `preview.cjs` | Serve the compiled React build on port 8765 and proxy API requests to port 8000. |
| `cache_model.py` | Download the embedding model into its configured cache. |
| `create_full_collection.py` | Initialize a new full exact-reference collection and hash index. Review its target before running it. |
| `import_full_culturax.py` | Import the CulturaX corpus into the full collection, using a checkpoint belonging to that database. |
| `prepare_semantic_sample.py` | Build the separate semantic reference metadata from the source corpus. |
| `generate_semantic_embeddings.py` | Generate vectors for the original local semantic metadata, with local resume state. |
| `expand_semantic_qdrant.py` | Build a resumable larger semantic vector index from the existing exact collection in the same Qdrant database. See the [expansion guide](../docs/SEMANTIC_EXPANSION.md). |
| `evaluate_semantic_threshold.py` | Evaluate calibration pairs and write the threshold configuration and local evaluation output. |
| `benchmark_semantic.py` | Read-only Urdu diagnostic benchmark with topic-separated calibration/test metrics and optional live corpus candidate collection. See [validation](../docs/SEMANTIC_VALIDATION.md). |
| `cache_semantic_verifier.py` | Download the pinned optional NLI verifier into the local project data directory. |
| `evaluate_semantic_verifier.py` | Compare E5-only and E5 plus bidirectional meaning verification without changing application thresholds. |
| `validate_semantic_index.py` | Check the prepared semantic index with the actual local model and vectors. |
| `verify_full_collection.py` | Verify the configured full Qdrant collection without importing or replacing data. |
| `smoke_accounts.py` | Exercise real local signup, Mailpit verification, password recovery, and billing requests. Add `--analysis` for a real PDF check. |
| `smoke_paraphrasing.py` | Explicit `--live` local Qwen3 check using public Urdu fixtures, local verified accounts and the full reference services. Runs real CPU inference; no AI provider bill. |
| `smoke_workspace.cjs` | Analyze a PDF using an existing verified test account; credentials come from environment variables. |
| `seed_workspace.py` | Optional sample fixture for an isolated test collection on port 6335. The normal application does not use it. |

The current automated Python suite is under `tests/`; React tests are beside their components in `frontend/src/`. Historical one-off debug drivers, sample import experiments, and collection-reset scripts have been removed. Their earlier versions remain available in Git history.

Generated checkpoints, reports, model files, vectors, and corpus data are local runtime assets excluded from Git. Keep resumable import/embedding state with its matching database or metadata/vector files. See the [project setup](../README.md) and [account/hosting guide](../docs/ACCOUNT_SETUP.md).
