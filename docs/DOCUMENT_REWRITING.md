# Report driven document paraphrasing

The workflow starts with an uploaded, text-based Urdu PDF. The system first
saves the similarity report, then automatically queues Local Qwen3 inspection of
every analysed Urdu sentence, including unmatched text. The upload screen
discloses local processing before submission. Open **Review improvements**
to see Local Qwen3's recommendations and reasons. The system proposes the parts;
users do not select sentence checkboxes. Choose **Yes, paraphrase the suggested
parts** or **No, keep my document unchanged**. No submits no rewrite request
and returns to the original report. Groups contain up to five eligible parts;
remaining recommendations are proposed automatically in the next group after
the current run. Already generated parts are excluded across the report's full
rewrite history, including runs outside the ten recent runs shown on screen.
Reading a saved report never repeats a completed inspection.
Matching text may be a legitimate quotation; suggestions are
optional and do not establish misconduct or a need to remove citations.

Local Qwen3 inspects clarity, wording, repetition and reference-overlap evidence.
Inspection returns existing sentence IDs, reasons and categories only; it does
not generate replacements or modify the file. An empty recommendation list is
valid. Model-supplied IDs and reasons are validated. Recommendations never
replace the similarity score or establish that rewriting is necessary.

Click **Yes, paraphrase the suggested parts** to send the system-proposed group and up to
two relevant reference excerpts per sentence to the local Qwen3 model.
Review the original, alternatives and automated warnings. **Keep original** is
the default for every sentence. Choose alternatives explicitly, then click
**Approve replacements and download DOCX**. The short-passage tool remains at
`/#/rewrite-text`; `/#/paraphrase` introduces the document workflow.

## Download behavior

The editable DOCX contains the extracted page text, with replacements applied
only to the selected sentence occurrences. Repeated sentences have separate
identifiers. All unselected extracted text, including text outside the Urdu
analysis, is retained. Headers and line breaks come from PDF extraction, which
may differ from the document's intended reading order.

The export uses a fresh text layout with Urdu right-to-left paragraphs. Original
PDF styling, images, tables and page geometry are not reconstructed. Extraction
cannot recover text that was never present in the PDF text layer. Scanned PDFs
still require OCR. DOCX upload and automatic rechecking of the export are not
part of this increment. The original report's score always describes the
original upload, never the rewritten download.

## Persistence and access

- Newly completed reports retain the original PDF and an occurrence manifest
  in `data/workspace/source_documents/<report-id>/`. The manifest binds each
  analysed sentence to its source page and character range.
- Old reports have no retained source. Reupload and analyse the PDF to enable
  download. Failed source mapping leaves the plagiarism report usable but
  disables rewriting rather than guessing where replacements belong.
- Private rewrite history lives in `data/workspace/document_rewrites.sqlite3`.
  The same database stores separate inspection status and recommendations.
  All routes require a verified account and enforce report/job ownership;
  mutations and exports require CSRF protection. Source files are not public.
- Deleting a finished report removes its retained source and rewrite history.
  Deletion is blocked while its analysis, inspection or rewrite is active. Temporary upload
  files are removed when analysis finishes. Backups need their own retention policy.
- Only alternatives generated for that report/run can be exported. The server
  checks the manifest digest and source spans again before applying changes.
  Exports are returned with `Cache-Control: no-store`.

## Execution and limits

The existing Qdrant retrieval, local model runtime and local meaning verifier
are shared with the short-passage tool; see [provider setup](PARAPHRASING.md).
Each sentence must fit its 3–80-word, 1,000-character input limit. Overlong
sentences remain visible with a limitation and cannot be selected.

Inspection and rewrite queues each permit one active run per user and four
globally. Inspections and both writing tools share a configurable hourly work allowance (default 60 units).
Inspection batches contain up to six analysed Urdu sentences and 3,000 serialized
characters. Writing review supports up to 200 sentences, 60,000 sentence characters
and at most 60 batches per document. Larger inputs are explicitly declined for
review, while their similarity reports remain available; no silent partial
review is presented as complete. Each batch reserves one request unit.
Completed inspections are cached by document digest and local model revision; retired cloud reviews must be repeated locally. Failed/interrupted reviews can be explicitly
restarted with **Review document with Local Qwen3**. A document
run reserves selected sentence slots upfront, then returns slots for sentences
never attempted when an earlier call fails or the process restarts. Attempted
calls remain counted, including failures with uncertain local work.
Startup reconciliation also returns unstarted slots from older failed runs.
Use **Retry unfinished sentences** to start a new run for only the unfinished
items, leaving completed alternatives in their original run. PDF analysis allowance is charged only
for the original successful plagiarism check, not writing/export.

Generation runs sequentially under the existing analysis lock. Requests use
the private local model service, with no external provider or cloud fallback.
Failed or ambiguous generation requests are never automatically replayed.
On failure, finished suggestions remain usable; unfinished sentences stay
unchanged. Unattempted inspection and rewrite units are returned, including
after restart. Restart recovery preserves finished suggestions.
Use one API
worker per workspace, as with the existing background analysis queue.

## Verification

```powershell
.runtime/python312/python.exe -m pytest tests/test_document_store.py tests/test_document_rewrites.py -q
npm.cmd --prefix frontend test
npm.cmd --prefix frontend run build
```

With the local API, Qdrant, Mailpit and Local Qwen3 configured, explicitly authorize
live inspection and rewriting against the repository's public PDF fixture:

```powershell
.runtime/python312/python.exe scripts/smoke_document_rewriting.py --live
```

For repeated local runs, add `--reuse-test-accounts` after two document test
accounts exist. It uses normal password recovery through local Mailpit for only
the specifically named `document-<hex>@gmail.com` test accounts; credentials stay
in memory and signup protections remain enabled. Recovery/login rate limits
still apply. Never point this development check at a public mail deployment.

This creates local test accounts, checks ownership and explicit approval,
verifies retained original bytes and every exported paragraph, and writes the
test DOCX and evidence under ignored `output/`. It consumes one PDF analysis
for its test account, the review batch requests and one rewrite request. Independent Urdu quality review
is still needed; automated meaning checks can miss changed facts.
