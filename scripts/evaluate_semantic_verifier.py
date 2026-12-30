"""Compare E5-only and E5+NLI on a topic-separated diagnostic benchmark."""
import argparse
import hashlib
import json
import os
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
    parser.add_argument('--output', type=Path)
    parser.add_argument('--engine', choices=['torch', 'onnx'], default='torch')
    parser.add_argument('--threads', type=int, default=4)
    parser.add_argument('--reference', type=Path, help='Previous verifier report to compare fixed-threshold decisions')
    args = parser.parse_args()
    if args.output is None:
        filename = 'semantic_verifier_evaluation.json' if args.engine == 'torch' else 'semantic_verifier_onnx_evaluation.json'
        args.output = ROOT / 'output' / filename
    if args.reference and args.reference.resolve() == args.output.resolve():
        raise SystemExit('Use different reference and output paths to preserve comparison evidence.')
    pairs = load_pairs(args.dataset)
    baseline = json.loads(args.baseline.read_text(encoding='utf-8'))
    digest = hashlib.sha256(args.dataset.read_bytes()).hexdigest()
    if baseline.get('dataset_sha256') != digest:
        raise SystemExit('Baseline dataset differs. Run benchmark_semantic.py with this dataset first.')
    lookup = {r['id']: r for r in baseline['pairs']}
    if set(lookup) != {p['id'] for p in pairs}:
        raise SystemExit('Baseline pair IDs do not match.')
    os.environ['ASLOOB_VERIFIER_ENGINE'] = args.engine
    os.environ['ASLOOB_VERIFIER_THREADS'] = str(args.threads)
    if args.engine == 'torch':
        import torch
        torch.set_num_threads(args.threads)
    from src.semantic_verifier import score_pairs, get_runtime, MODEL_ID, MODEL_REVISION
    started = time.perf_counter()
    get_runtime()
    load_seconds = time.perf_counter() - started
    verifications = score_pairs([(p['query'], p['passage']) for p in pairs])
    rows = [dict(p, cosine=lookup[p['id']]['score'], verification=v) for p, v in zip(pairs, verifications)]
    result = dict(evaluate(rows, baseline['current_threshold']), dataset_sha256=digest,
                  model=MODEL_ID, revision=MODEL_REVISION, engine=args.engine, threads=args.threads, pair_count=len(pairs),
                  runtime_load_seconds=round(load_seconds, 2),
                  scoring_seconds=round(time.perf_counter() - started - load_seconds, 2),
                  elapsed_seconds=round(time.perf_counter() - started, 2),
                  limitations=['Small developer-authored diagnostic set; independent Urdu review required.',
                               'Calibration topics select the threshold; test topics do not select it.',
                               'Previously viewed test set is not a new independent final evaluation.',
                               'Not a million-vector retrieval benchmark or proof of SRS accuracy.'])
    if args.reference:
        reference = json.loads(args.reference.read_text(encoding='utf-8'))
        if (reference.get('dataset_sha256') != digest or reference.get('revision') != MODEL_REVISION
                or reference.get('model') != MODEL_ID):
            raise SystemExit('Reference model/dataset does not match this evaluation.')
        ref_rows = {p['id']: p for p in reference['pairs']}
        if set(ref_rows) != {p['id'] for p in pairs}:
            raise SystemExit('Reference pair IDs do not match.')
        fixed_threshold = reference['candidate_threshold']
        fixed_rows = [dict(p, score=p['verification']['score']
                          if p['verification']['score'] is not None and p['cosine'] >= baseline['current_threshold'] else -1)
                      for p in rows]
        changes = []
        for row in fixed_rows:
            ref_row = ref_rows[row['id']]
            old = (ref_row['verification']['score'] is not None
                   and ref_row['cosine'] >= baseline['current_threshold']
                   and ref_row['verification']['score'] >= fixed_threshold)
            if (row['score'] >= fixed_threshold) != old:
                changes.append(row['id'])
        result['reference_comparison'] = {'fixed_threshold': fixed_threshold, 'decision_changes': changes,
            'splits': {split: metrics([r for r in fixed_rows if r['split'] == split], fixed_threshold)
                       for split in ('calibration', 'test')}}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({k: result[k] for k in ['pair_count', 'engine', 'candidate_threshold', 'splits',
                                            'runtime_load_seconds', 'scoring_seconds', 'elapsed_seconds']}, indent=2))
    if 'reference_comparison' in result:
        print('Reference comparison:', json.dumps(result['reference_comparison'], indent=2))
    print('Report:', args.output)


if __name__ == '__main__':
    main()
