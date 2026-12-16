const {chromium}=require('playwright')
const fs=require('node:fs'),path=require('node:path'),os=require('node:os'),assert=require('node:assert/strict')
const before=process.argv[2]==='before',brave=process.argv.includes('--brave')
const port=process.env.QR_PREVIEW==='0'?8000:8001
const target='http://127.0.0.1:'+port+'/artifact/CMA-165154'
const file=path.join(os.tmpdir(),'museum-voice-proof','0.wav')
;(async()=>{
 const browser=await chromium.launch({headless:true,...(brave?{executablePath:path.join(process.env.LOCALAPPDATA,'BraveSoftware/Brave-Browser/Application/brave.exe')}:{channel:'msedge'}),
 args:['--use-fake-device-for-media-stream','--use-fake-ui-for-media-stream','--use-file-for-fake-audio-capture='+file+'%noloop','--mute-audio']})
 let stats={browser:browser.version(),port,device:'Windows SAPI file',runs:[]}
 try{
  for(const stub of (before?[false]:[false,true])){
   const p=await browser.newPage()
   const run={stub,errors:[],calls:[]};stats.runs.push(run)
   p.setDefaultTimeout(8000)
   p.on('pageerror',err=>run.errors.push(err.name))
   await p.addInitScript(({stub})=>{
    window.proof={speech:[],audio:0,camera:0,recognition:0}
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
      if(r.url().endsWith('/api/chat')){const {artifact_id,question}=r.postDataJSON();run.calls.push({artifact_id,question})}
      if(r.url().endsWith('/api/stt'))run.mime=r.headers()['content-type']
   })
   p.on('response',async r=>{if(r.url().endsWith('/api/stt')){run.code=r.status();run.transcript=(await r.json().catch(()=>({}))).text}})
   await p.goto(target)
   const mic=p.locator('.mic-button')
   await mic.waitFor()
   await p.waitForTimeout(550)
   run.voices=await p.evaluate(()=>speechSynthesis.getVoices().length)
   assert.equal(await p.evaluate(()=>proof.audio+proof.camera),0)
   if(!await mic.isDisabled()){
     await mic.click()
     await p.waitForTimeout(3300)
     if(await mic.getAttribute('aria-pressed')==='true')await mic.click()
     await p.waitForFunction(()=>proof.speech.length>0,null,{timeout:14000}).catch(()=>{})
   }
   run.auto=await p.evaluate(()=>proof.speech.length)
   if(!before)await p.waitForFunction(()=>proof.speech.some(s=>s.events.includes('end')),null,{timeout:12000})
   const manual=p.getByRole('button',{name:'Read answer aloud'}).last()
   if(await manual.isEnabled()){await manual.click();await p.waitForTimeout(500)}
   await p.waitForFunction(()=>proof.speech.at(-1)?.events.includes('end'),null,{timeout:10500}).catch(()=>{})
   run.proof=await p.evaluate(()=>window.proof)
   console.log(run.code,run.transcript,run.auto,run.calls,run.proof.speech.map(s=>s.events))
   if(!before){
      assert.equal(run.code,200);assert.match(run.transcript,/who owned it last/i)
      assert.equal(run.calls.length,1);assert.equal(run.calls[0].artifact_id,'CMA-165154')
      assert.equal(run.proof.camera,0);assert.equal(run.proof.audio,1);assert(run.auto>=1)
      const speech=run.proof.speech.at(-1)
      assert.match(speech.text,/Cleveland Museum of Art/)
      assert(!/page 1|https?:|faithfulness/i.test(speech.text))
      assert(run.proof.speech.length>=2)
      assert.equal(run.proof.recognition,0)
      assert(speech.events.includes('end'))
      assert(run.proof.speech[0].events.includes('end'))
      assert.deepEqual(run.errors,[])
      if(!stub){
        await p.getByRole('button',{name:'Test voice',exact:true}).click()
        await p.getByRole('button',{name:'Record 3 seconds'}).click()
        await p.locator('meter[aria-label="Microphone level"]').waitFor()
        await p.waitForFunction(()=>/who owned it last/i.test(document.querySelector('.voice-test').innerText),null,{timeout:12500})
        assert.equal(run.calls.length,1)
        await p.getByRole('button',{name:'Play test sentence'}).click()
        await p.waitForTimeout(400)
        run.panel=await p.locator('.voice-test').innerText()
      }
   }
   await p.close()
  }
 }finally{
  fs.writeFileSync('docs/isolation/browser-'+(brave?'brave':'edge')+'-'+(before?'before':'after')+'.json',JSON.stringify(stats,null,2)+'\n')
  await browser.close()
 }
})().catch(e=>{console.error(e.message);process.exitCode=1})
