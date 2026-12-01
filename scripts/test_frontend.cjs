const fs = require('fs');
const vm = require('vm');
const assert = require('assert/strict');
const html = fs.readFileSync('web/combined.html', 'utf8');
const elements = new Map();
for (const [, id] of html.matchAll(/\bid="([^"]+)"/g)) {
  elements.set(id, {textContent:'', innerHTML:'', style:{}, files:[], disabled:false, handlers:{}, classList:{add(){},remove(){}}, addEventListener(event, fn){this.handlers[event]=fn}, setAttribute(){},removeAttribute(){},scrollIntoView(){},insertAdjacentHTML(_, s){this.innerHTML+=s}});
}
let report;
const context = vm.createContext({document:{getElementById:id=>{assert(elements.has(id),id);return elements.get(id)}},URL,console,FormData:class{append(){}},fetch:async path=>({ok:path!='/api/health',json:async()=>path==='/api/health'?{ok:false}:report})});
const script=html.match(/<script>([\s\S]*?)<\/script>/)[1];
new vm.Script(script).runInContext(context);
const run=code=>vm.runInContext(code,context);
(async()=>{
  const input=elements.get('pdfFile'), button=elements.get('checkButton');
  for(const file of [{name:'bad.txt',size:10},{name:'big.pdf',size:26*1024*1024},{name:'empty.pdf',size:0}]){
    input.files=[file];input.handlers.change();assert(button.disabled);assert.equal(elements.get('error').style.display,'block');
  }
  input.files=[{name:'Urdu.pdf',size:1024}];input.handlers.change();assert.equal(button.disabled,false);
  assert.equal(run("webUrl('javascript:alert(1)')"),'');
  assert.equal(run("webUrl('https://example.com')"),'https://example.com/');
  assert(!run("renderSources([{url:'javascript:alert(1)'}])").includes('href='));
  report={mode:'exact_plus_semantic',summary:{overall_plagiarism_percentage:30,exact_plagiarism_percentage:20,semantic_plagiarism_percentage:10,original_percentage:70,total_sentences:10,exact_sentences:2,semantic_sentences:1,original_sentences:7,semantic_threshold_percentage:85},exact_matches:[{page_number:1,uploaded_sentence:'<script>alert(1)</script>',matched_text:'Example',sources:[{url:'https://example.com'}]}],semantic_matches:[],original:[]};
  await button.handlers.click();
  assert.equal(elements.get('overallScore').textContent,'20%');assert.equal(elements.get('semanticScore').textContent,'10%');assert.equal(elements.get('results').style.display,'block');assert.equal(input.disabled,false);assert.equal(button.disabled,false);
  assert(elements.get('exactMatches').innerHTML.includes('&lt;script&gt;'));
  report={mode:'exact_only'};await button.handlers.click();assert.equal(elements.get('error').style.display,'block');assert.equal(elements.get('results').style.display,'none');assert.equal(button.disabled,false);
  console.log('PASS: upload validation, unsafe URL handling, report rendering, escaped document text, incorrect API mode rejection, and loading recovery.');
})().catch(error=>{console.error(error);process.exitCode=1});
