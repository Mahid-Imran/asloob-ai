import { useEffect, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { api } from "../lib/api";
import { useAuth } from "../context/AuthContext";
import { Alert, Badge, Icon, PageHeading, Spinner } from "../components/UI";

const pending = (job) => ["queued", "running"].includes(job?.status);

export function DocumentParaphraseHome() {
  const { user } = useAuth();
  const [reports, setReports] = useState([]), [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    const controller = new AbortController();
    api("/api/reports", { signal: controller.signal }).then((data) => {
      if (active) setReports(data.reports.filter((report) => report.status === "completed").slice(0, 6));
    }).catch((failure) => { if (active && failure.name !== "AbortError") setError(failure.message); });
    return () => { active = false; controller.abort(); };
  }, [user.id]);
  return <>
    <PageHeading eyebrow="DOCUMENT WRITING WORKFLOW" title="Let the system find the parts to improve" description="See the recommended parts, then say yes to paraphrasing or keep your document unchanged." />
    <section className="panel document-workflow-intro">
      <ol className="improvement-steps">
        <li><span>1</span><strong>Upload a PDF</strong><p>Check your text-based Urdu document against the reference corpus.</p></li>
        <li><span>2</span><strong>Read the report and AI review</strong><p>See similarity evidence, then highlighted passages and the reasons to improve them.</p></li>
        <li><span>3</span><strong>Say yes or keep it unchanged</strong><p>The system proposes the parts to paraphrase. You decide whether it should proceed.</p></li>
        <li><span>4</span><strong>Download DOCX</strong><p>Say yes once, then download a document with checked improvements.</p></li>
      </ol>
      <Link className="button" to="/checker"><Icon name="FilePlus2" size={18} />Upload PDF and check plagiarism</Link>
      <p className="hint">After similarity analysis, analysed Urdu sentences are processed locally by Qwen3 for a writing review. Rewriting and downloading changes remain optional.</p>
    </section>
    {error && <Alert tone="error">{error}</Alert>}
    <section className="panel document-workflow-intro"><h2>Or start from an existing report</h2>
      {!reports.length && <p>Your completed document reports will appear here.</p>}
      {reports.map((report) => <Link key={report.id} className="document-report-link" to={`/report/${encodeURIComponent(report.id)}`}><span>{report.file_name}</span><span>Open plagiarism report <Icon name="ChevronRight" size={16} /></span></Link>)}
    </section>
    <p className="hint">For a separate short passage, you can still use the <Link to="/rewrite-text">text-only writing tool</Link>.</p>
  </>;
}

function DocumentPaper({ document, updated = false }) {
  if (!document?.pages?.length) return <p className="hint">The document preview is unavailable. Upload and analyse the PDF again to retain its text.</p>;
  return <div className={`passage-document ${updated ? "is-updated" : ""}`} aria-label={updated ? "Updated document preview" : "Document with suggested passages"}>
    {document.pages.map((page) => <article className="passage-paper" key={page.page_number}>
      <div className="passage-page-label"><Icon name="FileText" size={16} />Page {page.page_number}</div>
      <div className="passage-copy urdu" lang="ur" dir="rtl">{page.segments.map((segment, index) => segment.highlighted
        ? <mark key={index} title={`Suggested part ${segment.part_id}`}><span className="passage-number" aria-label={`Part ${segment.part_id}`}>{segment.part_id}</span>{segment.text}</mark>
        : <span key={index}>{segment.text}</span>)}</div>
    </article>)}
  </div>;
}

