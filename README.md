# Asloob

An Urdu PDF originality website built with React, Vite, FastAPI, Qdrant, and multilingual E5 embeddings.

The React application in `frontend/` includes a public home page, features, pricing, signup, login, email verification, password recovery, and optional Google sign-in. Signed-in users have a dashboard, document checker, private report history, account settings, plan/usage screens, and live system diagnostics. Each completed report has sentence filters, source comparisons, and a JSON download. Analysis runs in the background, so navigation does not interrupt a submitted document.

Accounts and reports persist in SQLite across restarts. Passwords are stored as Argon2id hashes. Analysis and report access require a verified account; changes use session cookies and CSRF protection. See [account, Google, and email setup](docs/ACCOUNT_SETUP.md) before configuring a public website.

## Implementation status

The current implementation includes PDF similarity analysis, source evidence and private JSON reports, a responsive React workspace, account verification/password recovery/optional Google sign-in, and local-model document improvement. After analysis, the local writing model inspects the retained document and groups recommended edits into passages. The user can keep the original or approve generation; eligible checked replacements can be exported as an editable DOCX. The original PDF remains unchanged. See [document improvements](docs/DOCUMENT_REWRITING.md) and [local model validation](docs/LOCAL_MODEL_VALIDATION.md).

The development deployment most recently verified on 30 December 2026 used **45,595,328 exact sentence records** and **1,000,000 semantic vectors**, both healthy. These are observed reference counts, not an accuracy guarantee or complete Urdu coverage. Semantic candidates and generated writing still require human judgment.

| Capability | Implementation and remaining work |
| --- | --- |
| PDF intake, exact/semantic search and reports | Implemented; independent quality and performance acceptance remains open. |
| Local Urdu paraphrasing | Qwen3-4B via llama.cpp, with corpus retrieval, document inspection, approval and DOCX output. No ASLOOB-specific fine-tuning or hosted generation fallback. |
| Web and accounts | React/JavaScript/JSX, Python/FastAPI, SQLite, session/CSRF protections and configurable Google OAuth/SMTP. Credentials must be supplied privately for each installation. |
| Additional input | Direct text plagiarism analysis and DOCX upload/extraction remain unfinished. DOCX export does not provide DOCX input support. |
| Language assistance | Dedicated grammar correction and contextual synonym suggestions remain unfinished. |
| Mobile and OCR | Flutter/Dart application, camera review and OCR remain unfinished. |
| Release preparation | Administrator roles, post-use feedback, independent accuracy/usability/speed evaluation and clean-server restore validation remain incomplete. |

The [Phase II SDS assessment](docs/PHASE_II_SDS_ASSESSMENT.md) estimates **63% implementation / 37% remaining** across 33 equally weighted mandatory stories. This is an engineering estimate, not accepted story points, measured model accuracy or release approval. The core technologies match the SDS; Flutter remains unimplemented, while local Qwen3 and ONNX verification are additional design choices. The exact-only headline follows the current product instruction; SDS decision D01 still needs reconciliation with its older combined-coverage acceptance wording.

The current development setup is **local only** at `http://127.0.0.1:8000`; its public PC tunnel was stopped. The optional [Amplify/PC gateway guide](docs/PC_BACKEND.md) remains available for an explicitly configured demonstration. An [Oracle migration assessment](docs/ORACLE_MIGRATION_ASSESSMENT.md) is prepared, but VM creation encountered capacity limits. No laptop-independent production deployment is claimed.

## Fresh clone

```powershell
git clone https://github.com/Mahid-Imran/asloob-ai.git
cd asloob-ai
Copy-Item .env.example .env
```

Check the branch or release revision before following these instructions: the current local-model/passage/gateway work was published on feature branches for review, and may not yet be merged into `main`. Use the branch attached to the current implementation pull request when reviewing that work. The historical `frontend` branch is retained. Edit the copied configuration for your machine; never replace an existing private `.env` without checking its settings.

