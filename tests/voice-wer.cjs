const fs=require('node:fs'),path=require('node:path'),os=require('node:os'),assert=require('node:assert/strict')
const folder=path.join(os.tmpdir(),'museum-voice-proof'),qa=JSON.parse(fs.readFileSync(path.join(folder,'questions.json')))
const tokens=s=>s.toLowerCase().match(/[a-z0-9]+/g)||[]
function distance(a,b){
 let r=Array.from({length:b.length+1},(_,i)=>i)
 for(const x of a){
   let next=[r[0]+1]
   b.forEach((y,j)=>next.push(Math.min(next[j]+1,r[j+1]+1,r[j]+(x===y?0:1))))
   r=next
 }
 return r.at(-1)
}
;(async()=>{
 const arm=process.argv[2]||'after',url='http://127.0.0.1:'+(process.argv[3]||8001)
 const rows=[]
 for(let i=0;i<qa.length;i++){
   const audio=fs.readFileSync(path.join(folder,i+'.wav'))
   let res,start
   do {
     start=performance.now()
     res=await fetch(url+'/api/stt',{method:'POST',body:audio,headers:{'Content-Type':'audio/wav',Origin:url}})
     if(res.status===429)await new Promise(r=>setTimeout(r,61000))
   }while(res.status===429)
   const data=await res.json()
   const transcript=data.text||''
   rows.push({reference:qa[i],transcript,code:res.status,ms:Math.round(performance.now()-start),words:tokens(qa[i]).length,errors:distance(tokens(qa[i]),tokens(transcript))})
   console.log(i,res.status,transcript,rows.at(-1).ms)
 }
 const sorted=rows.map(r=>r.ms).sort((a,b)=>a-b)
 const result={rows,wer:rows.reduce((n,r)=>n+r.errors,0)/rows.reduce((n,r)=>n+r.words,0),p50:sorted[4],p95:sorted[9]}
 fs.writeFileSync('docs/isolation/voice-'+arm+'.json',JSON.stringify(result,null,2)+'\n')
 console.log('WER',result.wer)
})().catch(e=>{console.error(e.message);process.exitCode=1})
