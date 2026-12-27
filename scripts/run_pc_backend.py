"""Run the single API worker behind the authenticated PC tunnel boundary."""
import argparse
import os
from pathlib import Path
import secrets
import sys
from urllib.parse import urlsplit

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def key_file(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        with path.open('x', encoding='utf-8') as output:
            output.write(secrets.token_urlsafe(48))
        if os.name != 'nt': path.chmod(0o600)
    return path.read_text(encoding='utf-8').strip()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--public-url', default='https://asloob-ai.amplify.app')
    parser.add_argument('--prepare-only', action='store_true')
    args = parser.parse_args()
    public = urlsplit(args.public_url)
    if (public.scheme != 'https' or not public.hostname or not public.hostname.endswith('.amplify.app')
            or public.path not in {'', '/'} or public.query or public.fragment or public.username or public.password):
        raise SystemExit('Use the exact HTTPS Amplify origin for this PC-demo launcher.')
    relay = ROOT / '.runtime/pc-relay.key'
    key_file(relay)
    if args.prepare_only:
        print('Private PC relay key prepared. No service has been exposed.')
        return
    load_dotenv(ROOT / '.env', override=False)
    os.environ['ASLOOB_ENV'] = 'production'
    os.environ['ASLOOB_PUBLIC_URL'] = args.public_url.rstrip('/')
    os.environ['ASLOOB_PC_RELAY_KEY_FILE'] = str(relay)
    if len(os.getenv('ASLOOB_AUTH_SECRET', '')) < 32:
        os.environ['ASLOOB_AUTH_SECRET'] = key_file(ROOT / '.runtime/public-auth.key')
    os.environ['QDRANT_URL'] = 'http://127.0.0.1:6333'
    print('Starting protected PC backend for', os.environ['ASLOOB_PUBLIC_URL'], flush=True)
    import uvicorn
    uvicorn.run('app:app', host='127.0.0.1', port=8000, access_log=False,
                proxy_headers=True, forwarded_allow_ips='127.0.0.1')


if __name__ == '__main__':
    main()
