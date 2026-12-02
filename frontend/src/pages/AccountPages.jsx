import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { api } from "../lib/api";
import { useAuth } from "../context/AuthContext";
import { Alert, Icon, PageHeading, Spinner } from "../components/UI";
import { displayDate, money, PlanCards, useMountedPage } from "./PublicPages";

const number = (value) => Number(value || 0).toLocaleString();

export function AccountPage() {
  const { user, plans, setSession, logout } = useAuth();
  const mounted = useMountedPage();
  const identity = useRef(user?.id);
  identity.current = user?.id;
  const navigate = useNavigate();
  const [name, setName] = useState(user?.name || "");
  const [busy, setBusy] = useState(false);
  const [resetBusy, setResetBusy] = useState(false);
  const [logoutBusy, setLogoutBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [securityMessage, setSecurityMessage] = useState("");
  const [securityError, setSecurityError] = useState("");
  useEffect(() => setName(user?.name || ""), [user?.id, user?.name]);
  async function save(event) {
    event.preventDefault();
    if (busy) return;
    setBusy(true);
    setError("");
    setMessage("");
    const owner = user.id;
    try {
      const result = await api("/api/account/profile", {
        method: "PATCH",
        json: { name: name.trim() },
      });
      if (!mounted.current || identity.current !== owner) return;
      setSession(result);
      setMessage("Your profile has been updated.");
    } catch (failure) {
      if (mounted.current) setError(failure.message);
    } finally {
      if (mounted.current) setBusy(false);
    }
  }
  async function requestReset() {
    setResetBusy(true);
    setSecurityError("");
    setSecurityMessage("");
    try {
      const result = await api("/api/auth/forgot-password", {
        method: "POST",
        json: { email: user.email },
      });
      if (mounted.current)
        setSecurityMessage(
          result.message || "Check your inbox for a password-reset link.",
        );
    } catch (failure) {
      if (mounted.current) setSecurityError(failure.message);
    } finally {
      if (mounted.current) setResetBusy(false);
    }
  }
  async function signOut() {
    setLogoutBusy(true);
    setSecurityError("");
    try {
      await logout();
      navigate("/home");
    } catch (failure) {
      setSecurityError(failure.message);
      setLogoutBusy(false);
    }
  }
  if (!user) return null;
  return (
    <>
      <PageHeading
        title="My account"
        description="A little space for your profile and account preferences."
      />
      {!user.email_verified && (
        <Alert tone="info">
          Your email still needs verification.{" "}
          <Link to="/verify-email">Open verification options</Link> before
          starting an analysis.
        </Alert>
      )}
      <div className="settings-grid">
        <section className="panel profile-panel">
          <div className="panel-heading">
            <div className="icon-tile">
              <Icon name="UserRound" size={23} />
            </div>
            <div>
              <h2>Personal information</h2>
              <p>Make your workspace feel like yours.</p>
            </div>
          </div>
          {error && <Alert tone="error">{error}</Alert>}
          {message && <Alert tone="success">{message}</Alert>}
          <form onSubmit={save} className="profile-form">
            <div className="form-field">
              <label htmlFor="profile-name">Full name</label>
              <input
                id="profile-name"
                value={name}
                onChange={(event) => setName(event.target.value)}
                autoComplete="name"
                minLength={2}
                maxLength={80}
                required
                disabled={busy}
              />
            </div>
            <div className="form-field">
              <label htmlFor="profile-email">Email address</label>
              <div className="input-with-status">
                <input
                  id="profile-email"
                  value={user.email}
                  readOnly
                  autoComplete="email"
                />
                <span
                  className={`input-status ${user.email_verified ? "verified" : ""}`}
                >
                  <Icon
                    name={user.email_verified ? "BadgeCheck" : "Clock3"}
                    size={17}
                  />
                  {user.email_verified ? "Verified" : "Pending"}
                </span>
              </div>
              <small>
                Your verified address is used for sign-in and account recovery.
              </small>
            </div>
            <div className="profile-form-footer">
              <span>Keep your name up to date.</span>
              <button
                className="button"
                type="submit"
                disabled={busy || !name.trim()}
              >
                {busy ? "Saving profile…" : "Save changes"}
              </button>
            </div>
          </form>
        </section>
        <aside className="account-summary panel">
          <div className="profile-avatar">
            {(user.name || user.email || "A").slice(0, 1).toUpperCase()}
          </div>
          <h2>{user.name}</h2>
          <p>{user.email}</p>
          <div className="account-summary-details">
            <div>
              <span>Current plan</span>
              <strong>
                {plans.find((plan) => plan.id === user.plan_id)?.name || "Free"}
              </strong>
            </div>
            <div>
              <span>Email status</span>
              <strong className={user.email_verified ? "success-text" : ""}>
                {user.email_verified ? "Verified" : "Pending"}
              </strong>
            </div>
            <div>
              <span>Google sign-in</span>
              <strong>
                {user.google_connected ? "Connected" : "Not connected"}
              </strong>
            </div>
          </div>
          <Link className="button secondary full" to="/billing">
            Manage plan & usage
          </Link>
        </aside>
      </div>
      <div className="settings-grid">
        <section className="panel">
          <div className="panel-heading">
            <div className="icon-tile">
              <Icon name="ShieldCheck" size={23} />
            </div>
            <div>
              <h2>Security & access</h2>
              <p>Keep your writing and reports in safe hands.</p>
            </div>
          </div>
          {securityError && <Alert tone="error">{securityError}</Alert>}
          {securityMessage && <Alert tone="success">{securityMessage}</Alert>}
          <div className="security-setting">
            <div>
              <h3>
                {user.has_password
                  ? "Change your password"
                  : "Set an account password"}
              </h3>
              <p>
                We’ll send a secure reset link to your account email. The link
                expires after 30 minutes.
              </p>
            </div>
            <button
              className="button secondary"
              onClick={requestReset}
              disabled={resetBusy}
            >
              {resetBusy ? "Sending email…" : "Send reset link"}
            </button>
          </div>
          <div className="security-setting">
            <div>
              <h3>Sign out of this session</h3>
              <p>You can log back in when you’re ready for your next review.</p>
            </div>
            <button
              className="button ghost danger"
              onClick={signOut}
              disabled={logoutBusy}
            >
              <Icon name="LogOut" size={17} />
              {logoutBusy ? "Signing out…" : "Log out"}
            </button>
          </div>
        </section>
        <aside className="account-privacy-card">
          <Icon name="FolderLock" size={31} />
          <h3>Your words stay in your workspace.</h3>
          <p>
            Your reports belong to your account. Temporary PDF uploads are
            removed after analysis, and saved reports are available only after
            you sign in.
          </p>
          <Link className="text-link" to="/help">
            About your account
          </Link>
        </aside>
      </div>
    </>
  );
}

function useBilling() {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError("");
    api("/api/billing", { signal: controller.signal })
      .then((result) => {
        if (!controller.signal.aborted) setData(result);
      })
      .catch((failure) => {
        if (!controller.signal.aborted) setError(failure.message);
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [revision]);
  return {
    data,
    loading,
    error,
    retry: () => setRevision((current) => current + 1),
  };
}

export function BillingPage() {
  const { plans } = useAuth();
  const { data, loading, error, retry } = useBilling();
  return (
    <>
      <PageHeading
        title="Plan & usage"
        description="Know what’s included. Keep room for your next draft."
        action={
          <Link className="button secondary" to="/pricing">
            Compare plans
          </Link>
        }
      />
      {loading ? (
        <Spinner label="Loading your plan and usage…" />
      ) : error ? (
        <section className="panel">
          <Alert tone="error">{error}</Alert>
          <button className="button secondary" onClick={retry}>
            Try again
          </button>
        </section>
      ) : (
        data && (
          <>
            <div className="billing-grid">
              <section className="panel current-plan-panel">
                <div className="billing-card-top">
                  <span className="eyebrow">Your current plan</span>
                  <span className="badge success">
                    <Icon name="Check" size={13} />
                    Active
                  </span>
                </div>
                <div className="billing-plan-icon">
                  <Icon
                    name={data.plan.id === "free" ? "Leaf" : "Sparkles"}
                    size={28}
                  />
                </div>
                <div className="billing-plan-title">
                  <h2>{data.plan.name}</h2>
                  <strong>
                    {money(data.plan)}
                    <small> / month</small>
                  </strong>
                </div>
                <p>
                  {number(data.plan.monthly_documents)} PDF analyses per month.
                  Exact matching, separate semantic insights, and your own
                  report history.
                </p>
                <div className="current-plan-detail">
                  <span>
                    <Icon name="FileText" size={16} />
                    Up to {number(data.plan.max_file_mb)} MB per PDF
                  </span>
                  <span>
                    <Icon name="FolderLock" size={16} />
                    Private account reports
                  </span>
                </div>
              </section>
              <section className="panel usage-card">
                <div className="billing-card-top">
                  <span className="eyebrow">This month’s allowance</span>
                  <Icon name="ChartNoAxesCombined" size={21} />
                </div>
                <div className="usage-big-number">
                  <strong>{number(data.usage.used)}</strong>
                  <span>/ {number(data.usage.limit)} analyses used</span>
                </div>
                <progress
                  className="usage-progress"
                  value={data.usage.used}
                  max={Math.max(1, data.usage.limit)}
                  aria-label="Monthly document allowance"
                />
                <div className="usage-caption">
                  <strong>{number(data.usage.remaining)} remaining</strong>
                  <span>Resets {displayDate(data.usage.period_end)}</span>
                </div>
                <div className="usage-note">
                  <Icon name="Info" size={16} />
                  <p>
                    In-progress checks reserve an analysis. Failed checks
                    release their reserved credit.
                  </p>
                </div>
              </section>
            </div>
            {data.pending_request && (
              <Alert tone="info">
                Your{" "}
                {plans.find((plan) => plan.id === data.pending_request.plan_id)
                  ?.name || "paid"}{" "}
                plan request is saved. Payments are not connected, so your
                active plan and allowance stay unchanged.
              </Alert>
            )}
            <section className="billing-plans-section">
              <div className="section-heading">
                <span className="eyebrow">More room when you need it</span>
                <h2>Find your writing rhythm.</h2>
                <p>
                  Explore the planned allowances. You can save a request without
                  paying or changing your active plan.
                </p>
              </div>
              <PlanCards compact />
              <p className="pricing-footnote">
                <Icon name="ShieldCheck" size={17} />
                No card details collected. No payment taken. Paid access stays
                inactive until billing is connected.
              </p>
            </section>
          </>
        )
      )}
    </>
  );
}

export function CheckoutPage() {
  const mounted = useMountedPage();
  const { plans } = useAuth();
  const [params] = useSearchParams();
  const planId = params.get("plan") || "pro";
  const selectedPlan = useRef(planId);
  selectedPlan.current = planId;
  const plan = plans.find((item) => item.id === planId);
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  useEffect(() => {
    setSaved(false);
    setMessage("");
    setError("");
  }, [planId]);
  async function submit(event) {
    event.preventDefault();
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      const result = await api("/api/billing/checkout", {
        method: "POST",
        json: { plan_id: plan.id },
      });
      if (!mounted.current || selectedPlan.current !== plan.id) return;
      setSaved(true);
      setMessage(
        result.message ||
          "Your plan request is saved. No payment was taken and your current allowance stays unchanged.",
      );
    } catch (failure) {
      if (mounted.current) setError(failure.message);
    } finally {
      if (mounted.current) setBusy(false);
    }
  }
  if (!plan)
    return (
      <section className="panel">
        <h1>That plan is not available.</h1>
        <p>Choose one of the available plans from the pricing page.</p>
        <Link className="button" to="/pricing">
          View plans
        </Link>
      </section>
    );
  const free = Number(plan.amount_cents || 0) === 0;
  return (
    <>
      <Link className="back-link" to="/billing">
        Back to plan & usage
      </Link>
      <PageHeading
        title={
          free
            ? "Your free workspace"
            : saved
              ? "Your request is saved"
              : "A little more room to write"
        }
        description={
          free
            ? "Everything you need to start reviewing your Urdu documents."
            : "Review the planned allowance before saving a non-binding request."
        }
      />
      <div className="checkout-grid">
        <section className="panel checkout-details">
          <div className="checkout-steps">
            <span className="current">
              <Icon name="Check" size={15} />
              Choose a plan
            </span>
            <span className="divider" />
            <span className={saved ? "current" : ""}>
              <Icon name={saved ? "Check" : "FileCheck2"} size={15} />
              Save your request
            </span>
          </div>
          <div className="auth-symbol">
            <Icon
              name={saved ? "BadgeCheck" : free ? "Leaf" : "Sparkles"}
              size={32}
            />
          </div>
          <h2>
            {free
              ? "A good place to begin."
              : saved
                ? "Thanks for your interest."
                : "Clear expectations. A simple next step."}
          </h2>
          <p>
            {free
              ? "Your active Free allowance includes exact and semantic review tools, within the monthly document limit."
              : saved
                ? "Your selected plan is recorded in your account. You can return to Plan & usage to see the request."
                : "Paid checkout is being prepared. Save your interest in this plan now. Your current plan stays active, and nothing is charged."}
          </p>
          {error && <Alert tone="error">{error}</Alert>}
          {message && <Alert tone="success">{message}</Alert>}
          <ul className="checkout-assurances">
            <li>
              <Icon name="CreditCard" size={20} />
              <div>
                <strong>No payment details needed</strong>
                <span>We do not collect card information in this step.</span>
              </div>
            </li>
            <li>
              <Icon name="ShieldCheck" size={20} />
              <div>
                <strong>Your current allowance stays active</strong>
                <span>
                  Saving a request does not start a paid subscription.
                </span>
              </div>
            </li>
            <li>
              <Icon name="FolderCheck" size={20} />
              <div>
                <strong>Saved to your account</strong>
                <span>View your pending request on your plan page.</span>
              </div>
            </li>
          </ul>
          {free || saved ? (
            <Link className="button full" to={free ? "/dashboard" : "/billing"}>
              {free ? "Open workspace" : "View plan & usage"}
            </Link>
          ) : (
            <form onSubmit={submit}>
              <button className="button full" type="submit" disabled={busy}>
                {busy ? "Saving request…" : "Save plan request"}
              </button>
            </form>
          )}
          <p className="auth-fine-print">
            {free
              ? "No credit card required."
              : "This is a non-binding plan request. No payment or recurring charge is created."}
          </p>
        </section>
        <aside className="checkout-summary">
          <span className="eyebrow">Your selected plan</span>
          <div className="checkout-plan-icon">
            <Icon
              name={free ? "Leaf" : plan.id === "team" ? "Layers3" : "Sparkles"}
              size={27}
            />
          </div>
          <h2>{plan.name}</h2>
          <div className="plan-price">
            {money(plan)}
            <span>/ month</span>
          </div>
          <p>
            {free
              ? "Your free account allowance."
              : "Planned monthly pricing. Billing is not active."}
          </p>
          <div className="checkout-summary-row">
            <span>Monthly PDF analyses</span>
            <strong>{number(plan.monthly_documents)}</strong>
          </div>
          <div className="checkout-summary-row">
            <span>Maximum PDF size</span>
            <strong>{number(plan.max_file_mb)} MB</strong>
          </div>
          <div className="checkout-summary-row">
            <span>Due now</span>
            <strong>{money({ ...plan, amount_cents: 0 })}</strong>
          </div>
          <ul className="check-list">
            {(plan.features || [])
              .filter((feature) => !/^\d+ PDF analyses/.test(feature))
              .map((feature) => (
                <li key={feature}>
                  <Icon name="Check" size={16} />
                  {feature}
                </li>
              ))}
          </ul>
          <div className="checkout-summary-note">
            <Icon name="LockKeyhole" size={17} />
            <span>
              {free
                ? "Free allowance applies to your account."
                : "Paid access can only activate after a real billing integration is connected."}
            </span>
          </div>
        </aside>
      </div>
    </>
  );
}
