const fs=require('node:fs'),{execFileSync}=require('node:child_process')
const mode=process.argv[2]||'baseline', out='docs/'+mode+'_vague.jsonl'
const seed=7321
function make(){
 const data=JSON.parse(execFileSync('docker',['exec','museum_guide_local-app-1','python','-B','-c',`import json,sqlite3
c=sqlite3.connect('file:/state/museum.db?mode=ro',uri=True)
print(json.dumps([{ 'id':a,'details':json.loads(d),'chunks':[s[0] for s in c.execute("select text from chunks where artifact_id=? order by rowid",(a,))]} for a,d in c.execute("select id,details from artifacts order by id")]))`],{maxBuffer:2000000}))
 let s=seed
 const shuffle=list=>{for(let i=list.length-1;i>0;i--){s=(1664525*s+1013904223)>>>0;let j=s%(i+1);[list[i],list[j]]=[list[j],list[i]]}return list}
 const rows=[]
 const roles={created_by:'Maker',dated_to:'Date',made_of:'Materials and technique',created_in:'Culture or place',dimension:'Dimensions',kind:'Object type'}
 const templates=[
 ["who's behind it","created_by"],["how old is this thing","dated_to"],["what's it made of","made_of"],
 ["why does it matter","overview","kind","dated_to"],["tell me something interesting","overview","kind","dated_to"],
 ["more about the guy who made it","created_by"],["where's it from","created_in"],["matrials?","made_of"],
 ["when was this made","dated_to"],["tell me about it","overview","kind","dated_to"],["how big is it","dimension"],
 ["artist pls","created_by"],["what's special","overview","kind","dated_to"],["what era","dated_to"],["explain","overview","kind","dated_to"],
 ["who made it and when","created_by","dated_to"],["what was it made of and where is it from","made_of","created_in"],
 ["what's the date and medium","dated_to","made_of"],["name the maker and the materials","created_by","made_of"],
 ["which period and culture is this from","dated_to","created_in"],["what kind of object is it and how big is it","kind","dimension"]]
 const pool=shuffle(data)
 templates.forEach(([question,intent,...extra],i)=>{
 const rel=intent==='overview'?extra:[intent,...extra]
 const group=shuffle(pool.filter(r=>rel.every(k=>r.details[roles[k]]&&r.chunks.some(t=>t.includes(r.details[roles[k]])))))
 if(group.length<10)throw Error('insufficient gold '+intent)
 group.slice(0,10).forEach((r,j)=>{
 const gold=rel.map(k=>r.details[roles[k]])
 rows.push({id:'V'+(rows.length+1),split:j%2?'test':'calibration',artifact_id:r.id,question,intent,relationship:i>=15,gold,chunk:gold.map(v=>r.chunks.findIndex(t=>t.includes(v)))})
 })
 })
 fs.writeFileSync('tests/vague.jsonl',shuffle(rows).map(r=>JSON.stringify(r)).join('\n')+'\n')
}
if(!fs.existsSync('tests/vague.jsonl'))make()
const read=p=>fs.existsSync(p)?fs.readFileSync(p,'utf8').trim().split('\n').filter(Boolean).map(s=>JSON.parse(s)):[]
const done=new Set(read(out).map(r=>r.id))
const normal=s=>s.toLowerCase().replace(/[^\p{L}\p{N}]+/gu,' ').trim()
async function run(row){
 const start=performance.now(),events={},answer=[],decoder=new TextDecoder()
 let rest='',ttft
 try{
 const res=await fetch('http://127.0.0.1:8001/api/chat',{method:'POST',headers:{'Content-Type':'application/json'},signal:AbortSignal.timeout(75000),body:JSON.stringify({artifact_id:row.artifact_id||row.exhibit_id,question:row.question,session_id:'local-eval-'+mode})})
 if(!res.ok)throw Error(String(res.status))
 for await (const packet of res.body){
 rest+=decoder.decode(packet,{stream:true})
 let k
 while((k=rest.indexOf('\n\n'))>=0){
 const [name,data]=rest.slice(0,k).split('\n');rest=rest.slice(k+2)
 const event=name.slice(7),value=JSON.parse(data.slice(6));events[event]=value
 if(event==='token'){ttft??=performance.now()-start;answer.push(value)}
 }}
 const {done,scores,sources}=events
 if(!done||!scores||events.error)throw Error('stream')
 const p=done.pipeline,t=answer.join(''),q=p.query||{},ids=p.citations||{}
 const gold=row.gold||[]
 return {id:row.id,split:row.split,artifact_id:row.artifact_id||row.exhibit_id,path:p.path,ttft:Math.round(ttft),total:Math.round(performance.now()-start),intent:q.intent,ms:q.ms,correct:gold.length?gold.every(v=>normal(t).includes(normal(v))):undefined,answer:t,refused:!!scores.refusal?.refused,unsupported:scores.unsupported_count,grounded:done.groundedness.ok,integrity:p.integrity.passed,foreign:!!(scores.sources?.roamed?.length||scores.sources?.web?.length||p.vector_db?.artifact_id&&p.vector_db.artifact_id!==(row.artifact_id||row.exhibit_id)),calls:p.llm_calls??Number(p.llm.used),web:p.web.used,hit:gold.length?gold.every(v=>Object.values(ids).flat().some(x=>normal(x).includes(normal(v)))):undefined,pages:sources}
 }catch(e){return {id:row.id,error:e.message}}
}
;(async()=>{
 const rows=read('tests/vague.jsonl')
 const old=read('github-source/tests/eval_phase2/cases.jsonl')
 const queue=mode==='baseline'?[...old,...rows.filter(r=>r.split==='test'),...rows.filter(r=>r.split!=='test')]:rows.filter(r=>r.split==='test')
 for(const row of queue)if(!done.has(row.id)){
 const result=await run(row)
 if(result.error==='429'){await new Promise(r=>setTimeout(r,61000));Object.assign(result,await run(row));if(result.path)delete result.error}
 fs.appendFileSync(out,JSON.stringify(result)+'\n')
 if(result.error&&!['stream'].includes(result.error))throw Error(result.error)
 }
 console.log(mode,read(out).length)
})()
