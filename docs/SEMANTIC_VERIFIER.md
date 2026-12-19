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
Candidates are checked in descending cosine order, stopping at the first passing
candidate. Identical query/source text pairs reuse one score within the current
request only; no document-text cache survives across analyses or users.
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
.runtime/python312/python.exe scripts/cache_semantic_verifier.py --engine onnx
.runtime/python312/python.exe scripts/benchmark_semantic.py
.runtime/python312/python.exe scripts/evaluate_semantic_verifier.py --engine onnx
```

The cache tool downloads the pinned full-precision ONNX model and tokenizer into
`data/semantic/verifier_model` on the project's drive. No corpus vectors are
rebuilt. Model assets are excluded from Git. Application requests load cached
files only, with remote code disabled; downloading is an explicit setup step.
Use `--engine torch` to cache the original safetensors runtime for comparison.
The selected engine never silently falls back to another runtime. ONNX uses the
CPU execution provider with four intra-operation threads by default and disables
idle thread spinning to reduce contention with other project services.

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
ASLOOB_VERIFIER_ENGINE=onnx
ASLOOB_VERIFIER_THREADS=4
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

The engine defaults to `onnx`; `torch` remains available for controlled comparisons.
Thread count must be between 1 and 16. `requirements.txt` includes the tested CPU
ONNX Runtime version. Install updated requirements and cache the selected engine
before enabling the feature. The source template keeps the feature off; the
development workstation may explicitly enable it for integration experiments.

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

## Optimized inference comparison

The publisher's quantized ONNX export was evaluated and rejected because it
substantially degraded the diagnostic classifications. The application only
supports the full-precision ONNX export from the same pinned model revision.

The integrated full-precision ONNX runner processed all 64 pairs in 45.48 seconds:
28.31 seconds for cold runtime loading and 17.17 seconds for scoring. At the
original fixed 0.88 threshold, **none of the 64 accept/reject decisions changed**
relative to the recorded PyTorch report. The separate-topic diagnostic test
remained TP=8, FP=0, FN=2, TN=22. This is an observed improvement over the earlier
379.34-second run, not a controlled hardware comparison or new independent
accuracy evaluation. Different system load and cold imports affect timing.

Reproduce a fixed-threshold comparison without overwriting the reference:

```powershell
.runtime/python312/python.exe scripts/evaluate_semantic_verifier.py --engine onnx --reference output/semantic_verifier_evaluation.json
```

ONNX output defaults to `output/semantic_verifier_onnx_evaluation.json`; the
original PyTorch output keeps its previous filename. Reports separate runtime
loading and scoring time and list any fixed-threshold decision changes.

The first authenticated 469-word PDF integration run with the full Qdrant corpus
completed in 64.07 seconds including submission and polling. It scored 45 unique
candidates in 32.7935 seconds including verifier loading. Main exact similarity
remained 29%; accepted semantic coverage was reported separately as 27.72%.
This cold run **did not meet the 30-second SRS target**. It also passed account
verification, source collection checks, private-report isolation, usage accounting,
password reset and session revocation. Existing saved reports are not rescored.

The second run on the same PDF with the server's models already loaded completed
in **28.53 seconds**, including submission and polling. Verification scored the
same 45 unique candidates in 21.1642 seconds and produced the same percentages.
This one warm sample falls below 30 seconds; it does not establish the target
across representative documents, concurrent users or cold starts. The local
development `.env` enabled `nli` with the `onnx` engine for these tests. Source
defaults keep NLI off until a deployment explicitly enables it.
