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
_runtime_key = None
_lock = threading.Lock()


def model_path():
    return Path(os.getenv('ASLOOB_VERIFIER_MODEL_PATH', str(DEFAULT_MODEL_PATH)))


def verifier_mode():
    mode = os.getenv('ASLOOB_SEMANTIC_VERIFIER', 'off').strip().lower()
    if mode not in {'off', 'nli'}:
        raise ValueError('ASLOOB_SEMANTIC_VERIFIER must be off or nli.')
    return mode


def verifier_engine():
    engine = os.getenv('ASLOOB_VERIFIER_ENGINE', 'onnx').strip().lower()
    if engine not in {'torch', 'onnx'}:
        raise ValueError('ASLOOB_VERIFIER_ENGINE must be torch or onnx.')
    return engine


def verifier_threads():
    count = int(os.getenv('ASLOOB_VERIFIER_THREADS', '4'))
    if not 1 <= count <= 16:
        raise ValueError('ASLOOB_VERIFIER_THREADS must be between 1 and 16.')
    return count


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
        result.update(model=MODEL_ID, revision=MODEL_REVISION, threshold=verifier_threshold(), engine=verifier_engine())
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
    reviewed = []
    for entry in report['reports']:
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
        candidates.sort(key=lambda c: float(c['similarity_score']), reverse=True)
        reviewed.append(candidates)

    # Work down the ranks only for queries that still lack an accepted match.
    # The cache exists for this request only; text is never retained globally.
    cache, accepted_by_query = {}, {}
    scored_count = cache_hits = 0
    for rank in range(max((len(c) for c in reviewed), default=0)):
        locations, pending = [], {}
        for index, candidates in enumerate(reviewed):
            if index in accepted_by_query or rank >= len(candidates):
                continue
            candidate = candidates[rank]
            source = candidate.get('text')
            if not isinstance(source, str) or not source.strip():
                continue
            key = (queries[index], source)
            locations.append((index, candidate, key))
            if key in cache or key in pending:
                cache_hits += 1
            else:
                pending[key] = None
        if pending:
            verification = score_pairs(list(pending))
            if len(verification) != len(pending):
                raise RuntimeError('Verifier result count does not match candidate count.')
            cache.update(zip(pending, verification))
            scored_count += len(pending)
        for index, candidate, key in locations:
            evidence = cache[key]
            candidate['verification'] = evidence
            score = evidence.get('score')
            if score is not None and not math.isfinite(score):
                raise ValueError('Verifier score must be finite.')
            if evidence['status'] == 'scored' and score is not None and score >= threshold:
                accepted_by_query[index] = candidate
    reports = []
    for index, (entry, candidates) in enumerate(zip(report['reports'], reviewed)):
        accepted = [accepted_by_query[index]] if index in accepted_by_query else []
        review = None
        if candidates and not accepted:
            best = max(candidates, key=lambda c: float(c['similarity_score']))
            review = {'status': 'needs_review', 'reason': 'meaning_not_confirmed',
                      'candidate_text': best.get('text'), 'source_url': best.get('source_url'),
                      'cosine_score': best['similarity_score'], 'verification': best['verification']}
        reports.append(dict(entry, results=accepted, verification_review=review))
    return dict(report, reports=reports, verifier={'mode': 'nli', 'model': MODEL_ID,
                'revision': MODEL_REVISION, 'engine': verifier_engine(), 'threshold': threshold, 'candidate_limit': candidate_limit(),
                'scored_candidates': scored_count, 'reused_scores': cache_hits,
                'elapsed_seconds': round(time.perf_counter() - started, 4)})


def validate_model_files():
    directory = model_path()
    engine = verifier_engine()
    weights = 'onnx/model.onnx' if engine == 'onnx' else 'model.safetensors'
    required = ('config.json', weights, 'tokenizer.json', 'asloob_verifier.json')
    if not all((directory / name).is_file() for name in required):
        raise RuntimeError('Semantic verifier is not cached. Run scripts/cache_semantic_verifier.py first.')
    metadata = json.loads((directory / 'asloob_verifier.json').read_text(encoding='utf-8'))
    if metadata != {'model': MODEL_ID, 'revision': MODEL_REVISION}:
        raise RuntimeError('Semantic verifier model revision does not match the configured implementation.')
    if engine == 'onnx':
        import importlib.util
        if importlib.util.find_spec('onnxruntime') is None:
            raise RuntimeError('ONNX Runtime is not installed. Install the project requirements first.')
        verifier_threads()
    return directory


def get_runtime():
    global _runtime, _runtime_key
    engine = verifier_engine()
    key = (str(model_path().resolve()), engine, verifier_threads() if engine == 'onnx' else None)
    with _lock:
        if _runtime is None or _runtime_key != key:
            from transformers import AutoTokenizer
            directory = validate_model_files()
            tokenizer = AutoTokenizer.from_pretrained(directory, local_files_only=True, trust_remote_code=False)
            config = json.loads((directory / 'config.json').read_text(encoding='utf-8'))
            labels = {str(name).lower(): int(index) for index, name in config['id2label'].items()}
            if set(labels) != {'entailment', 'neutral', 'contradiction'}:
                raise RuntimeError('Verifier label mapping is incompatible.')
            if engine == 'onnx':
                import onnxruntime as ort
                options = ort.SessionOptions()
                options.intra_op_num_threads = verifier_threads()
                options.inter_op_num_threads = 1
                options.add_session_config_entry('session.intra_op.allow_spinning', '0')
                model = ort.InferenceSession(str(directory / 'onnx/model.onnx'),
                                            sess_options=options, providers=['CPUExecutionProvider'])
            else:
                from transformers import AutoModelForSequenceClassification
                model = AutoModelForSequenceClassification.from_pretrained(
                    directory, local_files_only=True, use_safetensors=True, trust_remote_code=False).eval()
            _runtime = tokenizer, model, labels
            _runtime_key = key
    return _runtime


def score_pairs(pairs, batch_size=4):
    """Score (query, source) pairs with no silent truncation or network access."""
    if not pairs:
        return []
    engine = verifier_engine()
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
                            padding=True, truncation=False, return_tensors='np' if engine == 'onnx' else 'pt')
        # Long sentences are left for review rather than scored on partial text.
        if encoded['input_ids'].shape[1] > min(tokenizer.model_max_length, 512):
            if len(chunk) > 1:
                for pair in chunk:
                    results.extend(score_pairs([pair], batch_size=1))
            else:
                results.append({'status': 'needs_review', 'reason': 'input_too_long', 'score': None})
            continue
        if engine == 'onnx':
            import numpy as np
            feeds = {}
            for input_info in model.get_inputs():
                if input_info.name not in encoded or input_info.type != 'tensor(int64)':
                    raise RuntimeError('ONNX verifier input signature is incompatible.')
                feeds[input_info.name] = np.asarray(encoded[input_info.name], dtype=np.int64)
            logits = np.asarray(model.run(['logits'], feeds)[0], dtype=np.float64)
            if logits.shape != (len(directions), 3) or not np.isfinite(logits).all():
                raise RuntimeError('ONNX verifier returned invalid logits.')
            probabilities = np.exp(logits - logits.max(axis=1, keepdims=True))
            probabilities = (probabilities / probabilities.sum(axis=1, keepdims=True)).tolist()
        else:
            import torch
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
                            'model': MODEL_ID, 'revision': MODEL_REVISION, 'engine': engine})
    return results
