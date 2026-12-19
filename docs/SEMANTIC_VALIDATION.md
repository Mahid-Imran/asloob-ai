# Semantic validation

Run from the project root:

```powershell
.runtime/python312/python.exe -m pytest tests/test_semantic_benchmark.py -q
.runtime/python312/python.exe -u scripts/benchmark_semantic.py
```

The benchmark contains 64 developer-authored Urdu sentence pairs: 20 paraphrases,
20 unrelated pairs, 20 hard negatives (negation, opposite claims and changed
direction), and four changed facts (number, date, entity and reversed roles).
The original 40 pairs are retained from the legacy evaluation script. Labels
describe meaning equivalence, not whether an author committed plagiarism.

Calibration and held-out test sets contain different topic groups. The runner
uses the application's cached E5 model with `query: ` and `passage: ` prefixes
and normalized embeddings. It selects a candidate threshold by calibration F1,
then reports both thresholds on held-out topics. False positives, false negatives,
precision, recall, F1 and category breakdowns are saved alongside all scores in
`output/semantic_benchmark.json`. The model revision and dataset SHA-256 identify
the evaluated artifacts. **The application's threshold is never changed.**

This is a small diagnostic benchmark, not a validated Urdu research dataset.
The legacy pairs previously influenced the current threshold, so its held-out
results are not an independent evaluation of that historical choice. New labels
also require independent Urdu review. Changing the benchmark or repeatedly
tuning against its test results requires a new unseen final evaluation set.

## Evaluate the live corpus separately

With the existing Qdrant instance ready and the configured backend set to Qdrant:

```powershell
.runtime/python312/python.exe -u scripts/benchmark_semantic.py --corpus
```

This reads the existing index and collects top-five matches for manual review;
it never inserts fixture sentences or modifies corpus data. The report records
the actual vector count, collection, model revision and search duration. A known
benchmark passage is not necessarily present in the production corpus, and a
query may legitimately match a different sentence. Therefore unlabeled corpus
results do not establish retrieval precision or recall.

Before applying a threshold, review errors and retrieved sources, create a
separate corpus-grounded set of known source IDs and paraphrases, annotate
retrieved distractors, and measure recall@k and false alarms on unseen topics.
If contradiction scores overlap paraphrase scores, threshold tuning alone is
insufficient; assess a second-stage verifier with its own independent benchmark.
Keep exact-only document similarity unchanged throughout this evaluation.

The older `evaluate_semantic_threshold.py` is a legacy calibration tool that
writes the application's threshold. Use the read-only benchmark for diagnostics.

## Initial diagnostic result — December 10, 2026

The cached `intfloat/multilingual-e5-small` model was run on all 64 pairs. At the
current threshold of 0.83, it accepted all 20 paraphrases and rejected all 20
unrelated pairs, but incorrectly accepted all 24 hard negatives. On the 32-pair
held-out topic split: TP=10, FP=12, FN=0, TN=10; precision=45.45%, recall=100%,
F1=62.5%. These figures apply only to this diagnostic dataset.

Calibration selected 0.88, but that candidate produced identical classifications
on both splits. It was **not applied**. Similar vocabulary and topic dominate
these contradiction/fact-change examples; increasing the threshold alone did
not resolve them. Next, evaluate a second-stage equivalence/contradiction
verifier and build an independently reviewed corpus-grounded retrieval set.

Qdrant was offline during this run. No million-vector retrieval quality claim
is made, and the existing corpus, vectors and application scoring were unchanged.
Full per-pair scores are in the local `output/semantic_benchmark.json` artifact.
