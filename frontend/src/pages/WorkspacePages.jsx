import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api } from "../lib/api";
import { useAuth } from "../context/AuthContext";
import { Alert, Badge, Icon, PageHeading, Spinner } from "../components/UI";
import DepthSurface from "../components/DepthSurface";

const count = (value) => Number(value || 0).toLocaleString();
const percent = (value) => `${Number(Number(value || 0).toFixed(2))}%`;
const date = (value) =>
  new Date(value).toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
const shortDate = (value) =>
  new Date(value).toLocaleDateString(undefined, {
    month: "short",
    day: "numeric",
  });
const pendingJob = (value) => ["queued", "running"].includes(value?.status);
export const exactSimilarity = (summary) =>
  summary?.exact_plagiarism_percentage ??
  (summary?.total_words > 0
    ? (Number(summary.exact_words || 0) / summary.total_words) * 100
    : 0);
export const safeSourceURL = (value) => {
  try {
    const url = new URL(value);
    return ["http:", "https:"].includes(url.protocol) ? url.href : "";
  } catch {
    return "";
  }
};

// Every fetch belongs to this component and account. Cleanup cancels polling and
// prevents a response from a previous account from entering the current screen.
function useLiveData(path, { interval = 0, pollWhile } = {}) {
  const { user } = useAuth();
  const key = `${user?.id || ""}:${path}`;
  const [revision, setRevision] = useState(0);
  const [state, setState] = useState({
    key: "",
    data: null,
    error: "",
    loading: true,
  });
  useEffect(() => {
    let active = true,
      timer;
    const controller = new AbortController();
    setState((previous) => ({
      key,
      data: previous.key === key ? previous.data : null,
      error: "",
      loading: true,
    }));
    async function load() {
      try {
        const data = await api(path, { signal: controller.signal });
        if (!active) return;
        setState({ key, data, error: "", loading: false });
        if (interval && (!pollWhile || pollWhile(data)))
          timer = setTimeout(load, interval);
      } catch (error) {
        if (!active || error.name === "AbortError") return;
        setState((previous) => ({
          key,
          data:
            path === "/api/health" && error.data?.semantic_database
              ? error.data
              : previous.key === key
                ? previous.data
                : null,
          error: error.message || "This information could not be loaded.",
          loading: false,
        }));
        if (interval) timer = setTimeout(load, interval);
      }
    }
    load();
    return () => {
      active = false;
      controller.abort();
      clearTimeout(timer);
    };
  }, [path, key, revision, interval, pollWhile]);
  return {
    ...(state.key === key ? state : { data: null, error: "", loading: true }),
    refresh: useCallback(() => setRevision((value) => value + 1), []),
  };
}

function LoadError({ message, retry }) {
  return (
    <section className="panel error-panel">
      <div className="empty-icon">
        <Icon name="CloudOff" />
      </div>
      <h2>We couldn’t load this page.</h2>
      <p>{message}</p>
      <button className="button secondary" onClick={retry}>
        <Icon name="RefreshCw" size={16} />
        Try again
      </button>
    </section>
  );
}

function EmptyReports({ filtered = false }) {
  return (
    <div className="empty-state">
      <div className="empty-icon">
        <Icon name={filtered ? "Search" : "Files"} size={28} />
      </div>
      <h3>
        {filtered
          ? "No documents match your search."
          : "Your next draft starts here."}
      </h3>
      <p>
        {filtered
          ? "Try a different name or choose another status."
          : "Check your first Urdu PDF and keep its originality report in your private workspace."}
      </p>
      {!filtered && (
        <Link to="/checker" className="button">
          <Icon name="Plus" size={17} />
          New analysis
        </Link>
      )}
    </div>
  );
}

function UsageCard({ billing }) {
  if (!billing) return null;
  const { plan, usage } = billing;
  const used = Math.min(
    100,
    usage.limit ? (usage.used / usage.limit) * 100 : 0,
  );
  return (
    <section className="panel usage-card">
      <div className="usage-card-title">
        <div className="icon-tile">
          <Icon name="Layers" size={20} />
        </div>
        <div>
          <span className="eyebrow">YOUR {plan.name.toUpperCase()} PLAN</span>
          <h3>{count(usage.remaining)} analyses available</h3>
        </div>
      </div>
      <div className="usage-card-meter">
        <div className="meter-label">
          <span>
            {count(usage.used)} of {count(usage.limit)} used this month
          </span>
          <span>Resets {shortDate(usage.period_end)}</span>
        </div>
        <div
          className="progress-track"
          role="progressbar"
          aria-label="Monthly analysis usage"
          aria-valuemin={0}
          aria-valuemax={usage.limit}
          aria-valuenow={usage.used}
        >
          <span style={{ width: `${used}%` }} />
        </div>
      </div>
      <Link to="/billing" className="button secondary small">
        View plan
      </Link>
    </section>
  );
}

