"""Optional bidirectional NLI verification after E5 candidate retrieval.

Entailment is directional: requiring it in both directions reduces acceptance
of related sentences that do not make equivalent claims. Model scores remain
diagnostic evidence, never probabilities of plagiarism.
"""
import json
import math
import os
from pathlib import Path
import threading
import time

MODEL_ID = 'MoritzLaurer/mDeBERTa-v3-base-mnli-xnli'
MODEL_REVISION = '8adb042d524ecd5c26d3e3ba0e3fbcf7e2d0864c'
DEFAULT_MODEL_PATH = Path(__file__).resolve().parents[1] / 'data/semantic/verifier_model'
_runtime = None
_lock = threading.Lock()


def model_path():
    return Path(os.getenv('ASLOOB_VERIFIER_MODEL_PATH', str(DEFAULT_MODEL_PATH)))


def verifier_mode():
    mode = os.getenv('ASLOOB_SEMANTIC_VERIFIER', 'off').strip().lower()
    if mode not in {'off', 'nli'}:
        raise ValueError('ASLOOB_SEMANTIC_VERIFIER must be off or nli.')
    return mode


def verifier_threshold():
    value = float(os.getenv('ASLOOB_VERIFIER_THRESHOLD', '0.88'))
    if not math.isfinite(value) or not 0 <= value <= 1:
        raise ValueError('ASLOOB_VERIFIER_THRESHOLD must be between 0 and 1.')
    return value


def verifier_status():
    mode = verifier_mode()
    result = {'mode': mode, 'ready': True}
    if mode == 'nli':
        validate_model_files()
        result.update(model=MODEL_ID, revision=MODEL_REVISION, threshold=verifier_threshold())
    return result


def candidate_limit():
    return 3 if verifier_mode() == 'nli' else 1


def verify_search_report(report, queries, cosine_threshold):
    """Keep candidates passing both stages; preserve rejected evidence for review."""
    if verifier_mode() == 'off':
        return report
    started = time.perf_counter()
    threshold = verifier_threshold()
    if len(report['reports']) != len(queries):
        raise RuntimeError('Semantic response count does not match submitted queries.')
    eligible, locations = [], []
    reviewed = []
    for index, (query, entry) in enumerate(zip(queries, report['reports'])):
        candidates = []
        for match in entry['results']:
            score = float(match['similarity_score'])
            if not math.isfinite(score):
                raise ValueError('Semantic candidate score must be finite.')
            if score < cosine_threshold:
                continue
            candidate = dict(match)
            candidate['verification'] = {'status': 'needs_review', 'reason': 'missing_source_text', 'score': None}
            candidates.append(candidate)
            if str(match.get('text') or '').strip():
                locations.append((index, len(candidates) - 1))
                eligible.append((query, match['text']))
        reviewed.append(candidates)
    verification = score_pairs(eligible)
    if len(verification) != len(locations):
        raise RuntimeError('Verifier result count does not match candidate count.')
    for (index, position), evidence in zip(locations, verification):
        reviewed[index][position]['verification'] = evidence
    reports = []
    for entry, candidates in zip(report['reports'], reviewed):
        accepted = []
        for candidate in candidates:
            evidence = candidate['verification']
            score = evidence.get('score')
            if score is not None and not math.isfinite(score):
                raise ValueError('Verifier score must be finite.')
            if evidence['status'] == 'scored' and score is not None and score >= threshold:
                accepted.append(candidate)
        accepted.sort(key=lambda c: float(c['similarity_score']), reverse=True)
        review = None
        if candidates and not accepted:
            best = max(candidates, key=lambda c: float(c['similarity_score']))
            review = {'status': 'needs_review', 'reason': 'meaning_not_confirmed',
                      'candidate_text': best.get('text'), 'source_url': best.get('source_url'),
                      'cosine_score': best['similarity_score'], 'verification': best['verification']}
        reports.append(dict(entry, results=accepted, verification_review=review))
    return dict(report, reports=reports, verifier={'mode': 'nli', 'model': MODEL_ID,
                'revision': MODEL_REVISION, 'threshold': threshold, 'candidate_limit': candidate_limit(),
                'scored_candidates': len(eligible), 'elapsed_seconds': round(time.perf_counter() - started, 4)})


def validate_model_files():
    directory = model_path()
    required = ('config.json', 'model.safetensors', 'tokenizer.json', 'asloob_verifier.json')
    if not all((directory / name).is_file() for name in required):
        raise RuntimeError('Semantic verifier is not cached. Run scripts/cache_semantic_verifier.py first.')
    metadata = json.loads((directory / 'asloob_verifier.json').read_text(encoding='utf-8'))
    if metadata != {'model': MODEL_ID, 'revision': MODEL_REVISION}:
        raise RuntimeError('Semantic verifier model revision does not match the configured implementation.')
    return directory


def get_runtime():
    global _runtime
    with _lock:
        if _runtime is None:
            from transformers import AutoTokenizer, AutoModelForSequenceClassification
            directory = validate_model_files()
            tokenizer = AutoTokenizer.from_pretrained(directory, local_files_only=True, trust_remote_code=False)
            model = AutoModelForSequenceClassification.from_pretrained(
                directory, local_files_only=True, use_safetensors=True, trust_remote_code=False).eval()
            labels = {str(name).lower(): int(index) for index, name in model.config.id2label.items()}
            if set(labels) != {'entailment', 'neutral', 'contradiction'}:
                raise RuntimeError('Verifier label mapping is incompatible.')
            _runtime = tokenizer, model, labels
    return _runtime


def score_pairs(pairs, batch_size=4):
    """Score (query, source) pairs with no silent truncation or network access."""
    if not pairs:
        return []
    import torch
    tokenizer, model, labels = get_runtime()
    if batch_size < 1:
        raise ValueError('Verifier batch size must be positive.')
    results = []
    for start in range(0, len(pairs), batch_size):
        chunk = pairs[start:start + batch_size]
        for query, source in chunk:
            if not isinstance(query, str) or not isinstance(source, str) or not query.strip() or not source.strip():
                raise ValueError('Verifier requires nonempty query and source text.')
        directions = [(a, b) for a, b in chunk] + [(b, a) for a, b in chunk]
        encoded = tokenizer([p[0] for p in directions], [p[1] for p in directions],
                            padding=True, truncation=False, return_tensors='pt')
        # Long sentences are left for review rather than scored on partial text.
        if encoded['input_ids'].shape[1] > min(tokenizer.model_max_length, 512):
            if len(chunk) > 1:
                for pair in chunk:
                    results.extend(score_pairs([pair], batch_size=1))
            else:
                results.append({'status': 'needs_review', 'reason': 'input_too_long', 'score': None})
            continue
        with torch.inference_mode():
            probabilities = model(**encoded).logits.softmax(dim=-1).cpu().tolist()
        for index in range(len(chunk)):
            forward, reverse = probabilities[index], probabilities[index + len(chunk)]
            if not all(math.isfinite(p) for p in forward + reverse):
                raise RuntimeError('Verifier returned non-finite probabilities.')
            results.append({'status': 'scored', 'score': min(forward[labels['entailment']], reverse[labels['entailment']]),
                            'forward_entailment': forward[labels['entailment']],
                            'reverse_entailment': reverse[labels['entailment']],
                            'contradiction_score': max(forward[labels['contradiction']], reverse[labels['contradiction']]),
                            'model': MODEL_ID, 'revision': MODEL_REVISION})
    return results
