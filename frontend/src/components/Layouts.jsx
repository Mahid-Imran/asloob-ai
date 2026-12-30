import { useEffect, useRef, useState } from "react";
import {
  Link,
  NavLink,
  Outlet,
  useLocation,
  useNavigate,
} from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { api } from "../lib/api";
import { Alert, Brand, Icon } from "./UI";

function SessionLinks({ close }) {
  const { user } = useAuth();
  return user ? (
    <>
      <Link onClick={close} to="/account" className="nav-login">
        My account
      </Link>
      <Link
        onClick={close}
        className="button small"
        to={user.email_verified ? "/dashboard" : "/verify-email"}
      >
        Open workspace
      </Link>
    </>
  ) : (
    <>
      <Link onClick={close} to="/login" className="nav-login">
        Log in
      </Link>
      <Link onClick={close} className="button small" to="/signup">
        Get started free
      </Link>
    </>
  );
}

function SkipLink() {
  return (
    <a
      className="skip-link"
      href="#main-content"
      onClick={(event) => {
        event.preventDefault();
        const main = document.getElementById("main-content");
        main?.focus();
        main?.scrollIntoView({ block: "start" });
      }}
    >
      Skip to content
    </a>
  );
}

export function PublicLayout() {
  const [open, setOpen] = useState(false);
  const location = useLocation();
  useEffect(() => {
    setOpen(false);
  }, [location.pathname]);
  return (
    <div className="public-shell">
      <SkipLink />
      <header className="site-header">
        <div className="site-header-inner">
          <Link className="brand-link" aria-label="Asloob home" to="/home">
            <Brand />
          </Link>
          <nav className="site-navigation" aria-label="Website">
            <NavLink to="/features">How it works</NavLink>
            <NavLink to="/pricing">Pricing</NavLink>
            <NavLink to="/help">Help center</NavLink>
          </nav>
          <div className="public-session">
            <SessionLinks />
          </div>
          <button
            className="icon-button mobile-menu-button"
            aria-label={open ? "Close navigation" : "Open navigation"}
            aria-expanded={open}
            aria-controls="mobile-site-nav"
            onClick={() => setOpen(!open)}
          >
            <Icon name={open ? "X" : "Menu"} />
          </button>
        </div>
        {open && (
          <nav
            id="mobile-site-nav"
            className="mobile-site-nav"
            aria-label="Mobile website"
          >
            <Link to="/features">How it works</Link>
            <Link to="/pricing">Pricing</Link>
            <Link to="/help">Help center</Link>
            <SessionLinks close={() => setOpen(false)} />
          </nav>
        )}
      </header>
      <main id="main-content" tabIndex={-1} className="public-main">
        <Outlet />
      </main>
      <footer className="site-footer">
        <div className="site-container footer-top">
          <div>
            <Link aria-label="Asloob home" to="/home">
              <Brand compact />
            </Link>
            <p>
              A clearer view of originality.
              <br />
              Made for the Urdu word.
            </p>
          </div>
          <nav aria-label="Footer">
            <Link to="/features">How it works</Link>
            <Link to="/pricing">Plans & pricing</Link>
            <Link to="/help">Help & verification</Link>
            <Link to="/dashboard">Your workspace</Link>
          </nav>
          <div className="footer-language" lang="ur" dir="rtl">
            ہر لفظ کی اپنی پہچان۔
          </div>
        </div>
        <div className="site-container footer-bottom">
          <span>
            © {new Date().getFullYear()} Asloob. Built for thoughtful writing.
          </span>
          <span>Exact matching. Separate semantic insights.</span>
        </div>
      </footer>
    </div>
  );
}

const navigation = [
  ["/dashboard", "LayoutDashboard", "Overview"],
  ["/checker", "FilePlus2", "New analysis"],
  ["/paraphrase", "Languages", "Document paraphrasing"],
  ["/reports", "Files", "My reports"],
  ["/billing", "CreditCard", "Plan & usage"],
  ["/account", "UserRound", "My account"],
  ["/system", "Activity", "System status"],
];
const titles = {
  dashboard: "Overview",
  checker: "New analysis",
  paraphrase: "Urdu paraphrasing",
  "rewrite-text": "Short text rewriting",
  improve: "Document improvements",
  reports: "My reports",
  report: "Originality report",
  billing: "Plan & usage",
  checkout: "Plan request",
  account: "My account",
  system: "System status",
};

