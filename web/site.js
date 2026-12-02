/* Public pages and account flows. The workspace owns routing and startup. */
(function () {
  'use strict';
  const Site = {
    user: null,
    csrfToken: null,
    config: {},
    plans: [],
    publicRoutes: ['home', 'features', 'pricing', 'login', 'signup', 'verify-email', 'forgot-password', 'reset-password', 'help'],
    onSessionChange: null,
  };
  let generation = 0;
  let verificationSucceeded = false;
  const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const byId = id => document.getElementById(id);
  const count = value => Number(value || 0).toLocaleString();
  const displayDate = value => {
    if (!value) return 'the next billing period';
    const date = new Date(typeof value === 'number' && value < 1e12 ? value * 1000 : value);
    return Number.isNaN(date.getTime()) ? 'the next billing period' : date.toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' });
  };
  const price = plan => new Intl.NumberFormat('en-US', { style: 'currency', currency: plan.currency || 'USD', maximumFractionDigits: Number(plan.amount_cents || 0) % 100 ? 2 : 0 }).format(Number(plan.amount_cents || 0) / 100);
  const startHref = () => Site.user ? (Site.user.email_verified ? '#dashboard' : '#verify-email') : '#signup';
  function internalDestination(value) {
    if (typeof value !== 'string' || value.length > 512) return '';
    const destination = value.startsWith('#') ? value.slice(1) : value;
    if (/^(dashboard|checker|reports|system|account|billing)$/.test(destination)) return destination;
    if (/^report\/[A-Za-z0-9_-]{1,128}$/.test(destination)) return destination;
    if (!destination.startsWith('checkout?')) return '';
    const query = new URLSearchParams(destination.slice(9));
    const plan = query.get('plan');
    return Array.from(query.keys()).length === 1 && Site.plans.some(p => p.id === plan) ? `checkout?plan=${encodeURIComponent(plan)}` : '';
  }
  function authQuery(params) {
    const query = new URLSearchParams();
    const next = internalDestination(params.get('next'));
    if (next) query.set('next', next);
    const plan = params.get('plan');
    if (Site.plans.some(p => p.id === plan)) query.set('plan', plan);
    return query.size ? `?${query}` : '';
  }
  function developmentInboxURL() {
    try {
      const url = new URL(Site.config.mailbox_url || 'http://127.0.0.1:8025');
      if (['http:', 'https:'].includes(url.protocol) && ['localhost', '127.0.0.1', '[::1]'].includes(url.hostname) && !url.username && !url.password) return url.href;
    } catch (_) { /* Invalid optional configuration falls back to the local inbox. */ }
    return 'http://127.0.0.1:8025';
  }
  const paramsFor = input => {
    const hashQuery = location.hash.includes('?') ? location.hash.slice(location.hash.indexOf('?') + 1) : '';
    const result = new URLSearchParams(hashQuery);
    if (input instanceof URLSearchParams) input.forEach((value, key) => result.set(key, value));
    else if (input && typeof input === 'object') Object.entries(input).forEach(([key, value]) => { if (value != null) result.set(key, String(value)); });
    else if (typeof input === 'string' && input) result.set('id', input);
    return result;
  };

  async function refreshCSRF() {
    const response = await fetch('/api/auth/csrf', { credentials: 'same-origin', cache: 'no-store' });
    const data = await response.json();
    if (!response.ok || !data.csrf_token) throw new Error('A secure session could not be started. Refresh this page and try again.');
    Site.csrfToken = data.csrf_token;
    return data;
  }

  Site.request = async function (path, options = {}) {
    const method = String(options.method || 'GET').toUpperCase();
    const headers = new Headers(options.headers || {});
    const init = { ...options, method, headers, credentials: 'same-origin', cache: 'no-store' };
    if (options.json !== undefined) {
      headers.set('Content-Type', 'application/json');
      init.body = JSON.stringify(options.json);
      delete init.json;
    }
    if (!['GET', 'HEAD', 'OPTIONS'].includes(method)) {
      if (!Site.csrfToken) await refreshCSRF();
      headers.set('X-CSRF-Token', Site.csrfToken);
    }
    const response = await fetch(path, init);
    let data = {};
    if (response.status !== 204) {
      try { data = await response.json(); }
      catch { const error = new Error('The server returned an unreadable response. Please try again.'); error.status = response.status; throw error; }
    }
    if (!response.ok) {
      const error = new Error(typeof data.detail === 'string' ? data.detail : typeof data.message === 'string' ? data.message : 'Please check the form and try again.');
      error.status = response.status;
      error.data = data;
      throw error;
    }
    if (data.csrf_token) Site.csrfToken = data.csrf_token;
    return data;
  };

  function sessionChanged(data) {
    if (Object.prototype.hasOwnProperty.call(data, 'user')) {
      if ((Site.user?.id || null) !== (data.user?.id || null)) verificationSucceeded = false;
      Site.user = data.user;
    }
    if (data.csrf_token) Site.csrfToken = data.csrf_token;
    Site.syncChrome();
    if (typeof Site.onSessionChange === 'function') Site.onSessionChange(Site.user);
  }

  Site.refreshUser = async function () {
    try {
      const data = await Site.request('/api/auth/me');
      Site.user = data.user || null;
      if (data.csrf_token) Site.csrfToken = data.csrf_token;
    } catch (error) {
      if (error.status !== 401) throw error;
      Site.user = null;
    }
    Site.syncChrome();
    return Site.user;
  };

  Site.bootstrap = async function () {
    const [configuration, catalog] = await Promise.all([Site.request('/api/auth/config'), Site.request('/api/plans')]);
    Site.config = configuration;
    Site.plans = Array.isArray(catalog.plans) ? catalog.plans : [];
    await refreshCSRF();
    await Site.refreshUser();
    return Site.user;
  };

  Site.syncChrome = function () {
    const user = Site.user;
    const publicLinks = byId('public-session-links');
    if (publicLinks) publicLinks.innerHTML = user ? `<a href="#account" class="nav-login">My account</a><a class="button small" href="${startHref()}">${user.email_verified ? 'Open workspace' : 'Verify email'}</a>` : '<a href="#login" class="nav-login">Log in</a><a href="#signup" class="button small">Start free</a>';
    const account = byId('account-menu');
    if (account) {
      account.innerHTML = user ? `<div class="account-menu"><a href="#account"><span class="avatar-small">${esc((user.name || user.email || 'A').slice(0, 1).toUpperCase())}</span><span class="account-name">${esc((user.name || 'My account').split(' ')[0])}</span></a><button class="logout-mini" id="header-logout">Log out</button></div>` : '';
      const button = byId('header-logout');
      if (button) button.onclick = logout;
    }
    const sidebar = byId('sidebar-account');
    if (sidebar) sidebar.innerHTML = user ? `<a class="sidebar-user" href="#account"><span class="avatar-small">${esc((user.name || 'A').slice(0, 1).toUpperCase())}</span><span><strong>${esc(user.name || user.email)}</strong><small>${esc(Site.plans.find(p => p.id === user.plan_id)?.name || 'Free')} workspace</small></span></a>` : '';
  };

  async function logout() {
    try {
      await Site.request('/api/auth/logout', { method: 'POST', json: {} });
      Site.csrfToken = null;
      sessionChanged({ user: null });
      location.hash = 'home';
    } catch (error) {
      const toast = byId('toast');
      if (toast) { toast.textContent = error.message; toast.hidden = false; setTimeout(() => { toast.hidden = true; }, 5000); }
    }
  }

  function footer() {
    return '<footer class="site-footer"><span>asloob. &nbsp; Thoughtful tools for original writing.</span><div class="site-footer-links"><a href="#features">How it works</a><a href="#pricing">Pricing</a><a href="#help">Help & verification</a></div></footer>';
  }
  function callToAction() {
    return `<section class="site-container site-section"><div class="site-cta"><div><h2>Give your words a little clarity.</h2><p>Start with a free account and your next Urdu document.</p></div><a class="button" href="${startHref()}">${Site.user ? 'Open your workspace' : 'Create your free account'}</a></div></section>`;
  }
  function preview() {
    return '<div class="hero-demo-wrap" aria-label="Illustrative originality report"><div class="hero-demo"><div class="demo-top"><div class="demo-file"><span class="demo-file-icon" aria-hidden="true">PDF</span>My Urdu document.pdf</div><span>Example report</span></div><div class="demo-content"><div class="demo-caption">Your writing, in context</div><div class="demo-urdu" lang="ur">ہر لفظ کی اپنی پہچان ہے۔<br><mark>اپنی تحریر کو نئی نظر سے دیکھیں۔</mark><br><mark class="semantic-mark">خیال اور اظہار کا فرق سمجھیں۔</mark></div><div class="demo-score-row"><div><strong>24%</strong><span>Exact similarity</span></div><div><strong>18%</strong><span>Separate semantic coverage</span></div></div><div class="demo-note">Illustrative values. Your report uses your document and the connected collection.</div></div></div><div class="demo-tag"><span aria-hidden="true">✓</span>Evidence to review. Context to understand.</div></div>';
  }
  function home() {
    return `<section class="site-container site-hero"><div><div class="site-eyebrow">Made for the Urdu word</div><h1>Your words.<br>Your ideas.<br><span>Your originality.</span></h1><p class="hero-description">A thoughtful way to review Urdu writing. Find copied text, explore similar meanings, and understand the evidence in one clear workspace.</p><div class="site-action-row"><a class="button" href="${startHref()}">${Site.user ? 'Open workspace' : 'Start your free account'}</a><a class="button secondary" href="#features">Explore how it works</a></div><div class="hero-reassurance"><span>No card needed</span><span>Text-based Urdu PDFs</span><span>Private account history</span></div></div>${preview()}</section>
    <section class="value-strip"><div class="site-container value-strip-inner"><div><strong>Exact words, measured clearly</strong><p>Main similarity is based on exact-matched words.</p></div><div><strong>Meaning, shown separately</strong><p>Semantic signals add context to your review.</p></div><div><strong>Your own working space</strong><p>Keep your documents and reports in your account.</p></div></div></section>
    <section class="site-container site-section"><div class="site-section-heading center"><div class="site-eyebrow">A deeper view of your writing</div><h2>Look beyond a single percentage.</h2><p>Asloob helps you see what matched, where it came from, and what deserves a closer look.</p></div><div class="site-feature-grid"><article class="site-feature"><div class="feature-symbol" aria-hidden="true">≡</div><h3>Find exact matches</h3><p>Check Urdu sentences against the connected reference collection and measure the share of checked words that match exactly.</p></article><article class="site-feature"><div class="feature-symbol" aria-hidden="true">✧</div><h3>Explore semantic insights</h3><p>Review passages with similar meaning. Semantic coverage stays separate from your main similarity percentage.</p></article><article class="site-feature"><div class="feature-symbol" aria-hidden="true">▤</div><h3>Keep the evidence together</h3><p>Read sentence comparisons, follow available sources, and return to saved reports in your private account.</p></article></div></section>
    <section class="site-section soft"><div class="site-container site-story"><div><div class="site-eyebrow">A natural part of your writing process</div><h2>From a document<br>to a clearer understanding.</h2><p>Upload a text-based Urdu PDF, let the two checks run, and review your results without losing the context of the original sentence.</p><ul class="check-list"><li>Verified email and secure account access</li><li>Background analysis that continues as you navigate</li><li>Sentence filters and downloadable JSON reports</li><li>Plan limits and usage you can keep track of</li></ul><a class="text-link" href="#features">See the complete workflow</a></div><div class="workflow-preview"><h3>Your next originality check.</h3><div class="preview-document"><span aria-hidden="true">⇧</span>Choose your Urdu PDF</div><div class="preview-stage"><span aria-hidden="true">✓</span><div><strong>Read the exact text</strong><small>Copied wording is measured first.</small></div></div><div class="preview-stage"><span aria-hidden="true">✧</span><div><strong>Understand similar meanings</strong><small>Semantic matches are a separate review signal.</small></div></div><div class="preview-stage"><span aria-hidden="true">▤</span><div><strong>Keep your report</strong><small>Save the evidence in your own account.</small></div></div></div></div></section>${callToAction()}${footer()}`;
  }

  function features() {
    return `<div class="site-container"><header class="page-intro"><div class="site-eyebrow">Clear evidence. Thoughtful review.</div><h1>Originality is more than a number.</h1><p>Use two distinct checks to understand the wording and meaning of an Urdu document.</p></header></div><section class="site-container site-section" style="padding-top:10px"><div class="site-options"><article class="option-panel"><div class="feature-symbol" aria-hidden="true">≡</div><h3>Exact text matching</h3><p>Sentences are normalized and compared with the full connected exact-reference collection. The main similarity percentage is exact-matched words divided by all checked words.</p></article><article class="option-panel"><div class="feature-symbol" aria-hidden="true">✧</div><h3>Separate semantic matching</h3><p>Meaning-based similarity is checked against a separate embedding index. Its coverage and per-sentence confidence are shown independently and never added to exact similarity.</p></article></div></section><section class="site-section soft"><div class="site-container site-story"><div>${preview()}</div><div><div class="site-eyebrow">Review, with context</div><h2>Follow the passage,<br>not just the percentage.</h2><p>Every match can include the uploaded sentence, its reference passage, the document page, and any available source links. Filter exact matches, semantic matches, and unmatched sentences.</p><ul class="check-list"><li>Exact matches count toward the main similarity score</li><li>Semantic matches help you investigate related meanings</li><li>Quotations and shared expressions can match too</li><li>A match does not by itself establish plagiarism</li></ul></div></div></section><section class="site-container site-section"><div class="site-section-heading"><div class="site-eyebrow">A workspace that belongs to you</div><h2>Keep your review moving.</h2></div><div class="site-feature-grid"><article class="site-feature"><h3>Verify your email</h3><p>Confirm ownership through an emailed link or Google sign-in when available. Your reports are linked to your account.</p></article><article class="site-feature"><h3>Leave analysis running</h3><p>Your submitted check runs in the background. You can browse other screens and return when your report is complete.</p></article><article class="site-feature"><h3>Know your usage</h3><p>Your plan page shows the current document allowance, remaining usage, and the next usage-period reset.</p></article></div></section>${callToAction()}${footer()}`;
  }

  function planCards(compact = false) {
    if (!Site.plans.length) return '<div class="form-alert info">The plan catalog is temporarily unavailable. Refresh this page to try again.</div>';
    return `<div class="pricing-grid ${compact ? 'compact-pricing' : ''}">${Site.plans.map(plan => {
      const isFree = Number(plan.amount_cents || 0) === 0;
      const active = Site.user && Site.user.plan_id === plan.id;
      const target = active || isFree ? startHref() : `#checkout?plan=${encodeURIComponent(plan.id)}`;
      const description = isFree ? 'A place to begin your Urdu writing review.' : plan.id === 'team' ? 'A larger allowance for ongoing document work.' : 'More room for regular writing and research.';
      return `<article class="pricing-card ${plan.id === 'pro' ? 'featured' : ''}"><div class="plan-kicker">${active ? 'Your current plan' : isFree ? 'Start here' : 'Launch plan'}</div><h2 class="plan-name">${esc(plan.name)}</h2><p class="plan-description">${description}</p><div class="plan-price">${esc(price(plan))}<small> / month</small></div><div class="plan-billing-note">${isFree ? 'Free account. No card required.' : 'Planned pricing. Paid checkout is not active.'}</div><ul class="check-list"><li>${count(plan.monthly_documents)} documents per month</li><li>Up to ${count(plan.max_file_mb)} MB per PDF</li>${(Array.isArray(plan.features) ? plan.features : []).map(feature => `<li>${esc(feature)}</li>`).join('')}</ul><a class="button ${isFree || plan.id === 'pro' ? '' : 'secondary'}" href="${target}">${active ? 'Open workspace' : isFree ? 'Create free account' : 'View plan details'}</a></article>`;
    }).join('')}</div>`;
  }

  const faqEntries = [
    ['What counts toward the similarity percentage?', 'Only exact-matched words count toward the main percentage. Semantic coverage is shown separately and does not increase that score.'],
    ['Does a semantic match prove copying?', 'No. A model can flag loosely related passages, including false positives. Review the sentence, reference text, and source before drawing conclusions.'],
    ['Can I upload a scanned PDF?', 'Use a PDF with selectable Urdu text. Image-only pages need OCR before they can be checked.'],
    ['How is my email verified?', 'Open the verification link sent to your address. Google sign-in can also verify a Gmail or Google Workspace address when that sign-in option is configured.'],
    ['Will a paid plan request charge me?', 'No. Paid checkout is not connected yet. Saving a plan request does not take payment or activate paid limits.'],
    ['What happens when I reach my allowance?', 'New analyses are paused until your next usage period or an active plan with a larger allowance. Failed analyses do not consume successful-use credits.'],
  ];
  function faq() { return `<div class="faq-grid">${faqEntries.map(([question, answer]) => `<article class="faq-item"><h3>${question}</h3><p>${answer}</p></article>`).join('')}</div>`; }
  function pricing() {
    return `<div class="site-container"><header class="page-intro"><div class="site-eyebrow">Room for your next draft</div><h1>A plan for your writing rhythm.</h1><p>Start free. See your allowance clearly. Explore more room when you need it.</p></header><section class="site-section" style="padding-top:4px">${planCards()}<p class="pricing-note">Paid plans are in setup. Prices shown are planned monthly prices; saving a plan request does not charge you or change your current allowance.</p></section><section class="site-section" style="padding-top:0"><div class="site-section-heading"><h2>A few things to know.</h2></div>${faq()}</section></div>${footer()}`;
  }
  function help() {
    return `<div class="site-container"><header class="page-intro"><div class="site-eyebrow">A little guidance</div><h1>Make sense of your next check.</h1><p>Answers about documents, scores, verification, and your account.</p></header><section class="site-section" style="padding-top:0">${faq()}</section><section class="site-section soft" style="border-radius:14px;padding:30px"><h2>Having trouble signing in?</h2><p class="subtitle" style="margin-bottom:20px">Use a fresh password-reset link, or resend your verification email. Check your spam folder as well.</p><div class="site-action-row"><a class="button secondary" href="#forgot-password">Reset password</a><a class="button secondary" href="#verify-email">Verify email</a></div>${Site.config.development ? '<p class="provider-note" style="margin-top:18px">Development mode: verification emails go to the configured local test inbox.</p>' : ''}</section><div style="height:45px"></div></div>${footer()}`;
  }

  function googleButton() {
    return `<button class="google-button" type="button" id="google-signin" ${Site.config.google_enabled ? '' : 'disabled'}><span aria-hidden="true" style="font-family:Arial,sans-serif;font-size:20px;font-weight:700;color:#4285f4">G</span>Continue with Google</button>${!Site.config.google_enabled ? '<p class="provider-note">Google sign-in is being configured. You can use email and password.</p>' : ''}<div class="auth-divider">or continue with email</div>`;
  }
  function passwordField(label, id, autocomplete, confirmation = false) {
    return `<div class="auth-field"><label for="${id}">${label}</label><div class="password-wrap"><input id="${id}" name="${id}" type="password" autocomplete="${autocomplete}" ${autocomplete === 'new-password' ? 'minlength="12" maxlength="128"' : 'maxlength="128"'} required><button type="button" class="password-toggle" data-password="${id}" aria-label="Show ${confirmation ? 'confirmation password' : 'password'}">Show</button></div>${autocomplete === 'new-password' && !confirmation ? '<p class="field-hint">Use at least 12 characters. A few memorable words work well.</p>' : ''}</div>`;
  }
  function bindPasswordToggles() {
    document.querySelectorAll('[data-password]').forEach(button => { button.onclick = () => { const input = byId(button.dataset.password); const reveal = input.type === 'password'; input.type = reveal ? 'text' : 'password'; button.textContent = reveal ? 'Hide' : 'Show'; button.setAttribute('aria-label', `${reveal ? 'Hide' : 'Show'} password`); }; });
  }
  function showFormMessage(message, type = 'error', id = 'form-message') {
    const element = byId(id);
    if (!element) return;
    element.className = `form-alert ${type === 'error' ? '' : type}`;
    element.textContent = message;
    element.hidden = false;
  }
  function bindForm(id, handler, label = 'Please wait…') {
    const form = byId(id);
    if (!form) return;
    form.addEventListener('submit', async event => {
      event.preventDefault();
      if (!form.reportValidity()) return;
      const submit = form.querySelector('[type="submit"]');
      const original = submit?.textContent;
      if (submit) { submit.disabled = true; submit.textContent = label; }
      const message = byId('form-message');
      if (message) { message.textContent = ''; message.hidden = true; }
      try { await handler(form); }
      catch (error) { showFormMessage(error.message || 'That request could not be completed. Please try again.'); }
      finally { if (submit?.isConnected) { submit.disabled = false; submit.textContent = original; } }
    });
  }
  function authDestination(params) {
    if (!Site.user?.email_verified) return 'verify-email';
    const next = internalDestination(params.get('next'));
    if (next) return next;
    const plan = params.get('plan');
    return Site.plans.some(p => p.id === plan) ? `checkout?plan=${encodeURIComponent(plan)}` : 'dashboard';
  }
  function authPage(signup, params) {
    const query = esc(authQuery(params));
    return `<div class="auth-layout"><aside class="auth-story"><div class="site-eyebrow">A space for your original voice</div><h1>${signup ? 'Every first draft<br>deserves a clear view.' : 'Welcome back<br>to your words.'}</h1><p>Review your Urdu documents, keep the evidence together, and make your next draft more considered.</p><div class="auth-urdu" lang="ur">آپ کے الفاظ،<br>آپ کی پہچان۔</div><div class="auth-principles"><div class="auth-principle"><span aria-hidden="true">✓</span>Your own saved report history</div><div class="auth-principle"><span aria-hidden="true">≡</span>Exact similarity with semantic insights separate</div><div class="auth-principle"><span aria-hidden="true">◈</span>Clear plans and monthly usage</div></div></aside><section class="auth-panel"><div class="auth-box"><h2>${signup ? 'Create your account' : 'Good to see you again'}</h2><p class="auth-subtitle">${signup ? `Already have an account? <a href="#login${query}">Log in</a>` : `New to Asloob? <a href="#signup${query}">Create an account</a>`}</p>${googleButton()}<div id="form-message" class="form-alert" role="alert" hidden></div><form id="auth-form">${signup ? '<div class="auth-field"><label for="full-name">Your name</label><input id="full-name" name="name" autocomplete="name" minlength="2" maxlength="80" placeholder="How should we address you?" required></div>' : ''}<div class="auth-field"><label for="email-address">Email address</label><input id="email-address" name="email" type="email" autocomplete="username" maxlength="254" placeholder="you@gmail.com" required></div>${passwordField('Password', 'account-password', signup ? 'new-password' : 'current-password')}${signup ? passwordField('Confirm password', 'confirm-password', 'new-password', true) : '<div class="form-between"><span>Use your account email</span><a href="#forgot-password">Forgot password?</a></div>'}<button class="button full form-submit" type="submit">${signup ? 'Create free account' : 'Log in'}</button></form><p class="auth-fine-print">${signup ? 'We will send a link to verify that you own this email address. Only upload documents you have the right to process.' : 'Your reports are available after you sign in with a verified account.'}</p><a class="auth-bottom-link" href="#home">Back to Asloob</a></div></section></div>`;
  }
  function bindAuth(signup, params) {
    bindPasswordToggles();
    if (byId('google-signin') && Site.config.google_enabled) byId('google-signin').onclick = () => { location.href = '/api/auth/google/start'; };
    if (params.get('error')) showFormMessage('Google sign-in could not be completed. Try again or use your email and password.');
    bindForm('auth-form', async () => {
      const password = byId('account-password').value;
      if (signup && password !== byId('confirm-password').value) throw new Error('Your passwords do not match. Please enter them again.');
      const json = { email: byId('email-address').value.trim(), password };
      if (signup) json.name = byId('full-name').value.trim();
      const data = await Site.request(`/api/auth/${signup ? 'signup' : 'login'}`, { method: 'POST', json });
      sessionChanged(data);
      const destination = authDestination(params);
      location.hash = destination + (signup && (data.verification_sent === false || data.email_sent === false) && destination === 'verify-email' ? '?delivery=failed' : '');
    }, signup ? 'Creating your account…' : 'Signing you in…');
  }

  function verification(params) {
    const token = params.get('token');
    const alreadyVerified = !token && (verificationSucceeded || Site.user?.email_verified);
    if (alreadyVerified) return `<section class="single-auth"><div class="single-auth-card"><div class="mail-symbol" aria-hidden="true">✓</div><h1>Your email is verified.</h1><p>You are ready to start reviewing your Urdu documents.</p><a class="button full" href="${Site.user ? '#dashboard' : '#login'}">${Site.user ? 'Open your workspace' : 'Log in to continue'}</a></div></section>`;
    return `<section class="single-auth"><div class="single-auth-card"><div class="mail-symbol" aria-hidden="true">✉</div><h1>${token ? 'Confirm your email address.' : 'Check your inbox.'}</h1><p>${token ? 'Use this verification link to confirm ownership of your email address.' : `Open the verification email${Site.user?.email ? ` sent to <span class="verification-email">${esc(Site.user.email)}</span>` : ''}, then follow its link to activate your account.`}</p><div id="form-message" class="form-alert" role="alert" hidden></div>${token ? '<form id="verification-form"><button class="button full" type="submit">Verify email address</button></form>' : `<form id="resend-form">${!Site.user ? '<div class="auth-field"><label for="resend-email">Your email address</label><input type="email" id="resend-email" autocomplete="email" maxlength="254" required></div>' : ''}<button class="button full" type="submit">Resend verification email</button></form>`}<p class="auth-fine-print">Verification links expire and can be used once. Check your spam folder if the email has not arrived.</p>${Site.config.development ? `<div class="form-alert info" style="margin-top:19px">Development inbox: verification messages are captured locally, rather than sent to Gmail.<br><a href="${esc(developmentInboxURL())}" target="_blank" rel="noopener noreferrer" class="text-link">Open test email inbox</a></div>` : ''}<a class="auth-bottom-link" href="#login">Back to log in</a></div></section>`;
  }
  function bindVerification(params) {
    if (params.get('delivery') === 'failed') showFormMessage('Your account was created, but the verification email could not be sent. Please try resending it.');
    if (params.get('token')) bindForm('verification-form', async () => {
      await Site.request('/api/auth/verify-email', { method: 'POST', json: { token: params.get('token') } });
      verificationSucceeded = true;
      await Site.refreshUser();
      sessionChanged({ user: Site.user });
      if (window.history?.replaceState) window.history.replaceState(null, '', '#verify-email');
      byId('app').innerHTML = verification(new URLSearchParams());
    }, 'Verifying…');
    else bindForm('resend-form', async () => {
      const email = Site.user?.email || byId('resend-email')?.value.trim();
      const data = await Site.request('/api/auth/resend-verification', { method: 'POST', json: email ? { email } : {} });
      showFormMessage(data.message || 'If this address needs verification, a new email will be sent. Check your inbox.', 'success');
    }, 'Sending verification email…');
  }
  function passwordPage(reset, params) {
    const validToken = Boolean(params.get('token'));
    return `<section class="single-auth"><div class="single-auth-card"><div class="mail-symbol" aria-hidden="true">${reset ? '◎' : '✉'}</div><h1>${reset ? 'Choose a new password.' : 'Let’s get you back in.'}</h1><p>${reset ? 'Set a new password for your Asloob account. You will need to log in again afterward.' : 'Enter your account email. If it is registered, we will send a password-reset link.'}</p><div id="form-message" class="form-alert" role="alert" hidden></div>${reset && !validToken ? '<div class="form-alert info">Open the password-reset link from your email, or request a new one.</div><a class="button full" href="#forgot-password">Request a reset link</a>' : `<form id="password-form">${reset ? passwordField('New password', 'new-password', 'new-password') + passwordField('Confirm new password', 'confirm-password', 'new-password', true) : '<div class="auth-field"><label for="reset-email">Email address</label><input id="reset-email" type="email" autocomplete="email" maxlength="254" placeholder="you@gmail.com" required></div>'}<button class="button full form-submit" type="submit">${reset ? 'Reset password' : 'Send reset link'}</button></form>`}${Site.config.development && !reset ? `<p class="auth-fine-print">Development messages are available in the <a class="text-link" href="${esc(developmentInboxURL())}" target="_blank" rel="noopener noreferrer">local test inbox</a>.</p>` : ''}<a class="auth-bottom-link" href="#login">Back to log in</a></div></section>`;
  }
  function bindPasswordPage(reset, params) {
    bindPasswordToggles();
    bindForm('password-form', async () => {
      if (reset) {
        const password = byId('new-password').value;
        if (password !== byId('confirm-password').value) throw new Error('Your passwords do not match.');
        const data = await Site.request('/api/auth/reset-password', { method: 'POST', json: { token: params.get('token'), password } });
        Site.csrfToken = null;
        sessionChanged({ user: null });
        byId('password-form').hidden = true;
        showFormMessage(data.message || 'Your password has been reset. Log in with your new password.', 'success');
        if (window.history?.replaceState) window.history.replaceState(null, '', '#reset-password');
      } else {
        const data = await Site.request('/api/auth/forgot-password', { method: 'POST', json: { email: byId('reset-email').value.trim() } });
        showFormMessage(data.message || 'If that email is registered, a reset link will be sent. Check your inbox.', 'success');
      }
    }, reset ? 'Saving new password…' : 'Sending reset link…');
  }

  function account() {
    const user = Site.user;
    if (!user) return '<div class="site-error"><h1>Sign in to view your account.</h1><a class="button" href="#login">Log in</a></div>';
    return `<div class="page-heading"><div><h1>My account</h1><p class="subtitle">Your profile and account access, in one place.</p></div></div><div class="account-grid"><section class="panel account-panel"><h2>Your profile</h2><p class="auth-subtitle">Keep the name shown in your workspace up to date.</p><div id="form-message" class="form-alert" role="alert" hidden></div><form id="profile-form"><div class="auth-field"><label for="profile-name">Full name</label><input id="profile-name" value="${esc(user.name)}" autocomplete="name" minlength="2" maxlength="80" required></div><div class="auth-field"><label for="profile-email">Email address</label><input id="profile-email" value="${esc(user.email)}" readonly><p class="field-hint">${user.email_verified ? 'This email address has been verified.' : 'Verify this email before starting a document analysis.'}</p></div><button type="submit" class="button">Save profile</button></form><div class="account-meta"><div><span>Verification</span><strong>${user.email_verified ? 'Verified' : 'Pending'}</strong></div><div><span>Current plan</span><strong>${esc(Site.plans.find(p => p.id === user.plan_id)?.name || 'Free')}</strong></div></div></section><aside><section class="panel account-panel"><div class="account-avatar">${esc((user.name || 'A').slice(0, 1).toUpperCase())}</div><h2>Account access</h2><p class="auth-subtitle">${user.has_password ? 'Use a password-reset email to change your password securely.' : 'You can request a password-reset email to set a password for this account.'}</p><button class="button secondary full" id="account-reset-password">Send password-reset email</button><div id="security-message" class="form-alert" role="status" hidden style="margin-top:17px"></div><div class="settings-actions"><a class="text-link" href="#billing">Manage plan & usage</a><button class="logout-mini" id="account-logout">Log out</button></div></section><section class="panel tinted"><h3>Your reports belong to your account.</h3><p>Your document history is only available to your signed-in account. Temporary PDF uploads are removed after analysis.</p></section></aside></div>`;
  }
  function bindAccount() {
    bindForm('profile-form', async () => {
      const data = await Site.request('/api/account/profile', { method: 'PATCH', json: { name: byId('profile-name').value.trim() } });
      if (data.user) sessionChanged(data); else await Site.refreshUser();
      showFormMessage('Your profile has been updated.', 'success');
    }, 'Saving profile…');
    const reset = byId('account-reset-password');
    if (reset) reset.onclick = async () => {
      reset.disabled = true;
      try { const data = await Site.request('/api/auth/forgot-password', { method: 'POST', json: { email: Site.user.email } }); showFormMessage(data.message || 'Check your inbox for a password-reset link.', 'success', 'security-message'); }
      catch (error) { showFormMessage(error.message, 'error', 'security-message'); }
      finally { if (reset.isConnected) reset.disabled = false; }
    };
    if (byId('account-logout')) byId('account-logout').onclick = logout;
  }
  function billing(data) {
    const plan = data.plan || Site.plans.find(p => p.id === Site.user?.plan_id) || {};
    const usage = data.usage || {};
    const used = Number(usage.used || 0), limit = Number(usage.limit ?? plan.monthly_documents ?? 0);
    const percent = limit ? Math.min(100, Math.max(0, used / limit * 100)) : 0;
    const pending = data.pending_request;
    return `<div class="page-heading"><div><h1>Plan & usage</h1><p class="subtitle">Know what is included and how much you have used.</p></div><a class="button secondary" href="#pricing">Compare plans</a></div><div class="billing-grid"><section class="panel"><div class="section-label">Current subscription</div><div class="billing-plan-name">${esc(plan.name || 'Free')}</div><p class="billing-plan-copy">${count(plan.monthly_documents)} documents per month, up to ${count(plan.max_file_mb)} MB each. Your current allowance is enforced by the server.</p><span class="badge completed">Active</span></section><section class="panel"><div class="section-label">Document allowance</div><div class="usage-value">${count(used)} <small>/ ${count(limit)} used</small></div><div class="usage-meter" role="progressbar" aria-label="Document usage" aria-valuemin="0" aria-valuemax="${limit}" aria-valuenow="${Math.min(used, limit)}"><span style="width:${percent}%"></span></div><div class="usage-reset">${count(usage.remaining ?? Math.max(0, limit - used))} remaining. Resets ${esc(displayDate(usage.period_end))}.</div></section></div>${pending ? `<div class="alert info">Your ${esc(Site.plans.find(p => p.id === pending.plan_id)?.name || 'paid')} plan request is saved. Payments are not connected, so your current plan and allowance remain unchanged.</div>` : ''}<section class="panel"><div class="panel-head"><h2>Explore your next plan</h2><span class="section-label">Monthly plans</span></div>${planCards(true)}<p class="pricing-note">Paid checkout is not active yet. Plan requests are saved for follow-up and never charge you or grant paid access.</p></section>`;
  }
  function checkout(plan) {
    const isFree = Number(plan.amount_cents || 0) === 0;
    return `<section class="checkout-layout"><div class="site-eyebrow">A little more room to write</div><h1>${isFree ? 'Start with Free.' : 'Your plan request.'}</h1><p class="checkout-subtitle">${isFree ? 'Your free workspace includes the same exact and semantic review tools, within its monthly allowance.' : 'Review this plan before saving your interest. Paid checkout is not connected, so no payment is taken and your current plan stays active.'}</p><div class="checkout-grid"><div class="checkout-info"><h2>${isFree ? 'Ready for your next document?' : 'A clear next step.'}</h2><p>${isFree ? 'Open your workspace to upload an Urdu PDF and begin a check.' : 'Save a request for this plan in your account. This is a non-binding request, not a subscription purchase.'}</p><ul class="check-list"><li>No card details collected</li><li>No payment or recurring charge</li><li>${isFree ? 'Free allowance applies immediately' : 'Current allowance stays unchanged'}</li></ul><div id="form-message" class="form-alert" role="alert" hidden></div>${isFree ? '<a class="button full" href="#dashboard">Open workspace</a>' : '<form id="checkout-form"><button type="submit" class="button full">Save plan request</button></form>'}<a class="auth-bottom-link" href="#billing">Back to plan & usage</a></div><aside class="checkout-order"><div class="plan-kicker">Selected plan</div><h2 class="plan-name">${esc(plan.name)}</h2><div class="plan-price">${esc(price(plan))}<small> / month</small></div><p>${isFree ? 'No payment required.' : 'Planned monthly price. Billing is not active.'}</p><div class="checkout-line"><span>Monthly documents</span><strong>${count(plan.monthly_documents)}</strong></div><div class="checkout-line"><span>Maximum file size</span><strong>${count(plan.max_file_mb)} MB</strong></div><div class="checkout-line"><span>Due now</span><strong>${esc(price({ ...plan, amount_cents: 0 }))}</strong></div><p>Your profile and request are saved to your account. Paid access can only activate after a real billing integration is enabled.</p></aside></div></section>`;
  }

  Site.render = async function (page, input) {
    const current = ++generation, hash = location.hash, params = paramsFor(input);
    const currentPage = () => current === generation && hash === location.hash;
    const app = byId('app');
    if (!app) return;
    Site.syncChrome();
    const simple = { home, features, pricing, help };
    if (simple[page]) { app.innerHTML = simple[page](); return; }
    if (page === 'login' || page === 'signup') { app.innerHTML = authPage(page === 'signup', params); bindAuth(page === 'signup', params); return; }
    if (page === 'verify-email') { app.innerHTML = verification(params); bindVerification(params); return; }
    if (page === 'forgot-password' || page === 'reset-password') { app.innerHTML = passwordPage(page === 'reset-password', params); bindPasswordPage(page === 'reset-password', params); return; }
    if (page === 'account') { app.innerHTML = account(); bindAccount(); return; }
    try {
      app.innerHTML = '<div class="site-loading"><div class="spinner" aria-hidden="true"></div><p>Opening your account details…</p></div>';
      if (page === 'billing') {
        const data = await Site.request('/api/billing');
        if (currentPage()) app.innerHTML = billing(data);
        return;
      }
      if (page === 'checkout') {
        const id = params.get('plan') || params.get('id') || 'pro';
        const plan = Site.plans.find(p => p.id === id);
        if (!plan) throw new Error('This plan is not available. Choose a plan from the pricing page.');
        if (!currentPage()) return;
        app.innerHTML = checkout(plan);
        bindForm('checkout-form', async () => {
          const data = await Site.request('/api/billing/checkout', { method: 'POST', json: { plan_id: plan.id } });
          showFormMessage(data.message || 'Your plan request has been saved. No payment was taken and your current allowance is unchanged.', 'success');
          byId('checkout-form').hidden = true;
        }, 'Saving request…');
        return;
      }
      throw new Error('This page is not available.');
    } catch (error) {
      if (currentPage()) app.innerHTML = `<section class="site-error"><h1>This page could not load.</h1><p>${esc(error.message)}</p><div class="site-action-row"><a class="button" href="#${Site.user ? 'dashboard' : 'login'}">${Site.user ? 'Open workspace' : 'Log in'}</a><a class="button secondary" href="#pricing">View plans</a></div></section>`;
    }
  };
  Site.renderPlanCards = planCards;
  Site.logout = logout;
  window.AsloobSite = Site;
})();
