# Urdu paraphrasing with Gemini and the existing corpus

The main website now uses the [report driven document workflow](DOCUMENT_REWRITING.md):
upload PDF, review plagiarism evidence and automatic Gemini recommendations, say yes or keep the document unchanged, approve
alternatives and download editable DOCX. The short-passage tool described below
remains available at `/#/rewrite-text`.

This module implements the first working increment of SRS FR19 and FR20: short
Urdu input, distinct alternatives, original/rewrite comparison, selection/copy,
private saved history, and explicit generation failures. It is not final
acceptance of Urdu writing quality; independent human review is still required.

## Existing data and new generation

The existing semantic backend retrieves up to two distinct passages above its
configured relevance threshold from the same reference index. The development
index currently has one million vectors linked to the exact corpus. This does
not embed the remaining exact records or train Gemini on CulturaX. If no
passage meets the threshold, the result explicitly reports that no additional
reference context was used. Retrieval failure prevents generation rather than
silently pretending the corpus was searched.

Google Gemini receives the original text, protected terms and at most two
450-character corpus excerpts. These are untrusted data, not instructions.
The prompt asks for distinct Urdu wording without adding facts or changing
names, numbers, dates or negation. Returned JSON is validated, duplicate or
unchanged text is removed, and non-Urdu output is rejected.

The local NLI verifier checks each alternative in both directions. Additional
checks flag changed digit/date tokens, missing protected terms and exact wording
found in the full reference corpus. A passing NLI score does not override those
flags. Number words and unprotected names are not independently verified by
the deterministic checks. All alternatives require human review. Results with
no passing alternative are marked `needs_review`, not claimed as verified.
Reference passages support language context; they do not establish factual
truth or automatically become citations for the user's writing.
Paraphrasing always runs this local check even when the optional second-stage
check for the plagiarism workflow is disabled.

## Google Gemini setup

1. Create a key in [Google AI Studio](https://aistudio.google.com/apikey).
2. Edit the existing assignments in the private project `.env` file:

```dotenv
GEMINI_API_KEY=replace_with_your_private_key
ASLOOB_PARAPHRASE_ENABLED=true
ASLOOB_PARAPHRASE_MODEL=gemini-3.5-flash-lite
ASLOOB_VERIFIER_ENGINE=onnx
ASLOOB_VERIFIER_THRESHOLD=0.88
```

Do not put the key in frontend code, a `VITE_` variable, screenshots, source
control or chat. Rotate any key already shared outside the private configuration
and replace the existing value rather than adding duplicate assignments.
Review the provider's billing, quotas and data-use terms before normal use.
Model access depends on the configured Google project. The model is configurable;
changes need a new Urdu quality review.

The integration follows Google's current [Interactions API quickstart](https://ai.google.dev/gemini-api/docs/quickstart)
and [structured-output documentation](https://ai.google.dev/gemini-api/docs/structured-output).
It sends one bounded request to `v1beta/interactions` with API revision
`2026-05-20`, a JSON schema, a 1,536-output-token cap and `store=false`.
Disabling stored interactions is not a promise that Google never retains or
processes request data under its service terms. Read/write timeouts and most
provider errors are not automatically retried. An explicit HTTP 503 overload
response receives one retry after two seconds, following Google's guidance.
The client
allows one reconnection only after a connection-establishment error or timeout,
before the generation POST has been transmitted. Connection timeout is 20 seconds;
response timeout is 120 seconds. There are at most two attempts per operation,
including both connection and overload recovery. Read/write errors, other HTTP
errors and invalid responses never trigger a replay. Provider billing follows
Google's usage accounting; the preview budget counts logical request units.
Logs record only error classes and HTTP status.

Cache the local meaning verifier and provide the existing Qdrant assets:

```powershell
.runtime/python312/python.exe scripts/cache_semantic_verifier.py --engine onnx
```

Restart the FastAPI process after changing `.env`, then open
`http://127.0.0.1:8000/#/rewrite-text`. The verified account route discloses hosted
processing before submission. No provider key is returned by the configuration
API. Compose passes the backend variables without exposing them to React.

## Jobs, limits and privacy

- Accepts 3–80 words, up to 1,000 characters and three sentences, with 1–3 alternatives.
- Up to eight protected terms must occur in the original input.
- Uses the existing authentication, email verification, CSRF checks and shared
  analysis lock. One active rewrite per user and four queued/running writing
  jobs globally are allowed in this single-worker deployment.
- Preview limit: ten requests per user per hour, including failed attempts.
  A separate text-free counter survives history deletion and expires after a day.
- This preview is separate from PDF analysis quotas; it does not activate a paid
  plan or charge a subscription through Asloob.
- Private jobs persist in `data/workspace/paraphrases.sqlite3`, which is ignored
  by Git. Users can view/delete only their own finished jobs. Startup recovery
  marks interrupted work failed and never automatically repeats a provider call.
- Application failure logs contain job IDs and error types, not text, API keys
  or provider response bodies. Original text and alternatives remain in the
  account's private history until the user deletes them.

## Verification and review

```powershell
.runtime/python312/python.exe -m pytest tests/test_gemini_generation.py tests/test_paraphraser.py tests/test_paraphrase_api.py -q
npm.cmd --prefix frontend test
npm.cmd --prefix frontend run build
```

Automated tests mock provider calls and local models. They cover wire-format
contracts, failure redaction, input validation, retrieval limits, meaning/fact
flags, private job ownership, deletion, queue/rate limits and UI behavior.
They do not establish Gemini's Urdu fluency or factual reliability.

For a real check, start the local API, Qdrant and Mailpit, configure the key,
then explicitly authorize requests using public synthetic fixtures:

```powershell
.runtime/python312/python.exe scripts/smoke_paraphrasing.py --live --cases 3
```

This creates local test accounts and makes three real generation requests;
provider usage may be billed. It checks verification gating, RAG coverage,
local checks, history isolation, original retention and PDF quota separation.
Results are saved to ignored `output/paraphrasing_live_check.json`. No passwords,
verification tokens or API keys are printed.

Use `tests/fixtures/urdu_paraphrasing_review.json` as an initial review set.
For every alternative, independently rate meaning/fact preservation, grammar,
natural Urdu expression and distinct wording. Record reviewer, model, date,
configuration and failures before marking FR19/FR20 accepted. Expand beyond
these developer-selected examples and include longer text, negation, numbers,
dates, proper names and domain-specific vocabulary.

## Initial live functional evidence

On December 20, 2026, three public/synthetic Urdu fixtures each produced two
distinct alternatives through the configured Gemini model and the existing
one-million-vector index. Education used one reference excerpt; the numbers/place
and negation examples each used two. All six alternatives passed the current
local checks. Original text, the protected place names and digit tokens were
retained on those examples. Observed job times including polling were 31.64,
8.43 and 6.24 seconds; the first job included cold model setup. These are sample
timings, not a service guarantee or formal Urdu quality evaluation.

Private history, cross-account access rejection, email verification gating and
separation from PDF quotas passed. Generated text was inspected for the initial
rubric, but independent reviewers and a wider unseen set are still required for
SRS acceptance. Browser automation was unavailable in this session; React DOM
interaction tests and the production build passed, while live desktop/mobile
visual review remains a separate check.
