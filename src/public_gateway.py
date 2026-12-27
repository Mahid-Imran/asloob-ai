"""Opt-in token boundary for the PC backend; no public database or model ports."""
import hmac
import os
from pathlib import Path
import re
from urllib.parse import urlsplit


class PCRelayMiddleware:
    def __init__(self, app):
        self.app = app
        keyfile = os.getenv('ASLOOB_PC_RELAY_KEY_FILE', '').strip()
        self.key = None
        if keyfile:
            origin = urlsplit(os.getenv('ASLOOB_PUBLIC_URL', ''))
            if os.getenv('ASLOOB_ENV') != 'production' or origin.scheme != 'https' or not origin.hostname:
                raise RuntimeError('PC relay requires production mode and an HTTPS public origin.')
            try:
                key = Path(keyfile).read_text(encoding='utf-8').strip()
            except OSError:
                raise RuntimeError('The private PC relay key file is unavailable.') from None
            if not re.fullmatch(r'[A-Za-z0-9_-]{43,128}', key):
                raise RuntimeError('The private PC relay key is invalid.')
            self.key = key.encode('ascii')

    async def __call__(self, scope, receive, send):
        if self.key is not None and scope['type'] in {'http', 'websocket'}:
            values = [value for name, value in scope.get('headers', []) if name.lower() == b'x-asloob-relay-token']
            allowed = (scope.get('path', '').startswith('/api/') and len(values) == 1
                       and hmac.compare_digest(values[0], self.key))
            if not allowed:
                if scope['type'] == 'websocket':
                    await send({'type': 'websocket.close', 'code': 1008})
                else:
                    await send({'type': 'http.response.start', 'status': 404,
                                'headers': [(b'content-type', b'application/json'), (b'cache-control', b'no-store')]})
                    await send({'type': 'http.response.body', 'body': b'{"detail":"Not found."}'})
                return
            scope = {**scope, 'headers': [(name, value) for name, value in scope.get('headers', [])
                                          if name.lower() != b'x-asloob-relay-token']}
        await self.app(scope, receive, send)
