// Local STT only. Bind each recording and upload to a single question.
function Ge(options) {
  const callbacks=a.useRef(options), job=a.useRef(null)
  callbacks.current=options
  const [ui,set]=a.useState({phase:'idle',permission:'unknown',level:0})
  const update=patch=>set(old=>({...old,...patch}))
  const reason=!window.isSecureContext?'Voice input needs a secure connection.':
    !navigator.mediaDevices?.getUserMedia||!window.MediaRecorder?'Recording is unavailable in this browser.':''
  a.useEffect(()=>{
    let done=false, permission
    navigator.permissions?.query({name:'microphone'}).then(p=>{
      if(done)return
      permission=p
      p.onchange=()=>update({permission:p.state})
      p.onchange()
    }).catch(()=>{})
    return ()=>{done=true;if(permission)permission.onchange=null}
  },[])
  function release(j){
    clearInterval(j.meter);clearTimeout(j.timer)
    j.stream?.getTracks().forEach(t=>t.stop())
    j.context?.close().catch(()=>{})
    j.context=null
  }
  function cancel(){
    const j=job.current
    job.current=null
    if(j){j.abort.abort();release(j)}
    update({phase:'idle',level:0,status:'',retry:false,error:'',test:false,transcript:''})
  }
  a.useEffect(()=>{
    const leave=()=>{if(job.current)cancel()}
    const visibility=()=>{if(document.hidden)leave()}
    document.addEventListener('visibilitychange',visibility)
    window.addEventListener('pagehide',leave)
    return ()=>{
      document.removeEventListener('visibilitychange',visibility)
      window.removeEventListener('pagehide',leave)
    }
  },[])
  function stop(){
    const r=job.current?.recorder
    if(r?.state==='recording')r.stop()
  }
  async function start(draft='',test=false){
    if(reason||job.current||document.hidden)return
    callbacks.current.stopSpeech()
    const j={abort:new AbortController()}
    job.current=j
    const current=()=>job.current===j
    update({phase:'starting',test,status:'Allow microphone access to begin.',retry:false,error:'',transcript:''})
    function fail(code,message){
      if(!current())return
      cancel()
      update({error:code,status:message,retry:true,test})
    }
    try{
      const stream=await navigator.mediaDevices.getUserMedia({audio:true})
      if(!current()){stream.getTracks().forEach(t=>t.stop());return}
      j.stream=stream
      const mimeType=['audio/webm;codecs=opus','audio/ogg;codecs=opus','audio/mp4'].find(t=>MediaRecorder.isTypeSupported?.(t))
      const recorder=j.recorder=new MediaRecorder(stream,{...(mimeType?{mimeType}:{}),audioBitsPerSecond:96000})
      const parts=[]
      let size=0
      recorder.ondataavailable=({data})=>{
        if(!current())return
        size+=data.size
        if(data.size)parts.push(data)
      }
      recorder.onerror=()=>fail('recording','Could not record. Check your microphone.')
      recorder.onstop=async()=>{
        if(!current())return
        release(j)
        if(!size)return fail('empty','No sound recorded.')
        update({phase:'upload',level:0,status:'Transcribing locally…'})
        j.timer=setTimeout(()=>fail('timeout','Transcription timed out.'),30000)
        try{
          const body=new Blob(parts,{type:recorder.mimeType||parts[0].type})
          const response=await fetch('/api/stt',{method:'POST',body,signal:j.abort.signal})
          if(!response.ok)return fail('stt-'+response.status,({
            409:'Wait for the previous answer to finish.',429:'Voice limit reached. Wait one minute.',
            413:'Recording too long.',415:'Unsupported recording format.',422:'No clear speech detected.',
            503:'Local speech service is busy or unavailable.'
          })[response.status]||'Could not transcribe the recording.')
          const data=await response.json()
          if(!current())return
          const text=data.text?.trim()
          if(!text)return fail('no-speech','No clear speech detected.')
          clearTimeout(j.timer)
          job.current=null
          update({phase:'idle',status:test?'Test complete.':'',...(test?{transcript:text}:{})})
          if(!test){
            const question=[draft.trim(),text].filter(Boolean).join(' ')
            callbacks.current.onText(question)
            callbacks.current.onFinal(question,true)
          }
        }catch{fail('connection','Cannot reach local speech service.')}
      }
      if(test&&window.AudioContext){
        // Only the meter needs an analyser. Some browsers allow recording but
        // restrict Web Audio. Never route the microphone to the speakers.
        try{
          const context=j.context=new AudioContext(), analyser=context.createAnalyser()
          context.createMediaStreamSource(stream).connect(analyser)
          const levels=new Uint8Array(analyser.fftSize)
          j.meter=setInterval(()=>{
            analyser.getByteTimeDomainData(levels)
            if(current())update({level:Math.min(1,Math.max(...levels.map(n=>Math.abs(n-128)))/70)})
          },80)
        }catch{}
      }
      recorder.start(250)
      update({phase:'listening',permission:'granted',status:test?'Recording a 3-second test…':'Listening. Tap the mic again to finish.'})
      j.timer=setTimeout(()=>{if(current())stop()},test?3000:13500)
    }catch(err){
      fail(err.name,({NotAllowedError:'Allow microphone access in site settings.',NotFoundError:'Connect a microphone.',NotReadableError:'Microphone busy. Close other recording apps.'})[err.name]||'Unable to open the microphone.')
    }
  }
  return {...ui,reason,canListen:!reason,usingBrowser:false,status:reason||ui.status,
    listening:ui.phase==='listening',starting:['starting','upload'].includes(ui.phase),
    start,stop,cancel,cleanup:cancel}
}
function Ke(text){
  // The plain-text API also includes a numbered source list for non-visual clients.
  return text.split(/\n\n(?:Sources|Fuentes|स्रोत|সূত্র)\n\[1\] /)[0]
    .replace(/\s*\[\d+\](?=\s|$)/g,' ')
    .replace(/!?\[([^\]]*)\]\([^)]*\)/g,'$1').replace(/https?:\/\/\S+/gi,' ')
    .replace(/\[[^\]\n]+\s+p\.\s*\d+\]/gi,' ')
    .replace(/\[W\d+\]|[\[(]?\s*\bp(?:age)?\.?\s*\d+(?:\s*[,–-]\s*\d+)*\s*[\])]?(?=\s|[.,;!?]|$)/gi,' ')
    .replace(/(?:Backed by the museum record|Faithfulness|Est\. accuracy|Integrity Passed|Hallucination check)[^\n]*/gi,' ')
    .replace(/[\x60*_#>~|]/g,' ').replace(/\s+/g,' ').trim()
}
function Ye(text){
  const chunks=[]
  for(let sentence of Ke(text).match(/[^.!?]+[.!?]*/g)||[]){
    sentence=sentence.trim()
    while(sentence.length>115){
      let k=sentence.lastIndexOf(' ',115)
      if(k<40)k=115
      chunks.push(sentence.slice(0,k))
      sentence=sentence.slice(k).trim()
    }
    if(sentence)chunks.push(sentence)
  }
  return chunks
}
function Xe(language){
  const synth=window.speechSynthesis
  const [voices,setVoices]=a.useState([]), [status,set]=a.useState({state:'idle'})
  const ticket=a.useRef(0), current=a.useRef(null)
  const authorized=a.useRef(new Set())
  const list=()=>synth?.getVoices().filter(v=>v.localService)||[]
  const choose=items=>[language,'en-IN','en-GB','en-US'].map(code=>items.find(v=>v.lang.replace('_','-')===code)).find(Boolean)||items[0]
  const selected=choose(voices)
  a.useEffect(()=>{
    const refresh=()=>setVoices(list())
    const visibility=()=>{if(document.hidden)stop()}
    refresh()
    synth?.addEventListener('voiceschanged',refresh)
    document.addEventListener('visibilitychange',visibility)
    window.addEventListener('pagehide',stop)
    return ()=>{
      synth?.removeEventListener('voiceschanged',refresh)
      document.removeEventListener('visibilitychange',visibility)
      window.removeEventListener('pagehide',stop)
    }
  },[synth])
  function stop(){
    ticket.current++
    if(current.current||synth?.speaking||synth?.pending)synth?.cancel()
    current.current=null
    set(s=>({state:'idle',error:s.error}))
  }
  function authorize(id,result){
    const valid=result?.audio_ready===true&&result?.validation?.hallucination_check==='Passed'&&
      Array.isArray(result?.validation?.claim_checks)&&result.validation.claim_checks.every(x=>x.supported===true)
    if(valid)authorized.current.add(id)
    else authorized.current.delete(id)
    return valid
  }
  function speak(id,text){
    if(document.hidden||(id!=='test'&&!authorized.current.has(id)))return false
    const delay=!!(current.current||synth?.pending||synth?.speaking)
    stop()
    const n=ticket.current, parts=Ye(text), voice=choose(list())
    function fail(error){
      if(ticket.current!==n)return
      current.current=null
      set({state:'idle',error,hint:error==='no-voices'?'Install a Windows speech voice and reopen this page.':'Reading unavailable ('+error+'). Press the speaker to retry.'})
    }
    if(!voice||!window.SpeechSynthesisUtterance)return fail('no-voices')
    function next(){
      if(n!==ticket.current||document.hidden)return
      if(!parts.length){current.current=null;set({state:'idle'});return}
      const u=current.current=new SpeechSynthesisUtterance(parts.shift())
      u.voice=voice;u.lang=voice.lang
      u.onstart=()=>{if(ticket.current===n)set({state:'playing',active:id})}
      u.onend=next
      u.onerror=event=>fail(event.error||'speech-error')
      try{synth.speak(u)}catch{fail('speech-error')}
    }
    if(delay)setTimeout(next,75)
    else next()
  }
  function pause(){
    const resume=status.state==='paused'
    if(resume)synth.resume()
    else synth.pause()
    set({...status,state:resume?'playing':'paused'})
  }
  return {...status,speak,pause,stop,authorize,selected,voices}
}
function VoicePanel({mic,speaker,busy,draft}){
  const [open,toggle]=a.useState(false)
  const testing=mic.test&&mic.phase!=='idle'
  const playing=speaker.active==='test'
  const permission={prompt:'Permission needed',denied:'Access blocked',granted:'Access allowed'}[mic.permission]
  function toggleTest(){
    if(open&&testing)mic.cancel()
    if(open&&playing)speaker.stop()
    toggle(!open)
  }
  const button=(label,onClick,disabled=false)=>e.jsx('button',{type:'button',className:'page-chip',onClick,disabled,children:label})
  return e.jsxs('div',{className:'voice-test',children:[
    e.jsx('button',{type:'button',className:'page-chip voice-toggle','aria-expanded':open,
      'aria-controls':open?'voice-test-panel':undefined,onClick:toggleTest,children:'Test voice'}),
    mic.retry&&!mic.test&&button('Try again',()=>mic.start(draft),busy),
    !mic.test&&mic.phase!=='idle'&&button('Cancel recording',mic.cancel),
    open&&e.jsxs('div',{id:'voice-test-panel',children:[
      e.jsxs('section',{children:[
        e.jsx('strong',{children:'Microphone'}),
        e.jsx('p',{children:mic.reason||permission||'Ready to test'}),
        e.jsxs('div',{className:'voice-test-actions',children:[
          testing?button('Cancel test',mic.cancel):
            button('Record 3 seconds',()=>mic.start('',true),!!mic.reason||busy||mic.phase!=='idle'),
          e.jsx('meter',{min:0,max:1,value:mic.level,'aria-label':'Microphone level'})
        ]}),
        e.jsx('p',{role:'status',children:mic.transcript||(mic.test&&mic.status)||'Your test stays out of the chat.'})
      ]}),
      e.jsxs('section',{children:[
        e.jsx('strong',{children:'Speaker'}),
        e.jsx('p',{children:speaker.selected?.name||'No local voice available'}),
        playing?button('Stop test',speaker.stop):
          button('Play test sentence',()=>speaker.speak('test','Welcome to the museum. Your audio test is complete.'),mic.phase!=='idle'||!speaker.selected||busy)
      ]})
    ]})
  ]})
}
