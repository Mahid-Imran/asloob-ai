import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { api } from "../lib/api";
import { useAuth } from "../context/AuthContext";
import { Alert, Icon } from "../components/UI";
import DepthSurface from "../components/DepthSurface";

export const money = (plan) =>
  new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: plan.currency || "USD",
    maximumFractionDigits: Number(plan.amount_cents || 0) % 100 ? 2 : 0,
  }).format(Number(plan.amount_cents || 0) / 100);
export const displayDate = (value) =>
  value
    ? new Date(
        typeof value === "number" ? value * 1000 : value,
      ).toLocaleDateString(undefined, {
        month: "short",
        day: "numeric",
        year: "numeric",
      })
    : "the next usage period";
const number = (value) => Number(value || 0).toLocaleString();
const workspaceFor = (user) =>
  user ? (user.email_verified ? "/dashboard" : "/verify-email") : "/signup";
export function useMountedPage() {
  const mounted = useRef(true);
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);
  return mounted;
}

export function safeNextDestination(value, plans = []) {
  if (typeof value !== "string" || value.length > 512) return "";
  const destination = value.replace(/^#?\/?/, "");
  if (/^(dashboard|checker|reports|system|account|billing)$/.test(destination))
    return `/${destination}`;
  if (/^report\/[A-Za-z0-9_-]{1,128}$/.test(destination))
    return `/${destination}`;
  if (destination.startsWith("checkout?")) {
    const params = new URLSearchParams(destination.slice(9));
    const plan = params.get("plan");
    if (
      [...params.keys()].length === 1 &&
      plans.some((item) => item.id === plan)
    )
      return `/checkout?plan=${encodeURIComponent(plan)}`;
  }
  return "";
}

function StartLink({ className = "button", children }) {
  const { user } = useAuth();
  return (
    <Link className={className} to={workspaceFor(user)}>
      {children || (user ? "Open workspace" : "Start for free")}
    </Link>
  );
}

function ReportPreview() {
  const [mode, setMode] = useState("exact");
  return (
    <DepthSurface className="report-preview-wrap">
      <div className="preview-floating-note">
        <Icon name="ShieldCheck" size={18} />
        <span>Your writing. Your confidence.</span>
      </div>
      <div className="report-preview depth-plane" data-active-mode={mode}>
        <div className="preview-window-bar">
          <span className="preview-window-dots">
            <i />
            <i />
            <i />
          </span>
          <span>ORIGINALITY REPORT</span>
          <Icon name="MoreHorizontal" size={18} />
        </div>
        <div className="preview-mode-switch" role="group" aria-label="Example report view">
          <button type="button" aria-pressed={mode === "exact"} onClick={() => setMode("exact")}><Icon name="ScanText" size={15} />Exact matches</button>
          <button type="button" aria-pressed={mode === "semantic"} onClick={() => setMode("semantic")}><Icon name="Sparkles" size={15} />Meaning insights</button>
        </div>
        <div className="preview-document-heading">
          <div className="document-icon">
            <Icon name="FileText" size={23} />
          </div>
          <div>
            <strong>My Urdu research.pdf</strong>
            <small>Illustrative report preview</small>
          </div>
          <span className="badge success">Reviewed</span>
        </div>
        <div className="preview-document-copy" lang="ur" dir="rtl">
          ہر لفظ کی اپنی پہچان ہے۔
          <br />
          {mode === "exact" ? <mark>اپنی تحریر کو نئی نظر سے دیکھیے۔</mark> : <span>اپنی تحریر کو نئی نظر سے دیکھیے۔</span>}
          <br />
          {mode === "semantic" ? <mark className="semantic-highlight">خیال اور اظہار کا فرق سمجھیے۔</mark> : <span>خیال اور اظہار کا فرق سمجھیے۔</span>}
        </div>
        <p className="preview-context" aria-live="polite">{mode === "exact" ? "Exact matches compare the words. This is the main similarity score." : "Meaning insights compare related ideas. They stay separate from the exact score."}</p>
        <div className="preview-score-grid">
          <div>
            <span className="preview-label">
              <i className="color-dot exact" />
              Exact similarity
            </span>
            <strong>
              24<small>%</small>
            </strong>
            <div className="mini-track">
              <span style={{ width: "24%" }} />
            </div>
          </div>
          <div>
            <span className="preview-label">
              <i className="color-dot semantic" />
              Semantic coverage
            </span>
            <strong>
              18<small>%</small>
            </strong>
            <div className="mini-track semantic">
              <span style={{ width: "18%" }} />
            </div>
          </div>
        </div>
        <p className="preview-disclaimer">
          <Icon name="Info" size={14} />
          Example values. Your results come from your document.
        </p>
      </div>
      <div className="preview-floating-card">
        <div className="icon-tile mint">
          <Icon name="ScanText" size={23} />
        </div>
        <div>
          <strong>Clarity in every sentence</strong>
          <span>Exact words. Separate semantic insights.</span>
        </div>
      </div>
    </DepthSurface>
  );
}

function FeatureCard({ icon, title, children, className = "" }) {
  return (
    <article className={`feature-card ${className}`}>
      <div className="icon-tile">
        <Icon name={icon} size={25} />
      </div>
      <h3>{title}</h3>
      <p>{children}</p>
    </article>
  );
}

function FinalCTA() {
  return (
    <section className="site-container section">
      <div className="final-cta">
        <div>
          <div className="eyebrow light">A little clarity goes a long way</div>
          <h2>Let your original voice stand out.</h2>
          <p>Your next draft deserves a closer look.</p>
        </div>
        <StartLink className="button button-light">
          Create your workspace
        </StartLink>
      </div>
    </section>
  );
}

export function HomePage() {
  return (
    <>
      <section className="site-container site-hero">
        <div className="hero-copy">
          <div className="hero-kicker">
            <span className="kicker-line" />
            Built for the Urdu word
          </div>
          <h1>
            Your words.
            <br />
            Your original voice.
            <br />
            <em>Write with clarity.</em>
          </h1>
          <p className="hero-description">
            A thoughtful workspace for your Urdu writing. Check originality,
            understand the evidence, and improve your words—with every change
            in your hands.
          </p>
          <div className="hero-actions">
            <StartLink />
            <Link className="button secondary" to="/features">
              <Icon name="CirclePlay" size={19} />
              See how it works
            </Link>
          </div>
          <div className="hero-assurances">
            <span>
              <Icon name="Check" size={16} />
              No credit card needed
            </span>
            <span>
              <Icon name="LockKeyhole" size={15} />
              Private report history
            </span>
          </div>
        </div>
        <div className="hero-visual">
          <div className="hero-orbit" />
          <ReportPreview />
        </div>
      </section>
      <section className="benefit-band">
        <div className="site-container benefit-band-inner">
          <div>
            <Icon name="Languages" size={23} />
            <span>
              Made for <strong>Urdu writing</strong>
            </span>
          </div>
          <div>
            <Icon name="SearchCheck" size={23} />
            <span>
              Exact matching, <strong>measured clearly</strong>
            </span>
          </div>
          <div>
            <Icon name="Sparkles" size={23} />
            <span>
              Meaning, <strong>shown separately</strong>
            </span>
          </div>
          <div>
            <Icon name="FolderLock" size={23} />
            <span>
              Reports in <strong>your own account</strong>
            </span>
          </div>
        </div>
      </section>
      <section className="site-container section">
        <div className="section-heading centered">
          <span className="eyebrow">More context. Better judgment.</span>
          <h2>
            There’s a story behind
            <br />
            every matching sentence.
          </h2>
          <p>
            Go beyond a percentage. Understand what matched, how it matched, and
            what deserves a closer look.
          </p>
        </div>
        <div className="feature-grid">
          <FeatureCard icon="ScanText" title="Find the exact words">
            Identify wording that appears in the connected reference collection.
            Your main similarity score counts exact-matched words only.
          </FeatureCard>
          <FeatureCard icon="Sparkles" title="Understand the meaning">
            Explore passages that express similar ideas. Semantic insights stay
            separate, so your exact similarity score stays clear.
          </FeatureCard>
          <FeatureCard icon="PanelsTopLeft" title="Review the evidence">
            Compare sentences, follow available source links, and filter your
            results. Keep your reports together in a private workspace.
          </FeatureCard>
        </div>
      </section>
      <section className="section soft-section">
        <div className="site-container workflow-section">
          <div className="workflow-story">
            <span className="eyebrow">
              A simple part of your writing process
            </span>
            <h2>
              From your document
              <br />
              to a more informed review.
            </h2>
            <p>
              Bring your draft. We’ll help you see it with fresh eyes. Analysis
              runs in the background while you continue working.
            </p>
            <Link className="text-link" to="/features">
              Explore all features
            </Link>
            <div className="urdu-quote" lang="ur" dir="rtl">
              آپ کے الفاظ، آپ کی پہچان۔
              <span>Your words carry your identity.</span>
            </div>
          </div>
          <div className="workflow-steps">
            {[
              [
                "Upload",
                "Choose your document",
                "Upload a text-based Urdu PDF, up to 25 MB.",
              ],
              [
                "SearchCheck",
                "Let the two checks work",
                "We compare exact text first, then review semantic meaning.",
              ],
              [
                "FileCheck2",
                "Explore your report",
                "Review sentence comparisons, filter matches, and export your evidence.",
              ],
            ].map(([icon, title, copy]) => (
              <div className="workflow-step" key={title}>
                <div className="workflow-step-icon">
                  <Icon name={icon} size={24} />
                </div>
                <div>
                  <h3>{title}</h3>
                  <p>{copy}</p>
                </div>
                <Icon name="Check" size={17} />
              </div>
            ))}
          </div>
        </div>
      </section>
      <section className="site-container section">
        <div className="privacy-feature">
          <div className="privacy-feature-icon">
            <Icon name="ShieldCheck" size={45} />
          </div>
          <div>
            <span className="eyebrow">Built around your account</span>
            <h2>Your workspace belongs to you.</h2>
            <p>
              Verified access, private reports, and clear monthly usage.
              After similarity analysis, analysed Urdu sentences are processed locally by Qwen3 for writing recommendations. Rewriting requires your confirmation and approval. Temporary upload files are removed after analysis. A private source copy is kept with your report for optional rewriting and DOCX export; deleting the report removes that copy. Your
              evidence stays available in your account.
            </p>
          </div>
          <Link className="button secondary" to="/pricing">
            Explore the plans
          </Link>
        </div>
      </section>
      <FinalCTA />
    </>
  );
}

export function FeaturesPage() {
  return (
    <>
      <section className="site-container page-intro">
        <span className="eyebrow">The details make the difference</span>
        <h1>
          A thoughtful review.
          <br />
          <em>From words to meaning.</em>
        </h1>
        <p>
          Two distinct checks, one clear workspace. Understand the evidence
          before drawing a conclusion.
        </p>
      </section>
      <section className="site-container section compact-top">
        <div className="feature-grid two">
          <FeatureCard icon="ScanText" title="Exact text matching">
            Normalized Urdu sentences are checked against the full connected
            Qdrant reference collection. Your main similarity percentage is the
            share of checked words that match exactly.
          </FeatureCard>
          <FeatureCard icon="Sparkles" title="Separate semantic insights">
            Meaning-based matches come from a separate embedding index. Their
            coverage and sentence confidence are shown independently and never
            added to the exact similarity percentage.
          </FeatureCard>
        </div>
      </section>
      <section className="section soft-section">
        <div className="site-container workflow-section">
          <ReportPreview />
          <div>
            <span className="eyebrow">Evidence you can actually explore</span>
            <h2>
              Read the passage.
              <br />
              See the source.
              <br />
              Keep the context.
            </h2>
            <p className="section-copy">
              Your report brings the uploaded sentence, its reference passage,
              the page number, and available source links together. Filters make
              it easy to focus on exact matches, semantic matches, or unmatched
              text.
            </p>
            <ul className="check-list">
              <li>
                <Icon name="Check" size={17} />
                Exact similarity remains the primary percentage
              </li>
              <li>
                <Icon name="Check" size={17} />
                Semantic evidence is a separate review signal
              </li>
              <li>
                <Icon name="Check" size={17} />
                Quotations and shared phrases can match, too
              </li>
            </ul>
            <p className="muted small">
              Similarity provides evidence for review; it does not by itself
              establish plagiarism.
            </p>
          </div>
        </div>
      </section>
      <section className="site-container section">
        <div className="section-heading">
          <span className="eyebrow">Keep your review moving</span>
          <h2>Everything around your next draft.</h2>
        </div>
        <div className="feature-grid">
          <FeatureCard icon="BadgeCheck" title="Verified account access">
            Confirm your email with a verification link or configured Google
            sign-in. Your report history is linked to your own account.
          </FeatureCard>
          <FeatureCard icon="LoaderCircle" title="Background analysis">
            Navigate between screens while your submitted document is analyzed.
            Return to its saved status and report when it is ready.
          </FeatureCard>
          <FeatureCard icon="ChartNoAxesCombined" title="Clear plans and usage">
            See your monthly allowance, remaining analyses, and renewal date.
            Failed analyses release their reserved allowance.
          </FeatureCard>
        </div>
      </section>
      <FinalCTA />
    </>
  );
}

export function PlanCards({ compact = false }) {
  const { user, plans } = useAuth();
  if (!plans.length)
    return (
      <Alert tone="info">
        The plan catalog is temporarily unavailable. Refresh the page to try
        again.
      </Alert>
    );
  return (
    <div className={`pricing-grid${compact ? " compact" : ""}`}>
      {plans.map((plan) => {
        const free = Number(plan.amount_cents || 0) === 0;
        const current = user?.plan_id === plan.id;
        const destination =
          current || free
            ? workspaceFor(user)
            : `/checkout?plan=${encodeURIComponent(plan.id)}`;
        return (
          <article
            className={`plan-card ${plan.id === "pro" ? "featured" : ""}`}
            key={plan.id}
          >
            {plan.id === "pro" && (
              <span className="plan-recommendation">
                For a regular writing rhythm
              </span>
            )}
            <div className="plan-card-heading">
              <span className="eyebrow">
                {current
                  ? "Your current plan"
                  : free
                    ? "A place to begin"
                    : "Planned launch plan"}
              </span>
              <Icon
                name={
                  free ? "Leaf" : plan.id === "pro" ? "Sparkles" : "Layers3"
                }
                size={24}
              />
            </div>
            <h2>{plan.name}</h2>
            <p className="plan-description">
              {free
                ? "Make room for a more thoughtful first review."
                : plan.id === "pro"
                  ? "More space for your writing and research."
                  : "A larger allowance for ongoing document work."}
            </p>
            <div className="plan-price">
              {money(plan)}
              <span>/ month</span>
            </div>
            <p className="plan-billing-note">
              {free
                ? "Free account. No card required."
                : "Planned price. Payments are not connected."}
            </p>
            <Link
              className={`button full ${plan.id === "pro" ? "" : "secondary"}`}
              to={destination}
            >
              {current
                ? "Open workspace"
                : free
                  ? "Start for free"
                  : "View plan details"}
            </Link>
            <div className="plan-allowance">
              <strong>{number(plan.monthly_documents)}</strong> document
              analyses / month
            </div>
            <ul className="check-list">
              <li>
                <Icon name="Check" size={16} />
                Up to {number(plan.max_file_mb)} MB per PDF
              </li>
              {(plan.features || [])
                .filter((feature) => !/^\d+ PDF analyses/.test(feature))
                .map((feature) => (
                  <li key={feature}>
                    <Icon name="Check" size={16} />
                    {feature}
                  </li>
                ))}
            </ul>
          </article>
        );
      })}
    </div>
  );
}

const faq = [
  [
    "How is the similarity percentage calculated?",
    "Only exact-matched words count toward the main similarity percentage. Semantic coverage is shown separately and is never added to that percentage.",
  ],
  [
    "Does a semantic match prove copying?",
    "No. Similar meaning is a signal for review and can include false positives. Read the uploaded sentence, reference passage, and available source before drawing conclusions.",
  ],
  [
    "Which documents can I check?",
    "Use a PDF with selectable Urdu text, up to 25 MB. Image-only or scanned pages need OCR before they can be analyzed.",
  ],
  [
    "How do I verify my email?",
    "Open the verification link sent to your address. When Google sign-in is configured, verified Gmail or Google Workspace accounts can also verify your identity. Other Google account addresses may require an email link.",
  ],
  [
    "Will requesting a paid plan charge me?",
    "No. Paid checkout is not connected yet. A plan request saves your interest in your account. It does not collect card details, take payment, or activate a paid allowance.",
  ],
  [
    "What happens when I reach my allowance?",
    "New analyses are paused until the next monthly usage period or a larger active plan. Usage periods follow the UTC calendar month. Failed analyses release their reserved allowance.",
  ],
];
function FAQ({ all = true }) {
  return (
    <div className="faq-list">
      {(all ? faq : faq.slice(0, 4)).map(([question, answer]) => (
        <details className="faq-item" key={question}>
          <summary>
            {question}
            <Icon name="Plus" size={19} />
          </summary>
          <p>{answer}</p>
        </details>
      ))}
    </div>
  );
}
export function PricingPage() {
  return (
    <>
      <section className="site-container page-intro centered">
        <span className="eyebrow">Room for your next draft</span>
        <h1>
          Start with clarity.
          <br />
          <em>Grow at your own pace.</em>
        </h1>
        <p>
          Every plan keeps exact matching and semantic review clearly separated.
          Choose the allowance that fits your writing.
        </p>
        <div className="pricing-period">
          Monthly plans <span>No card needed to start</span>
        </div>
      </section>
      <section className="site-container section compact-top">
        <PlanCards />
        <p className="pricing-footnote">
          <Icon name="Info" size={17} />
          Paid plans are in setup. Saving a request does not charge you or
          change your current allowance.
        </p>
      </section>
      <section className="site-container section faq-section">
        <div className="section-heading">
          <span className="eyebrow">A few things to know</span>
          <h2>
            Clear answers.
            <br />
            No fine-print surprises.
          </h2>
          <p>
            Still exploring? Start with a free account and your next Urdu
            document.
          </p>
        </div>
        <FAQ />
      </section>
    </>
  );
}
export function HelpPage() {
  return (
    <>
      <section className="site-container page-intro centered">
        <span className="eyebrow">Help & guidance</span>
        <h1>
          A little context
          <br />
          <em>for your next check.</em>
        </h1>
        <p>
          Find answers about documents, similarity scores, verification, and
          your account.
        </p>
      </section>
      <section className="site-container section compact-top help-layout">
        <div>
          <div className="help-category">
            <Icon name="BookOpen" size={22} />
            <h2>Using Asloob</h2>
          </div>
          <FAQ />
        </div>
        <aside className="panel help-aside">
          <div className="icon-tile">
            <Icon name="LifeBuoy" size={25} />
          </div>
          <h3>Need help getting back in?</h3>
          <p>
            Request a fresh email link and check your spam folder. Verification
            and reset links expire and can only be used once.
          </p>
          <Link className="button secondary full" to="/forgot-password">
            Reset your password
          </Link>
          <Link className="text-link" to="/verify-email">
            Resend verification email
          </Link>
        </aside>
      </section>
    </>
  );
}

function PasswordField({
  label = "Password",
  id = "password",
  value,
  onChange,
  confirm = false,
  login = false,
}) {
  const [visible, setVisible] = useState(false);
  return (
    <div className="form-field">
      <label htmlFor={id}>{label}</label>
      <div className="password-input">
        <input
          id={id}
          name={id}
          type={visible ? "text" : "password"}
          value={value}
          onChange={onChange}
          required
          minLength={login ? 1 : 12}
          maxLength={128}
          autoComplete={login ? "current-password" : "new-password"}
          placeholder={
            confirm
              ? "Enter your password again"
              : login
                ? "Enter your password"
                : "Create a strong password"
          }
        />
        <button
          className="password-toggle"
          type="button"
          aria-label={`${visible ? "Hide" : "Show"} ${label.toLowerCase()}`}
          aria-pressed={visible}
          onClick={() => setVisible(!visible)}
        >
          <Icon name={visible ? "EyeOff" : "Eye"} size={18} />
        </button>
      </div>
      {!confirm && !login && <small>Use at least 12 characters.</small>}
    </div>
  );
}
function AuthStory({ signup }) {
  return (
    <aside className="auth-story">
      <div className="eyebrow light">A space for your original voice</div>
      <h1>
        {signup ? (
          <>
            Every first draft
            <br />
            deserves a<br />
            <em>clear perspective.</em>
          </>
        ) : (
          <>
            Welcome back
            <br />
            to your words.
            <br />
            <em>Make them count.</em>
          </>
        )}
      </h1>
      <p>
        Bring your writing, find the evidence, and make your next draft more
        considered.
      </p>
      <div className="auth-story-urdu" lang="ur" dir="rtl">
        آپ کے الفاظ،
        <br />
        آپ کی پہچان۔
      </div>
      <div className="auth-story-note">
        <Icon name="ShieldCheck" size={23} />
        <span>
          Your own workspace.
          <br />
          <strong>Your original voice.</strong>
        </span>
      </div>
    </aside>
  );
}
function GoogleSignIn() {
  const { config } = useAuth();
  return (
    <>
      <button
        type="button"
        className="google-button"
        disabled={!config.google_enabled}
        onClick={() => {
          window.location.assign("/api/auth/google/start");
        }}
      >
        <span className="google-letter" aria-hidden="true">
          G
        </span>
        Continue with Google
      </button>
      {!config.google_enabled && (
        <p className="provider-note">
          Google sign-in is available once the site owner connects it.
        </p>
      )}
    </>
  );
}
function authQuery(params, plans) {
  const query = new URLSearchParams();
  const next = safeNextDestination(params.get("next"), plans);
  if (next) query.set("next", next);
  if (plans.some((plan) => plan.id === params.get("plan")))
    query.set("plan", params.get("plan"));
  return query.size ? `?${query}` : "";
}
function AuthPage({ signup = false }) {
  const { user, plans, config, setSession } = useAuth();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const [form, setForm] = useState({
    name: "",
    email: "",
    password: "",
    confirm: "",
  });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(
    params.get("error")
      ? "Google sign-in could not be completed. Try again or use your email and password."
      : "",
  );
  const mounted = useMountedPage();
  const change = (key) => (event) =>
    setForm((current) => ({ ...current, [key]: event.target.value }));
  async function submit(event) {
    event.preventDefault();
    if (busy) return;
    setError("");
    if (signup && form.password !== form.confirm) {
      setError("Your passwords do not match. Please enter them again.");
      return;
    }
    setBusy(true);
    try {
      const json = { email: form.email.trim(), password: form.password };
      if (signup) json.name = form.name.trim();
      const result = await api(`/api/auth/${signup ? "signup" : "login"}`, {
        method: "POST",
        json,
      });
      if (!mounted.current) return;
      setSession(result);
      let destination = "/verify-email";
      if (result.user?.email_verified)
        destination =
          safeNextDestination(params.get("next"), plans) ||
          (plans.some((plan) => plan.id === params.get("plan"))
            ? `/checkout?plan=${encodeURIComponent(params.get("plan"))}`
            : "/dashboard");
      else if (result.verification_sent === false)
        destination += "?delivery=failed";
      navigate(destination, { replace: true });
    } catch (failure) {
      if (mounted.current) setError(failure.message);
    } finally {
      if (mounted.current) setBusy(false);
    }
  }
  if (user?.email_verified)
    return (
      <section className="auth-single">
        <div className="auth-card">
          <div className="icon-tile">
            <Icon name="BadgeCheck" size={27} />
          </div>
          <h1>You’re already signed in.</h1>
          <p>Your workspace is ready when you are.</p>
          <Link className="button full" to="/dashboard">
            Open workspace
          </Link>
        </div>
      </section>
    );
  const query = authQuery(params, plans);
  return (
    <div className="auth-layout">
      <AuthStory signup={signup} />
      <section className="auth-form-section">
        <div className="auth-card">
          <div className="auth-card-kicker">
            {signup ? "YOUR ORIGINALITY WORKSPACE" : "GOOD TO SEE YOU AGAIN"}
          </div>
          <h1>{signup ? "Create your account." : "Welcome back."}</h1>
          <p className="auth-subtitle">
            {signup ? (
              <>
                Already have an account?{" "}
                <Link to={`/login${query}`}>Log in</Link>
              </>
            ) : (
              <>
                New to Asloob?{" "}
                <Link to={`/signup${query}`}>Start for free</Link>
              </>
            )}
          </p>
          <GoogleSignIn />
          <div className="form-divider">
            <span>or continue with email</span>
          </div>
          {error && <Alert tone="error">{error}</Alert>}
          <form onSubmit={submit} className="account-form">
            {signup && (
              <div className="form-field">
                <label htmlFor="full-name">Full name</label>
                <input
                  id="full-name"
                  value={form.name}
                  onChange={change("name")}
                  minLength={2}
                  maxLength={80}
                  autoComplete="name"
                  placeholder="How should we address you?"
                  required
                  disabled={busy}
                />
              </div>
            )}
            <div className="form-field">
              <label htmlFor="email">Email address</label>
              <input
                id="email"
                name="email"
                type="email"
                value={form.email}
                onChange={change("email")}
                maxLength={254}
                autoComplete="username"
                placeholder={
                  config.gmail_only ? "you@gmail.com" : "you@example.com"
                }
                required
                disabled={busy}
              />
              {signup && config.gmail_only && (
                <small>This workspace accepts Gmail addresses.</small>
              )}
            </div>
            <PasswordField
              value={form.password}
              onChange={change("password")}
              login={!signup}
            />
            {signup ? (
              <PasswordField
                label="Confirm password"
                id="confirm-password"
                value={form.confirm}
                onChange={change("confirm")}
                confirm
              />
            ) : (
              <div className="form-actions">
                <span>Use your verified account email</span>
                <Link to="/forgot-password">Forgot password?</Link>
              </div>
            )}
            <button type="submit" className="button full" disabled={busy}>
              {busy ? (
                <>
                  <Icon name="LoaderCircle" size={18} className="spin" />
                  {signup ? "Creating your account…" : "Signing in…"}
                </>
              ) : signup ? (
                "Create free account"
              ) : (
                "Log in"
              )}
            </button>
          </form>
          <p className="auth-fine-print">
            <Icon name="LockKeyhole" size={14} />
            {signup
              ? "We’ll email a link to confirm this address belongs to you. No credit card required."
              : "Secure account access for your writing and private reports."}
          </p>
        </div>
      </section>
    </div>
  );
}
export function LoginPage() {
  return <AuthPage key="login" />;
}
export function SignupPage() {
  return <AuthPage key="signup" signup />;
}

function DevelopmentInbox() {
  const { config } = useAuth();
  if (!config.development) return null;
  let href = "http://127.0.0.1:8025";
  try {
    const url = new URL(config.mailbox_url || href);
    if (
      ["http:", "https:"].includes(url.protocol) &&
      ["localhost", "127.0.0.1", "[::1]"].includes(url.hostname) &&
      !url.username &&
      !url.password
    )
      href = url.href;
  } catch {
    /* Use the local default. */
  }
  return (
    <div className="development-inbox">
      <Icon name="Mail" size={18} />
      <div>
        <strong>Local development inbox</strong>
        <p>
          Test messages are captured locally rather than delivered to Gmail.
        </p>
        <a
          className="text-link"
          href={href}
          target="_blank"
          rel="noopener noreferrer"
        >
          Open test email inbox
        </a>
      </div>
    </div>
  );
}
export function VerifyEmailPage() {
  const mounted = useMountedPage();
  const { user, refreshUser } = useAuth();
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const token = params.get("token");
  const [email, setEmail] = useState("");
  const [busy, setBusy] = useState(false);
  const [verified, setVerified] = useState(false);
  const [message, setMessage] = useState(
    params.get("delivery") === "failed"
      ? "Your account was created, but the email could not be delivered. Please try resending it."
      : "",
  );
  const [error, setError] = useState("");
  async function submit(event) {
    event.preventDefault();
    if (busy) return;
    setError("");
    setMessage("");
    setBusy(true);
    try {
      if (token) {
        await api("/api/auth/verify-email", {
          method: "POST",
          json: { token },
        });
        if (!mounted.current) return;
        await refreshUser();
        if (!mounted.current) return;
        setVerified(true);
        navigate("/verify-email", { replace: true });
      } else {
        const result = await api("/api/auth/resend-verification", {
          method: "POST",
          json: { email: user?.email || email.trim() },
        });
        if (mounted.current) setMessage(result.message);
      }
    } catch (failure) {
      if (mounted.current) setError(failure.message);
    } finally {
      if (mounted.current) setBusy(false);
    }
  }
  const success = !token && (verified || user?.email_verified);
  return (
    <section className="auth-single">
      <div className="auth-card verification-card">
        <div className={`auth-symbol ${success ? "success" : ""}`}>
          <Icon name={success ? "BadgeCheck" : "MailCheck"} size={33} />
        </div>
        <span className="eyebrow">One small step for your account</span>
        <h1>
          {success
            ? "Your email is verified."
            : token
              ? "Confirm your email."
              : "Check your inbox."}
        </h1>
        <p>
          {success ? (
            "Your workspace is ready. Bring your next Urdu document and explore it with a clearer perspective."
          ) : token ? (
            "Confirm that this email address belongs to you to activate your account."
          ) : (
            <>
              Open the verification message
              {user?.email ? (
                <>
                  {" "}
                  sent to <strong>{user.email}</strong>
                </>
              ) : (
                ""
              )}{" "}
              and follow its link to activate your account.
            </>
          )}
        </p>
        {error && <Alert tone="error">{error}</Alert>}
        {message && <Alert tone="info">{message}</Alert>}
        {success ? (
          <Link className="button full" to={user ? "/dashboard" : "/login"}>
            {user ? "Open workspace" : "Log in to continue"}
          </Link>
        ) : (
          <form onSubmit={submit}>
            {!token && !user && (
              <div className="form-field">
                <label htmlFor="verify-email-address">Email address</label>
                <input
                  id="verify-email-address"
                  type="email"
                  required
                  value={email}
                  onChange={(event) => setEmail(event.target.value)}
                  maxLength={254}
                  autoComplete="email"
                />
              </div>
            )}
            <button className="button full" type="submit" disabled={busy}>
              {busy
                ? "Please wait…"
                : token
                  ? "Verify email address"
                  : "Resend verification email"}
            </button>
          </form>
        )}
        {!success && (
          <p className="auth-fine-print">
            Links expire after 24 hours and can only be used once. Check your
            spam folder if the message has not arrived.
          </p>
        )}
        <DevelopmentInbox />
        <Link className="back-link" to="/login">
          Back to log in
        </Link>
      </div>
    </section>
  );
}

export function ForgotPasswordPage() {
  const mounted = useMountedPage();
  const [email, setEmail] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  async function submit(event) {
    event.preventDefault();
    if (busy) return;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const result = await api("/api/auth/forgot-password", {
        method: "POST",
        json: { email: email.trim() },
      });
      if (mounted.current) setMessage(result.message);
    } catch (failure) {
      if (mounted.current) setError(failure.message);
    } finally {
      if (mounted.current) setBusy(false);
    }
  }
  return (
    <section className="auth-single">
      <div className="auth-card">
        <div className="auth-symbol">
          <Icon name="KeyRound" size={31} />
        </div>
        <span className="eyebrow">Account recovery</span>
        <h1>Let’s get you back in.</h1>
        <p>
          Enter your account email. If it is registered, we’ll send you a link
          to choose a new password.
        </p>
        {error && <Alert tone="error">{error}</Alert>}
        {message && <Alert tone="success">{message}</Alert>}
        <form onSubmit={submit}>
          <div className="form-field">
            <label htmlFor="recovery-email">Email address</label>
            <input
              id="recovery-email"
              type="email"
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              required
              autoComplete="email"
              maxLength={254}
              placeholder="you@example.com"
            />
          </div>
          <button className="button full" type="submit" disabled={busy}>
            {busy ? "Sending instructions…" : "Send reset link"}
          </button>
        </form>
        <DevelopmentInbox />
        <Link className="back-link" to="/login">
          Back to log in
        </Link>
      </div>
    </section>
  );
}
export function ResetPasswordPage() {
  const mounted = useMountedPage();
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const { setSession } = useAuth();
  const token = params.get("token");
  const [form, setForm] = useState({ password: "", confirm: "" });
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);
  const [error, setError] = useState("");
  async function submit(event) {
    event.preventDefault();
    if (busy) return;
    setError("");
    if (form.password !== form.confirm) {
      setError("Your passwords do not match. Please enter them again.");
      return;
    }
    setBusy(true);
    try {
      await api("/api/auth/reset-password", {
        method: "POST",
        json: { token, password: form.password },
      });
      if (!mounted.current) return;
      setSession({ user: null, csrf_token: null });
      setDone(true);
      navigate("/reset-password", { replace: true });
    } catch (failure) {
      if (mounted.current) setError(failure.message);
    } finally {
      if (mounted.current) setBusy(false);
    }
  }
  return (
    <section className="auth-single">
      <div className="auth-card">
        <div className="auth-symbol">
          <Icon name={done ? "BadgeCheck" : "LockKeyhole"} size={31} />
        </div>
        <span className="eyebrow">A fresh start</span>
        <h1>{done ? "Password updated." : "Choose a new password."}</h1>
        <p>
          {done
            ? "Your previous sessions have been signed out. Log in with your new password to continue."
            : "Use a strong password to keep your writing and reports private."}
        </p>
        {error && <Alert tone="error">{error}</Alert>}
        {done ? (
          <Link className="button full" to="/login">
            Log in
          </Link>
        ) : !token ? (
          <>
            <Alert tone="info">
              Open the reset link from your email, or request a new one.
            </Alert>
            <Link className="button full" to="/forgot-password">
              Request reset link
            </Link>
          </>
        ) : (
          <form onSubmit={submit}>
            <PasswordField
              label="New password"
              id="new-password"
              value={form.password}
              onChange={(event) =>
                setForm((current) => ({
                  ...current,
                  password: event.target.value,
                }))
              }
            />
            <PasswordField
              label="Confirm new password"
              id="confirm-password"
              value={form.confirm}
              onChange={(event) =>
                setForm((current) => ({
                  ...current,
                  confirm: event.target.value,
                }))
              }
              confirm
            />
            <button className="button full" disabled={busy} type="submit">
              {busy ? "Updating password…" : "Reset password"}
            </button>
          </form>
        )}
        <Link className="back-link" to="/login">
          Back to log in
        </Link>
      </div>
    </section>
  );
}
