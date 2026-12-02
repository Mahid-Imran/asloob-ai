// Test actual workspace routing, private-data guards, and exact-only report rendering.
const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const path = require('node:path');
const elements = new Map();
function element(id) {
  if (!elements.has(id)) elements.set(id, {
    innerHTML: '', textContent: '', disabled: false, hidden: false, value: '', files: [], className: '',
    classList: { add() {}, remove() {}, toggle() {} },
    setAttribute() {}, removeAttribute() {},
    addEventListener(type, fn) { this[type] = fn; }, querySelectorAll() { return []; }, click() {},
  });
  return elements.get(id);
}
const job = {
  id: 'one', file_name: 'Urdu.pdf', status: 'completed', created_at: '2026-12-01T10:00:00Z',
  summary: { total_sentences: 3, exact_sentences: 1, semantic_sentences: 1, original_sentences: 1, overall_plagiarism_percentage: 66.7, exact_plagiarism_percentage: 33.3, semantic_plagiarism_percentage: 33.4, original_percentage: 33.3, semantic_threshold_percentage: 83 },
};
const report = {
  ...job,
  report: { summary: job.summary, exact_database_collection: 'asloob_exact_full', exact_database_points: 45579828, semantic_database_vectors: 100000, exact_matches: [{ page_number: 1, uploaded_sentence: '<script>bad</script>', matched_text: 'Example', sources: [{ url: 'javascript:alert(1)' }] }], semantic_matches: [], original: [] },
};
const verifiedUser = { id: 1, name: 'Writer', email: 'writer@example.com', email_verified: true, plan_id: 'free' };
const billing = { plan: { id: 'free', name: 'Free', monthly_documents: 5, max_file_mb: 25 }, usage: { used: 1, limit: 5, remaining: 4, period_end: '2027-01-01T00:00:00Z' } };
const requests = [], delegatedPages = [];
let offline = false, posted = false;
const site = {
  user: { ...verifiedUser },
  csrfToken: 'test-csrf',
  async bootstrap() { return this.user; },
  async refreshUser() { return this.user; },
  async render(page, params) { delegatedPages.push({ page, params }); element('app').innerHTML = `Public/account page: ${page}`; },
  async request(url, options = {}) {
    const headers = new Headers(options.headers || {});
    if (!['GET', 'HEAD', 'OPTIONS'].includes((options.method || 'GET').toUpperCase())) headers.set('X-CSRF-Token', this.csrfToken);
    const response = await mockFetch(url, { ...options, headers, credentials: 'same-origin' });
    const data = await response.json();
    if (!response.ok) { const error = new Error(data.detail); error.status = response.status; throw error; }
    return data;
  },
};
async function mockFetch(url, options = {}) {
  requests.push({ url, options });
  if (offline) throw Error('Offline');
  let data;
  if (url === '/api/analyses') {
    assert.equal(options.method, 'POST');
    assert.equal(options.headers.get('X-CSRF-Token'), 'test-csrf');
    assert.equal(options.credentials, 'same-origin');
    posted = true; data = { id: 'two', status: 'queued' };
  } else if (url === '/api/health') data = { ok: true, exact_database: { ok: true, points: 45579828 }, semantic_database: { ok: true, vector_count: 100000 } };
  else if (url === '/api/reports') data = { reports: [job] };
  else if (url === '/api/billing') data = billing;
  else if (url.startsWith('/api/reports/')) data = report;
  else throw new Error(`Unexpected API URL: ${url}`);
  return { ok: true, status: 200, json: async () => data };
}
const context = vm.createContext({
  document: { body: element('body'), getElementById: element, querySelectorAll: () => [], createElement: () => element('download') },
  location: { hash: '#dashboard' }, window: { AsloobSite: site, addEventListener() {}, confirm: () => true },
  fetch: mockFetch, console, URL, URLSearchParams, Headers, Blob, FormData: class { append() {} }, AbortSignal,
  setTimeout: () => 0, clearTimeout() {}, setInterval() {},
});
vm.runInContext(fs.readFileSync(path.join(__dirname, '../web/workspace.js'), 'utf8'), context);
const run = source => vm.runInContext(source, context);

