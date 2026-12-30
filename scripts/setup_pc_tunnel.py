"""Install the checksum-pinned official tunnel binary without opening a tunnel."""
import hashlib
from pathlib import Path
import httpx

ROOT = Path(__file__).resolve().parents[1]
URL = 'https://github.com/cloudflare/cloudflared/releases/download/2026.12.2/cloudflared-windows-amd64.exe'
SHA = '6957105acaf646bd45a85f651057bde93738a7124dc41d6324f8abfe530a7264'
SIZE = 56006800


def main():
    target = ROOT / '.runtime/cloudflared-2026.12.2.exe'
    target.parent.mkdir(exist_ok=True)
    if target.exists():
        if hashlib.sha256(target.read_bytes()).hexdigest() != SHA:
            raise SystemExit('Existing tunnel binary checksum mismatch.')
        print('Official tunnel binary already verified.')
        return
    partial = target.with_suffix('.download')
    with httpx.Client(timeout=120, follow_redirects=True, trust_env=False) as client:
        with client.stream('GET', URL) as response:
            response.raise_for_status()
            with partial.open('wb') as output:
                count = 0
                for chunk in response.iter_bytes(1024**2):
                    count += len(chunk)
                    if count > SIZE: raise RuntimeError('Unexpected tunnel binary size.')
                    output.write(chunk)
    if partial.stat().st_size != SIZE or hashlib.sha256(partial.read_bytes()).hexdigest() != SHA:
        raise SystemExit('Tunnel binary verification failed; it was not activated.')
    partial.replace(target)
    print('Official Cloudflare tunnel binary verified. No tunnel was started.')


if __name__ == '__main__': main()
