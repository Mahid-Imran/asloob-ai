# Phase II SDS implementation assessment

Reviewed 30 December 2026 against ASLOOB_AI_Phase_II_SDS.docx and local revision 6f4aba2. The attachment is an SDS version 2.0 based on historical revision bfc7553, not a newly approved SRS. Its proposed actions were treated as assessment criteria, not instructions to change the project.

## Estimate and limits

Estimated implementation progress: 62.9% complete and 37.1% remaining, rounded to 63% / 37%. This is an engineering estimate, not Product Owner acceptance, accuracy, semantic coverage or earned story points. The SDS explicitly says accepted story points are unconfirmed. No official accepted percentage can be calculated from this evidence.

Method: equally weight 33 non-optional user stories, assigning 0/25/50/75/100 for absent/early/partial/substantial/implemented scope. Optional US09 (supplementary online retrieval) and US29 (offline editing) are excluded, and neither is implemented. Total implementation credit 2075/3300. Scores of 100 denote visible implemented story functionality, not complete release acceptance. No fresh full regression, linguistic benchmark, security audit or user study was run for this read-only assessment.

| Story | Estimated implementation | Evidence or gap |
| --- | ---: | --- |
| US01 | 100% | Accounts, Google sign-in, verification, reset and logout implemented; SMTP was tested. |
| US02 | 100% | Profile and private report history implemented. |
| US03 | 0% | No direct text-to-plagiarism-analysis input route/UI. |
| US04 | 50% | PDF input implemented; DOCX upload/extraction absent. DOCX export is separate. |
| US05 | 100% | Urdu preprocessing implemented. |
| US06 | 75% | Resumable CulturaX ingestion and provenance implemented; independent coverage/source audit incomplete. |
| US07 | 100% | Qdrant exact index implemented and 45,595,328 records verified. |
| US08 | 100% | Qdrant semantic index/source-ID linkage implemented; one million vectors verified. |
| US10 | 100% | Normalized SHA-256 exact lookup implemented. |
| US11 | 100% | Source evidence resolution implemented. |
| US12 | 100% | Multilingual E5 384-dimensional encoding implemented. |
| US13 | 100% | Semantic cosine retrieval implemented; quality acceptance assessed under US14/US33. |
| US14 | 50% | Threshold and second-stage verifier implemented; independent release calibration incomplete. |
| US15 | 100% | Exact-first result merging and ordered classifications implemented. |
| US16 | 50% | Exact and semantic measures implemented; SDS D01 combined-coverage wording/acceptance unresolved. |
| US17 | 100% | Evidence and report viewer implemented. |
| US18 | 100% | JSON report export implemented. |
| US19 | 75% | Local Qwen3/RAG paraphrasing implemented; independent meaning-quality acceptance incomplete. |
| US20 | 75% | Alternative review/deduplication and approved passage/DOCX workflow implemented; independent quality/UX review incomplete. |
| US21 | 0% | Dedicated grammar suggestions with spans and explanations absent. |
| US22 | 0% | Contextual synonym module absent. |
| US23 | 0% | OCR extraction/review module absent. |
| US24 | 0% | Camera capture, permission handling and OCR review absent. |
| US25 | 100% | Responsive React web interface implemented. |
| US26 | 0% | No Flutter/Dart client found. |
| US27 | 50% | Web API client implemented; mobile integration absent. |
| US28 | 100% | Queued/running/completed/failed states and error handling implemented; temporary transport failures were observed. |
| US30 | 25% | System-status diagnostics exist; privileged administrator roles/user management absent. |
| US31 | 75% | Session, CSRF, password hashing, ownership checks implemented; complete security/retention/recovery audit incomplete. |
| US32 | 75% | Backend, React and gateway suites exist with prior passing runs; full cross-platform release evidence incomplete. |
| US33 | 25% | Developer diagnostic benchmarks exist; independent corpus-grounded quality/performance acceptance incomplete. |
| US34 | 0% | No implemented post-use feedback API/observed usability evaluation found; Phase I survey is not this feature. |
| US35 | 50% | Local runtime implemented and verified; Amplify/PC demonstration existed; Oracle creation failed on capacity; clean-server restore unverified. |