export function DocumentImprovementPage() {
  const { reportId } = useParams();
  const { user } = useAuth();
  const [params, setParams] = useSearchParams();
  const jobId = params.get("rewrite");
  const [data, setData] = useState(null), [job, setJob] = useState(null);
  const [error, setError] = useState(""), [notice, setNotice] = useState("");
  const [revision, setRevision] = useState(0);
  const [posting, setPosting] = useState(false), [downloading, setDownloading] = useState(false);
  const [reviewing, setReviewing] = useState(false), [loadingJob, setLoadingJob] = useState(false);
  const [showOriginal, setShowOriginal] = useState(false);
  const base = `/api/reports/${encodeURIComponent(reportId)}`;
  useEffect(() => { setData(null); setJob(null); setError(""); setNotice(""); }, [reportId, user.id]);
  useEffect(() => {
    let active = true, timer;
    const controller = new AbortController();
    api(`${base}/improvements`, { signal: controller.signal }).then((result) => {
      if (!active) return;
      setData(result);
      if (pending(result.inspection)) timer = setTimeout(() => setRevision((v) => v + 1), 2000);
    }).catch((failure) => { if (active && failure.name !== "AbortError") setError(failure.message); });
    return () => { active = false; controller.abort(); clearTimeout(timer); };
  }, [base, user.id, revision]);
  useEffect(() => {
    setJob(null); setLoadingJob(Boolean(jobId)); setShowOriginal(false);
    if (!jobId) return;
    let active = true, timer;
    const controller = new AbortController();
    async function load() {
      try {
        const result = await api(`${base}/rewrites/${encodeURIComponent(jobId)}`, { signal: controller.signal });
        if (!active) return;
        setLoadingJob(false); setJob(result);
        if (pending(result)) timer = setTimeout(load, 2000);
        else setData((previous) => previous ? { ...previous, jobs: [result, ...previous.jobs.filter((saved) => saved.id !== result.id)].slice(0, 10) } : previous);
      } catch (failure) { if (active && failure.name !== "AbortError") { setLoadingJob(false); setError(failure.message); } }
    }
    load();
    return () => { active = false; controller.abort(); clearTimeout(timer); };
  }, [base, jobId, user.id, revision]);
  const completed = data?.inspection?.status === "completed";
  const eligible = data?.suggestions.filter((part) => part.eligible).length || 0;
  const limited = (data?.suggestions.length || 0) - eligible;
  const summary = job?.document_summary;
  const busy = posting || reviewing || loadingJob || pending(job) || pending(data?.inspection);
  async function inspect() {
    setError(""); setReviewing(true);
    try { await api(`${base}/inspection`, { method: "POST" }); setRevision((v) => v + 1); }
    catch (failure) { setError(failure.message); }
    finally { setReviewing(false); }
  }
  async function generate() {
    setError(""); setNotice(""); setPosting(true);
    try {
      const result = await api(`${base}/rewrites`, { method: "POST", json: { whole_document: true } });
      setParams({ rewrite: result.id });
    } catch (failure) { setError(failure.message); }
    finally { setPosting(false); }
  }
  async function download() {
    setError(""); setDownloading(true);
    try {
      const blob = await api(`${base}/rewrites/${encodeURIComponent(jobId)}/document`, { method: "POST", responseType: "blob" });
      const url = URL.createObjectURL(blob), link = document.createElement("a");
      link.href = url; link.download = "asloob-updated.docx"; document.body.appendChild(link); link.click(); link.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
      setNotice("Your updated DOCX is ready. Unchanged and uncertain parts retain their original wording. The plagiarism report still describes the original upload.");
    } catch (failure) { setError(failure.message); }
    finally { setDownloading(false); }
  }
  return <>
    <Link className="text-link" to={`/report/${encodeURIComponent(reportId)}`}><Icon name="ChevronLeft" size={16} />Back to plagiarism report</Link>
    <PageHeading eyebrow="DOCUMENT IMPROVEMENT" title="A clearer document. One simple decision." description={data?.file_name || "Review your writing in context, then choose whether to improve it."} />
    {error && <Alert tone="error">{error}<button className="text-link" onClick={() => { setError(""); setRevision((v) => v + 1); }}>Refresh</button></Alert>}
    {notice && <Alert tone="success">{notice}</Alert>}
    {!data && !error && <Spinner label="Opening your document…" />}
    {data && <>
      <section className="passage-journey" aria-label="Document improvement progress">
        <span className="done"><Icon name="Check" size={17} />Similarity checked</span><Icon name="ChevronRight" size={16} />
        <span className={completed ? "done" : ""}><Icon name="ScanText" size={17} />Document reviewed</span><Icon name="ChevronRight" size={16} />
        <span className={job?.status === "completed" ? "done" : ""}><Icon name="FileCheck2" size={17} />Updated document</span>
      </section>
      {!data.document_available && <Alert tone="info">This older report has no retained source document. <Link to="/checker">Upload and analyze the PDF again</Link> to create an updated document.</Alert>}
      {!data.generation_configured && <Alert tone="info">The local writing model is unavailable. Your original document is unchanged.</Alert>}
      <div className="passage-workspace">
        <section className="passage-main">
          <div className="passage-heading"><div><h2>{job && !pending(job) ? summary?.updated ? "Your updated document" : "Original document retained" : "Your writing, in context"}</h2><p>{job && !pending(job) ? "Checked replacements appear in the highlighted passages. Everything else keeps its original wording." : "Highlighted passages are the parts the local model recommends improving."}</p></div><Badge status={completed ? "completed" : "queued"}>{completed ? "Review complete" : "Review in progress"}</Badge></div>
          {pending(data.inspection) && <Spinner label="Reviewing the whole analysed document for clarity and repetition…" />}
          {data.inspection?.error && <Alert tone="error">{data.inspection.error}</Alert>}
          {pending(job) && <div className="passage-running"><Spinner label="Rephrasing the recommended parts and checking their meaning…" /><p>{Math.round((summary?.processed || 0) / Math.max(summary?.suggested || eligible, 1) * 100)}% complete. You can leave this page and return later.</p></div>}
          {job && !pending(job) && <div className="passage-view-toggle" role="group" aria-label="Compare document versions"><button className={`button secondary small ${showOriginal ? "active" : ""}`} aria-pressed={showOriginal} onClick={() => setShowOriginal(true)}>Original document</button><button className={`button secondary small ${!showOriginal ? "active" : ""}`} aria-pressed={!showOriginal} onClick={() => setShowOriginal(false)}>Updated preview</button></div>}
          <DocumentPaper document={!showOriginal && !pending(job) && job?.document ? job.document : data.document} updated={Boolean(!showOriginal && job && !pending(job))} />
        </section>
        <aside className="passage-sidebar">
          <section className="panel passage-decision">
            <span className="passage-eyebrow"><Icon name="Sparkles" size={16} />LOCAL WRITING REVIEW</span>
            <h2>{job && !pending(job) ? summary?.updated ? "Your document is ready" : "Original wording retained" : "Improve the highlighted parts?"}</h2>
            {!completed && <><p>The model reviews the complete analysed text before suggesting passages. The original file stays unchanged.</p>{!pending(data.inspection) && <button className="button" onClick={inspect} disabled={busy || !data.document_available || !data.generation_configured}>{reviewing ? "Starting review…" : "Review whole document"}</button>}</>}
            {completed && !job && <>
              <p>{data.document?.parts?.length || 0} passages suggested for clearer wording. One approval lets the system handle all eligible highlighted parts.</p>
              {!data.suggestions.length && <Alert tone="success">No changes recommended. You can keep your document as it is.</Alert>}
              {limited > 0 && <Alert tone="info">Some highlighted text exceeds the current model limits and will keep its original wording.</Alert>}
              <button className="button" onClick={generate} disabled={busy || !eligible || !data.document_available || !data.generation_configured}><Icon name="Sparkles" size={18} />{posting ? "Starting…" : "Yes, improve my document"}</button>
              <Link className="button secondary" to={`/report/${encodeURIComponent(reportId)}`}>No, keep it unchanged</Link>
              <p className="hint">Only alternatives passing automated checks are included. Uncertain parts stay unchanged. Local processing can take several minutes.</p>
            </>}
            {job && <>
              {pending(job) ? <p>The system is working through the recommended parts. No sentence selection is needed.</p> : <>
                <div className="passage-totals"><div><strong>{summary?.updated || 0}</strong><span>rewrites applied</span></div><div><strong>{summary?.retained || 0}</strong><span>kept original</span></div></div>
                {limited > 0 && <Alert tone="info">Additional recommended text outside the model's input limits was kept unchanged.</Alert>}
                {job.error && <Alert tone="error">{job.error}</Alert>}
                {(summary?.retained || 0) > 0 && <Alert tone="info">Some parts could not be confidently rewritten. Their original wording is retained.</Alert>}
                {!summary?.updated && <p>No changes passed the automated checks. Your document has been kept unchanged.</p>}
                <button className="button" onClick={download} disabled={downloading || !summary?.updated || !data.document_available}><Icon name="Download" size={18} />{downloading ? "Preparing DOCX…" : "Download updated DOCX"}</button>
                <Link className="button secondary" to={`/report/${encodeURIComponent(reportId)}`}>Back to original report</Link>
                <p className="hint">Review the updated writing before using it. Automated checks do not guarantee accuracy. The new DOCX has not been checked again for plagiarism.</p>
              </>}
            </>}
          </section>
          {!job && !!data.document?.parts?.length && <section className="panel passage-notes"><h3>Why these parts?</h3>{data.document.parts.map((part) => <div key={part.id}><strong>Part {part.id} · Page {part.page_number}</strong><p>{part.reasons.join(" ")}</p></div>)}</section>}
          <p className="hint passage-format">{data.export_notice} Review covers up to 200 analysed sentences / 60,000 characters; larger documents need splitting. Review and rewriting share {data.requests_per_hour || 300} local work units per hour.</p>
        </aside>
      </div>
      {!!data.jobs.length && <details className="panel passage-history"><summary>Previous document versions</summary><div className="button-row">{data.jobs.map((item) => <button key={item.id} className="button secondary small" onClick={() => setParams({ rewrite: item.id })}>{new Date(item.created_at).toLocaleString()} · {item.status}</button>)}</div></details>}
    </>}
  </>;
}