function ReportTable({ reports, onDelete }) {
  if (!reports.length) return <EmptyReports />;
  return (
    <div className="table-scroll">
      <table className="reports-table">
        <thead>
          <tr>
            <th>Document</th>
            <th>Exact similarity</th>
            <th>Semantic coverage</th>
            <th>Status</th>
            <th className="table-actions-heading">Actions</th>
          </tr>
        </thead>
        <tbody>
          {reports.map((report) => (
            <tr key={report.id}>
              <td>
                <Link
                  to={`/report/${encodeURIComponent(report.id)}`}
                  className="document-cell"
                >
                  <span className="document-icon">
                    <Icon name="FileText" size={20} />
                  </span>
                  <span>
                    <strong title={report.file_name}>{report.file_name}</strong>
                    <small>{date(report.created_at)}</small>
                  </span>
                </Link>
              </td>
              <td>
                {report.summary ? (
                  <span className="table-score">
                    {percent(exactSimilarity(report.summary))}
                  </span>
                ) : (
                  <span className="muted">—</span>
                )}
              </td>
              <td>
                {report.summary ? (
                  <span className="semantic-value">
                    {percent(report.summary.semantic_plagiarism_percentage)}
                  </span>
                ) : (
                  <span className="muted">—</span>
                )}
              </td>
              <td>
                <Badge status={report.status} />
              </td>
              <td>
                <div className="row-actions">
                  <Link
                    to={`/report/${encodeURIComponent(report.id)}`}
                    className="text-link"
                  >
                    {report.status === "completed"
                      ? "Open report"
                      : "View status"}
                  </Link>
                  {onDelete &&
                    ["completed", "failed"].includes(report.status) && (
                      <button
                        type="button"
                        className="icon-button danger"
                        onClick={() => onDelete(report)}
                        aria-label={`Delete ${report.file_name}`}
                      >
                        <Icon name="Trash2" size={16} />
                      </button>
                    )}
                </div>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function DashboardPage() {
  const { user } = useAuth();
  const reports = useLiveData("/api/reports", { interval: 15000 });
  const billing = useLiveData("/api/billing", { interval: 30000 });
  const items = reports.data?.reports || [];
  const completed = items.filter(
    (item) => item.status === "completed" && item.summary,
  );
  const average = completed.length
    ? completed.reduce(
        (sum, item) => sum + Number(exactSimilarity(item.summary)),
        0,
      ) / completed.length
    : null;
  const sentences = completed.reduce(
    (sum, item) => sum + Number(item.summary.total_sentences || 0),
    0,
  );
  const pending = items.filter(pendingJob).length;
  return (
    <>
      <PageHeading
        title={`Welcome back, ${(user?.name || "writer").split(" ")[0]}.`}
        description="A clear view of your writing, all in one place."
        action={
          <Link to="/checker" className="button">
            <Icon name="Plus" size={18} />
            New analysis
          </Link>
        }
      />
      <section className="dashboard-banner">
        <div>
          <span className="eyebrow">A LITTLE CLARITY FOR YOUR NEXT DRAFT</span>
          <h2>
            Your ideas deserve
            <br />
            their own voice.
          </h2>
          <p>
            See the wording that matches. Understand the meaning behind it. Make
            your next draft more considered.
          </p>
          <Link to="/checker" className="button light">
            <Icon name="FileScan" size={18} />
            Check a document
          </Link>
        </div>
        <DepthSurface className="dashboard-illustration" aria-hidden="true">
          <div className="dashboard-paper depth-plane">
            <span className="paper-caption">THE URDU WORD</span>
            <div lang="ur" dir="rtl">
              ہر لفظ کی
              <br />
              اپنی پہچان۔
            </div>
            <span className="paper-line" />
            <span className="paper-line short" />
            <span className="paper-line" />
            <span className="paper-line short" />
          </div>
          <span className="floating-label">
            <Icon name="ShieldCheck" size={17} />
            Originality, with context
          </span>
        </DepthSurface>
      </section>
      <nav className="workspace-launchpad" aria-label="Writing tools">
        {[
          ["/checker", "FileScan", "Check originality", "Upload your PDF and explore the evidence.", "teal"],
          ["/paraphrase", "Sparkles", "Refine your writing", "See suggested improvements. You decide.", "violet"],
          ["/reports", "FolderCheck", "Explore your reports", "Your documents and results, together.", "gold"],
        ].map(([to, icon, title, description, tone]) => (
          <Link to={to} className={`launch-card ${tone}`} key={to}>
            <span className="launch-icon"><Icon name={icon} size={22} /></span>
            <span><strong>{title}</strong><small>{description}</small></span>
            <Icon name="ChevronRight" size={17} />
          </Link>
        ))}
      </nav>
      <div className="metric-grid">
        {[
          [
            "Documents checked",
            count(completed.length),
            "Completed reports in your history",
            "Files",
            "green",
          ],
          [
            "Average exact similarity",
            average === null ? "—" : percent(average),
            "Based only on exact-matched words",
            "ScanText",
            "amber",
          ],
          [
            "Sentences reviewed",
            count(sentences),
            "Across your completed documents",
            "TextQuote",
            "purple",
          ],
          [
            "In progress",
            count(pending),
            "Queued or currently being checked",
            "Clock3",
            "blue",
          ],
        ].map(([label, value, description, icon, color]) => (
          <section className="metric-card" key={label}>
            <div className="metric-label">
              {label}
              <span className={`icon-tile ${color}`}>
                <Icon name={icon} size={19} />
              </span>
            </div>
            <strong className="metric-value">{value}</strong>
            <span className="metric-note">{description}</span>
          </section>
        ))}
      </div>
      {billing.data && <UsageCard billing={billing.data} />}
      <div className="workspace-grid">
        <section className="panel">
          <div className="panel-heading">
            <div>
              <h2>Recent documents</h2>
              <p>Your latest checks and saved reports.</p>
            </div>
            <Link to="/reports" className="text-link">
              View all reports
            </Link>
          </div>
          {reports.loading && !reports.data ? (
            <Spinner label="Loading your documents…" />
          ) : reports.error ? (
            <Alert kind="error">
              {reports.error}
              <button onClick={reports.refresh} className="text-link">
                Try again
              </button>
            </Alert>
          ) : (
            <ReportTable reports={items.slice(0, 5)} />
          )}
        </section>
        <aside className="dashboard-aside">
          <section className="panel review-guide">
            <span className="eyebrow">READING YOUR REPORT</span>
            <h2>
              Two checks.
              <br />A clearer perspective.
            </h2>
            <div className="guide-item">
              <span className="icon-tile amber">
                <Icon name="ScanText" size={20} />
              </span>
              <div>
                <h3>Exact wording</h3>
                <p>Your main similarity score measures exact-matched words.</p>
              </div>
            </div>
            <div className="guide-item">
              <span className="icon-tile purple">
                <Icon name="Sparkles" size={20} />
              </span>
              <div>
                <h3>Similar meaning</h3>
                <p>
                  Semantic coverage helps you review related ideas separately.
                </p>
              </div>
            </div>
            <Link to="/help" className="text-link">
              Understand the results
            </Link>
          </section>
          <div className="context-note">
            <Icon name="Info" size={19} />
            <p>
              Quotations and shared expressions can match too. Always review the
              context.
            </p>
          </div>
        </aside>
      </div>
    </>
  );
}

export function CheckerPage() {
  const { config } = useAuth();
  const maxUploadMB = config?.max_upload_mb || 25;
  const health = useLiveData("/api/health", { interval: 30000 });
  const billing = useLiveData("/api/billing", { interval: 30000 });
  const navigate = useNavigate();
  const [file, setFile] = useState(null),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false),
    [dragging, setDragging] = useState(false);
  const input = useRef(null),
    mounted = useRef(true),
    requestController = useRef(null);
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
      requestController.current?.abort();
    };
  }, []);
  const quotaExhausted = billing.data?.usage.remaining === 0;
  function chooseFile(value) {
    if (!value || busy) return;
    if (
      !/\.pdf$/i.test(value.name) ||
      value.size === 0 ||
      value.size > maxUploadMB * 1024 * 1024
    ) {
      setFile(null);
      setError(`Choose a non-empty PDF no larger than ${maxUploadMB} MB.`);
      return;
    }
    setFile(value);
    setError("");
  }
  async function submit(event) {
    event.preventDefault();
    if (!file || busy || quotaExhausted || !health.data?.ok || !billing.data)
      return;
    setBusy(true);
    setError("");
    const controller = new AbortController();
    requestController.current = controller;
    try {
      const body = new FormData();
      body.append("file", file);
      const job = await api("/api/analyses", {
        method: "POST",
        body,
        signal: controller.signal,
      });
      if (mounted.current) navigate(`/report/${encodeURIComponent(job.id)}`);
    } catch (failure) {
      if (mounted.current && failure.name !== "AbortError")
        setError(failure.message);
    } finally {
      if (mounted.current) setBusy(false);
    }
  }
  return (
    <>
      <PageHeading
        title="Start a new analysis"
        description="A closer look at the words and ideas in your Urdu document."
      />
      <UsageCard billing={billing.data} />
      <div className="checker-layout">
        <section className="panel upload-panel">
          <div className="panel-heading">
            <div>
              <span className="eyebrow">YOUR NEXT ORIGINALITY CHECK</span>
              <h2>Upload your document</h2>
            </div>
            <span className="tag">
              <Icon name="ShieldCheck" size={15} />
              Private to you
            </span>
          </div>
          {health.loading && !health.data ? (
            <div className="service-check">
              <Spinner label="Checking analysis services…" />
            </div>
          ) : health.error ? (
            <Alert kind="error">
              {health.error} <Link to="/system">Check service status</Link>
            </Alert>
          ) : !health.data?.ok ? (
            <Alert kind="warning">
              The analysis services are still getting ready.{" "}
              <Link to="/system">View system status</Link>
            </Alert>
          ) : (
            <div className="ready-message">
              <Icon name="CircleCheck" size={17} />
              Ready to analyze your document
            </div>
          )}
          {billing.error && (
            <Alert kind="error">
              {billing.error}{" "}
              <button className="text-link" onClick={billing.refresh}>
                Try again
              </button>
            </Alert>
          )}
          {quotaExhausted && (
            <Alert kind="warning">
              You’ve used this month’s allowance.{" "}
              <Link to="/billing">Review your plan and renewal date.</Link>
            </Alert>
          )}
          <form onSubmit={submit}>
            <div
              className={`upload-dropzone ${dragging ? "dragging" : ""} ${file ? "has-file" : ""}`}
              onDragOver={(event) => {
                event.preventDefault();
                if (!busy) setDragging(true);
              }}
              onDragLeave={() => setDragging(false)}
              onDrop={(event) => {
                event.preventDefault();
                setDragging(false);
                chooseFile(event.dataTransfer.files[0]);
              }}
            >
              <span className="upload-icon">
                <Icon name={file ? "FileCheck2" : "CloudUpload"} size={34} />
              </span>
              <h3>{file ? file.name : "Drop your Urdu PDF here"}</h3>
              <p>
                {file
                  ? `${(file.size / 1048576).toFixed(2)} MB · PDF document`
                  : "or choose a file from your device"}
              </p>
              <button
                type="button"
                className="button secondary"
                disabled={busy}
                onClick={() => input.current?.click()}
              >
                {file ? "Choose another file" : "Browse files"}
              </button>
              <input
                ref={input}
                type="file"
                accept=".pdf,application/pdf"
                aria-label="Choose an Urdu PDF"
                disabled={busy}
                onChange={(event) => chooseFile(event.target.files[0])}
                className="visually-hidden"
              />
              <span className="upload-limit">
                PDF only · Up to {maxUploadMB} MB · Selectable Urdu text
              </span>
            </div>
            {file && (
              <div className="selected-file">
                <Icon name="FileText" size={18} />
                <span>{file.name}</span>
                <button
                  type="button"
                  className="icon-button"
                  disabled={busy}
                  aria-label="Remove selected document"
                  onClick={() => {
                    setFile(null);
                    if (input.current) input.current.value = "";
                  }}
                >
                  <Icon name="X" size={17} />
                </button>
              </div>
            )}
            {error && <Alert kind="error">{error}</Alert>}
            <button
              type="submit"
              className="button full"
              disabled={
                !file ||
                busy ||
                !health.data?.ok ||
                !billing.data ||
                quotaExhausted
              }
            >
              <Icon
                name={busy ? "LoaderCircle" : "ScanText"}
                size={19}
                className={busy ? "spin" : ""}
              />
              {busy ? "Uploading your document…" : "Analyze document"}
            </button>
            <p className="privacy-note">
              <Icon name="LockKeyhole" size={14} />
              After similarity analysis, Local Qwen3 reviews your analysed Urdu text for writing suggestions. Your document is changed only after your approval.
            </p>
          </form>
        </section>
        <aside>
          <section className="panel process-panel">
            <span className="eyebrow">FROM UPLOAD TO UNDERSTANDING</span>
            <h2>Here’s what happens next.</h2>
            {[
              [
                "FileScan",
                "Read the text",
                "We extract and normalize the usable Urdu sentences in your PDF.",
              ],
              [
                "ScanText",
                "Check exact wording",
                "Sentences are compared with the full connected reference collection.",
              ],
              [
                "Sparkles",
                "Review similar meaning",
                "The separate semantic index adds meaning-based evidence.",
              ],
              [
                "FileCheck2",
                "Explore your report",
                "See matches, compare passages, and follow available sources.",
              ],
            ].map(([icon, title, description]) => (
              <div className="process-item" key={title}>
                <span className="icon-tile">
                  <Icon name={icon} size={20} />
                </span>
                <div>
                  <h3>{title}</h3>
                  <p>{description}</p>
                </div>
              </div>
            ))}
          </section>
          <section className="panel soft-panel">
            <Icon name="Lightbulb" size={22} />
            <h3>A better PDF makes a better check.</h3>
            <p>
              Use selectable Urdu text. Scanned images need OCR first; very
              short passages may be excluded.
            </p>
            <p>After similarity analysis, Qwen3 reviews the analysed document locally and highlights passages that could be improved. Say yes once to improve the recommended parts, or keep the document unchanged. Uncertain changes retain their original wording. A private source copy is retained with your report; deleting the report removes it.</p>
          </section>
        </aside>
      </div>
      {health.data?.ok && (
        <div className="coverage-strip">
          <Icon name="Database" size={18} />
          <span>
            <strong>{count(health.data.exact_database.points)}</strong> exact
            reference records
          </span>
          <span className="coverage-divider" />
          <span>
            <strong>{count(health.data.semantic_database.vector_count)}</strong>{" "}
            separate semantic embeddings
          </span>
        </div>
      )}
    </>
  );
}

export function ReportsPage() {
  const resource = useLiveData("/api/reports", { interval: 15000 });
  const [query, setQuery] = useState(""),
    [status, setStatus] = useState("all"),
    [deleting, setDeleting] = useState(null),
    [busy, setBusy] = useState(false),
    [message, setMessage] = useState(""),
    [error, setError] = useState("");
  const mounted = useRef(true),
    modal = useRef(null);
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);
  useEffect(() => {
    if (!deleting) return;
    const previousFocus = document.activeElement,
      previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    modal.current?.querySelector("button")?.focus();
    function onKeyDown(event) {
      if (
        event.key === "Escape" &&
        modal.current?.getAttribute("aria-busy") !== "true"
      ) {
        event.preventDefault();
        setDeleting(null);
        setError("");
      }
      if (event.key !== "Tab") return;
      const controls = [
        ...(modal.current?.querySelectorAll(
          'button:not(:disabled),a[href],input:not(:disabled),[tabindex="0"]',
        ) || []),
      ];
      const first = controls[0],
        last = controls.at(-1);
      if (!first) {
        event.preventDefault();
        return;
      }
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    }
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.body.style.overflow = previousOverflow;
      document.removeEventListener("keydown", onKeyDown);
      if (previousFocus?.isConnected) previousFocus.focus();
    };
  }, [deleting?.id]);
  const items = resource.data?.reports || [];
  const filtered = useMemo(
    () =>
      items.filter(
        (report) =>
          report.file_name.toLowerCase().includes(query.toLowerCase()) &&
          (status === "all" ||
            (status === "running"
              ? pendingJob(report)
              : report.status === status)),
      ),
    [items, query, status],
  );
  async function removeReport() {
    if (!deleting || busy) return;
    setBusy(true);
    setError("");
    try {
      await api(`/api/reports/${encodeURIComponent(deleting.id)}`, {
        method: "DELETE",
      });
      if (mounted.current) {
        setDeleting(null);
        setMessage(
          "Report deleted. Completed analyses still count toward your monthly allowance.",
        );
        resource.refresh();
      }
    } catch (failure) {
      if (mounted.current) setError(failure.message);
    } finally {
      if (mounted.current) setBusy(false);
    }
  }
  return (
    <>
      <PageHeading
        title="Your document library"
        description="Every check. Every insight. Saved privately to your account."
        action={
          <Link to="/checker" className="button">
            <Icon name="Plus" size={18} />
            New analysis
          </Link>
        }
      />
      {message && <Alert kind="success">{message}</Alert>}
      <section className="panel library-panel">
        <div className="panel-heading">
          <div>
            <h2>
              My reports <span className="count-chip">{items.length}</span>
            </h2>
            <p>Open a report to review its evidence.</p>
          </div>
        </div>
        <div className="reports-toolbar">
          <label className="search-field">
            <Icon name="Search" size={18} />
            <input
              type="search"
              aria-label="Search documents"
              placeholder="Search by document name"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
            />
          </label>
          <label className="status-filter">
            <Icon name="SlidersHorizontal" size={17} />
            <select
              value={status}
              aria-label="Filter reports by status"
              onChange={(event) => setStatus(event.target.value)}
            >
              <option value="all">All statuses</option>
              <option value="completed">Completed</option>
              <option value="running">In progress</option>
              <option value="failed">Needs attention</option>
            </select>
          </label>
        </div>
        {resource.loading && !resource.data ? (
          <Spinner label="Loading your reports…" />
        ) : resource.error && !resource.data ? (
          <LoadError message={resource.error} retry={resource.refresh} />
        ) : filtered.length ? (
          <ReportTable reports={filtered} onDelete={setDeleting} />
        ) : (
          <EmptyReports filtered={items.length > 0} />
        )}
        {resource.error && resource.data && (
          <Alert kind="warning">
            Your report list could not refresh. {resource.error}
          </Alert>
        )}
      </section>
      <p className="library-footnote">
        <Icon name="LockKeyhole" size={14} />
        Only your account can access these reports.
      </p>
      {deleting && (
        <div
          className="modal-backdrop"
          onMouseDown={(event) => {
            if (event.target === event.currentTarget && !busy) {
              setDeleting(null);
              setError("");
            }
          }}
        >
          <section
            ref={modal}
            className="modal"
            role="dialog"
            aria-modal="true"
            aria-busy={busy}
            aria-labelledby="delete-report-title"
          >
            <span className="icon-tile danger">
              <Icon name="Trash2" size={24} />
            </span>
            <h2 id="delete-report-title">Delete this report?</h2>
            <p>
              <strong>{deleting.file_name}</strong> will be removed from your
              saved reports. This cannot be undone.
            </p>
            {error && <Alert kind="error">{error}</Alert>}
            <div className="modal-actions">
              <button
                className="button secondary"
                disabled={busy}
                onClick={() => {
                  setDeleting(null);
                  setError("");
                }}
              >
                Keep report
              </button>
              <button
                className="button danger"
                disabled={busy}
                onClick={removeReport}
              >
                {busy ? "Deleting…" : "Delete report"}
              </button>
            </div>
          </section>
        </div>
      )}
    </>
  );
}

