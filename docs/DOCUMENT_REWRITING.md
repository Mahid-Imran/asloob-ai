# Report driven document paraphrasing

The main writing workflow starts with an uploaded, text-based Urdu PDF. Open
its completed plagiarism report, choose **Review improvements**, then select
up to five suggested sentences. Reading the report or opening this page never
calls Gemini. Matching text may be a legitimate quotation; suggestions are
optional and do not establish misconduct or a need to remove citations.

Click **Paraphrase selected sentences** to send only those sentences and up to
two relevant reference excerpts per sentence to the configured Gemini provider.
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
  All routes require a verified account and enforce report/job ownership;
  mutations and exports require CSRF protection. Source files are not public.
- Deleting a finished report removes its retained source and rewrite history.
  Deletion is blocked while its analysis or rewrite is active. Temporary upload
  files are removed when analysis finishes. Backups need their own retention policy.
- Only alternatives generated for that report/run can be exported. The server
  checks the manifest digest and source spans again before applying changes.
  Exports are returned with `Cache-Control: no-store`.

## Execution and limits

The existing Qdrant retrieval, Gemini configuration and local meaning verifier
are shared with the short-passage tool; see [provider setup](PARAPHRASING.md).
Each sentence must fit its 3–80-word, 1,000-character input limit. Overlong
sentences remain visible with a limitation and cannot be selected.

The document queue permits one active run per user and four globally. Both
writing tools share a ten-sentence-request hourly preview budget. A document
run reserves all its selected sentence slots upfront, including slots left
unused if an earlier sentence fails. PDF analysis allowance is charged only
for the original successful plagiarism check, not writing/export.

Generation runs sequentially under the existing analysis lock. There are no
automatic provider retries. On failure, finished suggestions remain usable;
unfinished sentences stay unchanged. Restart recovery marks interrupted runs
and preserves completed suggestions without repeating requests. Use one API
worker per workspace, as with the existing background analysis queue.

## Verification

```powershell
.runtime/python312/python.exe -m pytest tests/test_document_store.py tests/test_document_rewrites.py -q
npm.cmd --prefix frontend test
npm.cmd --prefix frontend run build
```

With the local API, Qdrant, Mailpit and Gemini configured, explicitly authorize
one live request against the repository's public PDF fixture:

```powershell
.runtime/python312/python.exe scripts/smoke_document_rewriting.py --live
```

This creates local test accounts, checks ownership and explicit approval,
verifies retained original bytes and every exported paragraph, and writes the
test DOCX and evidence under ignored `output/`. It consumes one PDF analysis
for its test account and one provider request. Independent Urdu quality review
is still needed; automated meaning checks can miss changed facts.
