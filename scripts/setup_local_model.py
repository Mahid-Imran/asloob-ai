"""Download checksum-pinned local assets. Never downloads or handles user documents."""
import hashlib
import os
from pathlib import Path
import secrets
import shutil
import time
import zipfile

import httpx

ROOT = Path(__file__).resolve().parents[1]
MODEL_NAME = 'Qwen3-4B-Instruct-2507-Q4_K_M.gguf'
REVISION = 'a06e946bb6b655725eafa393f4a9745d460374c9'
ASSETS = [
    (f'https://huggingface.co/unsloth/Qwen3-4B-Instruct-2507-GGUF/resolve/{REVISION}/{MODEL_NAME}',
     ROOT / 'data/generation' / MODEL_NAME, 2497281120,
     '3605803b982cb64aead44f6c1b2ae36e3acdb41d8e46c8a94c6533bc4c67e597'),
    ('https://github.com/ggml-org/llama.cpp/releases/download/b13368/llama-b13368-bin-win-cpu-x64.zip',
     ROOT / '.runtime/llama-b13368-bin-win-cpu-x64.zip', 27446602,
     '6ddc1b22f4d41c191097cb1474e6ccc64d76f006c2b178cb04c61e64cddc103f'),
]


def digest(path):
    hasher = hashlib.sha256()
    with path.open('rb') as source:
        for block in iter(lambda: source.read(4 * 1024**2), b''):
            hasher.update(block)
    return hasher.hexdigest()


def download(url, target, size, checksum):
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        if target.stat().st_size != size or digest(target) != checksum:
            raise RuntimeError(f'Checksum mismatch: {target.name}. Remove the damaged asset and rerun setup.')
        print(f'Verified {target.name}', flush=True)
        return
    partial = target.with_suffix(target.suffix + '.partial')
    for attempt in range(5):
        offset = partial.stat().st_size if partial.exists() else 0
        if shutil.disk_usage(target.parent).free < size - offset + 3 * 1024**3:
            raise RuntimeError('Need download space plus at least 3 GiB free on the project drive.')
        try:
            with httpx.Client(timeout=httpx.Timeout(120, connect=30), follow_redirects=True, trust_env=False) as client:
                with client.stream('GET', url, headers={'Range': f'bytes={offset}-'} if offset else {}) as response:
                    response.raise_for_status()
                    if offset and (response.status_code != 206 or not response.headers.get('content-range', '').startswith(f'bytes {offset}-')):
                        raise RuntimeError('Download server did not honor resume; partial file was preserved.')
                    printed = offset // (256 * 1024**2)
                    with partial.open('ab' if offset else 'wb') as output:
                        for block in response.iter_bytes(1024**2):
                            output.write(block)
                            offset += len(block)
                            if offset > size:
                                raise RuntimeError('Asset exceeds its expected size.')
                            if offset // (256 * 1024**2) > printed:
                                printed = offset // (256 * 1024**2)
                                print(f'{target.name}: {offset / size:.0%}', flush=True)
            break
        except httpx.HTTPError:
            if attempt == 4:
                raise RuntimeError('Asset download interrupted. Rerun setup to resume.') from None
            time.sleep(2)
    if partial.stat().st_size != size or digest(partial) != checksum:
        raise RuntimeError('Asset checksum mismatch. The downloaded asset was not activated.')
    partial.replace(target)
    print(f'Verified {target.name}', flush=True)


def main():
    if os.name != 'nt':
        raise SystemExit('This setup installs the Windows CPU runtime. See docs/PARAPHRASING.md for Linux.')
    for asset in ASSETS:
        download(*asset)
    runtime = ROOT / '.runtime/llama-b13368-cpu'
    runtime.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(ASSETS[1][1]) as archive:
        for name in archive.namelist():
            if not (runtime / name).resolve().is_relative_to(runtime.resolve()):
                raise RuntimeError('Unsafe runtime archive entry.')
        archive.extractall(runtime)
    key = ROOT / 'data/generation/local-llm.key'
    if not key.exists():
        key.write_text(secrets.token_urlsafe(48), encoding='utf-8')
    print('Local assets ready. Start scripts/Start-LocalModel.ps1. No hosted API key is required.')


if __name__ == '__main__':
    main()
