/* Asloob workspace. All records and analysis results come from the local API. */
'use strict';
const state = {health:null, reports:[], report:null, billing:null, file:null, busy:false, filter:'all', query:'', status:'all'};
const site = window.AsloobSite;
const app = document.getElementById('app');
let pollTimer, routeVersion=0, healthBusy=false;
const escapeHTML = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const number = value => Number(value || 0).toLocaleString();
const percent = value => `${Number(Number(value || 0).toFixed(2))}%`;
const exactSimilarity = summary => summary.exact_plagiarism_percentage ?? (summary.total_words > 0 ? Number(summary.exact_words || 0) / summary.total_words * 100 : 0);
const date = value => new Date(value).toLocaleString(undefined,{month:'short',day:'numeric',hour:'2-digit',minute:'2-digit'});
const safeURL = value => {try {const u=new URL(value);return ['http:','https:'].includes(u.protocol)?u.href:'';}catch{return '';}};
const route = () => {const [path,query='']=location.hash.slice(1).split('?');const parts=path.split('/').filter(Boolean);parts.params=new URLSearchParams(query);return parts;};
const badge = status => `<span class="badge ${escapeHTML(status)}">${escapeHTML(({completed:'Completed',failed:'Needs attention',running:'Analyzing',queued:'Queued'})[status] || status)}</span>`;

