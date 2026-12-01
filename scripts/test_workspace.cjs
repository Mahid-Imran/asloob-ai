// Test screen rendering and API-dependent workflows without a browser dependency.
const fs=require('fs'),vm=require('vm'),assert=require('assert/strict');
const elements=new Map();
function element(id){if(!elements.has(id))elements.set(id,{innerHTML:'',textContent:'',disabled:false,hidden:false,value:'',files:[],className:'',classList:{add(){},remove(){},toggle(){}},setAttribute(){},removeAttribute(){},addEventListener(type,fn){this[type]=fn},querySelectorAll(){return []},click(){}});return elements.get(id);}
const job={id:'one',file_name:'Urdu.pdf',status:'completed',created_at:'2026-12-01T10:00:00Z',summary:{total_sentences:3,exact_sentences:1,semantic_sentences:1,original_sentences:1,overall_plagiarism_percentage:66.7,exact_plagiarism_percentage:33.3,semantic_plagiarism_percentage:33.4,original_percentage:33.3,semantic_threshold_percentage:83}};
const report={...job,report:{summary:job.summary,exact_database_collection:'asloob_exact_full',exact_database_points:45579828,semantic_database_vectors:100000,exact_matches:[{page_number:1,uploaded_sentence:'<script>bad</script>',matched_text:'Example',sources:[{url:'javascript:alert(1)'}]}],semantic_matches:[],original:[]}};
let offline=false,posted=false;
const context=vm.createContext({document:{getElementById:element,querySelectorAll:()=>[],createElement:()=>element('download')},location:{hash:'#dashboard'},window:{addEventListener(){}},fetch:async(path,options)=>{
  if(offline)throw Error('Offline');
  if(path==='/api/analyses'){assert.equal(options.method,'POST');posted=true;return {ok:true,json:async()=>({id:'two',status:'queued'})};}
  return {ok:true,json:async()=>path==='/api/health'?{ok:true,exact_database:{ok:true,points:45579828},semantic_database:{ok:true,vector_count:100000}}:path==='/api/reports'?{reports:[job]}:report};
},console,URL,Blob,FormData:class{append(){}},AbortSignal,setTimeout:()=>0,clearTimeout(){},setInterval(){}});
vm.runInContext(fs.readFileSync('web/workspace.js','utf8'),context);
const run=source=>vm.runInContext(source,context);
(async()=>{
  await run('refreshReports()');await run('refreshHealth()');
  run('dashboard()');assert(element('app').innerHTML.includes('Recent documents'));assert(element('app').innerHTML.includes('Urdu.pdf'));assert(element('app').innerHTML.includes('Average exact similarity'));assert(!element('app').innerHTML.includes('66.7%'));
  run('checker()');assert(element('app').innerHTML.includes('Upload your document'));assert(element('app').innerHTML.includes('45,579,828'));
  run('state.file={name:"a.pdf",size:1024}; submit()');await new Promise(setImmediate);assert(posted);assert.equal(context.location.hash,'report/two');
  run('reports()');run('state.query="missing";filteredReports()');assert(element('report-list').innerHTML.includes('No documents match'));
  run('system()');assert(element('app').innerHTML.includes('Qdrant exact reference collection'));assert(element('app').innerHTML.includes('45,579,828'));
  context.testReport=report;run('detail(testReport)');assert(element('app').innerHTML.includes('Originality report'));assert(element('app').innerHTML.includes('asloob_exact_full'));assert(element('app').innerHTML.includes('45,579,828'));assert(element('sentence-matches').innerHTML.includes('&lt;script&gt;'));assert(!element('sentence-matches').innerHTML.includes('javascript:'));
  assert(element('app').innerHTML.includes('<strong>33.3%</strong><small>Similarity (exact only)</small>'));
  assert(element('app').innerHTML.includes('Semantic score (separate)'));
  assert(element('app').innerHTML.includes('33.4%'));
  assert.equal(run('exactSimilarity({exact_plagiarism_percentage:0,overall_plagiarism_percentage:100})'),0);
  assert.equal(run('percent(30.72)'),'30.72%');
  run('state.filter="original";matchList()');assert(element('sentence-matches').innerHTML.includes('No sentences'));
  offline=true;await run('refreshHealth()');assert.equal(element('health-label').textContent,'Backend offline');
  console.log('PASS: dashboard, upload submission, history search, system status, detailed report, safe document/source rendering, filters, and offline status.');
})().catch(error=>{console.error(error);process.exitCode=1;});
