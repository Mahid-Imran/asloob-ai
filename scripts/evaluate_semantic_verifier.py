"""Compare E5-only and E5+NLI on a topic-separated diagnostic benchmark."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.benchmark_semantic import load_pairs, metrics


def evaluate(rows, cosine_threshold):
    scored = [dict(r, score=r['verification']['score']
                   if r['verification']['score'] is not None and r['cosine'] >= cosine_threshold else -1)
              for r in rows]
    calibration = [r for r in scored if r['split'] == 'calibration']
    candidate = max([i / 100 for i in range(5, 96)],
                    key=lambda t: (metrics(calibration, t)['f1'], -metrics(calibration, t)['fp'], t))
    result = {'candidate_threshold': candidate, 'threshold_applied': False, 'splits': {}}
    for split in ('calibration', 'test'):
        selected = [r for r in scored if r['split'] == split]
        baseline = [dict(r, score=r['cosine']) for r in selected]
        result['splits'][split] = {'e5_only': metrics(baseline, cosine_threshold),
                                  'e5_plus_verifier': metrics(selected, candidate)}
    result['pairs'] = scored
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dataset', type=Path, default=ROOT / 'tests/fixtures/semantic_benchmark.json')
    parser.add_argument('--baseline', type=Path, default=ROOT / 'output/semantic_benchmark.json')
    parser.add_argument('--output', type=Path, default=ROOT / 'output/semantic_verifier_evaluation.json')
    args = parser.parse_args()
    pairs = load_pairs(args.dataset)
    baseline = json.loads(args.baseline.read_text(encoding='utf-8'))
    digest = hashlib.sha256(args.dataset.read_bytes()).hexdigest()
    if baseline.get('dataset_sha256') != digest:
        raise SystemExit('Baseline dataset differs. Run benchmark_semantic.py with this dataset first.')
    lookup = {r['id']: r for r in baseline['pairs']}
    if set(lookup) != {p['id'] for p in pairs}:
        raise SystemExit('Baseline pair IDs do not match.')
    import torch
    torch.set_num_threads(4)
    from src.semantic_verifier import score_pairs, MODEL_ID, MODEL_REVISION
    started = time.perf_counter()
    verifications = score_pairs([(p['query'], p['passage']) for p in pairs])
    rows = [dict(p, cosine=lookup[p['id']]['score'], verification=v) for p, v in zip(pairs, verifications)]
    result = dict(evaluate(rows, baseline['current_threshold']), dataset_sha256=digest,
                  model=MODEL_ID, revision=MODEL_REVISION, pair_count=len(pairs),
                  elapsed_seconds=round(time.perf_counter() - started, 2),
                  limitations=['Small developer-authored diagnostic set; independent Urdu review required.',
                               'Calibration topics select the threshold; test topics do not select it.',
                               'Previously viewed test set is not a new independent final evaluation.',
                               'Not a million-vector retrieval benchmark or proof of SRS accuracy.'])
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({k: result[k] for k in ['pair_count', 'candidate_threshold', 'splits', 'elapsed_seconds']}, indent=2))
    print('Report:', args.output)


if __name__ == '__main__':
    main()