function Coverage({ report }) {
  if (report.exact_database_points == null)
    return (
      <Alert kind="info">
        Reference coverage was not recorded for this older report. Run a new
        analysis to use the currently connected collection.
      </Alert>
    );
  return (
    <section className="coverage-grid">
      <div>
        <Icon name="Database" size={19} />
        <span>
          Exact reference collection
          <strong>{count(report.exact_database_points)} sentences</strong>
          <small>
            {report.exact_database_collection || "Configured collection"}
          </small>
        </span>
      </div>
      <div>
        <Icon name="Sparkles" size={19} />
        <span>
          Separate semantic index
          <strong>
            {report.semantic_database_vectors == null
              ? "Coverage not recorded"
              : `${count(report.semantic_database_vectors)} embeddings`}
          </strong>
          <small>
            {report.semantic_database_backend === "qdrant"
              ? report.semantic_database_collection || "Qdrant semantic index"
              : "Meaning-based matching"}
          </small>
        </span>
      </div>
    </section>
  );
}

function SentenceMatch({ match }) {
  const semantic = match.type === "semantic",
    original = match.type === "original",
    review = match.semantic_review;
  const sources = review ? [{ url: review.source_url }] : match.sources;
  return (
    <article className={`match-card ${match.type}`}>
      <header className="match-header">
        <Badge status={match.type}>
          {original ? (review ? "Review suggested" : "Unmatched") : semantic ? "Semantic match" : "Exact match"}
        </Badge>
        <span>
          Page {match.page_number ?? "—"}
          {match.similarity_percentage != null && (
            <span className="match-confidence">
              {" "}
              · {percent(match.similarity_percentage)} sentence similarity
            </span>
          )}
        </span>
      </header>
      <div className="sentence-label">YOUR DOCUMENT</div>
      <p className="urdu uploaded-passage" lang="ur" dir="rtl">
        {match.uploaded_sentence}
      </p>
      {review && (
        <p className="hint">
          Similar wording was found, but equivalent meaning was not confirmed.
          Review the candidate below; this does not establish originality.
        </p>
      )}
      {match.semantic_verification && <p className="hint">Passed the additional meaning check. Human review is still required.</p>}
      {(!original || review) && (
        <>
          <div className="reference-passage">
            <span className="sentence-label">REFERENCE PASSAGE</span>
            <p className="urdu" lang="ur" dir="rtl">
              {review ? review.candidate_text : match.matched_text}
            </p>
          </div>
          <div className="match-sources">
            <Icon name="Link" size={14} />
            <div>
              {sources?.length ? (
                sources.map((source, index) => {
                  const href = safeSourceURL(source.url);
                  return href ? (
                    <a
                      key={`${href}-${index}`}
                      href={href}
                      target="_blank"
                      rel="noopener noreferrer"
                    >
                      {href}
                    </a>
                  ) : (
                    <span key={index}>Source link unavailable</span>
                  );
                })
              ) : (
                <span>Source link unavailable</span>
              )}
            </div>
          </div>
        </>
      )}
    </article>
  );
}

