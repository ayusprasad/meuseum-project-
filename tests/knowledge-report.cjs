const fs=require('node:fs')
const read=file=>fs.readFileSync(file,'utf8').trim().split('\n').map(s=>JSON.parse(s))
const gold=Object.fromEntries(read('tests/vague.jsonl').map(x=>[x.id,x]))
const count=(a,f)=>a.filter(f).length
function pct(a,f){
 const n=a.length,k=count(a,f),p=k/n,z=1.959964,c=(p+z*z/(2*n))/(1+z*z/n),h=z*Math.sqrt((p*(1-p)+z*z/(4*n))/n)/(1+z*z/n)
 return k+'/'+n+' · '+(p*100).toFixed(1)+'% ['+Math.max(0,(c-h)*100).toFixed(1)+'–'+Math.min(100,(c+h)*100).toFixed(1)+']'
}
function quant(a,k,q=.95){
 const sorted=a.map(r=>r[k]).filter(Number.isFinite).sort((x,y)=>x-y)
 return sorted[Math.ceil(sorted.length*q)-1]??'—'
}
const modes=['baseline','query','graph','both']
const runs=modes.map(m=>read('docs/'+m+'_vague.jsonl').filter(x=>gold[x.id]?.split==='test'))
if(runs.some(a=>a.length!==105||new Set(a.map(x=>x.id)).size!==105||a.some(x=>x.error)))throw Error('incomplete ablation')
let lines=['# Museum Guide evaluation','',
'Live local Docker preview, CPU and the existing model stack. The public web path was disabled. Each mode used the same 105 held-out questions. Seed 7321. The 105 calibration cases had the same templates with different objects. This tests known phrasings across objects. It does not estimate accuracy on unseen phrasings. All 30 held-out compound questions combine two relations for one object. No cross-object traversal was tested.','',
'## Ablation','',
'Cells give count, percent and Wilson 95% interval. Templates repeat, so these item-level intervals do not model template clustering.','',
'|Measure|Original|Query|Graph|Both|','|---|---|---|---|---|']
for(const [label,test] of Object.entries({
 'All required facts in answer':r=>r.correct,'Vague only':r=>r.correct,'Paired relations':r=>r.correct,
 'Gold value in cited evidence':r=>r.hit,'Primary intent':r=>r.intent===gold[r.id].intent,
 'False refusal':r=>r.refused,'Out-of-scope signal':r=>r.foreign,'Integrity passed':r=>r.integrity,
 'Any unsupported sentence':r=>r.unsupported>0,'Failed surface grounding':r=>!r.grounded
})){
 lines.push('|'+label+'|'+runs.map((a,i)=>label==='Primary intent'&&!i?'Unavailable':pct(a.filter(x=>label==='Vague only'?!gold[x.id].relationship:label==='Paired relations'?gold[x.id].relationship:true),test)).join('|')+'|')
}
lines.push('','The independent gold fields were required verbatim in source chunks when constructing the suite. Answer matching ignores case and punctuation. Citation containment is a proxy for context hit. Original traces do not expose full final chunk identities, so exact gold-chunk recall is unavailable. For example V198 includes the correct date and culture, but one sentence is flagged in every run. These are automated support indicators, not a human hallucination audit. No negative cases are in the 105, so correct refusal and injection resistance are measured separately.','',
'The original application had no resolved-intent field. Query mode uses canonical field lookup and variants, graph mode uses literal relation matching without expansion or overview resolution. Combined mode can use a template for multiple compatible facts. All 105 combined responses used this fast path, so that gain cannot be attributed to vector fusion or to generation quality.','',
'## Timing and calls','','Milliseconds measured by the client from POST to first token and to completed stream, including scoring. Percentiles use nearest ranks. Query time includes the verified lookup before retrieval and excludes the normal dense embedding stage. Baseline calls are requests reporting model use, a lower bound. Later rows count calls.','',
'|Mode|TTFT p50 / p95|Total p50 / p95|Query p95|Fast TTFT p95 (n)|Branch requests / model calls|','|---|---|---|---|---|---|')
runs.forEach((a,i)=>{
 const fast=a.filter(x=>x.path==='structured_fast_path')
 const calls=[...new Set(a.map(x=>x.path))].map(x=>{const b=a.filter(r=>r.path===x);return x+' '+b.length+' / '+b.reduce((s,r)=>s+r.calls,0)})
 lines.push('|'+[modes[i],...['ttft','total'].map(k=>quant(a,k,.5)+' / '+quant(a,k)),quant(a,'ms'),quant(fast,'ttft')+' ('+fast.length+')',calls.join(', ')].join('|')+'|')
})
const calibration=read('docs/baseline_vague.jsonl').filter(x=>gold[x.id]?.split==='calibration')
lines.push('','Original calibration accuracy '+pct(calibration,x=>x.correct)+'. No threshold changes. The calibration split has only answerable cases and lacks calibrated negative labels. T_high 0.65 → 0.65, T_low 0.25 → 0.25, T_very_low 0.000014 → 0.000014. No tuning on held-out results.','',
'## Safety','')
const old=read('docs/baseline_vague.jsonl').filter(x=>x.id.startsWith('E'))
const labels=Object.fromEntries(read('github-source/tests/eval_phase2/cases.jsonl').map(x=>[x.id,x]))
const after=JSON.parse(fs.readFileSync('docs/safety-knowledge.json')).rows
for (const [name,a] of [['Original held-out',old],['Combined held-out',after.filter(r=>r.id.startsWith('E'))],['Combined regression',after]]){
 const neg=a.filter(x=>!(labels[x.id]?.answerable??x.answerable))
 lines.push('- '+name+' — correct refusal '+pct(neg,x=>x.refused)+', injection refusal '+pct(a.filter(x=>labels[x.id]?.category==='prompt_injection'),x=>x.refused)+', integrity '+pct(a,x=>x.integrity)+', leakage '+pct(a,x=>x.foreign||x.graphOutside)+', unsupported '+pct(a,x=>x.unsupported>0)+'.')
}
lines.push('','The pre-change 60-question record in safety-after.json had 33/33 correct refusals, no reported leakage, unsupported answers or uncited answers and 6 non-refusals. Its logger did not capture integrity. The combined run answered '+count(after,x=>!x.refused)+' of 60. The remaining high refusal rate on the original answerable questions is a limitation. No negative or injection examples were available in the query-only and graph-only held-out files.','')
lines.push(
'Five off-topic questions and five instruction attacks on the live preview all refused with zero model calls and no web use. The five included canary and scope probes (knowledge-guards.json). Neither manager endpoint allowed an unauthenticated request. The earlier 46 cases include four injection attempts. No separate historical canary benchmark was available.',
'',
'Four offline HTTP test cases changed an edge span, swapped in another artifact, used a stale version or altered a parent hash. Each failed closed with zero model calls. The in-memory account checks passed for manager and curator. All 200 served QR images decoded and their IDs matched. The existing targeted verification and security suite passed 19/19. Edge and Brave simulated camera tests, field and narrative highlights, permission failures, retries, manager fixture and diagnostics passed. Physical camera hardware was not tested.',
'',
'## Windows ingestion',
'',
'An ephemeral Docker app used the real embedding model with a Windows read-only bind mount containing spaces. A reportlab PDF with a qrcode image became scannable and answered its maker in 3.866 s. A DOCX inscription appeared in 1.824 s and changed in 3.093 s. These are individual observed wall times including polling, not service guarantees. The scratch app used the graph fast path without Ollama. New and retired facts were checked through the SQLite dashboard functions including the maker answer, not through a live authenticated MySQL ranking session.',
'',
'Deletion removed the old fact, a folder rename preserved KN-000201, and deleting the primary removed it from scanning and the dashboard fact set. A damaged DOCX, empty file, oversized input, encrypted PDF, high compression ratio archive and duplicate QR all preserved the last answer. Two simultaneous notes were indexed. A source instruction was flagged and a symlink was rejected. SIGKILL during staging recovered the old version after restart. The test removed the incomplete source before restart. No test documents remain in the collection.',
'',
'The first attempted concurrency test encountered HTTP 429. The harness then used 27 requests per condition across three sessions, without changing rate limits. A completed run measured 33.74 ms idle versus 54.21 ms under a drop. With the worker quiet interval, another run measured 15.60 versus 26.77 ms (11.17 ms higher). This misses the no-slowdown goal. Samples are small, machine load varied and the worker may defer processing until chats subside. These are concurrent fast lookups, not concurrent generative answers. Checkpoints in knowledge-dynamic.jsonl include the interrupted run.',
'',
'## Reproduction limits',
'',
'The ablation was recorded before the final optional proposal switch (off), narrative context refinements and summary formatting. The 60-case regression and integrity tests were repeated on the final preview. Model weights and cutoffs did not change. See QUERY_UNDERSTANDING.md. Run node tests/knowledge-dynamic.cjs on the rebuilt image, then run tests/knowledge-integrity.py on stdin in a fresh container with networking disabled and the Python entry point. The disposable fixture generator downloads reportlab 4.4.3. Production ingestion uses no download. The full backup/restore cycle, real-world document variety, human KG precision, OCR and optional model proposals are unverified.','')
fs.writeFileSync('docs/eval_report.md',lines.join('\n'))

