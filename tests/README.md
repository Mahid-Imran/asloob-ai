# ASLOOB AI Phase I — automated verification

Prepared against main commit f800e735c399bbcc442b6bacc9b620e21b3c08e4 and SRS v1.7, Section 5.2, Table 19. The tests call the existing production modules and use small generated fixtures and mocks for external services. No real Qdrant collection is modified, no full corpus is imported, and the E5 model is not downloaded by these tests. They do not prove model accuracy or actual live database performance.

## Run from repository root (PowerShell)

```powershell
python -m pip install -r requirements-test.txt
New-Item -ItemType Directory -Force test_results | Out-Null
python -m pytest tests -v --junitxml=test_results/phase1-pytest.xml | Tee-Object test_results/phase1-pytest.txt
```

Use the existing project's virtual environment. Run only `tests`, not the legacy scripts directory; old scripts can depend on local data. Review the actual output and record the tested commit, date, Python version, and any failures. No pass count has been asserted by the author of this package.

## SRS mapping

| Test IDs | File | Coverage boundary |
|---|---|---|
| UT02, UT05, UT06, UT07, UT08 | test_preprocessing.py | UT02 covers sentence validation, not direct text submission API. |
| UT04, UT07 | test_pdf_and_corpus.py | Real machine-readable PDF, mocked Urdu extraction contract, generated Parquet and temporary checkpoint; live Urdu extraction still requires real Urdu fixture. |
| UT09, UT16, NFR03 | test_database_and_exact.py | Mock Qdrant retrieval, backend source metadata and simulated failure; not live restart or UI. |
| UT10, UT11, UT12, UT13 | test_semantic.py | Mock embedding generation, local NumPy retrieval and threshold config. No Qdrant vector index or real model accuracy. |
| UT13, UT14, UT15, UT16, NFR03 | test_combined.py | Threshold decisions, exact-first processing, percentages and source metadata with mocked dependencies. |
| UT03, UT23 | test_api.py | PDF filename/size and FastAPI response/cleanup; DOCX unsupported. |

Remaining UT01, UT17–UT22 and UT24 are planned and must be implemented against real corresponding modules. Tests for direct text submission, actual Urdu PDF fidelity, DOCX, full semantic Qdrant index, real model performance, UI source rendering and independent benchmark evaluation remain necessary. Mock successes are not formal acceptance evidence.