export function ReportPage() {
  const { id } = useParams();
  const resource = useLiveData(`/api/reports/${encodeURIComponent(id || "")}`, {
    interval: 2500,
    pollWhile: pendingJob,
  });
  const [filter, setFilter] = useState("all");
  useEffect(() => setFilter("all"), [id]);
  if (resource.loading && !resource.data)
    return <Spinner label="Opening your originality report…" />;
  if (resource.error && !resource.data)
    return <LoadError message={resource.error} retry={resource.refresh} />;
  const job = resource.data;
  if (!job) return null;
  if (pendingJob(job))
    return (
      <>
        <PageHeading
          title="Your analysis is in progress"
          description={job.file_name}
          action={
            <Link className="button secondary" to="/reports">
              All reports
            </Link>
          }
        />
        <section className="panel analysis-progress">
          <div className="analysis-orbit">
            <Icon name="ScanText" size={36} />
          </div>
          <Badge status={job.status} />
          <h2>
            {job.status === "queued"
              ? "Your document is in the queue."
              : "Looking beyond the words."}
          </h2>
          <p>
            We’re checking exact wording and similar meaning.
            <br />
            You can keep exploring; your report will be saved here.
          </p>
          <div className="analysis-stages">
            <span>
              <Icon name="FileCheck2" size={18} />
              Document received
            </span>
            <span className="active">
              <Icon name="LoaderCircle" className="spin" size={18} />
              Originality check
            </span>
            <span>
              <Icon name="FileText" size={18} />
              Saved report
            </span>
          </div>
          {resource.error && (
            <Alert kind="warning">
              {resource.error} Retrying automatically…
            </Alert>
          )}
        </section>
      </>
    );
  if (job.status === "failed")
    return (
      <>
        <PageHeading
          title="This document needs attention"
          description={job.file_name}
        />
        <section className="panel analysis-progress">
          <div className="empty-icon">
            <Icon name="FileWarning" size={32} />
          </div>
          <h2>We couldn’t complete this analysis.</h2>
          <Alert kind="error">
            {job.error || "An unexpected error occurred. Please try again."}
          </Alert>
          <p>
            Use a PDF with selectable Urdu text. Failed analyses release their
            reserved allowance.
          </p>
          <div className="button-row">
            <Link to="/checker" className="button">
              Try another document
            </Link>
            <Link to="/system" className="button secondary">
              System status
            </Link>
          </div>
        </section>
      </>
    );
  const report = job.report,
    summary = report?.summary;
  if (!summary)
    return (
      <LoadError
        message="This report is missing its analysis summary."
        retry={resource.refresh}
      />
    );
  const exact = Number(exactSimilarity(summary)),
    semantic = Number(summary.semantic_plagiarism_percentage || 0);
  const groups = [
    ["exact", report.exact_matches || []],
    ["semantic", report.semantic_matches || []],
    ["original", report.original || []],
  ];
  const reviewCount = (report.original || []).filter((value) => value.semantic_review).length;
  const matches = groups
    .filter(([type]) =>
      filter === "all" || type === filter,
    )
    .flatMap(([type, values]) => values
      .filter((value) => filter !== "all" || type !== "original" || value.semantic_review)
      .map((value) => ({ ...value, type })));
  function download() {
    const url = URL.createObjectURL(
      new Blob([JSON.stringify(report, null, 2)], { type: "application/json" }),
    );
    const link = document.createElement("a");
    link.href = url;
    link.download = `asloob-${job.id}.json`;
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  return (
    <>
      <div className="report-back">
        <Link className="text-link" to="/reports">
          <Icon name="ChevronLeft" size={16} />
          Back to your reports
        </Link>
      </div>
      <PageHeading
        title="Originality report"
        description={`${job.file_name} · ${date(job.created_at)}`}
        action={
          <button className="button secondary" onClick={download}>
            <Icon name="Download" size={17} />
            Download JSON
          </button>
        }
      />
      <section className="panel report-overview">
        <div className="report-score">
          <div
            className="score-ring"
            style={{ "--score": Math.min(100, Math.max(0, exact)) }}
          >
            <div>
              <strong>{percent(exact)}</strong>
              <span>Exact similarity</span>
            </div>
          </div>
          <p>Exact-matched words only</p>
        </div>
        <div className="report-overview-copy">
          <span className="eyebrow">YOUR WRITING, WITH MORE CONTEXT</span>
          <h2>
            Follow the evidence.
            <br />
            Understand the match.
          </h2>
          <p>
            Your main similarity score is based on exact wording. Semantic
            coverage is an independent signal for review.
          </p>
          <div className="score-bars">
            {[
              ["Exact similarity", exact, "exact"],
              ["Semantic coverage (separate)", semantic, "semantic"],
              [
                "Unmatched by either check",
                Number(summary.original_percentage || 0),
                "original",
              ],
            ].map(([label, value, type]) => (
              <div className="score-bar" key={type}>
                <div>
                  <span>{label}</span>
                  <strong>{percent(value)}</strong>
                </div>
                <div className={`progress-track ${type}`}>
                  <span
                    style={{ width: `${Math.min(100, Math.max(0, value))}%` }}
                  />
                </div>
              </div>
            ))}
          </div>
        </div>
      </section>
      <div className="report-stat-grid">
        {[
          ["Sentences checked", summary.total_sentences, "TextQuote"],
          ["Exact matches", summary.exact_sentences, "ScanText"],
          ["Semantic matches", summary.semantic_sentences, "Sparkles"],
          ["Unmatched sentences", summary.original_sentences, "FileCheck2"],
        ].map(([label, value, icon]) => (
          <div className="report-stat" key={label}>
            <Icon name={icon} size={19} />
            <strong>{count(value)}</strong>
            <span>{label}</span>
          </div>
        ))}
      </div>
      <Alert kind="info">
        Similarity is evidence for review. Quotations and common phrases may
        match too. Semantic coverage is the share of checked words in
        meaning-based matches; it is never added to exact similarity. Semantic
        confidence threshold: {percent(summary.semantic_threshold_percentage)}.
      </Alert>
      <Coverage report={report} />
      <section className="panel report-improvement-cta">
        <div><h2>Improve your document</h2><p>See recommended passages highlighted in the full document. Say yes once to rephrase eligible parts and download an updated DOCX, or keep your original wording.</p></div>
        <Link className="button secondary" to={`/improve/${encodeURIComponent(job.id)}`}><Icon name="Sparkles" size={18} />Review improvements</Link>
      </section>
      <section className="sentence-section">
        <div className="panel-heading">
          <div>
            <h2>Sentence-level evidence</h2>
            <p>Read your wording alongside the reference passages.</p>
          </div>
        </div>
        <div
          className="filter-tabs"
          role="group"
          aria-label="Filter sentence matches"
        >
          {[
            [
              "all",
              reviewCount ? "Matches & review" : "All matches",
              (report.exact_matches?.length || 0) +
                (report.semantic_matches?.length || 0) + reviewCount,
            ],
            ["exact", "Exact", report.exact_matches?.length || 0],
            ["semantic", "Semantic", report.semantic_matches?.length || 0],
            ["original", "Unmatched", report.original?.length || 0],
          ].map(([value, label, amount]) => (
            <button
              className={`filter-tab ${filter === value ? "active" : ""}`}
              aria-pressed={filter === value}
              key={value}
              onClick={() => setFilter(value)}
            >
              {label}
              <span>{amount}</span>
            </button>
          ))}
        </div>
        <div className="match-list">
          {matches.length ? (
            matches.map((match, index) => (
              <SentenceMatch
                key={`${match.type}-${match.page_number}-${index}`}
                match={match}
              />
            ))
          ) : (
            <div className="panel empty-state">
              <Icon name="ListFilter" size={28} />
              <h3>No sentences in this category.</h3>
              <p>Choose another filter to explore the report.</p>
            </div>
          )}
        </div>
      </section>
    </>
  );
}

export function SystemPage() {
  const health = useLiveData("/api/health", { interval: 30000 });
  const data = health.data,
    exact = data?.exact_database || {},
    semantic = data?.semantic_database || {};
  return (
    <>
      <PageHeading
        title="System status"
        description="Live availability and reference coverage for your originality checks."
        action={
          <button
            className="button secondary"
            onClick={health.refresh}
            disabled={health.loading}
          >
            <Icon
              name="RefreshCw"
              size={17}
              className={health.loading ? "spin" : ""}
            />
            Refresh status
          </button>
        }
      />
      {health.loading && !data ? (
        <Spinner label="Checking analysis services…" />
      ) : (
        <>
          <div
            className={`system-summary ${data?.ok ? "operational" : "attention"}`}
          >
            <span className="icon-tile">
              <Icon
                name={data?.ok ? "ShieldCheck" : "TriangleAlert"}
                size={27}
              />
            </span>
            <div>
              <h2>
                {data?.ok
                  ? "Ready for your next document."
                  : health.error && !data
                    ? "The analysis server could not be reached."
                    : "Some services need attention."}
              </h2>
              <p>
                {data?.ok
                  ? "The exact reference collection and separate semantic index are available."
                  : "The website remains available while analysis services recover."}
              </p>
            </div>
            <Badge status={data?.ok ? "completed" : "failed"}>
              {data?.ok ? "Operational" : "Needs attention"}
            </Badge>
          </div>
          {health.error && <Alert kind="error">{health.error}</Alert>}
          <div className="service-grid">
            <section className="panel service-card">
              <div className="service-card-top">
                <span className="icon-tile">
                  <Icon name="Server" size={22} />
                </span>
                <Badge status={data ? "completed" : "failed"}>
                  {data ? "Connected" : "Unavailable"}
                </Badge>
              </div>
              <h2>Application server</h2>
              <p>Processes document checks and keeps your account reports.</p>
              <strong className="service-value">
                {data ? "Online" : "Offline"}
              </strong>
              <span className="service-caption">Asloob API</span>
            </section>
            <section className="panel service-card">
              <div className="service-card-top">
                <span className="icon-tile amber">
                  <Icon name="Database" size={22} />
                </span>
                <Badge status={exact.ok ? "completed" : "failed"}>
                  {exact.ok ? "Connected" : "Unavailable"}
                </Badge>
              </div>
              <h2>Exact reference collection</h2>
              <p>
                The full connected Qdrant collection used for exact wording.
              </p>
              <strong className="service-value">{count(exact.points)}</strong>
              <span className="service-caption">
                Reference sentence records
              </span>
              <div className="service-detail">
                {exact.collection || "No collection response"}
              </div>
            </section>
            <section className="panel service-card">
              <div className="service-card-top">
                <span className="icon-tile purple">
                  <Icon name="Sparkles" size={22} />
                </span>
                <Badge status={semantic.ok ? "completed" : "failed"}>
                  {semantic.ok ? "Ready" : "Unavailable"}
                </Badge>
              </div>
              <h2>Semantic reference index</h2>
              <p>
                {semantic.backend === "qdrant"
                  ? "Embeddings built from the exact corpus in the same Qdrant database."
                  : "A separate local embedding index used to review similar meaning."}
              </p>
              <strong className="service-value">
                {count(semantic.vector_count)}
              </strong>
              <span className="service-caption">
                Available reference embeddings
              </span>
              {semantic.backend === "qdrant" && (
                <div className="service-detail">
                  Index: {semantic.collection}
                  <br />
                  Source: {semantic.source_collection}
                </div>
              )}
              <div className="service-detail">
                {semantic.metadata_ready
                  ? "Metadata ready"
                  : "Metadata unavailable"}{" "}
                ·{" "}
                {semantic.threshold_ready
                  ? "Threshold ready"
                  : "Threshold unavailable"}
              </div>
            </section>
          </div>
          {semantic.expansion?.status && (
            <section
              className="panel"
              aria-labelledby="semantic-expansion-title"
            >
              <div className="panel-heading">
                <div>
                  <span className="eyebrow">SEMANTIC EXPANSION</span>
                  <h2 id="semantic-expansion-title">
                    Growing coverage from the exact corpus.
                  </h2>
                  <p>
                    The completed vector count is separate from the source
                    corpus size.
                  </p>
                </div>
                <Badge
                  status={
                    semantic.expansion.status === "completed"
                      ? "completed"
                      : "running"
                  }
                >
                  {String(semantic.expansion.status).replaceAll("_", " ")}
                </Badge>
              </div>
              <div className="report-stat-grid">
                <div className="report-stat">
                  <strong>
                    {count(
                      semantic.expansion.vector_count ?? semantic.vector_count,
                    )}
                  </strong>
                  <span>Completed vectors in expansion index</span>
                </div>
                <div className="report-stat">
                  <strong>{count(semantic.expansion.source_scanned)}</strong>
                  <span>Source records scanned</span>
                </div>
                <div className="report-stat">
                  <strong>{count(semantic.expansion.source_total)}</strong>
                  <span>Records in the exact source</span>
                </div>
                <div className="report-stat">
                  <strong>{count(semantic.expansion.legacy_seeded)}</strong>
                  <span>Verified existing vectors reused</span>
                </div>
              </div>
              <p className="muted">
                Phase:{" "}
                {String(semantic.expansion.phase || "preparing").replaceAll(
                  "_",
                  " ",
                )}
                {semantic.expansion.updated_at
                  ? ` ? Checkpoint updated ${date(semantic.expansion.updated_at)}`
                  : ""}
                {semantic.expansion.max_points
                  ? ` ? Current stage limit ${count(semantic.expansion.max_points)} vectors`
                  : ""}
              </p>
              {semantic.expansion.message && (
                <p className="muted">{semantic.expansion.message}</p>
              )}
              {semantic.backend !== "qdrant" && (
                <Alert kind="info">
                  Document checks are still using the local semantic index shown
                  above. The expansion index becomes active only after the
                  server is configured to use it.
                </Alert>
              )}
            </section>
          )}
          {!semantic.ok && semantic.message && (
            <Alert kind="warning">{semantic.message}</Alert>
          )}
          <section className="panel system-explanation">
            <div>
              <span className="eyebrow">UNDERSTANDING COVERAGE</span>
              <h2>
                Different checks.
                <br />
                Coverage you can verify.
              </h2>
            </div>
            <div>
              <p>
                The exact checker uses the full configured Qdrant collection.
                The expanding semantic index uses sentences from that same
                database. Only records with completed embeddings are included in
                semantic search; the whole exact corpus is not counted as
                semantic coverage.
              </p>
              <p>
                Each completed report records the reference coverage available
                at the time of analysis.
              </p>
              {!data?.ok && (
                <p>
                  When the full collection is loading, analysis waits for it to
                  become available. A smaller sample collection is never
                  substituted.
                </p>
              )}
              <Link to="/help" className="text-link">
                Learn about your results
              </Link>
            </div>
          </section>
          {!exact.ok && exact.message && (
            <details className="panel technical-details">
              <summary>Connection details</summary>
              <p>{exact.message}</p>
            </details>
          )}
        </>
      )}
    </>
  );
}
