# Local Urdu writing model

Writing recommendations and paraphrasing run on the project's own CPU model.
There is no Gemini request, hosted fallback, external AI key or per-request AI
bill. The Python backend talks to a private llama.cpp process; React never
receives the local service token or connects to that process directly.

The [document workflow](DOCUMENT_REWRITING.md) remains: upload PDF → similarity
report → automatic model recommendations → user Yes/No → alternatives → explicit
approval → editable DOCX. The short-passage tool is at `/#/rewrite-text`.

## Model and provenance

- Base: [Qwen3-4B-Instruct-2507](https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507),
  an Apache-2.0 instruction model. This is a non-thinking model. Urdu is among
  the [Qwen3 supported languages](https://qwenlm.github.io/blog/qwen3/).
- Quantization: [Unsloth Q4_K_M GGUF](https://huggingface.co/unsloth/Qwen3-4B-Instruct-2507-GGUF),
  revision `a06e946bb6b655725eafa393f4a9745d460374c9`, 2,497,281,120 bytes.
- Model SHA-256: `3605803b982cb64aead44f6c1b2ae36e3acdb41d8e46c8a94c6533bc4c67e597`.
- Windows runtime: official llama.cpp `b13368`, CPU x64 archive SHA-256
  `6ddc1b22f4d41c191097cb1474e6ccc64d76f006c2b178cb04c61e64cddc103f`.
- Docker builds the same runtime from immutable source commit
  `7b923e60af99239b876f33c192b736623ab573cf` in `Dockerfile.local-model`.

Model weights, local tokens and runtime binaries are ignored by Git. Setup
checks full asset sizes and hashes before activating them. Initial setup needs
internet access; inference itself does not need an AI provider connection.

## Windows setup

Use the existing project Python environment and run from the repository root:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/Setup-LocalModel.ps1
powershell -ExecutionPolicy Bypass -File scripts/Start-LocalModel.ps1 -Background
powershell -ExecutionPolicy Bypass -File scripts/Start-Asloob.ps1 -LocalApi -DevEmail -LocalWriting
```

The setup downloads about 2.53 GB, checks available project-drive space, resumes
interrupted model downloads and creates `data/generation/local-llm.key` privately.
Only run one setup/download at a time. Startup never silently downloads weights.
The local runtime uses four CPU threads, one inference slot and a 4,096-token
context. After 120 idle seconds it unloads model memory and reloads automatically
for the next generation. Port 8081 binds to loopback, requires a generated local token and has
the generic model web UI disabled. Open Asloob at `http://127.0.0.1:8000`.

Backend configuration in the ignored `.env`:

```dotenv
ASLOOB_PARAPHRASE_ENABLED=true
ASLOOB_PARAPHRASE_MODEL=asloob-urdu-qwen3-4b
ASLOOB_LOCAL_LLM_URL=http://127.0.0.1:8081
ASLOOB_LOCAL_LLM_KEY_FILE=data/generation/local-llm.key
ASLOOB_WRITING_REQUESTS_PER_HOUR=300
```

The application validates the loaded model alias before accepting work. It
rejects cloud URLs, URL credentials, paths, query strings and redirects. The
retired Gemini key is no longer read. Google account sign-in settings are
separate and remain supported.

## Docker and hosting

After downloading the same verified model and creating the local key, run:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/Start-Asloob.ps1 -DevEmail -LocalWriting
```

This enables Compose's `writing` profile. The model sidecar has no published
port, uses a read-only model mount and runs without root privileges on an
internal network shared only with the application. The backend connects to
`http://local-llm:8081`. Qdrant remains the existing database and volume; never
run two Qdrant containers against that volume. Without `-LocalWriting`, the
website starts and reports local writing unavailable if the service is off.
Choose the Windows host model or the Compose model sidecar; avoid running both
model processes on the 16 GB development PC. The tested local topology uses
Windows Python and llama.cpp with Qdrant and Mailpit in Docker.

On Linux, obtain the same model revision and verify the stated model hash;
create `data/generation/local-llm.key` with at least 32 random URL-safe characters
using Python's `secrets.token_urlsafe(48)`. Then enable the Compose `writing`
profile with `ASLOOB_PARAPHRASE_ENABLED=true`. The Docker image does not use
Windows setup's binary. Protect keys, workspace and backups with host file
permissions. A public installation also needs HTTPS and production account/email
configuration.

The development PC has 16 GB RAM, a four-core i7 CPU and integrated graphics.
Qdrant can approach its 9 GB limit during recovery; inference adds several GB,
and embedding/meaning models need additional memory. CPU writing can take
minutes and memory pressure may cause paging. A server with 32 GB or more RAM
is a more suitable starting point for this full corpus; measure actual load
before sizing production hardware. Free weights avoid AI usage fees; hardware,
electricity and hosting still cost.

## Existing data and validation

The same one-million-vector semantic collection retrieves up to two relevant,
distinct, 450-character excerpts. The 45,595,328-record exact collection checks
output overlap. The corpus supplies optional language context; it does not
automatically train the model or replace the user's facts. If retrieval fails,
generation fails explicitly. No reference is fabricated when none is relevant.

Structured JSON output is constrained and validated. Inspection can recommend
only IDs from the supplied document, and never rewrites at that stage. Old
cloud reviews are invalidated by a model-specific cache key. Rewrites retain
original text, protected terms, digit/date checks, Urdu validation, deduplication
and bidirectional local NLI. Additional conservative checks flag changed explicit
future-tense cues and time words such as during, until, before and after, even
when NLI gives a high score. These cues are not a complete Urdu grammar or tense
parser. Chinese full stops are normalized before deduplication. Uncertain outputs are marked `needs_review`.
Human approval remains necessary; these checks do not prove factual correctness
or originality.

No ASLOOB-specific fine-tuning is claimed. The pretrained model is the initial
baseline. Raw corpus sentences are not aligned original/rewrite pairs and
should not be mislabeled as paraphrase training examples. Fine-tuning needs
licensed Urdu pairs, document-level train/validation/test separation, expert
review and suitable GPU hardware. Train only if a held-out evaluation shows a
useful improvement; keep that evaluation separate from prompt examples and
training data.

## Limits and checks

Short passages accept 3–80 words, up to 1,000 characters, with 1–3 alternatives.
Document review supports up to 200 analysed sentences / 60,000 characters in
groups of at most six sentences / 3,000 serialized characters, at most 60 groups.
Longer input is declined explicitly. Review and rewriting share a configurable
hourly work allowance (default 300). Unattempted reserved units are returned on
failure/restart. One active job per user and four queued jobs per workflow are
allowed; actual ML work is serialized by the existing analysis lock. Use one
API worker per workspace. Failed generation is never automatically replayed.

```powershell
.runtime/python312/python.exe -m pytest tests -q
npm.cmd --prefix frontend test
npm.cmd --prefix frontend run build
.runtime/python312/python.exe scripts/smoke_paraphrasing.py --live --cases 3
.runtime/python312/python.exe scripts/smoke_document_rewriting.py --live --pdf output/pdf/asloob_writing_review_fixture.pdf --require-replacement
```

Unit tests mock inference and do not establish Urdu quality. Live checks use
public fixtures and verified local test accounts; they exercise the real local
model, retrieval, meaning checks, ownership and approval/export rules. Results
go to ignored `output/`. Broader independent Urdu evaluation is required for
formal SRS accuracy acceptance.
