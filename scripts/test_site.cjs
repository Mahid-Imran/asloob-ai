/* Exercise the actual public-site module against a small DOM and API fixture. */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const elements = new Map();
class Element {
  constructor(id, attrs = '') {
    this.id = id;
    this.value = /\bvalue="([^"]*)"/.exec(attrs)?.[1] || '';
    this.type = /\btype="([^"]*)"/.exec(attrs)?.[1] || '';
    this.dataset = {};
    const password = /\bdata-password="([^"]*)"/.exec(attrs)?.[1];
    if (password) this.dataset.password = password;
    this.hidden = /\bhidden\b/.test(attrs);
    this.disabled = /\bdisabled\b/.test(attrs);
    this.isConnected = true;
    this.listeners = {};
    this.textContent = '';
  }
  addEventListener(name, callback) { this.listeners[name] = callback; }
  reportValidity() { return true; }
  setAttribute(name, value) { this[name] = value; }
  querySelector(selector) {
    if (selector === '[type="submit"]') return this.submitButton ||= new Element('submit', 'type="submit"');
    return null;
  }
  async submit() {
    assert.equal(typeof this.listeners.submit, 'function', `Form ${this.id} has a submit handler`);
    await this.listeners.submit({ preventDefault() {} });
  }
}
const app = new Element('app');
Object.defineProperty(app, 'innerHTML', {
  get() { return this.html || ''; },
  set(html) {
    for (const [id, element] of elements) if (id !== 'app') { element.isConnected = false; elements.delete(id); }
    this.html = html;
    for (const match of html.matchAll(/<\w+\b([^>]*\bid="([^"]+)"[^>]*)>/g)) elements.set(match[2], new Element(match[2], match[1]));
  },
});
elements.set('app', app);

const plans = [
  { id: 'free', name: 'Free', amount_cents: 0, currency: 'USD', monthly_documents: 5, max_file_mb: 25, features: ['Exact and semantic checks'] },
  { id: 'pro', name: 'Pro', amount_cents: 1900, currency: 'USD', monthly_documents: 100, max_file_mb: 25, features: ['Saved reports'] },
  { id: 'team', name: 'Team', amount_cents: 4900, currency: 'USD', monthly_documents: 500, max_file_mb: 25, features: ['Larger allowance'] },
];
const calls = [];
let user = null;
let token = 'csrf-guest';
const location = { hash: '#home', href: '' };
const response = (data, status = 200) => ({ ok: status < 400, status, json: async () => data });
const sandbox = {
  window: { history: { replaceState(_state, _title, hash) { location.hash = hash; } } },
  location, URL, URLSearchParams, Headers, Intl, console,
  setTimeout() {},
  document: {
    getElementById(id) { return elements.get(id) || null; },
    querySelectorAll(selector) { return selector === '[data-password]' ? [...elements.values()].filter(element => element.dataset.password) : []; },
  },
  async fetch(url, init = {}) {
    const body = init.body ? JSON.parse(init.body) : {};
    calls.push({ url, init, body });
    if (url === '/api/auth/config') return response({ google_enabled: false, email_enabled: true, development: true, mailbox_url: 'http://localhost:8125' });
    if (url === '/api/plans') return response({ plans, payments_enabled: false });
    if (url === '/api/auth/csrf') return response({ csrf_token: token });
    if (url === '/api/auth/me') return user ? response({ user, csrf_token: token }) : response({ detail: 'Sign in' }, 401);
    if (url === '/api/auth/signup') {
      user = { id: Number(calls.length), name: body.name, email: body.email, email_verified: false, plan_id: 'free', has_password: true };
      token = 'csrf-user';
      return response({ user, csrf_token: token, verification_sent: true });
    }
    if (url === '/api/auth/login') {
      user = { id: 42, name: 'Verified writer', email: body.email, email_verified: true, plan_id: 'free', has_password: true };
      token = 'csrf-user';
      return response({ user, csrf_token: token });
    }
    if (url === '/api/auth/logout') { user = null; token = 'csrf-guest'; return response({ message: 'Signed out' }); }
    if (url === '/api/auth/verify-email') { user = { ...user, email_verified: true }; return response({ message: 'Verified' }); }
    if (url === '/api/auth/resend-verification') return response({ message: 'Check your inbox' });
    if (url === '/api/billing') return response({ plan: plans[0], usage: { used: 2, limit: 5, remaining: 3, period_end: '2027-01-01' } });
    if (url === '/api/billing/checkout') return response({ message: 'Your request is saved. No payment was taken.' });
    throw new Error(`Unexpected API URL ${url}`);
  },
};
vm.createContext(sandbox);
vm.runInContext(fs.readFileSync(path.join(__dirname, '../web/site.js'), 'utf8'), sandbox);
const site = sandbox.window.AsloobSite;
const field = (id, value) => { assert.ok(elements.has(id), `Field ${id} exists`); elements.get(id).value = value; };
async function render(page, query = '') {
  location.hash = `#${page}${query ? '?' + query : ''}`;
  await site.render(page, new URLSearchParams(query));
}
async function login(next) {
  await render('login', `next=${encodeURIComponent(next)}`);
  field('email-address', 'writer@example.com');
  field('account-password', 'safe test password');
  await elements.get('auth-form').submit();
}

(async () => {
  await site.bootstrap();
  assert.equal(site.user, null);
  assert.equal(site.csrfToken, 'csrf-guest');
  assert.equal(site.plans.length, 3);
  for (const page of ['home', 'features', 'pricing', 'help']) {
    await render(page);
    assert.ok(app.innerHTML.length > 500, `${page} has useful content`);
    assert.ok(!app.innerHTML.includes('undefined'));
  }
  await render('pricing');
  for (const expected of ['Free', 'Pro', 'Team', '$19', '$49', 'not active']) assert.ok(app.innerHTML.includes(expected));
  await render('signup', 'next=checker');
  assert.equal(elements.get('google-signin').disabled, true);
  assert.ok(app.innerHTML.includes('#login?next=checker'));
  field('full-name', '<script>Writer</script>');
  field('email-address', 'writer@example.com');
  field('account-password', 'safe test password');
  field('confirm-password', 'wrong password');
  const before = calls.length;
  await elements.get('auth-form').submit();
  assert.equal(calls.length, before, 'Password mismatch never reaches the API');
  assert.match(elements.get('form-message').textContent, /do not match/);
  field('confirm-password', 'safe test password');
  await elements.get('auth-form').submit();
  assert.equal(site.user.email_verified, false);
  assert.equal(location.hash, 'verify-email');
  const signup = calls.find(call => call.url === '/api/auth/signup');
  assert.equal(signup.init.headers.get('X-CSRF-Token'), 'csrf-guest');
  assert.equal(signup.init.credentials, 'same-origin');
  assert.equal(signup.init.headers.get('Content-Type'), 'application/json');
  assert.equal(site.csrfToken, 'csrf-user');

  await render('account');
  assert.ok(app.innerHTML.includes('&lt;script&gt;Writer&lt;/script&gt;'));
  assert.ok(!app.innerHTML.includes('<script>Writer</script>'));
  await render('verify-email');
  assert.ok(app.innerHTML.includes('http://localhost:8125/'));
  assert.ok(app.innerHTML.includes('Resend verification email'));
  await elements.get('resend-form').submit();
  assert.equal(calls.at(-1).body.email, 'writer@example.com');
  await render('verify-email', 'token=one-time-token');
  await elements.get('verification-form').submit();
  assert.ok(app.innerHTML.includes('Your email is verified.'));
  await render('verify-email', 'token=another-account-token');
  assert.ok(elements.has('verification-form'), 'An incoming verification token can be used even with an already verified session');
  await site.logout();
  assert.equal(site.user, null);
  await render('signup');
  field('full-name', 'Another writer'); field('email-address', 'another@example.com');
  field('account-password', 'safe test password'); field('confirm-password', 'safe test password');
  await elements.get('auth-form').submit();
  await render('verify-email');
  assert.ok(app.innerHTML.includes('Resend verification email'), 'Verified UI state is cleared across account changes');
  assert.ok(!app.innerHTML.includes('Your email is verified.'));
  site.config.mailbox_url = 'javascript:alert(1)';
  await render('forgot-password');
  assert.ok(!app.innerHTML.includes('javascript:'));
  assert.ok(app.innerHTML.includes('http://127.0.0.1:8025'));
  site.config.mailbox_url = 'https://example.com/inbox';
  await render('verify-email');
  assert.ok(!app.innerHTML.includes('https://example.com/inbox'));

  await login('checker'); assert.equal(location.hash, 'checker');
  await login('report/123e4567-e89b-12d3-a456-426614174000'); assert.equal(location.hash, 'report/123e4567-e89b-12d3-a456-426614174000');
  await login('checkout?plan=pro'); assert.equal(location.hash, 'checkout?plan=pro');
  for (const unsafe of ['https://evil.example', '//evil.example', 'javascript:alert(1)', 'report/../../evil', 'checkout?plan=pro&redirect=https://evil.example']) {
    await login(unsafe);
    assert.equal(location.hash, 'dashboard', `Unsafe next destination ${unsafe} is rejected`);
  }
  await render('billing');
  assert.ok(app.innerHTML.includes('3 remaining'));
  assert.ok(app.innerHTML.includes('Your current allowance is enforced by the server'));
  await render('checkout', 'plan=pro');
  assert.ok(app.innerHTML.includes('No card details collected'));
  await elements.get('checkout-form').submit();
  assert.equal(calls.at(-1).body.plan_id, 'pro');
  assert.equal(calls.at(-1).init.headers.get('X-CSRF-Token'), 'csrf-user');
  assert.equal(elements.get('checkout-form').hidden, true);
  assert.equal(site.user.plan_id, 'free', 'A plan request never activates a paid plan');
  assert.match(elements.get('form-message').textContent, /No payment was taken/);
  console.log('Public site tests passed: rendering, auth forms, session changes, CSRF/cookies, safe navigation, escaping, verification, mailbox links, billing and non-paying checkout.');
})().catch(error => { console.error(error); process.exitCode = 1; });
