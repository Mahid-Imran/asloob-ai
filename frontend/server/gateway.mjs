import { createServer } from 'node:http';
import { request as httpsRequest } from 'node:https';
import { pathToFileURL } from 'node:url';

const MAX_UPLOAD = 5 * 1024 * 1024; // Stay below Amplify's 6 MB invocation limit.
const METHODS = new Set(['GET', 'HEAD', 'POST', 'PUT', 'PATCH', 'DELETE', 'OPTIONS']);
const INPUT_HEADERS = ['accept', 'content-type', 'cookie', 'origin', 'referer', 'x-csrf-token'];
const OUTPUT_HEADERS = ['content-type', 'content-disposition', 'location', 'set-cookie', 'www-authenticate', 'retry-after'];

export function settings(env = process.env) {
  let target;
  try { target = new URL(env.ASLOOB_BACKEND_URL); } catch { throw new Error('The PC backend URL is not configured.'); }
  if (target.protocol !== 'https:' || !/^[a-z0-9]+(?:-[a-z0-9]+)*\.trycloudflare\.com$/.test(target.hostname)
      || target.username || target.password || target.search || target.hash || target.pathname !== '/'
      || (target.port && target.port !== '443')) throw new Error('The PC backend must use a private-configured HTTPS tunnel origin.');
  const token = env.ASLOOB_RELAY_TOKEN || '';
  if (!/^[A-Za-z0-9_-]{43,128}$/.test(token)) throw new Error('The private PC relay token is not configured.');
  return { origin: target.origin, token };
}

function fail(response, status, message) {
  if (response.writableEnded || response.destroyed) return;
  if (response.headersSent) { response.destroy(); return; }
  response.writeHead(status, { 'content-type': 'application/json', 'cache-control': 'no-store',
    'x-content-type-options': 'nosniff', 'referrer-policy': 'no-referrer' });
  response.end(JSON.stringify({ detail: message }));
}

export function createGateway({ environment = () => process.env, requestImpl = httpsRequest } = {}) {
  return createServer((request, response) => {
    let path;
    try {
      const raw = request.url || '';
      if (!raw.startsWith('/api/')) return fail(response, 404, 'Not found.');
      const parsed = new URL(raw, 'https://gateway.invalid');
      const decoded = decodeURIComponent(parsed.pathname);
      const normalized = new URL(decoded, 'https://gateway.invalid');
      if (parsed.origin !== 'https://gateway.invalid' || !decoded.startsWith('/api/')
          || decoded.includes('\\') || /[\x00-\x20]/.test(decoded)
          || normalized.origin !== 'https://gateway.invalid' || normalized.pathname !== decoded)
        return fail(response, 400, 'Invalid API path.');
      path = parsed.pathname + parsed.search;
    } catch { return fail(response, 400, 'Invalid API path.'); }
    if (!METHODS.has(request.method)) return fail(response, 405, 'Unsupported method.');
    const length = request.headers['content-length'];
    if (length && (!/^\d+$/.test(length) || Number(length) > MAX_UPLOAD))
      return fail(response, 413, 'The uploaded document is too large.');
    let config;
    try { config = settings(environment()); }
    catch { return fail(response, 503, 'The PC backend is not connected yet. Please try again later.'); }
    const headers = {};
    for (const name of INPUT_HEADERS) if (request.headers[name]) headers[name] = request.headers[name];
    headers['x-asloob-relay-token'] = config.token;
    headers['x-forwarded-proto'] = 'https';
    let upstream;
    try {
      upstream = requestImpl(new URL(path, config.origin), { method: request.method, headers }, (result) => {
        const forwarded = { 'cache-control': 'private, no-store', 'pragma': 'no-cache',
          'x-content-type-options': 'nosniff', 'referrer-policy': 'no-referrer' };
        for (const name of OUTPUT_HEADERS) if (result.headers[name]) forwarded[name] = result.headers[name];
        // Redirects go back to the browser; never follow them with the relay credential.
        response.writeHead(result.statusCode || 502, forwarded);
        result.on('error', () => response.destroy());
        result.pipe(response);
      });
    } catch { return fail(response, 502, 'Could not reach the PC backend.'); }
    upstream.setTimeout(45_000, () => { fail(response, 504, 'The PC backend response timed out.'); upstream.destroy(); });
    upstream.on('error', () => fail(response, 502, 'The PC backend is offline or unavailable.'));
    let bytes = 0;
    request.on('data', (chunk) => {
      bytes += chunk.length;
      if (bytes > MAX_UPLOAD) { fail(response, 413, 'The uploaded document is too large.'); request.unpipe(upstream); upstream.destroy(); }
    });
    request.on('aborted', () => upstream.destroy());
    response.on('close', () => { if (!response.writableFinished) upstream.destroy(); });
    request.pipe(upstream);
  });
}

// The Amplify adapter imports this entrypoint and supplies HOST/PORT.
if (process.env.AWS_LAMBDA_HTTP_ENDPOINT || (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href)) {
  createGateway().listen(Number(process.env.PORT || 3001), process.env.HOST || '127.0.0.1');
}
