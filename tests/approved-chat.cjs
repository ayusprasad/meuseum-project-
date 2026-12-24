// Real LAN chat and verbatim, approval-scoped source checks. Creates anonymous Q&A entries.
const assert = require('node:assert/strict')
const {readFileSync} = require('node:fs')
const {parseEnv} = require('node:util')
const base = 'http://' + parseEnv(readFileSync(require('node:path').join(__dirname,'../.env'),'utf8')).MUSEUM_LAN_IP + ':8000'
const gandhi = 'F-a2fbf2bd90ea402bbb4f9f3513321b34'
const bhagat = 'F-85063c2348c64edfa14e725990fe0a61'
const biography = 'faad5189f64e666961c48875f04a25f5'
const essay = 'e3ddc7bc18819fe95be020010a414181'
const book = '52ff8d0707cf3fb5d80240a07b5c821f'
const fame = 'why was he famous'
const cases = {
  fame:[gandhi,null,fame,/satyagraha|non.?violen|freedom|independence|leadership/i],
  follow:[gandhi,biography,'Where was he born?',/Porbandar/i,fame],
  essay:[bhagat,essay,'What does the author say about the existence of God?',/God/i],
  book:[bhagat,book,'विश्वप्रेम लेख किस साप्ताहिक में छपा था?',/मतवाला/],
  absent:[gandhi,biography,'What was the registration number of his lunar spacecraft?',null],
  es:[gandhi,biography,'¿Dónde nació Gandhi?',/Porbandar/i],
  bn:[gandhi,biography,'গান্ধী কোথায় জন্মগ্রহণ করেন?',/[\u0980-\u09ff]/],
  mr:[gandhi,biography,'गांधीजींचा जन्म कुठे झाला?',/[\u0900-\u097f]/],
}
async function test(name) {
  const [folder_id,expectedDoc,question,pattern,previous] = cases[name]
  const history = previous ? [{role:'user',text:previous}] : []
  const start = Date.now()
  const response = await fetch(base+'/api/chat',{method:'POST',headers:{'Content-Type':'application/json',Origin:base},
    body:JSON.stringify({folder_id,artifact_id:folder_id,question,history}),signal:AbortSignal.timeout(265000)})
  assert.equal(response.status,200)
  const events={}
  let answer=''
  for(const part of (await response.text()).split(/\r?\n\r?\n/)){
    const match=part.match(/^event: (\w+)\r?\ndata: (.+)/)
    if(!match)continue
    if(match[1]==='token')answer+=JSON.parse(match[2])
    else events[match[1]]=JSON.parse(match[2])
  }
  console.log(name,Math.round((Date.now()-start)/1000)+'s',question,answer)
  assert(!events.error,events.error)
  assert.equal(events.result.answer,answer)
  const pipeline=events.done.pipeline
  console.log('Model usage',pipeline.llm,'Verification',pipeline.verification)
  assert.equal(events.result.verified,!!pattern)
  assert.equal(pipeline.artifact_id,folder_id)
  assert.equal(pipeline.folder_id,folder_id)
  assert(!('document_id' in pipeline))
  const citations=pipeline.citations
  for(const ref of citations){
    assert.equal(ref.folder_id,folder_id)
    const page=await fetch(base+'/api/folders/'+folder_id+'/documents/'+ref.doc_id+'/source?page='+ref.page)
    assert.equal(page.status,200)
    const source=await page.json()
    assert.equal(source.doc_id,ref.doc_id)
    assert.equal(source.folder_id,folder_id)
    assert.equal(source.page,ref.page)
    assert(ref.text && source.text.includes(ref.text))
    assert(answer.includes(ref.doc_name+' p. '+ref.page))
    console.log('Verified',ref.doc_name,ref.page,ref.text.slice(0,180))
  }
  if(pattern){
    assert.equal(events.done.groundedness.ok,true)
    assert(citations.some(r=>r.doc_id===(expectedDoc||biography)))
    assert.match(answer,pattern)
  }else{
    assert.equal(citations.length,0)
    assert.match(answer,/not available/i)
  }
  console.log('PASS',name)
}
;(async()=>{for(const name of process.argv.length>2?process.argv.slice(2):Object.keys(cases)){
  try{await test(name)}catch(error){console.error('FAIL',name,error.message);process.exitCode=1}
}})()
