"""Exercise the real local model on public Urdu fixtures; no cloud calls or user files."""
import argparse
import json
from pathlib import Path
import sys
import time

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src import local_generation as generation


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live', action='store_true', help='Run real local CPU inference')
    args = parser.parse_args()
    if not args.live:
        parser.error('Pass --live to run the local model benchmark.')
    load_dotenv(ROOT / '.env')
    generation.ensure_ready()
    cases = json.loads((ROOT / 'tests/fixtures/urdu_paraphrasing_review.json').read_text(encoding='utf-8'))
    evidence = {'provider': generation.PROVIDER, 'model': generation.MODEL,
                'revision': generation.MODEL_REVISION, 'cases': []}
    for case in cases:
        started = time.perf_counter()
        result = generation.generate(case['text'], [], 2, case['protected_terms'])
        elapsed = round(time.perf_counter() - started, 2)
        distinct = [text for text in result['alternatives'] if text.strip() != case['text'].strip()]
        assert distinct, f"No distinct output for {case['id']}"
        assert all(all(term in text for term in case['protected_terms']) for text in distinct), 'Protected term lost'
        evidence['cases'].append({'fixture': case, 'result': result, 'elapsed_seconds': elapsed})
        print(f"{case['id']}: {len(distinct)} alternatives, {elapsed}s", flush=True)
    sentences = [
        {'sentence_id': 0, 'text': 'یہ بات جو ہے وہ اس بات کی وجہ سے ہے کہ یہ بات بہت زیادہ اہم اہم ہے۔',
         'similarity_classification': 'original'},
        {'sentence_id': 1, 'text': 'لاہور پاکستان کا ایک تاریخی شہر ہے۔', 'similarity_classification': 'original'},
    ]
    started = time.perf_counter()
    evidence['inspection'] = {'input': sentences, 'recommendations': generation.inspect_sentences(sentences),
                              'elapsed_seconds': round(time.perf_counter() - started, 2)}
    output = ROOT / 'output/local_model_benchmark.json'
    output.parent.mkdir(exist_ok=True)
    output.write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding='utf-8')
    assert any(item['sentence_id'] == 0 for item in evidence['inspection']['recommendations']), 'Awkward fixture was not recommended'
    print('Local generation and inspection checks passed. Evidence:', output, flush=True)
    print('This is a functional fixture check, not an independent Urdu accuracy evaluation.', flush=True)


if __name__ == '__main__':
    main()