(async () => {
  // Let the real startup bootstrap finish before explicitly changing routes.
  await new Promise(setImmediate);
  await run('refreshReports()'); await run('refreshHealth()'); await run('refreshBilling()');
  run('dashboard()');
  for (const text of ['Recent documents', 'Urdu.pdf', 'Average exact similarity', '1 of 5 monthly analyses used']) assert.ok(element('app').innerHTML.includes(text));
  assert.ok(!element('app').innerHTML.includes('66.7%'));
  run('checker()');
  assert.ok(element('app').innerHTML.includes('Upload your document'));
  assert.ok(element('app').innerHTML.includes('45,579,828'));
  run('state.file={name:"a.pdf",size:1024}'); await run('submit()');
  assert.ok(posted); assert.equal(context.location.hash, 'report/two');
  run('reports()'); run('state.query="missing";filteredReports()');
  assert.ok(element('report-list').innerHTML.includes('No documents match'));
  run('system()');
  assert.ok(element('app').innerHTML.includes('Qdrant exact reference collection'));
  assert.ok(element('app').innerHTML.includes('45,579,828'));
  context.testReport = report; run('detail(testReport)');
  for (const text of ['Originality report', 'asloob_exact_full', '45,579,828', '<strong>33.3%</strong><small>Similarity (exact only)</small>', 'Semantic score (separate)', '33.4%']) assert.ok(element('app').innerHTML.includes(text), text);
  assert.ok(element('sentence-matches').innerHTML.includes('&lt;script&gt;'));
  assert.ok(!element('sentence-matches').innerHTML.includes('javascript:'));
  assert.equal(run('exactSimilarity({exact_plagiarism_percentage:0,overall_plagiarism_percentage:100})'), 0);
  assert.equal(run('percent(30.72)'), '30.72%');
  run('state.filter="original";matchList()'); assert.ok(element('sentence-matches').innerHTML.includes('No sentences'));

  site.user = null;
  for (const page of ['dashboard', 'checker', 'reports', 'report/one', 'system', 'billing', 'checkout?plan=pro', 'account']) {
    context.location.hash = '#' + page;
    const before = requests.length;
    await run('renderRoute()');
    assert.equal(context.location.hash, 'login?next=' + encodeURIComponent(page));
    assert.equal(requests.length, before, `Guest ${page} does not request private data`);
  }
  site.user = { ...verifiedUser, email_verified: false };
  for (const page of ['dashboard', 'checker', 'reports', 'report/one', 'system', 'billing', 'checkout?plan=pro']) {
    context.location.hash = '#' + page;
    const before = requests.length;
    await run('renderRoute()');
    assert.equal(context.location.hash, 'verify-email');
    assert.equal(requests.length, before, `Unverified ${page} does not request private data`);
  }
  context.location.hash = '#account';
  const beforeAccount = requests.length;
  await run('renderRoute()');
  assert.equal(delegatedPages.at(-1).page, 'account', 'Unverified users can manage their profile');
  assert.equal(requests.length, beforeAccount);
  context.location.hash = '#pricing'; await run('renderRoute()');
  assert.equal(delegatedPages.at(-1).page, 'pricing');

  site.user = { ...verifiedUser };
  context.location.hash = '#dashboard'; await run('renderRoute()');
  assert.ok(element('app').innerHTML.includes('Recent documents'));
  context.location.hash = '#billing'; await run('renderRoute()');
  assert.equal(delegatedPages.at(-1).page, 'billing');
  context.location.hash = '#checkout?plan=pro'; await run('renderRoute()');
  assert.equal(delegatedPages.at(-1).params.get('plan'), 'pro');
  offline = true; await run('refreshHealth()');
  assert.equal(element('health-label').textContent, 'Backend offline');
  console.log('PASS: verified workspace screens, upload, usage, exact-only reports, safe sources, auth/verification guards with no private fetch, account routing and offline status.');
})().catch(error => { console.error(error); process.exitCode = 1; });
