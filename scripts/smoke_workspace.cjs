// Opt-in integration check against a running app; creates a real saved report.
const fs=require('fs'),assert=require('assert/strict');
const base=process.env.ASLOOB_URL||'http://127.0.0.1:8000';
const sleep=ms=>new Promise(resolve=>setTimeout(resolve,ms));
(async()=>{
  const health=await fetch(base+'/api/health');assert.equal(health.status,200);const coverage=await health.json();assert(coverage.ok);
  assert.equal(coverage.exact_database.collection,process.env.ASLOOB_EXPECT_COLLECTION||'asloob_exact_full');
  if(coverage.exact_database.collection==='asloob_exact_full')assert(coverage.exact_database.points>=45000000,'Expected the full Qdrant corpus');
  for(const path of ['/','/assets/workspace.js','/assets/workspace.css'])assert.equal((await fetch(base+path)).status,200,path);
  const file=process.argv[2]||'test_pdfs/asloob_combined_web_test.pdf';
  const data=new FormData();data.append('file',new Blob([fs.readFileSync(file)],{type:'application/pdf'}),file.split(/[\\/]/).pop());
  const response=await fetch(base+'/api/analyses',{method:'POST',body:data});
  const created=await response.json();assert.equal(response.status,202,JSON.stringify(created));console.log('Analysis accepted:',created.id);
  for(let i=0;i<180;i++){
    let job;
    try{
      const poll=await fetch(base+'/api/reports/'+created.id);
      if(!poll.ok)throw Error('Report request returned HTTP '+poll.status);
      job=await poll.json();
    }catch(error){
      if(i===179)throw error;
      console.log('Retrying report status after a temporary connection error.');
      await sleep(2000);continue;
    }
    if(i%10===0)console.log('Status:',job.status);
    if(job.status==='failed'){
      if(process.argv.includes('--expect-failure')){assert(job.error);console.log('PASS: invalid/scanned document failure is saved with an actionable error:',job.error);return;}
      throw Error(job.error);
    }
    if(job.status==='completed'){
      assert(!process.argv.includes('--expect-failure'),'Expected this document to be rejected');
      assert(job.report.summary.total_sentences>0);
      assert.equal(job.report.summary.similarity_basis,'exact_matches_only');
      assert.equal(job.report.summary.overall_plagiarism_percentage,job.report.summary.exact_plagiarism_percentage);
      assert.equal(job.report.exact_database_collection,coverage.exact_database.collection);
      assert.equal(job.report.exact_database_points,coverage.exact_database.points);
      const history=await(await fetch(base+'/api/reports')).json();assert(history.reports.some(r=>r.id===created.id));
      console.log('PASS: live health, frontend assets, PDF upload, background analysis, saved report, and report history.');console.log(JSON.stringify(job.report.summary));return;
    }
    await sleep(2000);
  }
  throw Error('Analysis did not complete within six minutes.');
})().catch(error=>{console.error(error);process.exitCode=1;});
