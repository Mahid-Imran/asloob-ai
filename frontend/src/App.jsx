import { Component, useEffect, useRef } from "react";
import { Navigate, Outlet, Route, Routes, useLocation } from "react-router-dom";
import { useAuth } from "./context/AuthContext";
import { PublicLayout, WorkspaceLayout } from "./components/Layouts";
import { Alert, Brand, Spinner } from "./components/UI";
import {
  HomePage,
  FeaturesPage,
  PricingPage,
  HelpPage,
  LoginPage,
  SignupPage,
  VerifyEmailPage,
  ForgotPasswordPage,
  ResetPasswordPage,
} from "./pages/PublicPages";
import { AccountPage, BillingPage, CheckoutPage } from "./pages/AccountPages";
import TextParaphrasePage from "./pages/ParaphrasePage";
import { DocumentParaphraseHome, DocumentImprovementPage } from "./pages/DocumentImprovementPages";
import {
  DashboardPage,
  CheckerPage,
  ReportsPage,
  ReportPage,
  SystemPage,
} from "./pages/WorkspacePages";

export function RequireAuth({ verified = true }) {
  const { user, loading } = useAuth();
  const location = useLocation();
  if (loading) return <Spinner label="Opening your account…" />;
  if (!user)
    return (
      <Navigate
        replace
        to={`/login?next=${encodeURIComponent(location.pathname + location.search)}`}
      />
    );
  if (verified && !user.email_verified)
    return <Navigate replace to="/verify-email" />;
  return <Outlet key={user.id} />;
}

function RouteFocus() {
  const location = useLocation();
  const first = useRef(true);
  useEffect(() => {
    const titles = {
      home: "Urdu originality, with context",
      features: "How it works",
      pricing: "Plans & pricing",
      help: "Help center",
      login: "Log in",
      signup: "Create an account",
      "verify-email": "Verify your email",
      "forgot-password": "Password recovery",
      "reset-password": "Choose a password",
      dashboard: "Overview",
      checker: "New analysis",
      paraphrase: "Urdu paraphrasing",
      "rewrite-text": "Short text rewriting",
      improve: "Document improvements",
      reports: "My reports",
      report: "Originality report",
      account: "My account",
      billing: "Plan & usage",
      checkout: "Plan request",
      system: "System status",
    };
    document.title = `${titles[location.pathname.split("/")[1]] || "Urdu originality"} · Asloob`;
    window.scrollTo({ top: 0, behavior: "instant" });
    if (!first.current)
      document.getElementById("main-content")?.focus({ preventScroll: true });
    first.current = false;
  }, [location.pathname]);
  return null;
}

export class AppErrorBoundary extends Component {
  state = { error: null };
  static getDerivedStateFromError(error) {
    return { error };
  }
  render() {
    if (this.state.error)
      return (
        <div className="boot-screen">
          <Brand />
          <h1>This page needs a fresh start.</h1>
          <p>Your saved reports are still stored in your account.</p>
          <button className="button" onClick={() => window.location.reload()}>
            Reload Asloob
          </button>
        </div>
      );
    return this.props.children;
  }
}

export default function App() {
  const { loading, error, retry } = useAuth();
  if (loading)
    return (
      <div className="boot-screen">
        <Brand />
        <Spinner label="Opening Asloob…" />
      </div>
    );
  if (error)
    return (
      <div className="boot-screen">
        <Brand />
        <h1>Let’s reconnect your workspace.</h1>
        <Alert tone="error">{error}</Alert>
        <button className="button" onClick={retry}>
          Try again
        </button>
      </div>
    );
  return (
    <>
      <RouteFocus />
      <Routes>
        <Route element={<PublicLayout />}>
          <Route index element={<Navigate replace to="/home" />} />
          <Route path="home" element={<HomePage />} />
          <Route path="features" element={<FeaturesPage />} />
          <Route path="pricing" element={<PricingPage />} />
          <Route path="help" element={<HelpPage />} />
          <Route path="login" element={<LoginPage />} />
          <Route path="signup" element={<SignupPage />} />
          <Route path="verify-email" element={<VerifyEmailPage />} />
          <Route path="forgot-password" element={<ForgotPasswordPage />} />
          <Route path="reset-password" element={<ResetPasswordPage />} />
          <Route path="*" element={<Navigate replace to="/home" />} />
        </Route>
        <Route element={<RequireAuth verified={false} />}>
          <Route element={<WorkspaceLayout />}>
            <Route path="account" element={<AccountPage />} />
          </Route>
        </Route>
        <Route element={<RequireAuth />}>
          <Route element={<WorkspaceLayout />}>
            <Route path="dashboard" element={<DashboardPage />} />
            <Route path="checker" element={<CheckerPage />} />
            <Route path="paraphrase" element={<DocumentParaphraseHome />} />
            <Route path="rewrite-text" element={<TextParaphrasePage />} />
            <Route path="improve/:reportId" element={<DocumentImprovementPage />} />
            <Route path="reports" element={<ReportsPage />} />
            <Route path="report/:id" element={<ReportPage />} />
            <Route path="system" element={<SystemPage />} />
            <Route path="billing" element={<BillingPage />} />
            <Route path="checkout" element={<CheckoutPage />} />
          </Route>
        </Route>
      </Routes>
    </>
  );
}
