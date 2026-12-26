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
        <li><span>2</span><strong>Read the report and AI review</strong><p>See similarity evidence, then Local Qwen3's sentence recommendations and reasons.</p></li>
        <li><span>3</span><strong>Say yes or keep it unchanged</strong><p>The system proposes the parts to paraphrase. You decide whether it should proceed.</p></li>
        <li><span>4</span><strong>Download DOCX</strong><p>Only approved replacements go into the updated text document.</p></li>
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

export function DocumentImprovementPage() {
  const { reportId } = useParams();
  const { user } = useAuth();
  const [params, setParams] = useSearchParams();
  const jobId = params.get("rewrite");
  const [data, setData] = useState(null), [job, setJob] = useState(null);
  const [approved, setApproved] = useState({});
  const [error, setError] = useState(""), [notice, setNotice] = useState("");
  const [revision, setRevision] = useState(0), [jobRevision, setJobRevision] = useState(0);
  const [posting, setPosting] = useState(false), [downloading, setDownloading] = useState(false);
  const [loadingJob, setLoadingJob] = useState(false);
  const [reviewing, setReviewing] = useState(false);
  const busy = posting || loadingJob || pending(job) || reviewing || pending(data?.inspection);
  const base = `/api/reports/${encodeURIComponent(reportId)}`;

  useEffect(() => { setApproved({}); setData(null); setError(""); }, [reportId]);
  useEffect(() => {
    let active = true, timer;
    const controller = new AbortController();
    api(`${base}/improvements`, { signal: controller.signal }).then((result) => {
      if (active) {
        setData(result);
        if (pending(result.inspection)) timer = setTimeout(() => setRevision((value) => value + 1), 1500);
      }
    }).catch((failure) => { if (active && failure.name !== "AbortError") setError(failure.message); });
    return () => { active = false; controller.abort(); clearTimeout(timer); };
  }, [base, user.id, revision]);

  useEffect(() => {
    setJob(null); setApproved({}); setLoadingJob(Boolean(jobId));
    if (!jobId) return;
    let active = true, timer;
    const controller = new AbortController();
    async function load() {
      try {
        const result = await api(`${base}/rewrites/${encodeURIComponent(jobId)}`, { signal: controller.signal });
        if (!active) return;
        setLoadingJob(false);
        setJob(result);
        if (pending(result)) timer = setTimeout(load, 1500);
        else setRevision((value) => value + 1);
      } catch (failure) { if (active && failure.name !== "AbortError") { setLoadingJob(false); setError(failure.message); } }
    }
    load();
    return () => { active = false; controller.abort(); clearTimeout(timer); };
  }, [base, jobId, user.id, jobRevision]);

  const reviewedIds = new Set([...(data?.generated_sentence_ids || []), ...[...(data?.jobs || []), ...(job ? [job] : [])].flatMap((run) => run.items || []).filter((item) => item.status === "ready").map((item) => item.sentence_id)]);
  const remainingParts = (data?.suggestions || []).filter((sentence) => sentence.eligible && !reviewedIds.has(sentence.sentence_id));
  const proposedIds = remainingParts.slice(0, 5).map((sentence) => sentence.sentence_id);
  async function inspect() {
    setError(""); setReviewing(true);
    try {
      await api(`${base}/inspection`, { method: "POST" });
      setRevision((value) => value + 1);
    } catch (failure) { setError(failure.message); }
    finally { setReviewing(false); }
  }
  async function generate(sentenceIds) {
    const ids = Array.isArray(sentenceIds) ? sentenceIds : proposedIds;
    setError(""); setNotice(""); setPosting(true);
    try {
      const result = await api(`${base}/rewrites`, { method: "POST", json: { sentence_ids: ids } });
      setParams({ rewrite: result.id }); setRevision((value) => value + 1);
    } catch (failure) { setError(failure.message); }
    finally { setPosting(false); }
  }
  const retryIds = job?.items.filter((item) => item.status !== "ready" && data?.suggestions.some((s) => s.sentence_id === item.sentence_id && s.eligible)).map((item) => item.sentence_id) || [];
  const replacements = Object.entries(approved).filter(([, value]) => value != null).map(([sentenceId, alternativeId]) => ({ sentence_id: Number(sentenceId), alternative_id: alternativeId }));
  async function download() {
    setError(""); setDownloading(true);
    try {
      const blob = await api(`${base}/rewrites/${encodeURIComponent(jobId)}/export`, { method: "POST", responseType: "blob", json: { approved: true, replacements } });
      const url = URL.createObjectURL(blob), link = document.createElement("a");
      link.href = url; link.download = "asloob-updated.docx"; document.body.appendChild(link); link.click(); link.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
      setNotice("Your updated DOCX is ready. Unselected sentences were kept unchanged. The original plagiarism report still applies to the original upload.");
    } catch (failure) { setError(failure.message); }
    finally { setDownloading(false); }
  }

  return <>
    <Link className="text-link" to={`/report/${encodeURIComponent(reportId)}`}><Icon name="ChevronLeft" size={16} />Back to plagiarism report</Link>
    <PageHeading title="These parts could benefit from rephrasing" description={data?.file_name || "The system identifies the parts. You decide whether to proceed."} />
    {error && <Alert tone="error">{error}<button className="text-link" onClick={() => { setError(""); setRevision((v) => v + 1); setJobRevision((v) => v + 1); }}>Refresh</button></Alert>}
    {notice && <Alert tone="success">{notice}</Alert>}
    {!data && !error && <Spinner label="Reviewing the document report…" />}
    {data && <>
      <Alert tone="info">{data.notice}</Alert>
      {!data.document_available && <Alert tone="info">This older report has no retained source document. <Link to="/checker">Upload and analyze the PDF again</Link> before generating an updated file.</Alert>}
      {!data.generation_configured && <Alert tone="info">The administrator needs to connect Local Qwen3 before sentence rewriting is available.</Alert>}
      <section className="panel improvement-selection" aria-label="Local Qwen3 document review">
        <h2>Local Qwen3 document review</h2>
        <p>Local Qwen3 reviews all analysed Urdu sentences for unclear wording, repetition and reference overlap. It recommends changes with reasons; it does not rewrite the file at this stage.</p>
        <p className="hint">Review supports up to 200 sentences and 60,000 characters. Review batches and rewrites share a limit of {data.requests_per_hour || 60} local requests per hour. CPU review may take several minutes.</p>
        {pending(data.inspection) && <Spinner label="Local Qwen3 is inspecting your document. Your similarity report is already available." />}
        {pending(data.inspection) && data.inspection.reviewed_sentences > 0 && <p className="hint">Reviewed {data.inspection.reviewed_sentences} sentences so far. You can return to the similarity report while review continues.</p>}
        {data.inspection?.status === "completed" && <p>Reviewed {data.inspection.reviewed_sentences} sentences. {data.suggestions.length} recommended for your consideration.</p>}
        {data.inspection?.error && <Alert tone="error">{data.inspection.error}</Alert>}
        {!pending(data.inspection) && data.inspection?.status !== "completed" && <button className="button secondary" disabled={busy || !data.document_available || !data.generation_configured} onClick={inspect}>{reviewing ? "Starting review…" : "Review document with Local Qwen3"}</button>}
      </section>
      <section className="panel improvement-selection" aria-label="Suggested sentences">
        <h2>The system's suggested parts</h2><p>Local Qwen3 identified the parts below and explained why they could be improved. You do not need to select sentences. Say yes to the proposed group, or keep your document unchanged.</p>
        {proposedIds.length > 0 && <Alert tone="info">The system proposes {proposedIds.length} parts for this run.{remainingParts.length > 5 ? ` Further suggestions remaining: ${remainingParts.length - 5}. The system proposes the next group after this run.` : ""} No rewriting starts until you say yes.</Alert>}
        {data.suggestions.length > 0 && !remainingParts.length && <p>All eligible recommendations have been reviewed. Open a previous run below to review its alternatives.</p>}
        {!data.suggestions.length && data.inspection?.status === "completed" && <p>Local Qwen3 did not recommend any sentences for rephrasing. You can keep your document unchanged. This does not guarantee originality; review your citations and wording as needed.</p>}
        {data.suggestions.map((sentence) => <article key={sentence.sentence_id} className="improvement-sentence">
          <h3>Suggested part {sentence.sentence_id + 1} · Page {sentence.page_number}</h3>
          <p className="hint">{reviewedIds.has(sentence.sentence_id) ? "Alternatives already generated; see the previous run." : proposedIds.includes(sentence.sentence_id) ? "Proposed by the system for this run" : sentence.eligible ? "A further suggestion for the next group" : "This part needs a shorter input before it can be rewritten."}</p>
          <p className="urdu" lang="ur" dir="rtl">{sentence.text}</p><p className="hint">Local Qwen3 recommendation: {sentence.reason}</p>
          {sentence.limitation && <p className="rewrite-warning">{sentence.limitation}</p>}
        </article>)}
        <p className="rewrite-disclosure">Saying yes lets the local Qwen3 model generate alternatives from the proposed parts and relevant reference excerpts. Document text stays on this server. Each proposed part uses one local request. Your original file remains unchanged until you approve the updated DOCX.</p>
        <div className="button-row"><button className="button" onClick={generate} disabled={busy || !proposedIds.length || !data.document_available || !data.generation_configured}><Icon name="Sparkles" size={18} />{posting ? "Starting…" : "Yes, paraphrase the suggested parts"}</button>
        <Link className="button secondary" to={`/report/${encodeURIComponent(reportId)}`}>No, keep my document unchanged</Link></div>
      </section>
      {!!data.jobs.length && <div className="button-row document-rewrite-history"><span>Previous rewrite runs:</span>{data.jobs.map((item) => <button key={item.id} className="button secondary small" onClick={() => setParams({ rewrite: item.id })}>{new Date(item.created_at).toLocaleString()} · {item.status}</button>)}</div>}
    </>}
    {job && <section className="document-rewrite-results" aria-label="Proposed document replacements">
      <h2>Review proposed replacements</h2><p>Keep the original or select one alternative for each sentence. Nothing is changed until you approve the download.</p>
      {pending(job) && <Spinner label="Generating and checking selected sentences…" />}
      {job.error && <Alert tone="error">{job.error}</Alert>}
      {!pending(job) && retryIds.length > 0 && <div className="panel document-export"><p>Completed alternatives are kept in this run. Retry only the unfinished sentences in a new run; sentences never attempted do not use your preview allowance.</p><button className="button secondary" disabled={busy || !data?.document_available || !data?.generation_configured} onClick={() => generate(retryIds)}>Retry unfinished sentences ({retryIds.length})</button></div>}
      {job.items.map((item) => <article className="panel document-rewrite-item" key={item.sentence_id}>
        <h3>Sentence {item.sentence_id + 1} · Page {item.page_number}</h3><p className="urdu" lang="ur" dir="rtl">{item.text}</p>
        <label className="replacement-option"><input type="radio" name={`replacement-${item.sentence_id}`} checked={approved[item.sentence_id] == null} onChange={() => setApproved((values) => ({ ...values, [item.sentence_id]: null }))} />Keep original sentence {item.sentence_id + 1}</label>
        {item.error && <Alert tone="error">{item.error}</Alert>}
        {!item.result && <p className="hint">{pending(job) ? item.status : "No replacement generated; original text will be kept."}</p>}
        {item.result?.alternatives.map((alternative) => <div className="document-alternative" key={alternative.id}>
          <label className="replacement-option"><input type="radio" name={`replacement-${item.sentence_id}`} checked={approved[item.sentence_id] === alternative.id} onChange={() => setApproved((values) => ({ ...values, [item.sentence_id]: alternative.id }))} />Use alternative {alternative.id} for sentence {item.sentence_id + 1}</label>
          <Badge status={alternative.status === "checks_passed" ? "completed" : "queued"}>{alternative.status === "checks_passed" ? "Automated checks passed" : "Review suggested"}</Badge>
          <p className="urdu" lang="ur" dir="rtl">{alternative.text}</p>
          {alternative.warnings.map((warning, index) => <p className="rewrite-warning" key={index}>{warning}</p>)}
        </div>)}
      </article>)}
      <section className="panel document-export"><h2>Download the updated document</h2><p>{data?.export_notice}</p>
        <p className="hint">{replacements.length} approved replacements · All other extracted text is retained. This DOCX has not been re-analysed for plagiarism.</p>
        <button className="button" disabled={busy || downloading || !replacements.length || !data?.document_available} onClick={download}><Icon name="Download" size={18} />{downloading ? "Preparing DOCX…" : "Approve replacements and download DOCX"}</button>
      </section>
    </section>}
  </>;
}
