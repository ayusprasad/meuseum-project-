const fs=require('node:fs'),path=require('node:path'),os=require('node:os'),assert=require('node:assert/strict')
const {chromium}=require(require.resolve('playwright',{paths:[__dirname,path.dirname(process.execPath)]}))
const before=process.argv[2]==='before',brave=process.argv.includes('--brave')
const base=process.env.MUSEUM_URL||'http://127.0.0.1:'+(process.env.QR_PREVIEW==='0'?8000:8001)
const port=new URL(base).port
// Ask for a directly cited field so the voice check does not depend on how the
// model interprets ownership history. Keep the original fixture for "before".
const file=path.join(os.tmpdir(),'museum-voice-proof',before?'0.wav':'1.wav')
;(async()=>{
 const params=new URLSearchParams({limit:100})
 if(process.env.MUSEUM_FOLDER_ID)params.set('ids',process.env.MUSEUM_FOLDER_ID)
 const {items}=await (await fetch(base+'/api/artifacts?'+params)).json()
 const folder=items.find(row=>process.env.MUSEUM_EXPECTED_DATE||row.date&&/\d{3,}/.test(row.date))
 assert(folder,'A folder with an explicit date is required for the voice check')
 const folderId=folder.id,target=base+'/artifact/'+encodeURIComponent(folderId)
 const dates=(process.env.MUSEUM_EXPECTED_DATE||folder.date).match(/\d{3,}/g)
 const browser=await chromium.launch({headless:true,...(brave?{executablePath:path.join(process.env.LOCALAPPDATA,'BraveSoftware/Brave-Browser/Application/brave.exe')}:{channel:'msedge'}),
 args:['--use-fake-device-for-media-stream','--use-fake-ui-for-media-stream','--use-file-for-fake-audio-capture='+file+'%noloop','--mute-audio']})
 let stats={browser:browser.version(),port,device:'Windows SAPI file',runs:[]}
 try{
  for(const stub of (before?[false]:[false,true])){
   const p=await browser.newPage()
   const run={stub,stalePreference:stub,errors:[],calls:[]};stats.runs.push(run)
   p.setDefaultTimeout(8000)
   p.on('pageerror',err=>run.errors.push(err.name))
   await p.addInitScript(({stub})=>{
    if(stub)localStorage.setItem('museum-read-voice','true')
    window.proof={speech:[],audio:0,camera:0,recognition:0,unmutedMedia:0}
    document.addEventListener('play',e=>{
      if(e.target instanceof HTMLMediaElement&&!e.target.muted&&e.target.volume>0)proof.unmutedMedia++
    },true)
    window.webkitSpeechRecognition=window.SpeechRecognition=class {start(){proof.recognition++;this.onerror?.({error:'network'})}abort(){}stop(){}}
    if(navigator.mediaDevices){
      const get=navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices)
      navigator.mediaDevices.getUserMedia=spec=>{if(spec.audio)proof.audio++;if(spec.video)proof.camera++;return get(spec)}
    }
    const synth=window.speechSynthesis, speak=synth.speak.bind(synth)
    synth.speak=u=>{
      const obs={text:u.text,voice:u.voice?.name,events:[]}
      proof.speech.push(obs)
      for(const name of ['start','end','error'])u.addEventListener(name,e=>obs.events.push(e.error||name))
      if(stub){u.dispatchEvent(new Event('start'));setTimeout(()=>u.dispatchEvent(new Event('end')),40)}
      else speak(u)
    }
   },{stub})
   if(stub)await p.route('**/api/chat',async r=>{
     const response=await r.fetch(),body=await response.text()
     const blocks=body.split('\n\n').map(x=>x.startsWith('event: scores')?'event: scores\ndata: {"status":"unavailable"}':x)
     await r.fulfill({response,body:blocks.join('\n\n')})
   })
   p.on('request',r=>{
      if(r.url().endsWith('/api/chat')){const {folder_id,question,input_mode}=r.postDataJSON();run.calls.push({folder_id,question,input_mode})}
      if(r.url().endsWith('/api/stt'))run.mime=r.headers()['content-type']
   })
   p.on('response',async r=>{if(r.url().endsWith('/api/stt')){run.code=r.status();run.transcript=(await r.json().catch(()=>({}))).text}})
   await p.goto(target)
   const mic=p.locator('.mic-button')
   await mic.waitFor()
   await p.waitForTimeout(550)
   run.voices=await p.evaluate(()=>speechSynthesis.getVoices().length)
   assert.equal(await p.evaluate(()=>proof.audio+proof.camera),0)
   const manual=p.getByRole('button',{name:'Read answer aloud'})
   const speechCount=()=>p.evaluate(()=>proof.speech.length)
   async function recordQuestion(){
     await mic.click()
     await p.waitForSelector('.mic-button[aria-pressed="true"]')
     await p.waitForTimeout(3300)
     await mic.click()
   }
   if(before){
     if(!await mic.isDisabled()){
       await recordQuestion()
       await p.waitForFunction(()=>proof.speech.length>0,null,{timeout:14000}).catch(()=>{})
       run.auto=await speechCount()
       if(await manual.count()&&await manual.last().isEnabled())await manual.last().click()
       await p.waitForFunction(()=>proof.speech.at(-1)?.events.includes('end'),null,{timeout:10500}).catch(()=>{})
     }
     run.proof=await p.evaluate(()=>window.proof)
     await p.close()
     continue
   }
   async function ask(send){
     const index=run.calls.length
     const response=p.waitForResponse('**/api/chat',{timeout:18000})
     await send()
     const answer=await response
     assert.equal(answer.status(),200)
     await answer.finished()
     await manual.nth(index).waitFor()
     await p.waitForFunction(n=>{
       const button=document.querySelectorAll('button[aria-label="Read answer aloud"]')[n]
       return button&&!button.disabled
     },index)
     // Playback can queue briefly after the score or stream completion event.
     await p.waitForTimeout(250)
     assert.equal(run.calls.length,index+1)
     assert.equal(run.calls[index].folder_id,folderId)
   }
   async function expectReading(start){
     await p.waitForFunction(n=>proof.speech.length>n&&proof.speech.slice(n).every(s=>s.events.includes('end')),start,{timeout:12000})
     const spoken=await p.evaluate(n=>proof.speech.slice(n).map(s=>s.text).join(' '),start)
     assert(dates.some(date=>spoken.includes(date)),'Read-aloud must include a date from this folder')
     assert.doesNotMatch(spoken,/\.pdf|page 1|https?:|faithfulness/i)
   }
   const settings=p.locator('.voice-settings summary')
   const read=p.getByRole('checkbox',{name:/read .*aloud/i})
   await settings.click()
   assert.equal(await read.isChecked(),false,'Read-aloud must start off, including with old preferences')
   await settings.click()
   assert.equal(await speechCount(),0)
   await ask(recordQuestion)
   assert.equal(run.code,200)
   assert.match(run.transcript,/what is the date/i)
   assert.equal(run.calls[0].input_mode,'voice')
   run.auto=await speechCount()
   assert.equal(run.auto,0,'Voice questions must be silent by default')
   await manual.last().click()
   await expectReading(0)
   const explicit=await speechCount()
   await settings.click()
   await read.check()
   await settings.click()
   await ask(async()=>{
     await p.locator('#question').fill('What material is this object made of?')
     await p.locator('#question').press('Enter')
   })
   assert.equal(run.calls[1].input_mode,'text')
   assert.equal(await speechCount(),explicit,'Typed replies should stay silent after voice opt-in')
   await ask(recordQuestion)
   assert.equal(run.calls[2].input_mode,'voice')
   await expectReading(explicit)
   run.optIn=await speechCount()-explicit
   run.proof=await p.evaluate(()=>window.proof)
   assert.equal(run.proof.camera,0)
   assert.equal(run.proof.audio,2)
   assert.equal(run.proof.unmutedMedia,0)
   assert.equal(run.proof.recognition,0)
   if(!stub){
     await p.getByRole('button',{name:'Test voice',exact:true}).click()
     await p.getByRole('button',{name:'Record 3 seconds'}).click()
     await p.locator('meter[aria-label="Microphone level"]').waitFor()
     await p.waitForFunction(()=>/what is the date/i.test(document.querySelector('.voice-test').innerText),null,{timeout:12500})
     assert.equal(run.calls.length,3)
     assert.equal(await speechCount(),run.proof.speech.length)
     await p.getByRole('button',{name:'Play test sentence'}).click()
     await p.waitForFunction(()=>proof.speech.some(s=>/welcome to the museum/i.test(s.text)&&s.events.includes('end')))
     run.panel=await p.locator('.voice-test').innerText()
   }
   assert.deepEqual(run.errors,[])
   console.log(run.code,run.transcript,run.auto,run.optIn,run.calls,run.proof.speech.map(s=>s.events))
   await p.close()
  }
 }finally{
  const output=process.env.MUSEUM_VOICE_LOG||'docs/isolation/browser-'+(brave?'brave':'edge')+'-'+(before?'before':'after')+'.json'
  fs.writeFileSync(output,JSON.stringify(stats,null,2)+'\n')
  await browser.close()
 }
})().catch(e=>{console.error(e.message);process.exitCode=1})
