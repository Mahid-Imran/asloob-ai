"""Download the pinned Urdu-capable NLI verifier; application requests stay offline."""
import argparse
import json
import os
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main():
    from src.semantic_verifier import MODEL_ID, MODEL_REVISION, DEFAULT_MODEL_PATH, verifier_engine
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directory', type=Path, default=DEFAULT_MODEL_PATH)
    parser.add_argument('--engine', choices=['torch', 'onnx'], default=verifier_engine())
    args = parser.parse_args()
    args.directory.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(args.directory).free < 3 * 1024**3:
        raise SystemExit('Verifier download requires at least 3 GiB free on its target drive.')
    os.environ.setdefault('HF_XET_CACHE', str(args.directory / '.cache/xet'))
    from huggingface_hub import snapshot_download
    weights = 'onnx/model.onnx' if args.engine == 'onnx' else 'model.safetensors'
    snapshot_download(MODEL_ID, revision=MODEL_REVISION, local_dir=args.directory,
                      allow_patterns=['config.json', weights, 'tokenizer.json',
                                      'tokenizer_config.json', 'special_tokens_map.json',
                                      'added_tokens.json', 'spm.model', 'README.md'], max_workers=2)
    (args.directory / 'asloob_verifier.json').write_text(json.dumps(
        {'model': MODEL_ID, 'revision': MODEL_REVISION}), encoding='utf-8')
    print('Verifier cached locally:', args.directory)


if __name__ == '__main__':
    main()
