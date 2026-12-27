"""Open only the protected HTTP API through the verified temporary tunnel client."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import time
from urllib.parse import urlsplit

import httpx

ROOT=Path(__file__).resolve().parents[1]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--public-url',default='https://asloob-ai.amplify.app')
    parser.add_argument('--verify-public',action='store_true',help='Explicitly allow sending the private relay token to this Cloudflare tunnel for a live verification check.')
    args=parser.parse_args()
    origin=urlsplit(args.public_url)
    if origin.scheme!='https' or not origin.hostname or not origin.hostname.endswith('.amplify.app'):
        raise SystemExit('Use the deployed HTTPS Amplify origin.')
    executable=ROOT/'.runtime/cloudflared-2026.12.2.exe'
    expected='6957105acaf646bd45a85f651057bde93738a7124dc41d6324f8abfe530a7264'
    if not executable.is_file() or hashlib.sha256(executable.read_bytes()).hexdigest()!=expected:
        raise SystemExit('Run scripts/Setup-PCTunnel.ps1 to install the verified client.')
    key=(ROOT/'.runtime/pc-relay.key').read_text(encoding='utf-8').strip()
    headers={'Host':origin.hostname,'X-Asloob-Relay-Token':key}
    with httpx.Client(timeout=10,trust_env=False) as client:
        response=client.get('http://127.0.0.1:8000/api/live',headers=headers)
        if response.status_code!=200 or response.json().get('service')!='asloob':
            raise SystemExit('The protected PC backend is not ready.')
        if client.get('http://127.0.0.1:8000/api/live',headers={'Host':origin.hostname}).status_code!=404:
            raise SystemExit('Relay protection is not active. No public tunnel was started.')
    log=ROOT/'.runtime/pc-tunnel.log'
    with log.open('wb') as output:
        process=subprocess.Popen([str(executable),'tunnel','--no-autoupdate','--url','http://127.0.0.1:8000',
            '--http-host-header',origin.hostname,'--protocol','http2','--loglevel','info'],
            stdout=output,stderr=subprocess.STDOUT,cwd=ROOT,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
    for _ in range(90):
        if process.poll() is not None:
            raise SystemExit('The tunnel client exited. Inspect .runtime/pc-tunnel.log locally.')
        match=re.search(r'https://[a-z0-9-]+\.trycloudflare\.com',log.read_text(encoding='utf-8',errors='replace'))
        if match:
            url=match.group()
            break
        time.sleep(1)
    else:
        process.terminate()
        raise SystemExit('No tunnel address was assigned; the client was stopped.')
    metadata={'url':url,'pid':process.pid,'public_url':args.public_url.rstrip('/')}
    (ROOT/'.runtime/pc-tunnel.json').write_text(json.dumps(metadata,indent=2),encoding='utf-8')
    configuration=ROOT/'.runtime/amplify-pc.env'
    configuration.write_text('ASLOOB_BACKEND_URL='+url+'\nASLOOB_RELAY_TOKEN='+key+'\n',encoding='utf-8')
    if os.name!='nt': configuration.chmod(0o600)
    print('Protected PC tunnel:',url,flush=True)
    print('Private Amplify runtime settings saved to .runtime/amplify-pc.env. Do not share or commit this file.',flush=True)
    if not args.verify_public:
        print('Public authenticated verification was not requested. Review the generated settings before connecting Amplify.',flush=True)
        return
    with httpx.Client(timeout=15,trust_env=False) as client:
        for _ in range(30):
            try:
                response=client.get(url+'/api/live',headers={'X-Asloob-Relay-Token':key})
                if response.status_code==200:
                    assert client.get(url+'/api/live').status_code==404
                    assert client.get(url+'/docs',headers={'X-Asloob-Relay-Token':key}).status_code==404
                    print('Verified: authenticated API reachable; direct unauthenticated access and non-API paths denied.',flush=True)
                    return
            except httpx.HTTPError:
                pass
            time.sleep(2)
    print('Tunnel assigned but public verification is still pending; check the client log and backend.',flush=True)
    raise SystemExit(1)


if __name__=='__main__': main()
