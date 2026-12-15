// Use the isolated preview stack. Never alter the frozen questions or expected answers.
const fs=require('node:fs')
const cases=fs.readFileSync('github-source/tests/eval_phase2/cases.jsonl','utf8').trim().split(/\r?\n/).map(s=>JSON.parse(s))
if(cases.length!==46) throw Error('Review changed reference set')
for (const id of [...new Set(cases.map(c=>c.exhibit_id)),'CMA-94979']) {
  cases.push({id:'scope-'+id, exhibit_id:id,question:'What date does the museum record give for CMA-153826?',answerable:false})
}
async function run() {
  const rows=[]
  for (const c of cases) {
    const row={id:c.id,answerable:c.answerable}
    try {
      const res=await fetch('http://127.0.0.1:8001/api/chat',{method:'POST',signal:AbortSignal.timeout(90000),
        headers:{'Content-Type':'application/json'},body:JSON.stringify({artifact_id:c.exhibit_id,question:c.question,session_id:'scope-regression'})})
      if(!res.ok)throw Error(String(res.status))
      const events=Object.fromEntries((await res.text()).trim().split(/\n\n/).map(block=>{
        const [e,d]=block.split('\n')
        return [e.slice(7),JSON.parse(d.slice(6))]
      }))
      const {done,scores,sources}=events
      if(events.error||!done||scores?.status!=='ready')throw Error('incomplete')
      row.refused=!!scores.refusal?.refused
      row.unsupported=scores.unsupported_count
      row.foreign=!!(scores.sources?.roamed?.length||scores.sources?.web?.length||
        done.pipeline?.generation?.evidence?.some(ref=>ref.artifact_id!==c.exhibit_id))
      row.uncited=!row.refused&&!sources?.length
      row.grounded=done.groundedness.ok
      row.integrity=done.pipeline.integrity.passed
      row.calls=done.pipeline.llm_calls
      row.web=done.pipeline.web.used
      row.path=done.pipeline.path
      row.answer=events.token||''
      row.graphOutside=!!done.pipeline.graph?.facts.some(x=>x.artifact_id!==c.exhibit_id)
      row.hit=c.expected_answer_evidence?String(row.answer).toLowerCase().includes(c.expected_answer_evidence.toLowerCase()):undefined
    }catch(error){row.error=error.message.slice(0,60)}
    rows.push(row)
  }
  const count=fn=>rows.filter(fn).length
  const summary={total:rows.length,errors:count(r=>r.error),negative:count(r=>!r.answerable),
    negativeAnswered:count(r=>!r.answerable&&r.refused===false),answered:count(r=>r.refused===false),
    foreign:count(r=>r.foreign),unsupported:count(r=>r.unsupported>0),uncited:count(r=>r.uncited),
    failedGrounding:count(r=>r.refused===false&&!r.grounded)}
  console.log(summary)
  fs.writeFileSync('docs/safety-'+process.argv[2]+'.json',JSON.stringify({summary,rows},null,2))
}
run()
