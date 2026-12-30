# Document-level improvement workflow

Upload a text-based Urdu PDF and complete plagiarism analysis first. The local
Qwen3 model then reviews every analysed Urdu sentence, including unmatched
writing, for unclear wording, repetition and reference overlap. Similarity
evidence is not proof that a passage needs rewriting. Reviews are cached by
source digest, model revision and review version; unavailable or interrupted
reviews can be started again explicitly.

The React improvement screen displays the complete retained text as pages.
Adjacent recommendations on the same page are grouped into highlighted
passages, with compact reasons beside the document. It does not show separate
sentence cards, checkboxes or alternative-selection forms. Choose **Yes,
improve my document** once to process all eligible recommendations, or **No,
keep it unchanged** to return to the report without a generation request.
The backend still uses bounded sentence inference internally to fit the CPU
model and preserve occurrence-safe source mappings.

After processing, the system selects the first alternative passing all current
automated checks for each recommended occurrence. Alternatives with warnings
are never silently applied. Failed, skipped, uncertain or overlong text keeps
its original wording; partial completion is shown clearly. Only actually
updated passages are highlighted in the updated preview. Original and updated
document views can be compared without choosing individual sentences.

**Download updated DOCX** exports these checked changes together. No additional
sentence approval is required. Download remains an explicit user action; no
export happens on page load. If no change passed the checks, the interface says
the original was retained and the updated-file endpoint declines the export.
Automated checks can miss factual or grammatical errors: review the resulting
writing before use. The original plagiarism report describes the original
upload; the download is not automatically rechecked.

## Input limits and execution

Review supports up to 200 analysed Urdu sentences / 60,000 characters. Larger
documents are declined explicitly rather than reviewed only in part. Local
inference reviews bounded groups and rewrites eligible passages internally in
units of 3–80 words and up to 1,000 characters. Unsupported text stays unchanged.
All recommendations are included in a single document job, replacing the
previous five-sentence UI batches. A configurable local allowance defaults to
300 work units per user per hour so a 200-sentence document plus its review can
fit. Earlier usage may still require waiting; administrators can lower this
allowance for shared hardware. CPU processing may take many minutes.

ML work runs sequentially under the existing analysis lock. Generation failure
stops further calls, preserves completed work and returns never-attempted
reserved units. Interrupted jobs are marked on restart; there is no hidden
retry. Use one API worker per workspace. Writing and export do not consume
additional PDF-analysis plan units.

## Privacy, persistence and export

All source previews, recommendations, jobs and exports require verified access
and report ownership. Mutations require CSRF protection. Source manifests bind
each analysed occurrence to its page and range; the server rechecks the source
digest and mappings before export. Repeated wording in different locations is
handled independently. No document text is sent to a hosted AI provider.

Private originals and manifests live in ignored
`data/workspace/source_documents/<report-id>/`. Inspection/rewrite history is
stored in the private SQLite workspace. Deleting a report removes its source
and history; deletion is blocked while work is active. Older reports lacking
retained source must be uploaded again. The document remains readable if
writing inspection fails; its similarity result is not overwritten.

DOCX preserves extracted text and changes only selected occurrences. PDF
layout, images and tables are not reconstructed. Scanned files still require
the separate OCR module. The existing explicit per-alternative API remains
available for compatibility and tests, but the React document workflow uses
`POST /api/reports/{id}/rewrites` with `{"whole_document":true}` and the owned
`POST /api/reports/{id}/rewrites/{job}/document` endpoint.

See [local model setup](LOCAL_MODEL.md) for assets, startup and model limits.
