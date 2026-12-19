# Automated verification

Run the current backend suite from the repository root:

```powershell
python -m pip install -r requirements-test.txt
python -m pytest
```

`pytest.ini` limits default discovery to `tests/`. The suite uses temporary files/databases and mocked external services; it does not import the full corpus, modify the running Qdrant collection, or download the embedding model. Set `ASLOOB_WORKSPACE` to a disposable directory if running tests beside a live local application.

## Backend coverage

| File | Coverage |
| --- | --- |
| `test_accounts.py` | Password hashing, verification/reset tokens, sessions, CSRF, Google identity claims, profile validation, plan requests, atomic quota limits, recovery, and development/production origins. |
| `test_api.py` | React entry/build errors, PDF validation, authenticated analysis endpoints, usage reservation/release, and temporary-file cleanup. |
| `test_workspace_api.py` | Private report ownership, background jobs, report deletion, queue limits, scoring normalization, and startup recovery. |
| `test_preprocessing.py` | Urdu normalization, sentence validation, exact hashes, and word counts. |
| `test_pdf_and_corpus.py` | PDF extraction, generated Parquet fixtures, corpus reading, and temporary checkpoint behavior. |
| `test_database_and_exact.py` | Qdrant retrieval contracts, source metadata, exact matching, and simulated connection failures. |
| `test_semantic.py` | Embedding contracts, NumPy retrieval, metadata, and threshold configuration. |
| `test_semantic_qdrant.py` | Qdrant semantic retrieval, model/source compatibility, expansion safeguards and resumable progress. |
| `test_semantic_benchmark.py` | Benchmark fixture integrity, topic isolation, threshold selection and false-match metrics. |
| `test_semantic_verifier.py` | Bidirectional verification, rejected-candidate evidence, second-candidate selection, model failures, long inputs and configuration validation. |
| `test_gemini_generation.py` | Gemini structured requests, redacted failures, incomplete/invalid outputs and response limits. |
| `test_paraphraser.py` | Urdu validation, relevant RAG context, distinct alternatives, meaning checks, digit/term flags and exact-reference evidence. |
| `test_paraphrase_api.py` | Verified account gating, CSRF, private history, job recovery and queue/rate limits that survive deletion. |

`conftest.py` isolates verifier settings from the developer's private `.env`.
Tests explicitly enable NLI when needed; ordinary functional tests never load
production verifier weights merely because the local website enables them.
| `test_combined.py` | Exact-first processing, separate semantic results, scoring, and evidence metadata. |

## React coverage

```powershell
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend test
npm.cmd --prefix frontend run build
```

The tests in `frontend/src/` cover route guards, session/CSRF transport, authentication forms, email verification, password recovery, private report rendering, PDF selection/submission, usage limits, safe source links, deletion, and unpaid plan requests. On Linux/macOS use `npm` in place of `npm.cmd`.

## Live checks

With the development API, full Qdrant collection, model assets, and Mailpit already running:

```powershell
python scripts/smoke_accounts.py --analysis
```

This opt-in check creates local test accounts, verifies captured emails, uploads a real PDF, checks report isolation and usage, and exercises password recovery. It prints no passwords or email tokens. It consumes a real successful analysis from the generated account's allowance.

`node scripts/smoke_workspace.cjs` can instead use an existing verified test account supplied through `ASLOOB_TEST_EMAIL` and `ASLOOB_TEST_PASSWORD`. See the [project verification instructions](../README.md#verification).

Mocked tests do not establish model accuracy, benchmark performance, real Google-project configuration, SMTP deliverability, or deployed-site readiness. Validate those using the actual configured services and representative Urdu documents.
