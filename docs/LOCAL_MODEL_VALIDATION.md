# Local writing validation — 26 December 2026

The implementation uses the pretrained Qwen3-4B-Instruct-2507 Q4_K_M model,
not an ASLOOB-fine-tuned model. Model and runtime downloads passed their pinned
SHA-256 checks. Both writing inspection and generation use the private local
runtime, with no hosted AI fallback.

## Automated checks

- Backend: 263 tests and five subtests passed.
- React: 48 tests passed; the Vite production build passed.
- Compose's writing profile passed configuration validation. The full Linux
  model image has not been built or load-tested on this development machine.
- PowerShell setup/start scripts passed syntax parsing.

Tests cover local-only URLs and credentials, bounded structured responses,
document ownership, approval and export rules, stale cloud-review invalidation,
CPU batch coverage, queue recovery, returned unattempted work units, and
generation warnings. Model weights and secrets are excluded from Git.

## Real local model checks

Three public fixtures cover education, numbers/place/time and negation. The
final prompt produced at least one distinct alternative for each. Original
copies in raw model output are removed by the application before presentation.
The numeric example retained Lahore, 2026, 12 schools, past tense and the
"during 2026" relationship. The negation example retained no rain and the
on-time match start. A separate two-sentence review flagged the deliberately
repetitive sentence and left the clear sentence unflagged.

Observed raw request times in this run were 83.89 seconds for the first
education request, 27.71 seconds for the numeric example and 26.53 seconds for
negation. The first request overlapped cold service/database startup; these
are sample observations, not steady-state latency guarantees. The machine
has a four-core i7 CPU, integrated graphics and 16 GB RAM.

Initial prompts produced tense/time errors and punctuation-only changes, even
with high NLI scores. The final prompt protects time expressions, and additional
application checks flag changed future/time cues independently of NLI. Chinese
full stops are normalized before deduplication. These are conservative checks,
not a complete factual or grammatical verifier. Outputs still require review.

Raw benchmark evidence is saved locally in ignored
`output/local_model_benchmark.json`. These are development fixtures, not a
held-out accuracy benchmark. Independent Urdu reviewers and a larger unseen
evaluation are still required for formal SRS quality acceptance.

## Full website PDF-to-DOCX check

The live check on 26 December used Windows Python/llama.cpp with Qdrant and
Mailpit in Docker. The connected collections contained 45,595,328 exact records
and 1,000,000 semantic vectors. The first document review missed the deliberately
awkward paragraph. Clarifying that an `original` similarity classification says
nothing about writing quality corrected this fixture's review; the review cache
version was advanced so earlier results are not reused.

The final real run completed PDF similarity, automatic local inspection,
optional generation and explicitly approved DOCX export in 110.31 seconds.
It reviewed both sentences and recommended the awkward unmatched paragraph.
The integration test verified cross-account rejection, rejection of export
without approval, unchanged original PDF bytes, preservation of every unselected
extracted-text paragraph and exactly one PDF-analysis usage unit.

The exported test alternative carried `needs_review` warnings. This export
checks the user's explicit-approval workflow, not the linguistic correctness
of that alternative. Other alternatives may pass automated checks while still
containing writing errors. Neither NLI nor these development fixtures establish
independent Urdu quality acceptance. No ASLOOB-specific fine-tuning has been
performed. The complete Linux model-sidecar image remains untested; Compose
configuration validation is separate from the verified host-model topology.

Local evidence: ignored `output/document_rewrite_live_check.json` and
`output/document_rewrite_live.docx`. Following the reviewer clarification,
43 provider/inspection regression tests passed.

## Passage-based document interface

The React workflow now shows retained document pages with adjacent recommended
spans grouped into highlighted passages. One Yes submits all eligible
recommendations, including more than five; No submits no generation request.
The updated preview and download use only alternatives with passing checks and
no warnings. Other text stays original. Original/updated views can be compared
without per-sentence controls. A zero-change run cannot claim an updated file.

The complete backend suite passed 267 tests plus five subtests; an additional
interrupted-document summary regression was added and the final 17 document
tests passed. The React suite passed 47 tests, the final seven document-screen
tests passed again after history handling changed, and the production build
succeeded. Tests include grouped passage boundaries, complete source previews,
all recommendations in one job, exclusion of uncertain alternatives, unchanged
text, owned export and interrupted-job retention.

The initial live check produced only uncertain alternatives: the new document
endpoint correctly refused a misleading updated-file download. A second public
paragraph fixture containing clear repeated clauses completed the entire real
flow in 102.26 seconds. It verified a single whole-document approval, exclusion
of uncertain alternatives, owner isolation, original PDF preservation, unchanged
unselected text and one PDF-plan unit. The checked DOCX is saved in ignored
`output/document_rewrite_live.docx`. Browser automation was unavailable; live
visual inspection was not claimed. DOM interaction tests and the running HTTP
service were verified.
