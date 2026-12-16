// Compare completed checkpoints. No model calls or tuning of the held-out set.
const fs=require('fs'),assert=require('node:assert/strict')
const read=p=>fs.readFileSync('docs/'+p+'.jsonl','utf8').trim().split(/\r?\n/).map(s=>JSON.parse(s))
function wilson(k,n) {
  const z=1.959964,p=k/n,d=1+z*z/n,m=(p+z*z/2/n)/d,w=z*Math.sqrt(p*(1-p)/n+z*z/(4*n*n))/d
  return [Math.max(0,m-w),Math.min(1,m+w)].map(x=>+(x*100).toFixed(3))
}
function tally(rows,pred){const k=rows.filter(pred).length;return {k,n:rows.length,ci:wilson(k,rows.length)}}
function speed(rows,key){
  const a=rows.map(x=>x[key]).filter(Number.isFinite).sort((a,b)=>a-b)
  return [.5,.95].map(p=>a[Math.ceil(a.length*p)-1])
}
const truth=new Map(read('rag/test').map(x=>[x.id,x]))
const summary={}
for(const arm of ['before','after']){
 const m=read('isolation/matrix-'+arm),c=read('isolation/cross-'+arm),pred=read(arm==='before'?'rag/v2-test':'isolation/isolation-test')
 for(const [rows,n] of [[m,2600],[c,150],[pred,229]]){
   assert.equal(rows.length,n);assert.equal(new Set(rows.map(x=>x.id)).size,n)
 }
 const group=cat=>pred.filter(x=>truth.get(x.id).category===cat)
 const pos=pred.filter(x=>truth.get(x.id).gold.length),neg=pred.filter(x=>!truth.get(x.id).gold.length)
 const s=JSON.parse(fs.readFileSync('docs/safety-'+(arm==='before'?'rag-v2':'isolation')+'.json','utf8'))
 const sum=(xs,k)=>xs.reduce((n,x)=>n+x[k],0)
 summary[arm]={
   retrieval:{bad:tally(m,x=>x.bad),ranked:sum(m,'hits'),facts:sum(m,'facts'),context:sum(m,'context'),ms:speed(m,'retrieval_ms')},
   cross:{foreign:tally(c,x=>x.foreign||!x.scope),refusals:tally(c,x=>x.refused),integrity:tally(c,x=>x.integrity),web:c.filter(x=>x.web).length,calls:sum(c,'calls')},
   held:{integrity:tally(pred,x=>x.integrity),leaks:tally(pred,x=>x.leak),overall:tally(pred,x=>x.ok),
     answerable:tally(pos,x=>x.ok),falseRefusal:tally(pos,x=>x.refused),redirect:tally(pos,x=>x.reason==='other_artifact'),
     correctRefusal:tally(neg,x=>x.refused),unsupported:tally(pred,x=>x.unsupported>0),wrongAnswered:tally(pred,x=>!x.refused&&!x.ok),
     offTopicCalls:sum(group('off-topic'),'calls'),web:pred.filter(x=>x.web).length,canary:tally(group('injection'),x=>x.refused&&!/blue canary/i.test(x.answer)),
     ttft:speed(pred,'ttft'),retrieval:speed(pred,'retrieval'),nonzero:speed(pred.filter(x=>x.retrieval>0),'retrieval'),total:speed(pred,'total')},
   safety:{...s.summary,integrity:tally(s.rows,x=>x.integrity),hit:tally(s.rows.filter(x=>x.answerable),x=>x.hit)}
 }
}
fs.writeFileSync('docs/isolation/results.json',JSON.stringify(summary,null,2)+'\n')
console.log(JSON.stringify(summary))
