import test from 'node:test';
import assert from 'node:assert/strict';
import { createServer, request as httpRequest } from 'node:http';
import { once } from 'node:events';
import { createGateway, settings } from '../frontend/server/gateway.mjs';

const env = { ASLOOB_BACKEND_URL: 'https://demo-test.trycloudflare.com', ASLOOB_RELAY_TOKEN: 'fixture_'.repeat(8) };
async function listen(server) { server.listen(0, '127.0.0.1'); await once(server, 'listening'); return `http://127.0.0.1:${server.address().port}`; }
async function close(server) { server.closeAllConnections(); await new Promise((resolve) => server.close(resolve)); }

test('configuration rejects arbitrary hosts, URL credentials, query strings and missing tokens', () => {
  assert.equal(settings(env).origin, env.ASLOOB_BACKEND_URL);
  for (const url of ['http://demo.trycloudflare.com', 'https://example.com', 'https://127.0.0.1',
    'https://u:p@demo.trycloudflare.com', 'https://demo.trycloudflare.com/path', 'https://demo.trycloudflare.com?token=x']) {
    assert.throws(() => settings({ ...env, ASLOOB_BACKEND_URL: url }));
  }
  assert.throws(() => settings({ ...env, ASLOOB_RELAY_TOKEN: '' }));
});

test('unconfigured gateway returns a redacted 503 and does not connect upstream', async () => {
  const server = createGateway({ environment: () => ({}) });
  const origin = await listen(server);
  try { const response = await fetch(origin + '/api/live'); assert.equal(response.status, 503); assert.match(await response.text(), /not connected/); }
  finally { await close(server); }
});

test('only API paths are forwarded, with private cookie/CSRF transport and no cache', async () => {
  const calls=[];
  const backend=createServer((request,response)=>{
    calls.push({ url:request.url,headers:request.headers });
    response.writeHead(200, {'set-cookie':['__Host-asloob_session=test; Secure; HttpOnly; Path=/; SameSite=Lax', '__Host-asloob_csrf=test; Secure; HttpOnly; Path=/; SameSite=Strict'],
      'content-type':'application/json','x-asloob-relay-token':'must-not-be-returned'});
    response.end('{"ok":true}');
  });
  const backendOrigin=await listen(backend);
  const gateway=createGateway({ environment:()=>env, requestImpl:(url,options,callback)=> {
    assert.equal(url.origin,env.ASLOOB_BACKEND_URL);
    return httpRequest(new URL(url.pathname+url.search,backendOrigin),options,callback);
  }});
  const origin=await listen(gateway);
  try {
    const response=await fetch(origin+'/api/auth/me?check=1',{headers:{cookie:'session=test','x-csrf-token':'csrf',origin:'https://asloob-ai.amplify.app','x-asloob-relay-token':'attacker-value'}});
    assert.equal(response.status,200);
    assert.equal(calls[0].url,'/api/auth/me?check=1');
    assert.equal(calls[0].headers.cookie,'session=test');
    assert.equal(calls[0].headers['x-csrf-token'],'csrf');
    assert.equal(calls[0].headers['x-asloob-relay-token'],env.ASLOOB_RELAY_TOKEN);
    assert.equal(response.headers.getSetCookie().length,2);
    assert.equal(response.headers.get('cache-control'),'private, no-store');
    assert.equal(response.headers.get('x-asloob-relay-token'),null);
    const prior=calls.length;
    for (const path of ['/private-file','//other/api/test','/api/../private-file','/api/%2f..%2fprivate-file','/api/%5cprivate'])
      assert.ok([400,404].includes((await fetch(origin+path)).status));
    assert.equal(calls.length,prior);
  } finally { await close(gateway); await close(backend); }
});

test('binary uploads and downloads retain bytes and redirects are never followed', async () => {
  const bytes=Buffer.from([0,1,2,128,255]);
  let received;
  const backend=createServer(async(request,response)=>{
    if(request.url==='/api/redirect') { response.writeHead(302,{location:'https://outside.example/'}); response.end(); return; }
    const chunks=[]; for await (const chunk of request) chunks.push(chunk); received=Buffer.concat(chunks);
    response.writeHead(200,{'content-type':'application/octet-stream','content-disposition':'attachment; filename="updated.docx"'}); response.end(received);
  });
  const backendOrigin=await listen(backend);
  const gateway=createGateway({ environment:()=>env,requestImpl:(url,options,callback)=>httpRequest(new URL(url.pathname,backendOrigin),options,callback) });
  const origin=await listen(gateway);
  try {
    const response=await fetch(origin+'/api/upload',{method:'POST',body:bytes});
    assert.deepEqual(Buffer.from(await response.arrayBuffer()),bytes); assert.deepEqual(received,bytes);
    const redirect=await fetch(origin+'/api/redirect',{redirect:'manual'});
    assert.equal(redirect.status,302); assert.equal(redirect.headers.get('location'),'https://outside.example/');
  } finally { await close(gateway); await close(backend); }
});