export function WorkspaceLayout() {
  const { user, plans, logout } = useAuth();
  const [menu, setMenu] = useState(false);
  const [health, setHealth] = useState(null);
  const [error, setError] = useState("");
  const [leaving, setLeaving] = useState(false);
  const location = useLocation(),
    navigate = useNavigate();
  const page = location.pathname.split("/")[1];
  const heading = titles[page] || "Workspace";
  const closeButton = useRef(null);

  useEffect(() => {
    setMenu(false);
    setError("");
  }, [location.pathname]);
  useEffect(() => {
    if (!user?.email_verified) return;
    const controller = new AbortController();
    let active = true;
    const refresh = async () => {
      try {
        const data = await api("/api/health", { signal: controller.signal });
        if (active) setHealth(data);
      } catch (failure) {
        if (active && failure.name !== "AbortError") setHealth({ ok: false });
      }
    };
    refresh();
    const interval = setInterval(refresh, 45000);
    return () => {
      active = false;
      controller.abort();
      clearInterval(interval);
    };
  }, [user?.id, user?.email_verified]);
  useEffect(() => {
    if (!menu) return;
    closeButton.current?.focus();
    const closeOnEscape = (event) => {
      if (event.key === "Escape") {
        setMenu(false);
        document.querySelector('[aria-label="Open navigation"]')?.focus();
      }
    };
    document.addEventListener("keydown", closeOnEscape);
    return () => document.removeEventListener("keydown", closeOnEscape);
  }, [menu]);

  const signOut = async () => {
    setLeaving(true);
    try {
      await logout();
      navigate("/home");
    } catch (failure) {
      setError(failure.message);
    } finally {
      setLeaving(false);
    }
  };
  const name = user?.name || "Your account";
  const plan = plans.find((item) => item.id === user?.plan_id);
  return (
    <div className="workspace-shell">
      <SkipLink />
      {menu && (
        <button
          className="sidebar-scrim"
          aria-label="Close navigation"
          onClick={() => setMenu(false)}
        />
      )}
      <aside
        id="workspace-navigation"
        className={`workspace-sidebar ${menu ? "is-open" : ""}`}
        aria-label="Workspace navigation"
      >
        <div className="sidebar-brand">
          <Link to="/dashboard" aria-label="Asloob dashboard">
            <Brand />
          </Link>
          <button
            ref={closeButton}
            className="icon-button mobile-sidebar-close"
            aria-label="Close navigation"
            onClick={() => setMenu(false)}
          >
            <Icon name="X" />
          </button>
        </div>
        <div className="sidebar-section-label">YOUR WORKSPACE</div>
        <nav className="workspace-navigation" aria-label="Workspace">
          {navigation.map(([to, icon, label]) => (
            <NavLink
              key={to}
              to={to}
              className={({ isActive }) =>
                isActive || (to === "/reports" && page === "report")
                  ? "active"
                  : ""
              }
            >
              <Icon name={icon} size={20} />
              <span>{label}</span>
              {to === "/checker" && <span className="nav-plus">+</span>}
            </NavLink>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <div className="sidebar-upgrade">
            <div className="sidebar-upgrade-icon">
              <Icon name="Sparkles" size={19} />
            </div>
            <strong>A little more room to write.</strong>
            <p>Explore plans for your next chapter.</p>
            <Link to="/billing" className="button small">
              Explore plans
            </Link>
          </div>
          <Link className="sidebar-help" to="/help">
            <Icon name="CircleHelp" size={18} />
            Help & support
          </Link>
          <Link className="sidebar-help" to="/home">
            <Icon name="Globe" size={18} />
            Visit website
          </Link>
          <div className="sidebar-profile">
            <span className="avatar">{name.slice(0, 1).toUpperCase()}</span>
            <Link to="/account">
              <strong>{name}</strong>
              <small>{plan?.name || "Free"} workspace</small>
            </Link>
            <button
              className="icon-button"
              aria-label="Log out"
              disabled={leaving}
              onClick={signOut}
            >
              <Icon name="LogOut" size={18} />
            </button>
          </div>
        </div>
      </aside>
      <div className="workspace-body">
        <header className="workspace-topbar">
          <div className="workspace-breadcrumb">
            <button
              className="icon-button workspace-menu"
              aria-label="Open navigation"
              aria-controls="workspace-navigation"
              aria-expanded={menu}
              onClick={() => setMenu(!menu)}
            >
              <Icon name="Menu" />
            </button>
            <span className="breadcrumb-prefix">Workspace</span>
            <Icon name="ChevronRight" size={14} />
            <strong>{heading}</strong>
          </div>
          <div className="topbar-tools">
            <Link
              to="/system"
              className={`service-indicator ${health?.ok ? "ready" : ""}`}
            >
              <span aria-hidden="true" />
              {health === null
                ? "Connecting services"
                : health.ok
                  ? "Services connected"
                  : "View service status"}
            </Link>
            <Link
              to="/account"
              className="account-shortcut"
              aria-label="My account"
            >
              <span className="avatar small">
                {name.slice(0, 1).toUpperCase()}
              </span>
              <span>{name.split(" ")[0]}</span>
              <Icon name="ChevronDown" size={14} />
            </Link>
          </div>
        </header>
        <main id="main-content" tabIndex={-1} className="workspace-main">
          {error && <Alert tone="error">{error}</Alert>}
          <div key={location.pathname} className="route-enter">
            <Outlet />
          </div>
        </main>
        <footer className="workspace-footer">
          <span>Asloob · Your writing, in perspective.</span>
          <span>Made for Urdu</span>
        </footer>
      </div>
    </div>
  );
}
