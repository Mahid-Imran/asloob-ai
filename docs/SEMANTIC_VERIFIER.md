# Semantic meaning verification

E5 retrieval scores measure similarity and can be high for contradictions and
changed facts. The optional second stage evaluates whether a retrieved source
and uploaded sentence support each other's meaning. Exact matching and the
exact-only main document percentage are unchanged.

## Model and decisions

The verifier uses
[`MoritzLaurer/mDeBERTa-v3-base-mnli-xnli`](https://huggingface.co/MoritzLaurer/mDeBERTa-v3-base-mnli-xnli),
revision `8adb042d524ecd5c26d3e3ba0e3fbcf7e2d0864c`. Its model card includes Urdu
and an MIT license. Its published NLI results are not Asloob accuracy results.

When enabled, the checker retrieves up to three E5 candidates for each sentence
not already classified as exact. Only candidates meeting the E5 threshold are
sent to the verifier. It evaluates both source-to-query and query-to-source
entailment; the smaller entailment score must meet the configured threshold.
The highest-cosine passing candidate is selected. This prevents a rejected first
candidate from hiding a passing lower-ranked candidate within the retrieved set.

If none passes, the sentence is not counted as an accepted semantic match. Its
best retrieved candidate and source remain available under **Review suggested**.
This means equivalence was not confirmed; it does not establish originality or
prove the absence of plagiarism. Changed claims may still involve reused text
and must remain available for human judgment.

Missing source text and text exceeding the model's 512-token pair limit require
review. Inputs are not silently truncated. Model failures propagate as failed
analysis; they never silently accept an E5 result. Functional tests use mocked
model outputs and do not establish language-model accuracy.

## Cache and evaluate

From the project root:

```powershell
.runtime/python312/python.exe scripts/cache_semantic_verifier.py
.runtime/python312/python.exe scripts/benchmark_semantic.py
.runtime/python312/python.exe scripts/evaluate_semantic_verifier.py
```

The cache tool downloads pinned safetensors and tokenizer assets into
`data/semantic/verifier_model` on the project's drive. No corpus vectors are
rebuilt. Model assets are excluded from Git. Application requests load cached
files only, with remote code disabled; downloading is an explicit setup step.

The evaluation checks the baseline dataset hash, selects a candidate NLI
threshold using calibration topics only, and reports E5-only versus hybrid
results on separate topics. Full output is saved locally to
`output/semantic_verifier_evaluation.json`. The benchmark is a small developer
diagnostic set that has already been inspected; it is not a fresh independent
final evaluation or a million-vector retrieval benchmark. Neither threshold is
automatically changed by the evaluator.

## Optional application configuration

The feature defaults to off pending evaluation of quality and CPU latency.
After caching and reviewing the results, set these in the private `.env`:

```dotenv
ASLOOB_SEMANTIC_VERIFIER=nli
ASLOOB_VERIFIER_THRESHOLD=0.88
```

The value 0.88 comes from the diagnostic calibration split, not a validated Urdu
accuracy guarantee. Use the reviewed calibration result for an experiment, then validate
on new independently labeled documents before production promotion. Restart
the application after configuration changes. `off` retains the existing E5-only
workflow and its documented limitations. Invalid settings fail explicitly.

Compose mounts the existing `data/semantic` directory read-only and uses
`/app/data/semantic/verifier_model`; local Python may use
`ASLOOB_VERIFIER_MODEL_PATH` for a different cache directory. The verifier needs
additional RAM and CPU time. Pair benchmark timing is not end-to-end PDF latency;
measure retrieval, extraction, queueing and verification together for the SRS
500-word/30-second target. Reverting the mode to `off` restores the prior
workflow without altering Qdrant or saved report data.

## Initial comparison — December 20, 2026

The calibration-only threshold selection chose 0.88. On its 32 calibration
pairs, the verifier produced TP=9, FP=0, FN=1, TN=22. On the 32 separate-topic
test pairs, E5 alone produced TP=10, FP=12, FN=0, TN=10. The hybrid produced
TP=8, FP=0, FN=2, TN=22: diagnostic accuracy 93.75%, precision 100%, recall 80%
and F1 88.89%. This reduces observed false matches at the cost of missed
paraphrases. The test set had already been inspected during earlier work, and
the labels need independent review; this is not the formal SRS evaluation.

Scoring all 64 pairs took 379.34 seconds including verifier initialization on
the Windows CPU workstation while other project services were active. It does
not satisfy or establish the SRS 500-word/30-second target. The feature remains
off by default. Before enabling it for normal use, benchmark an optimized
inference path and independently labeled corpus-grounded documents. Cached
evaluation output is not committed because it contains generated runtime data;
the fixture, runner and pinned revision make the comparison reproducible.