Before starting analysis, provide the existing full Qdrant database volume, the semantic index selected in configuration, and the cached embedding model. The NumPy backend needs the metadata/vector pair listed below; the expanding Qdrant backend needs its bound vector collection. These are external runtime assets, not application source. A source clone does not contain the 45-million-record database. Review the database and model setup sections before running the launcher.

## Start on Windows

Start Docker Desktop with its Linux engine, then run from the project directory:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/Start-Asloob.ps1 -DevEmail
```

Open **http://127.0.0.1:8000**, create an account, and open **http://127.0.0.1:8025** for its verification email. Follow the link before uploading a document. Mailpit captures local messages; it does not send email to real Gmail inboxes. The Docker build compiles the React application in a Node.js stage, then installs the CPU Python dependencies in the Python application image. An existing Hugging Face model cache is mounted automatically by the launcher.

To use an existing local Python environment with Qdrant in Docker, avoiding an application image download:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/Start-Asloob.ps1 -LocalApi -DevEmail
```

This builds the React frontend with your local Node.js installation, starts Qdrant with the existing full database volume, and serves the compiled application through FastAPI on port 8000. Install Node.js 24 LTS before using `-LocalApi`; the full Docker startup builds the frontend inside its Node.js stage instead. The API connects to `http://127.0.0.1:6333` and the `asloob_exact_full` collection. No sample collection is imported or selected automatically.

For the existing workstation with local writing-model assets and real SMTP already configured, run:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/Start-Asloob.ps1 -LocalApi -LocalWriting
```

For local-only use, keep `ASLOOB_ENV=development` and `ASLOOB_PUBLIC_URL=http://127.0.0.1:8000` in your private `.env`. Omit `-DevEmail` to retain real SMTP delivery instead of redirecting mail to Mailpit. Google OAuth must register the matching local callback separately; a production callback alone does not enable local Google sign-in. See [local model setup](docs/LOCAL_MODEL.md) before enabling writing on a fresh installation.

The application-image build downloads CPU dependencies and can take time. The Dockerfile uses longer timeouts and resumable-download retries; local API startup is available without that application image. The account website can be used while Qdrant loads; document analysis waits until its dependencies are ready.

## React frontend development

`frontend/src/` contains React components, routed pages, account state, and the API client. Vite compiles these files into `frontend/dist/`; FastAPI serves that compiled application and its hashed assets. React Router handles navigation, and the shared account context connects every screen to the API. Hash routing preserves existing emailed verification/reset links, and authenticated requests use FastAPI's session and CSRF protections.

From the repository root on Windows:

```powershell
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
```

The local launcher runs the build before starting the API and installs missing or updated locked dependencies. After a frontend edit, rebuild and refresh the browser; hashed asset names prevent stale JavaScript. An API started without a frontend build returns an actionable `503` page rather than silently serving the old UI.

For hot reload, keep the Python API running on port 8000 and use a second terminal:

```powershell
npm.cmd --prefix frontend run dev
```

Open **http://127.0.0.1:5173**. Vite proxies `/api` to the real backend on port 8000; it does not fabricate account or report data. Use the same hostname throughout a session. Default verification links and Google callbacks return to port 8000, where the compiled application remains available. On Linux/macOS, replace `npm.cmd` with `npm`.

The production application uses `npm run build`, not the Vite development server. The multi-stage Dockerfile compiles React and copies only the build into the Python image. `frontend/node_modules` and `frontend/dist` are generated outputs excluded from the source repository.

## Accounts and plans

The default workspace directory is `data/workspace`: `accounts.sqlite3` contains users, hashed credentials/tokens, sessions, usage, and pending plan requests; `reports.sqlite3` contains saved reports. Keep this directory private, persistent, and backed up. Existing reports without an account owner remain stored but are hidden from account report lists and cannot be opened through another account.