## Technology alignment

The documented core stack matches: React/React Router with JavaScript/JSX and CSS; Python 3.12/FastAPI; SQLite accounts/reports; Qdrant reference/vector stores; multilingual-e5-small with 384-dimensional embeddings; CulturaX Urdu data; SHA-256 normalized fingerprints; PyMuPDF extraction; NumPy backend option; Docker Compose; Pytest/Vitest test tooling. Flutter is required/planned for mobile but has no implemented Dart app. Plain HTML/CSS/JavaScript is not the frontend architecture: React components compile to browser HTML/CSS/JavaScript.

The SDS leaves generation-model selection open. Current Qwen3-4B-Instruct-2507 Q4_K_M via local llama.cpp is an additional implementation choice, not a documented mandatory named model. RAG reuses Qdrant context; it does not train/fine-tune Qwen3 on the entire corpus. mDeBERTa/ONNX meaning verification is an implemented extension of the SDS's proposed second-stage verifier and is not independent proof of correctness. Gemini is not the active paraphrasing provider. Vite builds the React client; SMTP and Google OAuth support implemented account delivery/sign-in.

## Material discrepancies and release gaps

- US16/D01: the current main overall field is exact-only by the user's previous instruction. The SDS quotes the older exact-plus-semantic acceptance formula and proposes separately labelled combined coverage. Do not silently change the agreed exact-only headline; reconcile the SDS, acceptance example, UI and JSON with the Product Owner.
- DOCX export of improved text exists; DOCX upload, extraction and plagiarism analysis do not. Direct text-to-plagiarism analysis also remains absent, even though the paraphraser accepts selected text.
- Paraphrasing is substantially implemented beyond the SDS snapshot, including document inspection, grouped passages, opt-in generation and checked DOCX output. The pretrained model has not been ASLOOB-fine-tuned; independent Urdu quality evaluation remains necessary.
- Grammar, contextual synonyms, Flutter, OCR/camera workflow, feedback collection and full administrator role management remain unfinished.
- Independent evidence for at least 85% classification accuracy, 500-word analysis within 30 seconds, 80% task completion and mean satisfaction 4/5 has not been established. Prior developer diagnostics are not final acceptance evidence.
- Security controls exist, but complete retention, accessibility, load, backup/restore and clean-host recovery evidence remains incomplete. Ten-thousand-user capacity is not established.
- Latest verified local readiness: API/frontend/auth/model HTTP 200; Qdrant exact 45,595,328 and semantic 1,000,000 both green. Readiness is not an end-to-end quality test. Public tunnel was disabled at user request; Oracle VM provisioning encountered out-of-capacity, so no laptop-independent server exists.
- One million semantic vectors represent about 2.19% of the exact record count. This is corpus coverage, not project completion, and the SDS does not require semantic vector coverage to equal the entire exact corpus.

## Suggested implementation order

Direct text and DOCX input; independent semantic/paraphrasing quality and speed evaluation plus D01 resolution; grammar; contextual synonyms; administrator roles/privacy and feedback; backup/restore, accessibility and load validation; Flutter mobile client; OCR with mobile camera review. This retains the user's requested mobile-before-OCR ordering. Add targeted regression coverage as each feature is implemented.

## Evidence locations

- src/accounts.py, src/workspace_api.py, app.py
- src/text_preprocessor.py, src/database.py, src/semantic_qdrant.py, src/semantic_verifier.py
- src/report_scoring.py, src/combined_checker.py
- src/paraphraser.py, src/local_generation.py, src/document_inspection.py, src/document_rewrites.py, src/docx_export.py
- frontend/package.json and frontend/src
- docs/LOCAL_MODEL_VALIDATION.md, docs/SEMANTIC_VALIDATION.md, docs/SEMANTIC_VERIFIER.md
- docs/ORACLE_MIGRATION_ASSESSMENT.md