async function api(path, options={}) {
  return site.request(path,options);
}
function notify(text) {
  const toast=document.getElementById('toast');toast.textContent=text;toast.hidden=false;
  setTimeout(()=>toast.hidden=true,4500);
}
function title(name,sub,action='') {return `<div class="page-heading"><div><h1>${name}</h1><p class="subtitle">${sub}</p></div>${action}</div>`;}
function newButton(){return '<a class="button" href="#checker"><span aria-hidden="true">＋</span> New analysis</a>';}
function empty(message='Your first report starts here.', sub='Upload an Urdu document to build your originality history.'){
  return `<div class="empty"><div class="empty-icon" aria-hidden="true">▤</div><h3>${message}</h3><p>${sub}</p><a class="button small" href="#checker">Check a document</a></div>`;
}
async function refreshHealth() {
  if(!site.user?.email_verified)return;
  if(healthBusy)return;
  healthBusy=true;
  try {
    state.health=await api('/api/health',{signal:AbortSignal.timeout(20000)});
    if(!('exact_database' in state.health))throw Error('Backend unavailable');
  } catch {state.health={ok:false,offline:true};}
  finally {healthBusy=false;}
  const h=state.health;
  document.getElementById('health-dot').className=`status-dot ${h.offline?'offline':h.ok?'':'pending'}`;
  document.getElementById('health-label').textContent=h.offline?'Backend offline':h.ok?'All systems operational':'Setup needs attention';
}
async function refreshReports(){const owner=site.user?.id,data=await api('/api/reports');if(owner!==site.user?.id)return;state.reports=data.reports;document.getElementById('report-count').textContent=data.reports.length;}
async function refreshBilling(){const owner=site.user?.id,data=await api('/api/billing');if(owner===site.user?.id)state.billing=data;}
function usageCard(){
  const b=state.billing;if(!b)return '';
  return `<section class="panel usage-panel"><div><div class="section-label">${escapeHTML(b.plan.name)} plan</div><h3>${number(b.usage.used)} of ${number(b.usage.limit)} monthly analyses used</h3><p>${number(b.usage.remaining)} remaining · Renews ${escapeHTML(new Date(b.usage.period_end).toLocaleDateString())}</p></div><a class="button secondary small" href="#billing">Manage plan</a></section>`;
}
async function removeReport(id){
  if(!window.confirm('Delete this saved report? This cannot be undone.'))return;
  try{await api('/api/reports/'+encodeURIComponent(id),{method:'DELETE'});await refreshReports();notify('Report deleted.');if(route()[0]==='dashboard')dashboard();else filteredReports();}
  catch(error){notify(error.message);}
}
function reportTable(items){
  if(!items.length)return empty();
  return `<div class="table-scroll"><table><thead><tr><th>Document</th><th>Similarity (exact)</th><th>Semantic (separate)</th><th>Status</th><th><span class="muted">Report</span></th></tr></thead><tbody>${items.map(r=>`<tr><td><div class="doc-cell"><div class="file-icon" aria-hidden="true">PDF</div><div><div class="file-title" title="${escapeHTML(r.file_name)}">${escapeHTML(r.file_name)}</div><div class="file-date">${escapeHTML(date(r.created_at))}</div></div></div></td><td>${r.summary?`<strong>${percent(exactSimilarity(r.summary))}</strong>`:'—'}</td><td>${r.summary?percent(r.summary.semantic_plagiarism_percentage):'—'}</td><td>${badge(r.status)}</td><td><a class="text-link" href="#report/${encodeURIComponent(r.id)}">${r.status==='completed'?'View report':'View status'}</a>${['completed','failed'].includes(r.status)?` <button class="text-link report-delete" data-delete-report="${escapeHTML(r.id)}" aria-label="Delete ${escapeHTML(r.file_name)}">Delete</button>`:''}</td></tr>`).join('')}</tbody></table></div>`;
}
function dashboard(){
  const completed=state.reports.filter(r=>r.status==='completed');
  const avg=completed.length?completed.reduce((s,r)=>s+Number(exactSimilarity(r.summary)),0)/completed.length:null;
  const sentences=completed.reduce((s,r)=>s+Number(r.summary.total_sentences||0),0);
  const pending=state.reports.filter(r=>['running','queued'].includes(r.status)).length;
  app.innerHTML=title(`Welcome, ${escapeHTML(site.user?.name || 'writer')}.`,'Your private documents, insights, and originality reports in one place.',newButton())+usageCard()+`
  <section class="hero-panel"><div class="hero-content"><div class="eyebrow">Every word has a story</div><h2>Make sure yours<br>is originally yours.</h2><p>Look beyond matching words. Discover exact copies and similar meanings across the Urdu reference collection.</p><a class="button" href="#checker">Check a document</a></div><div class="hero-art" aria-hidden="true"><div class="paper-art"><div class="urdu-art" lang="ur">آپ کے الفاظ</div><div class="paper-line"></div><div class="paper-line short"></div><div class="paper-line"></div><div class="paper-line short"></div></div><div class="verified">✓ &nbsp; A clearer view of originality<span>Built around the Urdu language</span></div></div></section>
  <div class="metrics">${[['Documents analyzed',number(completed.length),'Completed in this workspace','▤'],['Average exact similarity',avg===null?'—':percent(avg),'Across completed reports','◔'],['Sentences reviewed',number(sentences),'Exact + semantic analysis','≡'],['In progress',number(pending),'Queued or currently analyzing','◷']].map(([label,value,sub,icon])=>`<div class="metric"><div class="metric-top">${label}<span class="metric-icon" aria-hidden="true">${icon}</span></div><div class="metric-value">${value}</div><div class="metric-sub">${sub}</div></div>`).join('')}</div>
  <div class="columns"><section class="panel"><div class="panel-head"><h2>Recent documents</h2><a class="text-link" href="#reports">View all reports</a></div>${reportTable(state.reports.slice(0,5))}</section><aside class="side-panels"><section class="panel"><h2>A deeper kind of check</h2><div class="insight"><h3><span aria-hidden="true">≡</span>Exact matching</h3><p>Find text copied word for word.</p></div><div class="insight"><h3><span aria-hidden="true">✧</span>Semantic understanding</h3><p>Discover similar ideas in different words.</p></div><div class="insight"><h3><span aria-hidden="true">✓</span>Sources you can review</h3><p>Compare passages and follow available links.</p></div></section><section class="panel tinted"><div class="section-label">A note on similarity</div><h3 style="margin-top:12px">Context makes the difference.</h3><p>Quotations and shared expressions can match too. Use your report as evidence for a thoughtful review.</p></section></aside></div>`;
}
function availability(){
  if(!state.health)return '';
  if(state.health.ok)return `<div class="alert success">Ready to analyze. Exact search: <strong>${number(state.health.exact_database.points)} reference sentences</strong>. Semantic search: <strong>${number(state.health.semantic_database.vector_count)} reference embeddings</strong>.</div>`;
  return `<div class="alert">${state.health.offline?'The analysis server is offline.':'The analysis service needs attention before documents can be checked.'} <a href="#system">See service details</a>.</div>`;
}
function checker(){
  app.innerHTML=title('New analysis','A closer look at your Urdu writing.')+usageCard()+`<div class="checker-columns"><section class="panel"><div class="panel-head"><div><h2>Upload your document</h2><span class="subtitle">Start with a text-based Urdu PDF.</span></div><span class="badge completed">Exact + Semantic</span></div>${availability()}<label class="dropzone" id="dropzone"><span class="upload-symbol" aria-hidden="true">⇧</span><strong>Drop your PDF here or <span>browse files</span></strong><p>PDF documents only · Maximum 25 MB</p><input id="document-file" type="file" accept=".pdf,application/pdf" aria-label="Choose an Urdu PDF" ${state.busy?'disabled':''}></label><div class="selection"><span id="selected-file" role="status">${state.file?escapeHTML(state.file.name)+' · '+(state.file.size/1048576).toFixed(2)+' MB':'No document selected'}</span><button class="button secondary small" id="remove-file" ${!state.file||state.busy?'hidden':''}>Remove</button></div><div id="upload-error" role="alert"></div><button class="button full" id="analyze-button" ${!state.file||state.busy||!state.health?.ok||state.billing?.usage.remaining===0?'disabled':''}>${state.busy?'Uploading document…':'Analyze document'}</button><p class="microcopy">PDF uploads are removed after analysis. Saved reports are private to your account.</p></section><aside><section class="panel"><h2>What happens next</h2>${[['1','We read your document','Urdu sentences are extracted and normalized.'],['2','We look for matches','Exact matches first, then meaning-based similarities.'],['3','You explore the evidence','Review sentence comparisons, sources, and your report.']].map(([n,t,d])=>`<div class="status-step"><span class="step-mark">${n}</span><div><h3>${t}</h3><p>${d}</p></div></div>`).join('')}</section><section class="panel tinted"><h3>For the best results</h3><p>Use a PDF with selectable Urdu text. Scanned images need OCR before uploading. Very short or mixed-language passages may be excluded.</p></section></aside></div>`;
  const input=document.getElementById('document-file');
  const select=file=>{
    const error=document.getElementById('upload-error');
    if(!file)return;
    if(!/\.pdf$/i.test(file.name)||file.size===0||file.size>25*1048576){state.file=null;checker();document.getElementById('upload-error').innerHTML='<div class="alert error">Choose a non-empty PDF no larger than 25 MB.</div>';return;}
    state.file=file;checker();
  };
  input.addEventListener('change',()=>select(input.files[0]));
  const zone=document.getElementById('dropzone');
  ['dragenter','dragover'].forEach(e=>zone.addEventListener(e,event=>{event.preventDefault();zone.classList.add('dragging');}));
  ['drop','dragleave'].forEach(e=>zone.addEventListener(e,()=>zone.classList.remove('dragging')));
  zone.addEventListener('drop',e=>{e.preventDefault();if(!state.busy)select(e.dataTransfer.files[0]);});
  document.getElementById('remove-file').onclick=()=>{state.file=null;checker();};
  document.getElementById('analyze-button').onclick=submit;
}
async function submit(){
  if(!state.file||state.busy||state.billing?.usage.remaining===0)return;
  state.busy=true;checker();
  try{
    const data=new FormData();data.append('file',state.file);
    const job=await api('/api/analyses',{method:'POST',body:data});
    state.file=null;await refreshBilling();location.hash=`report/${job.id}`;
  }catch(error){const box=document.getElementById('upload-error');if(box)box.innerHTML=`<div class="alert error">${escapeHTML(error.message)}</div>`;notify(error.message);}
  finally{state.busy=false;const button=document.getElementById('analyze-button');if(button){button.disabled=!state.file||!state.health?.ok||state.billing?.usage.remaining===0;button.textContent='Analyze document';document.getElementById('document-file').disabled=false;document.getElementById('remove-file').hidden=!state.file;}}
}
function reports(){
  app.innerHTML=title('My reports','Your private analysis history, saved to your account.',newButton())+`<section class="panel"><div class="toolbar"><input class="search" id="report-search" type="search" placeholder="Search documents…" aria-label="Search documents" value="${escapeHTML(state.query)}"><select id="report-status" aria-label="Filter reports by status"><option value="all">All statuses</option><option value="completed">Completed</option><option value="running">In progress</option><option value="failed">Needs attention</option></select></div><div id="report-list"></div></section>`;
  document.getElementById('report-status').value=state.status;
  document.getElementById('report-search').oninput=e=>{state.query=e.target.value;filteredReports();};
  document.getElementById('report-status').onchange=e=>{state.status=e.target.value;filteredReports();};
  filteredReports();
}
function filteredReports(){
  const items=state.reports.filter(r=>r.file_name.toLowerCase().includes(state.query.toLowerCase())&&(state.status==='all'||(state.status==='running'?['running','queued'].includes(r.status):r.status===state.status)));
  document.getElementById('report-list').innerHTML=items.length?reportTable(items):state.reports.length?'<div class="empty">No documents match these filters.</div>':empty();
}
function downloadReport(){
  const report=state.report;if(!report?.report)return;
  const blob=new Blob([JSON.stringify(report.report,null,2)],{type:'application/json'});
  const url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download=`asloob-${report.id}.json`;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
function reportCoverage(report){
  if(report.exact_database_points == null)return '<div class="alert info">Reference coverage was not recorded for this older report. Run a new analysis to use the currently connected collection.</div>';
  return `<div class="alert info"><strong>Reference coverage for this analysis</strong><br>Exact search: ${number(report.exact_database_points)} sentences in ${escapeHTML(report.exact_database_collection || 'the configured collection')}. Semantic search: ${number(report.semantic_database_vectors)} embeddings.</div>`;
}
function detail(job){
  state.report=job;
  if(['queued','running'].includes(job.status)){
    app.innerHTML=title('Analysis in progress',escapeHTML(job.file_name),'<a class="button secondary" href="#reports">All reports</a>')+`<section class="panel loading-card"><div class="spinner" aria-hidden="true"></div><h2>${job.status==='queued'?'Your document is in the queue.':'Looking beyond the words.'}</h2><p>We are comparing exact text and semantic meaning.<br>You can visit other screens; your report will be saved here.</p><div role="status">${badge(job.status)}</div></section>`;return;
  }
  if(job.status==='failed'){
    app.innerHTML=title('This document needs attention',escapeHTML(job.file_name))+`<section class="panel screen-error"><h2>We couldn’t complete the analysis.</h2><div class="alert error">${escapeHTML(job.error||'An unexpected error occurred.')}</div><p class="subtitle">Check the service status or upload another text-based Urdu PDF.</p><div style="display:flex;gap:12px;margin-top:22px"><a class="button" href="#checker">Try another document</a><a class="button secondary" href="#system">System status</a></div></section>`;return;
  }
  const s=job.report.summary;
  app.innerHTML=title('Originality report',escapeHTML(job.file_name)+' · '+escapeHTML(date(job.created_at)),'<button class="button secondary" id="download-report">Download JSON</button>')+`<section class="panel"><div class="report-summary"><div class="score-ring" style="--score:${Math.min(100,Math.max(0,Number(exactSimilarity(s))||0))}"><div><strong>${percent(exactSimilarity(s))}</strong><small>Similarity (exact only)</small></div></div><div><h2>Your document, with more context.</h2><p class="subtitle" style="font-size:13px;margin-bottom:20px">Main similarity counts exact-matched words only. Semantic matches are a separate signal.</p><div class="report-bars">${[['Exact matches',s.exact_plagiarism_percentage,'exact'],['Semantic score (separate)',s.semantic_plagiarism_percentage,'semantic'],['Unmatched by either check',s.original_percentage,'']].map(([t,p,c])=>`<div><div class="bar-label"><span>${t}</span><strong>${percent(p)}</strong></div><div class="bar-track"><div class="bar-fill ${c}" style="width:${Math.min(100,Math.max(0,Number(p)||0))}%"></div></div></div>`).join('')}</div></div></div><div class="report-stats">${[['Sentences checked',s.total_sentences],['Exact matches',s.exact_sentences],['Semantic matches',s.semantic_sentences],['Unmatched sentences',s.original_sentences]].map(([t,v])=>`<div><strong>${number(v)}</strong><span>${t}</span></div>`).join('')}</div></section><div class="alert info">Similarity is a signal for review. Quotations, common phrases, and properly cited text may match too. Semantic score is the share of checked words in semantic matches; it is not added to similarity. Semantic threshold: ${percent(s.semantic_threshold_percentage)}.</div>${reportCoverage(job.report)}<div class="filter-tabs" role="group" aria-label="Filter sentence matches">${[['all','All matches'],['exact','Exact'],['semantic','Semantic'],['original','Unmatched']].map(([k,t])=>`<button class="tab ${state.filter===k?'active':''}" data-filter="${k}" aria-pressed="${state.filter===k}">${t}</button>`).join('')}</div><div id="sentence-matches"></div>`;
  document.getElementById('download-report').onclick=downloadReport;
  app.querySelectorAll('[data-filter]').forEach(b=>b.onclick=()=>{state.filter=b.dataset.filter;detail(job);});
  matchList();
}
function matchList(){
  const r=state.report.report;
  const groups=[['exact',r.exact_matches||[]],['semantic',r.semantic_matches||[]],['original',r.original||[]]];
  const items=groups.filter(([k])=>state.filter==='all'?k!=='original':k===state.filter).flatMap(([type,items])=>items.map(item=>({type,...item})));
  document.getElementById('sentence-matches').innerHTML=items.length?items.map(m=>`<article class="match-card"><div class="match-meta"><span class="badge ${m.type==='original'?'completed':m.type}">${m.type==='original'?'Unmatched':m.type==='exact'?'Exact match':'Semantic match'}</span><span>Page ${escapeHTML(m.page_number)}${m.similarity_percentage!=null?' · '+percent(m.similarity_percentage)+' similarity':''}</span></div><div class="urdu" lang="ur">${escapeHTML(m.uploaded_sentence)}</div>${m.type!=='original'?`<div class="corpus-text"><small>Reference passage</small><div class="urdu" lang="ur">${escapeHTML(m.matched_text)}</div></div><div class="source">${(m.sources||[]).length?(m.sources||[]).map(source=>{const url=safeURL(source.url);return url?`<a href="${escapeHTML(url)}" target="_blank" rel="noopener noreferrer">${escapeHTML(url)}</a>`:'Source link unavailable';}).join('<br>'):'Source link unavailable'}</div>`:''}</article>`).join(''):'<section class="panel empty">No sentences in this category.</section>';
}
function system(){
  const h=state.health||{},exact=h.exact_database||{},semantic=h.semantic_database||{};
  app.innerHTML=title('System status','Live diagnostics for your local originality workspace.','<button class="button secondary" id="refresh-system">Refresh status</button>')+`<div class="service-grid"><div class="service-card">${badge(h.offline?'failed':'completed')}<h3>Application server</h3><p>${h.offline?'Cannot reach the Python application.':'Connected to the Asloob API.'}</p><div class="service-value">${h.offline?'Offline':'Online'}</div><p>Serves analysis jobs and saved reports.</p></div><div class="service-card">${badge(exact.ok?'completed':'failed')}<h3>Qdrant exact reference collection</h3><p>${exact.ok?'Reference collection connected.':'Connection or collection needs attention.'}</p><div class="service-value">${number(exact.points)}</div><p>Indexed reference records</p><p style="margin-top:10px">Collection: ${escapeHTML(exact.collection||'asloob_exact_full')}</p></div><div class="service-card">${badge(semantic.ok?'completed':'failed')}<h3>Semantic reference index</h3><p>${semantic.ok?'All required index files are present.':'One or more required files are missing.'}</p><div class="service-value">${number(semantic.vector_count)}</div><p>Semantic reference embeddings (separate index)</p><p style="margin-top:10px">${semantic.metadata_ready?'✓':'○'} Metadata &nbsp; ${semantic.threshold_ready?'✓':'○'} Threshold</p></div></div>
  <div class="panel" style="margin-top:24px"><div class="panel-head"><h2>${h.ok?'Your workspace is connected.':'Connection checklist'}</h2><span class="section-label">Docker + FastAPI + Qdrant</span></div>${h.ok?'<div class="alert success">Analysis services are ready. You can upload a document from New analysis.</div>':'<div class="alert">Service availability comes from live checks. Review the details below before starting an analysis.</div>'}<ol class="setup-list"><li><strong>Start the application container.</strong> The application connects to the configured Qdrant URL on the Docker network.</li><li><strong>Keep the reference collection available.</strong> The full asloob_exact_full collection is mounted from the existing database volume. No sample fallback is used.</li><li><strong>Provide the semantic files and model.</strong> The semantic index is separate from the full Qdrant exact collection. Its reference count is shown above.</li></ol><details><summary>Connection details</summary><p class="technical">${escapeHTML(exact.message||'No database response received.')}</p><pre class="code">docker compose up -d --build app</pre><p class="technical">Semantic files: semantic_vectors_100k.npy · semantic_sample_100k.jsonl · semantic_threshold.json</p></details></div>`;
  document.getElementById('refresh-system').onclick=async()=>{const b=document.getElementById('refresh-system');b.disabled=true;b.textContent='Checking…';await refreshHealth();if(route()[0]==='system')system();};
}
const publicPages = new Set(['home','features','pricing','login','signup','verify-email','forgot-password','reset-password','help']);
const accountPages = new Set(['account','billing','checkout']);
async function renderRoute(){
  const version=++routeVersion;clearTimeout(pollTimer);
  const parts=route(),[page=site.user?'dashboard':'home',id]=parts;
  const name=({home:'Home',features:'How it works',pricing:'Plans & pricing',login:'Log in',signup:'Create an account','verify-email':'Verify your email','forgot-password':'Reset your password','reset-password':'Choose a password',help:'Help',dashboard:'Overview',checker:'New analysis',reports:'My reports',report:'Originality report',system:'System status',account:'My account',billing:'Plan & usage',checkout:'Plan request'})[page];
  if(!name){location.hash=site.user?'dashboard':'home';return;}
  const isPublic=publicPages.has(page);
  if(!isPublic&&!site.user){location.hash='login?next='+encodeURIComponent(location.hash.slice(1)||'dashboard');return;}
  if(!isPublic&&page!=='account'&&!site.user.email_verified){location.hash='verify-email';return;}
  document.body.classList.toggle('public-route',isPublic);
  document.getElementById('page-label').textContent=name;
  document.title=`${name} ? Asloob`;
  document.querySelectorAll('[data-nav]').forEach(n=>{const active=n.dataset.nav===(page==='report'?'reports':page);n.classList.toggle('active',active);if(active)n.setAttribute('aria-current','page');else n.removeAttribute('aria-current');});
  app.classList.remove('fade-in');void app.offsetWidth;app.classList.add('fade-in');
  try{
    if(isPublic||accountPages.has(page)){await site.render(page,parts.params);return;}
    if(page==='system'){await refreshHealth();if(version===routeVersion)system();return;}
    if(page==='checker'){await Promise.all([refreshBilling(),state.health?Promise.resolve():refreshHealth()]);if(version===routeVersion)checker();return;}
    if(page==='report'){
      const job=await api('/api/reports/'+encodeURIComponent(id||''));if(version!==routeVersion)return;detail(job);
      if(['queued','running'].includes(job.status))pollTimer=setTimeout(renderRoute,2500);
      return;
    }
    await Promise.all([refreshReports(),refreshBilling()]);if(version!==routeVersion)return;
    if(page==='dashboard')dashboard();else reports();
    if(state.reports.some(r=>['running','queued'].includes(r.status)))pollTimer=setTimeout(renderRoute,5000);
  }catch(error){
    if(version!==routeVersion)return;
    if(error.status===401){site.user=null;location.hash='login';return;}
    if(error.status===403&&site.user&&!site.user.email_verified){location.hash='verify-email';return;}
    if(version===routeVersion)app.innerHTML=title(name,'')+`<section class="panel screen-error"><h2>This page could not load.</h2><div class="alert error">${escapeHTML(error.message)}</div><a class="button secondary" style="margin-top:18px" href="#help">Open help</a></section>`;
  }
}
app.addEventListener('click',event=>{const button=event.target.closest('[data-delete-report]');if(button)removeReport(button.dataset.deleteReport);});
window.addEventListener('hashchange',()=>{state.filter='all';renderRoute();});
site.onSessionChange=()=>{
  Object.assign(state,{health:null,reports:[],report:null,billing:null,file:null,query:'',status:'all'});
  document.getElementById('report-count').textContent='0';
  clearTimeout(pollTimer);
  if(site.user?.email_verified)refreshHealth();
};
(async()=>{
  try{await site.bootstrap();await renderRoute();if(site.user?.email_verified)refreshHealth();}
  catch(error){app.innerHTML=`<section class="panel screen-error"><h1>Unable to connect</h1><p>${escapeHTML(error.message)}</p><button class="button" id="retry-connection">Try again</button></section>`;document.getElementById('retry-connection').onclick=()=>location.reload();}
})();
setInterval(async()=>{if(!site.user?.email_verified)return;await refreshHealth();const page=route()[0];if(page==='system')system();if(page==='checker'&&!state.busy)checker();},30000);