| Plan | Monthly price (USD) | Monthly document allowance |
| --- | --- | --- |
| Free | $0 | 5 |
| Pro | $19, planned | 100, planned |
| Team | $49, planned | 500, planned |

The Free plan is active for new accounts. Usage resets each calendar month in UTC; failed analyses release their reserved allowance. Paid-plan checkout saves a pending request in the database. Payments are not connected, no charge is made, and a request does not activate a paid plan. Prices are configurable; the [setup guide](docs/ACCOUNT_SETUP.md#subscription-plans-and-checkout) explains the settings.

Google sign-in is available after setting a Google OAuth web-client ID and secret. Email verification and password reset need an SMTP sender; local development uses Mailpit. Keep credentials in the private `.env`, never in the repository or chat. Follow the [Google and live-email setup instructions](docs/ACCOUNT_SETUP.md) to connect real services.

## Docker Compose

```sh
docker compose --profile mail up -d --build
docker compose logs -f app qdrant
```

Compose uses the existing external Docker volume `asloob_qdrant_storage` and exposes Qdrant on localhost port 6333. It connects the app to `asloob_exact_full`. The import checkpoint records 45,579,828 sentence records; live verification on 2026-12-01 returned **45,595,328 records** after recovery. System status reports the live count returned by Qdrant. Startup does not import data, create a replacement collection, or fall back to the 100,000-record sample.

Keep the original `asloob-qdrant` container stopped while the Compose-managed Qdrant service uses its volume. The launcher refuses to continue if that original container is running. Direct `docker compose` commands bypass this check, so verify the original container is stopped first. Never run two Qdrant processes against the same database volume. Its existing data is preserved; the volume must already exist.

Qdrant starts with `low_memory_mode=no_populate` and one concurrent segment load to reduce startup memory pressure. The successful cold start on this machine took about 11 minutes. Loading the full collection may take time. If Qdrant is still loading or unavailable, the app reports that condition and does not substitute a sample database.

The container is limited to 9 GB RAM with up to 21 GB combined RAM and swap. Its existing mutable indexes may still need substantial swap during startup. The verified Windows setup used a 10 GB WSL memory allocation and 12 GB swap on a drive with sufficient free space. Configure WSL resources for your machine before starting the full collection; the launcher does not change host settings. Keep sufficient free space on both the database and swap drives. The raw dataset, model cache, database volume, local reports, and generated test artifacts are not included in this repository update.

## Reference coverage

The main **similarity percentage uses exact matches only**: exact-matched words divided by all checked words. Semantic match coverage is reported separately and is never added to the main percentage. Per-sentence semantic confidence remains available for review. Unmatched counts still mean no match in either check. Saved reports use this scoring rule when displayed or downloaded, including reports created under the previous combined-score rule.

- **Exact matching:** the full `asloob_exact_full` Qdrant collection, 45,595,328 sentence records at the last live verification.
- **Semantic matching:** the selected semantic backend. The original NumPy index contains 100,000 embeddings. The expanding Qdrant index is built from the existing exact collection in the same database; System status shows its completed vector count. The full exact corpus is not counted as semantic coverage before embeddings exist.

The full collection is the previous imported corpus, not the entire downloaded CulturaX Urdu dataset: its saved import checkpoint is incomplete. Exact and semantic coverage are reported separately in the interface.

See [semantic expansion](docs/SEMANTIC_EXPANSION.md) to build a resumable larger index from Qdrant, reuse compatible existing embeddings, monitor progress, and select the expanded backend. The first stage targets one million vectors; completing the full corpus needs additional storage and processing time.

The workstation's Qdrant index reached **1,000,000 vectors** at the last verification. That database remains an external runtime asset; cloning this repository does not download it. Follow the expansion guide to select the existing index or build one for your environment.

See [semantic validation](docs/SEMANTIC_VALIDATION.md) for the read-only Urdu benchmark, results and known limitations. The initial diagnostic exposed false matches on contradictions and changed facts; the existing threshold was retained pending further validation.

An optional [second-stage meaning verifier](docs/SEMANTIC_VERIFIER.md) can evaluate retrieved semantic candidates and preserve unconfirmed candidates for human review. It is disabled by default while its diagnostic quality and CPU latency are evaluated.

The [local Urdu writing module](docs/LOCAL_MODEL.md) reuses the same semantic corpus for retrieval and runs Qwen3-4B through a private CPU llama.cpp runtime for both document recommendations and paraphrasing. It needs verified local model weights and the cached meaning verifier, with no hosted AI key or cloud fallback. User approval and editable DOCX export remain required; independent Urdu quality acceptance remains pending.

All semantic backends require the model cache and `data/semantic/semantic_threshold.json`. The legacy NumPy backend additionally requires:

- `data/semantic/semantic_sample_100k.jsonl`
- `data/semantic/semantic_vectors_100k.npy`

If no model is cached, download it once into the model volume:

```sh
docker compose run --rm --no-deps app python scripts/cache_model.py
```

For local Python, after installing dependencies, use `python scripts/cache_model.py`.

### Rebuild reference data when no backup is available

The import and preparation source is included. Supply the CulturaX Urdu Parquet files under `data/raw/CulturaX_Urdu/ur` before running it. The full import requires all four `ur_part_00000.parquet` through `ur_part_00003.parquet` files and an initialized Qdrant collection; review `scripts/create_full_collection.py` before creating a new collection. Importing the corpus is a long-running data operation and is not performed at application startup.

For an empty database, set `FULL_IMPORT_CHECKPOINT` to a new checkpoint path. The example configuration uses `data/checkpoints/new_full_import_checkpoint.json`. Import checkpoints are local runtime state, excluded from Git. Preserve and back them up with their matching Qdrant database; a checkpoint from another database must not be used to skip rows in a fresh import.

From the repository root, the relevant commands are:

```powershell
python -m scripts.import_full_culturax
python -m scripts.prepare_semantic_sample
python scripts/cache_model.py
python -m scripts.generate_semantic_embeddings
```

The semantic preparation step creates `semantic_sample_100k.jsonl`; embedding generation creates the corresponding `semantic_vectors_100k.npy`. Keep the metadata and vector files together. Its local `embedding_checkpoint.json` is also excluded from Git and must match those files when resuming. A missing checkpoint starts a fresh generation. `semantic_threshold.json` is runtime configuration and is included in the source; generated calibration results and reports are excluded.

`scripts/seed_workspace.py` is an optional utility for a separate 100,000-record test collection on port 6335. It is included for completeness and is not used by the normal application or full-database startup. It does not replace the full collection.

For a host cache, set `ASLOOB_MODEL_CACHE` to its absolute directory before starting Compose. To connect the application container to a separately managed Qdrant service, set `ASLOOB_QDRANT_URL` (for example, `http://host.docker.internal:6333` to reach a host port). `ASLOOB_COLLECTION` can explicitly override the collection name; its default is `asloob_exact_full`. There is no automatic corpus import or sample fallback.

The external named volume preserves the full Qdrant database; other named volumes store temporary uploads and the model cache. Accounts and reports live in the bind-mounted `data/workspace` directory, shared by local and container startup modes. Stop the local API before starting the application container; both use port 8000. `docker compose stop` stops the containers without removing data. Bindings expose the application, Qdrant, and development inbox only on localhost.

Public hosting requires `ASLOOB_ENV=production`, an HTTPS `ASLOOB_PUBLIC_URL`, and a private `ASLOOB_AUTH_SECRET` of at least 32 characters; the API rejects production startup without the HTTPS URL and secret. Use a TLS-enabled live SMTP provider and register the production Google callback. Run one API worker/container against a workspace: the background queue and restart recovery are process-local. See [production deployment](docs/ACCOUNT_SETUP.md#production-deployment) for persistence and hosting requirements. Account features do not alter the reference collections. Semantic expansion adds a vector index beside the exact collection in the same Qdrant database; the exact corpus stays read-only during expansion.

## Local Python alternative

With Python 3.12 installed:

```sh
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt
npm --prefix frontend ci
npm --prefix frontend run build
.venv/Scripts/python -m uvicorn app:app --host 127.0.0.1 --port 8000 --workers 1 --no-access-log
```

Set `QDRANT_URL` and `QDRANT_COLLECTION` for the desired database. Local Python loads existing `.env` configuration; Compose passes configuration explicitly. Start Mailpit separately with `docker compose --profile mail up -d mailpit` when using local email settings. `node scripts/preview.cjs` optionally serves the same compiled React build on port 8765 and proxies every API request to the real application on port 8000; use port 8000 for verification links and Google sign-in with the default public URL.

## Verification

For optional document improvements after a plagiarism report, see the
[document paraphrasing workflow](docs/DOCUMENT_REWRITING.md). Newly analysed
PDFs are retained privately with their reports so approved sentence replacements
can be downloaded as editable DOCX. Deleting the report removes its retained
source and rewrite history. Original PDF layout and images are not preserved.

Use `npm.cmd` instead of `npm` in Windows PowerShell if execution policy blocks `npm.ps1`.

```sh
npm --prefix frontend ci
npm --prefix frontend test
npm --prefix frontend run build
python -m pip install -r requirements-test.txt
python -m pytest tests
python scripts/verify_full_collection.py --wait-seconds 900
```

With the API and local Mailpit running, `python scripts/smoke_accounts.py` exercises the development account flow using captured emails. Add `--analysis` to also test a real PDF against the full Qdrant collection, private report access, and usage accounting. This opt-in script creates real local test accounts without printing their credentials or tokens. The live document smoke test requires an already verified test account with remaining monthly allowance. Supply its credentials through environment variables:

```powershell
$env:ASLOOB_TEST_EMAIL = 'your-verified-test-account@example.com'
$env:ASLOOB_TEST_PASSWORD = 'your-test-account-password'
node scripts/smoke_workspace.cjs test_pdfs/asloob_combined_web_test.pdf
```

The document smoke test signs in, supplies session cookies and CSRF tokens, creates a real saved report, and consumes one successful analysis from that account's allowance. `ASLOOB_URL` can select a different running API origin. Keep test credentials private.

`GET /api/live` checks application liveness. `GET /api/health` checks the exact collection, selected semantic backend, completed semantic coverage, expansion progress, and locally cached model. Authenticated, verified users can call `POST /api/analyses` with a PDF to receive a job ID; `GET /api/reports/{id}` exposes only that user's progress and completed report. Uploads and report deletion require the session's CSRF token. Jobs interrupted by a restart are marked failed with a retry message. The legacy `/api/check-exact` and `/api/check-plagiarism` routes also require verified authentication and CSRF protection.

Uploads must be valid PDFs up to 25 MB. Scanned PDFs need OCR first. Similarity is evidence for human review, not a determination of misconduct.

## Repository layout

| Location | Contents |
| --- | --- |
| `frontend/` | React components, styles, routing, API client, component tests, and locked build dependencies. |
| `app.py`, `src/` | FastAPI application, accounts, private reports, scoring, extraction, and corpus/model support. |
| `tests/` | Automated Python verification; plain `pytest` is configured to discover this suite. |
| `scripts/` | Supported launch, rebuild, calibration, and verification tools; see the [tool guide](scripts/README.md). |
| `data/semantic/semantic_threshold.json` | Versioned semantic threshold configuration. Other datasets, reports, and checkpoints are generated local assets. |
| `docs/` | Email, Google sign-in, subscription, and production-hosting setup. |

Editor preferences, local environments, compiled output, credentials, databases, and generated reports/checkpoints are excluded from Git. The repository contains the source and test fixtures needed to build the current application; reference data and model assets are supplied separately. Historical one-off debug/import scripts remain available in Git history.
