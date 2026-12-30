import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api } from "../lib/api";
import { useAuth } from "../context/AuthContext";
import { Alert, Badge, Icon, PageHeading, Spinner } from "../components/UI";
import { safeSourceURL } from "./WorkspacePages";

const pending = (job) => ["queued", "running"].includes(job?.status);

export default function ParaphrasePage() {
  const { user } = useAuth();
  const [params, setParams] = useSearchParams();
  const id = params.get("job");
  const [config, setConfig] = useState(null), [history, setHistory] = useState([]);
  const [revision, setRevision] = useState(0), [job, setJob] = useState(null);
  const [jobRevision, setJobRevision] = useState(0);
  const [text, setText] = useState(""), [terms, setTerms] = useState("");
  const [alternatives, setAlternatives] = useState(2), [selected, setSelected] = useState(null);
  const [posting, setPosting] = useState(false), [loadingJob, setLoadingJob] = useState(false);
  const [error, setError] = useState(""), [notice, setNotice] = useState("");
  const [deleting, setDeleting] = useState(null);
  const words = text.trim() ? text.trim().split(/\s+/u).length : 0;
  const busy = posting || loadingJob || pending(job);

  useEffect(() => {
    let active = true;
    const controller = new AbortController();
    Promise.all([api("/api/paraphrasing/config", { signal: controller.signal }),
      api("/api/paraphrases", { signal: controller.signal })])
      .then(([settings, data]) => { if (active) { setConfig(settings); setHistory(data.jobs); } })
      .catch((failure) => { if (active && failure.name !== "AbortError") setError(failure.message); });
    return () => { active = false; controller.abort(); };
  }, [user.id, revision]);

  useEffect(() => {
    setSelected(null);
    setNotice("");
    setJob(null);
    if (!id) { setLoadingJob(false); return; }
    let active = true, timer, first = true;
    const controller = new AbortController();
    setLoadingJob(true);
    async function load() {
      try {
        const data = await api(`/api/paraphrases/${encodeURIComponent(id)}`, { signal: controller.signal });
        if (!active) return;
        setJob(data); setLoadingJob(false);
        if (first) { setText(data.input.text); setTerms(data.input.protected_terms.join(", ")); setAlternatives(data.input.alternatives); first = false; }
        if (pending(data)) timer = setTimeout(load, 1500);
        else setRevision((value) => value + 1);
      } catch (failure) {
        if (active && failure.name !== "AbortError") { setLoadingJob(false); setError(failure.message); }
      }
    }
    load();
    return () => { active = false; controller.abort(); clearTimeout(timer); };
  }, [id, user.id, jobRevision]);

  async function submit(event) {
    event.preventDefault(); setError(""); setNotice("");
    if (words < 3 || words > (config?.max_words || 80)) { setError("Enter between 3 and 80 words of Urdu text."); return; }
    setPosting(true);
    try {
      const data = await api("/api/paraphrases", { method: "POST", json: {
        text, alternatives, protected_terms: terms.split(/[,،]/u).map((value) => value.trim()).filter(Boolean),
      } });
      setParams({ job: data.id }); setRevision((value) => value + 1);
    } catch (failure) { setError(failure.message); }
    finally { setPosting(false); }
  }

  async function copy(choice) {
    setSelected(choice.id); setNotice("");
    try { await navigator.clipboard.writeText(choice.text); setNotice("Copied the selected wording."); }
    catch { setNotice("Select and copy the wording manually from the selection box below."); }
  }

  async function remove(jobId) {
    setError("");
    try {
      await api(`/api/paraphrases/${encodeURIComponent(jobId)}`, { method: "DELETE" });
      if (id === jobId) { setParams({}); setJob(null); }
      setDeleting(null); setRevision((value) => value + 1);
    } catch (failure) { setError(failure.message); }
  }

  const result = job?.result;
  const choice = result?.alternatives.find((value) => value.id === selected);
  return <>
    <PageHeading eyebrow="URDU WRITING TOOLS" title="Say it another way" description="Explore alternative wording while keeping your original meaning in view." />
    {error && <Alert tone="error">{error}<button className="text-link" onClick={() => { setError(""); setRevision((v) => v + 1); setJobRevision((v) => v + 1); }}>Refresh</button></Alert>}
    {notice && <Alert tone="info">{notice}</Alert>}
    {!config && !error && <Spinner label="Opening the writing workspace…" />}
    {config && !config.configured && <Alert tone="info">Local Qwen3 is not connected yet. An administrator needs to complete setup before generating rewrites.</Alert>}
    <div className="rewrite-layout">
      <section className="panel rewrite-editor">
        <div className="panel-heading"><div><h2>Your original text</h2><p>Start with a short Urdu passage. Your original stays unchanged.</p></div><Icon name="Languages" size={26} /></div>
        <form onSubmit={submit}>
          <div className="form-field"><label htmlFor="rewrite-text">Urdu text</label>
            <textarea id="rewrite-text" className="urdu" lang="ur" dir="rtl" rows={7} value={text}
              onChange={(event) => setText(event.target.value)} maxLength={config?.max_chars || 1000} disabled={busy}
              placeholder="یہاں اپنا اردو متن لکھیں یا پیسٹ کریں۔" required aria-describedby="rewrite-limit" />
            <small id="rewrite-limit">{words} / {config?.max_words || 80} words · Up to three sentences</small>
          </div>
          <div className="rewrite-options">
            <div className="form-field"><label htmlFor="rewrite-count">Alternatives</label>
              <select id="rewrite-count" value={alternatives} onChange={(event) => setAlternatives(Number(event.target.value))} disabled={busy}>
                {[1, 2, 3].map((value) => <option key={value} value={value}>{value} {value === 1 ? "alternative" : "alternatives"}</option>)}
              </select>
            </div>
            <div className="form-field"><label htmlFor="rewrite-terms">Keep these words unchanged (optional)</label>
              <input id="rewrite-terms" value={terms} onChange={(event) => setTerms(event.target.value)} disabled={busy} maxLength={320} placeholder="پاکستان، لاہور" />
              <small>Up to eight names or terms, separated by commas.</small>
            </div>
          </div>
          <p className="rewrite-disclosure"><Icon name="Globe" size={16} /> Clicking Generate processes your text and up to two short reference excerpts locally with Qwen3. No document text is sent to a hosted AI provider. Results are saved privately in your account.</p>
          <div className="button-row"><button className="button" type="submit" disabled={!config?.configured || busy || words < 3 || words > 80}>
            <Icon name="Sparkles" size={18} />{busy ? "Working on your wording…" : "Generate alternatives"}</button>
            <span className="hint">Local model · Up to {config?.requests_per_hour || 300} requests per hour</span></div>
        </form>
      </section>
      <aside className="panel rewrite-history"><h2>Recent rewrites</h2><p className="hint">Only you can open these drafts.</p>
        {!history.length && <div className="empty-state"><Icon name="TextQuote" /><p>Your rewrites will appear here.</p></div>}
        {history.map((item) => <div className="rewrite-history-row" key={item.id}>
          <button className="rewrite-history-open" onClick={() => { setError(""); setParams({ job: item.id }); }}>
            <span lang="ur" dir="rtl">{item.input.text.slice(0, 90)}</span>
            <small>{new Date(item.created_at).toLocaleString()} · {item.status.replaceAll("_", " ")}</small>
          </button>
          {!pending(item) && <button className="icon-button" aria-label="Delete saved rewrite" onClick={() => setDeleting(item.id)}><Icon name="Trash2" size={16} /></button>}
          {deleting === item.id && <div className="rewrite-delete" role="group" aria-label="Confirm rewrite deletion"><span>Delete this saved text and its alternatives?</span>
            <button className="button small danger" onClick={() => remove(item.id)}>Delete rewrite</button><button className="button small secondary" onClick={() => setDeleting(null)}>Keep it</button></div>}
        </div>)}
      </aside>
    </div>
    {(posting || pending(job)) && <section className="panel rewrite-progress" role="status"><Icon name="Sparkles" size={25} /><h2>{job?.status === "queued" ? "Your rewrite is in the queue" : "Retrieving context and exploring alternatives"}</h2><p>You can leave this page and open the result from Recent rewrites later.</p></section>}
    {loadingJob && <Spinner label="Opening your saved rewrite…" />}
    {job?.status === "failed" && <Alert tone="error">{job.error || "Generation could not finish. Please retry."}</Alert>}
    {result && <section className="rewrite-results" aria-label="Paraphrasing results">
      <div className="panel rewrite-original"><h2>Original used for this rewrite</h2><p className="urdu" lang="ur" dir="rtl">{result.original_text}</p>
        <p className="hint">{result.provider} · {result.retrieval.vector_count?.toLocaleString()} reference embeddings searched · Review names, meaning and facts before use.</p></div>
      <div className="rewrite-alternatives">{result.alternatives.map((alternative) => <article key={alternative.id} className={`panel rewrite-choice ${selected === alternative.id ? "selected" : ""}`}>
        <header><h2>Alternative {alternative.id}</h2><Badge status={alternative.status === "checks_passed" ? "completed" : "queued"}>{alternative.status === "checks_passed" ? "Automated checks passed" : "Review suggested"}</Badge></header>
        <p className="urdu" lang="ur" dir="rtl">{alternative.text}</p>
        {alternative.warnings.map((warning, index) => <p className="rewrite-warning" key={index}><Icon name="CircleAlert" size={16} />{warning}</p>)}
        {alternative.reference_matches.map((reference, index) => { const href = safeSourceURL(reference.source_url); return href ? <a key={index} href={href} target="_blank" rel="noopener noreferrer">Review reference source</a> : <span key={index} className="hint">Reference link unavailable</span>; })}
        <div className="button-row"><button className="button secondary small" aria-pressed={selected === alternative.id} aria-label={`Select alternative ${alternative.id}`} onClick={() => setSelected(alternative.id)}>Select</button><button className="button small" onClick={() => copy(alternative)}>Copy alternative {alternative.id}</button></div>
      </article>)}</div>
      {choice && <section className="panel rewrite-selection"><label htmlFor="selected-rewrite">Your selected wording</label><textarea id="selected-rewrite" className="urdu" lang="ur" dir="rtl" rows={4} readOnly value={choice.text} /><p className="hint">Your original text has been retained above for comparison.</p></section>}
      <details className="panel rewrite-context"><summary>Reference context used ({result.reference_context.length})</summary>
        {!result.reference_context.length && <p>No relevant reference passages met the retrieval threshold. Generation used your original text without additional corpus excerpts.</p>}
        {result.reference_context.map((reference, index) => { const href = safeSourceURL(reference.source_url); return <div key={index}><p className="urdu" lang="ur" dir="rtl">{reference.text}</p>{href ? <a href={href} target="_blank" rel="noopener noreferrer">Open reference source</a> : <span className="hint">Reference link unavailable</span>}</div>; })}
      </details>
    </section>}
  </>;
}
