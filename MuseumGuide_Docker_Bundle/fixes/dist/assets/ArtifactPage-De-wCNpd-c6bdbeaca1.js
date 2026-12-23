import {museumApi} from "./museum-api-c6bdbeaca1.js";
import{j as e,r as a,c as He,d as Ue,a as Se,L as Ie}from"./index-EerCaxE5-c6bdbeaca1.js";import{D as We}from"./ui-ibWB7J4--c6bdbeaca1.js";function Oe(r){try{const t=new URL(r);if(t.protocol==="https:"||t.protocol==="http:")return t.href}catch{return null}return null}const Ve=/\[([^\]]+)\]\(([^)]+)\)|(https?:\/\/[^\s<>()]+[^\s<>().,;!?])/gi;function ze({text:r}){const t=[];let i=0,n=0;for(const o of r.matchAll(Ve)){const l=o.index??0;if(l>i&&t.push(r.slice(i,l)),o[1]!==void 0&&o[2]!==void 0){const u=Oe(o[2].trim());u?t.push(e.jsx("a",{className:"web-source-link",href:u,target:"_blank",rel:"noopener noreferrer",children:o[1]},n++)):t.push(o[1])}else if(o[3]!==void 0){const u=Oe(o[3]);u?t.push(e.jsx("a",{className:"web-source-link",href:u,target:"_blank",rel:"noopener noreferrer",children:o[3]},n++)):t.push(o[3])}i=l+o[0].length}return i<r.length&&t.push(r.slice(i)),e.jsx("span",{className:"bubble-text",children:t})}function Je({text:r,sentences:t=[]}){return e.jsx(ze,{text:r})}const Me=r=>typeof r=="number"&&Number.isFinite(r)&&r>=0&&r<=100?`${Math.round(r)}%`:"N/A";function Qe(r){var n,o,l,u,h,y;const t=r.scores;if(r.error||r.stopped)return"Answer incomplete";if(!t&&r.checking)return"Checking the answer";if(!t||t.status==="unavailable")return"Source check unavailable";if((n=t.refusal)!=null&&n.refused)return t.refusal.reason_code==="not_in_records"?"Not found in museum records":"Could not verify an answer";const i=t.unsupported_count??((o=t.sentence_support)==null?void 0:o.filter(c=>!c.supported).length)??0;return((l=r.pipeline)==null?void 0:l.integrity.passed)===!1||i>0||t.hallucination_check==="Review needed"||t.hallucination_check==="Likely unsupported"?"Partly supported":((u=r.pipeline)==null?void 0:u.path)==="corrective_rag_web"?t.hallucination_check==="Passed"?"Backed by listed websites":"Partly supported":((h=r.pipeline)==null?void 0:h.integrity.passed)===!0&&(t.hallucination_check==="Passed"||(y=t.sources)!=null&&y.structured)?"Backed by the museum record":"Partly supported"}function qe({message:r}){var I,f;if(!r.text)return null;const t=r.scores,i=!t&&r.checking,n=(t==null?void 0:t.status)==="ready",o=(t==null?void 0:t.sentence_support)||[],l=(t==null?void 0:t.supported_count)??o.filter(x=>x.supported).length,u=(t==null?void 0:t.scored_sentence_count)??o.length,h=(t==null?void 0:t.unsupported_count)??(o.length?o.filter(x=>!x.supported).length:(I=t==null?void 0:t.unsupported_claims)==null?void 0:I.length),y=(f=r.pipeline)==null?void 0:f.integrity.passed,c=Qe(r),j=c==="Backed by the museum record"||c==="Backed by listed websites"?"supported":c==="Not found in museum records"||c==="Could not verify an answer"||c==="Answer incomplete"?"caution":"review";return e.jsxs("div",{className:`score-row visitor-evaluation visitor-evaluation-${j}`,role:"region","aria-label":"Answer evaluation",children:[e.jsx("span",{className:"visitor-trust-label",children:c}),!r.error&&!r.stopped&&!i&&e.jsxs("details",{className:"check-details visitor-evidence",children:[e.jsx("summary",{children:"How was this checked?"}),e.jsxs("div",{className:"check-body",children:[e.jsx("div",{className:"mg-metrics",children:!r.error&&!r.stopped&&e.jsxs(e.Fragment,{children:[e.jsxs("span",{className:"visitor-inline-metric",children:[e.jsx("strong",{children:"Faithfulness"})," ",n?Me(t==null?void 0:t.faithfulness):"N/A"]}),e.jsxs("span",{className:"visitor-inline-metric",children:[e.jsx("strong",{children:"Est. accuracy"})," ",n?Me(t==null?void 0:t.estimated_accuracy):"N/A"]}),e.jsxs("span",{className:"visitor-inline-metric",children:[e.jsx("strong",{children:"Supported"})," ",n&&u?`${l}/${u}`:"N/A"]}),e.jsxs("span",{className:"visitor-inline-metric",children:[e.jsx("strong",{children:"Unsupported"})," ",n&&u?h??0:"N/A"]}),e.jsxs("span",{className:"visitor-inline-metric",children:[e.jsx("strong",{children:"Integrity"})," ",y===!0?"Passed":y===!1?"Failed":"N/A"]}),e.jsxs("span",{className:"visitor-inline-metric",children:[e.jsx("strong",{children:"Hallucination check"})," ",n&&(t==null?void 0:t.hallucination_check)||"N/A"]})]})}),...(r.pipeline?.document_scope?.chunks||[]).map(c=>e.jsx("p",{children:c.file+" · p. "+c.page+" · "+c.chunk_id.slice(0,10)},c.chunk_id)),r.pipeline?.graph?.used&&e.jsxs("section",{children:[e.jsx("strong",{children:"Graph facts used"}),...r.pipeline.graph.facts.map((f,j)=>e.jsx("p",{children:f.statement+" · p."+f.page},j))]}),e.jsx("p",{children:"These automatic checks compare answer sentences with the sources shown. They can help you review an answer, but they do not guarantee that every detail is correct."}),!n&&e.jsx("p",{children:"The full source check is not available for this answer."}),o.length>0&&e.jsx("ul",{className:"visitor-sentence-evidence",children:o.map((x,P)=>e.jsxs("li",{children:[e.jsx("strong",{children:x.supported?"Found in the sources":"Not found in the sources"}),e.jsx("span",{children:x.sentence})]},`${P}-${x.sentence}`))})]})]})]})}// Local STT only. Bind each recording and upload to a single question.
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
        if(size>2097152)fail('size','Recording too large. Speak for a shorter time.')
        else if(data.size)parts.push(data)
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
  return text.replace(/!?\[([^\]]*)\]\([^)]*\)/g,'$1').replace(/https?:\/\/\S+/gi,' ')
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

function Ze({qaId:r}){const[t,i]=a.useState(null),[n,o]=a.useState(!1),[l,u]=a.useState("");async function h(y){if(!(n||t!==null)){o(!0),u("");try{if(!(await Se("/api/feedback",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({qa_id:r,rating:y})})).ok)throw new Error("Feedback was not saved");i(y)}catch{u("Could not save your rating. Please try again.")}finally{o(!1)}}}return e.jsxs("div",{className:"answer-feedback",role:"group","aria-label":"Rate this answer",children:[e.jsx("button",{type:"button","aria-label":"Mark answer helpful","aria-pressed":t===1,disabled:n||t!==null,onClick:()=>void h(1),children:e.jsx(Icon,{name:"like",size:17})}),e.jsx("button",{type:"button","aria-label":"Mark answer not helpful","aria-pressed":t===-1,disabled:n||t!==null,onClick:()=>void h(-1),children:e.jsx(Icon,{name:"dislike",size:17})}),t!==null&&e.jsx("span",{role:"status",children:"Thanks for your feedback."}),l&&e.jsx("span",{role:"alert",children:l})]})}function et(){return e.jsxs("svg",{"aria-hidden":"true",width:"20",height:"20",viewBox:"0 0 24 24",fill:"none",stroke:"currentColor",strokeWidth:"2",strokeLinecap:"round",children:[e.jsx("rect",{x:"9",y:"3",width:"6",height:"12",rx:"3"}),e.jsx("path",{d:"M5 11a7 7 0 0 0 14 0M12 18v3m-4 0h8"})]})}function tt(){return e.jsxs("svg",{"aria-hidden":"true",width:"19",height:"19",viewBox:"0 0 24 24",fill:"none",stroke:"currentColor",strokeWidth:"2",strokeLinecap:"round",strokeLinejoin:"round",children:[e.jsx("path",{d:"M4 9v6h4l5 4V5L8 9H4z"}),e.jsx("path",{d:"M16 9a5 5 0 0 1 0 6m2-9a9 9 0 0 1 0 12"})]})}function $e(r){try{const t=new URL(r);return t.protocol==="https:"||t.protocol==="http:"?t.hostname:""}catch{return""}}function Fe({urls:r}){const t=[...new Set(r)];return t.length?e.jsxs("div",{className:"web-source-list","aria-label":"Websites used for this answer",children:[e.jsx("span",{children:"Websites used:"}),t.map(i=>$e(i)?e.jsxs("a",{className:"web-source-link",href:i,target:"_blank",rel:"noopener noreferrer","aria-label":`${$e(i)} ↗`,children:[i," ↗"]},i):null)]}):null}function nt({message:r,artifactId,record}){var o,l,u,h,y,c,j,I;const t=r.scores,i=((o=r.pipeline)==null?void 0:o.path)==="corrective_rag_web",n=i?((l=r.pipeline)==null?void 0:l.web.urls)||((u=t==null?void 0:t.sources)==null?void 0:u.web)||[]:[];return r.error||r.stopped||!t||t.status==="unavailable"?e.jsxs(e.Fragment,{children:[e.jsx(qe,{message:r}),t?.status==="unavailable"&&pageChips(artifactId,r,record),!r.error&&!r.stopped&&e.jsx(Fe,{urls:n})]}):e.jsxs("div",{className:"answer-check",children:[e.jsx(qe,{message:r}),e.jsxs("div",{className:"score-sources","aria-label":"Answer sources",children:[!!n.length&&e.jsxs("span",{className:"source-badge internet-badge",children:["Internet · ",n.length," ",n.length===1?"source":"sources"]}),!i&&pageChips(artifactId,r,record)]}),e.jsx(Fe,{urls:n}),!((I=t.refusal)!=null&&I.refused)&&(t.hallucination_check==="Review needed"||t.hallucination_check==="Likely unsupported")&&e.jsx("div",{className:"verify-note",children:"Verify with museum staff"})]})}function it({onBackendState:r}){const t=He(),{id:i}=Ue(),[n,o]=a.useState(null),[l,u]=a.useState(""),[h,y]=a.useState(!1),[c,j]=a.useState(!1),[I,f]=a.useState(!1),[x,P]=a.useState(!1),[O,R]=a.useState(""),[E,B]=a.useState("checking"),[Q,_]=a.useState([]),[U,ee]=a.useState(""),[M,te]=a.useState(!1),[q,fe]=a.useState(""),[we,Ne]=a.useState(localStorage.getItem("museum-auto-voice")!=="false"),[be,Te]=a.useState(false),[xe,g]=a.useState(!1),[p,X]=a.useState(()=>navigator.language.toLowerCase()==="en-us"?"en-US":"en-IN"),[N,w]=a.useState(!1),[k,re]=a.useState(!0),[se,D]=a.useState(localStorage.getItem("museum-allow-web")!=="false"),v=a.useRef(null),W=a.useRef(null),$=a.useRef(null),V=a.useRef(!1),G=a.useRef(0),A=a.useRef(!1),K=a.useRef(sessionStorage.getItem("museum-session:"+i)||`visitor-${Date.now()}-${Math.random().toString(36).slice(2)}`);sessionStorage.setItem("museum-session:"+i,K.current);const he=a.useRef({autoVoice:we,readVoice:be});he.current={autoVoice:we,readVoice:be};const Ce=a.useRef(null),z=Xe(p);function pe(s){B(s?"online":"offline"),r==null||r(s)}a.useEffect(()=>{let s=!0;const m=async()=>{try{const Z=await fetch("/api/health",{cache:"no-store"});if(!Z.ok)throw new Error("Guide unavailable");const J=await Z.json();s&&(B("online"),w(!!J.qa_logging_enabled),re(!!J.roaming_rag))}catch{s&&B("offline")}},T=()=>B("offline"),H=()=>void m();m();const b=window.setInterval(()=>void m(),3e4);return window.addEventListener("offline",T),window.addEventListener("online",H),()=>{s=!1,window.clearInterval(b),window.removeEventListener("offline",T),window.removeEventListener("online",H)}},[]);const F=Ge({language:p,stopSpeech:z.stop,onText:s=>{ee(s),g(!0)},onFinal:(s,m)=>{m&&he.current.autoVoice&&ye(s,!0)}});a.useEffect(()=>()=>{var s;(s=$.current)==null||s.abort(),$.current=null,A.current=!1,W.current=null,Ce.current=null,F.cleanup(),z.stop()},[i]),a.useEffect(()=>{var J,ae;const s=++G.current;(J=$.current)==null||J.abort(),$.current=null,A.current=!1,W.current=null,te(!1),o(null),u(""),y(!1),ee(""),g(!1),_((((ae=t.state)==null?void 0:ae.uploadConversation)||[]).filter(msg=>msg.pipeline?.document_scope?.artifact_id===i));let m=!0,T=null,H=null,b=0;const Z=()=>{var ge;if(!m||s!==G.current)return;const ie=new AbortController;H=ie;const me=window.setTimeout(()=>ie.abort(),1e4),je=!!((ge=t.state)!=null&&ge.fromScan);museumApi.artifact(i||"",je&&b===0,ie.signal).then(async C=>{pe(!0);let d={};if(!C.ok)try{d=await C.json()}catch{}if(C.status===409&&String(d.message||"").toLowerCase().includes("still being prepared")&&b<20)return b+=1,m&&s===G.current&&(u(""),T=window.setTimeout(Z,1e3)),null;if(C.status===404)throw new Error(d.message||"This artifact could not be found.");if(!C.ok)throw new Error(d.message||"Could not load this artifact right now.");return C.json()}).then(C=>{C&&m&&s===G.current&&(C.id===i&&C.artifact_id===i?(u(""),o(C)):u("Scan this object again."))}).catch(C=>{if(!(!m||s!==G.current))if(C instanceof Error&&C.name==="AbortError")pe(!1),u("Artifact loading timed out. Please try again.");else if(C instanceof TypeError)pe(!1),u("Could not load this artifact. Check the connection and try again.");else{const d=C instanceof Error?C.message:"This artifact could not be found.";u(d==="Failed to fetch"?"Could not load this artifact. Check the connection and try again.":d)}}).finally(()=>window.clearTimeout(me))};return Z(),()=>{m=!1,H==null||H.abort(),T!==null&&window.clearTimeout(T)}},[i]),a.useEffect(()=>{var s;(s=v.current)==null||s.scrollIntoView({behavior:"smooth",block:"nearest"})},[Q]);function Ee(s,m,T){const H=z.active===s;return e.jsxs("div",{className:"speaker-controls",children:[e.jsx("button",{type:"button",className:"speaker-button","aria-label":"Read answer aloud",disabled:!T,onClick:()=>z.speak(s,m),children:e.jsx(tt,{})}),H&&e.jsxs(e.Fragment,{children:[e.jsx("button",{type:"button",className:"speaker-button","aria-label":z.state==="paused"?"Resume reading":"Pause reading",onClick:z.pause,children:z.state==="paused"?"▶":"Ⅱ"}),e.jsx("button",{type:"button",className:"speaker-button","aria-label":"Stop reading",onClick:z.stop,children:"■"})]})]})}function Pe(){var s;V.current=!0,(s=$.current)==null||s.abort()}async function ye(s,m=!1,T){var ge,C;if(s=s.trim(),!s||A.current||M||!n||n.id!==i)return;A.current=!0,V.current=!1,R(""),F.cancel(),z.stop(),fe(s),T||(ee(""),g(!1));const H=Q.filter(d=>d.id!==T&&!d.error&&d.text.trim()).slice(-8).map(({role:d,text:ne})=>({role:d,text:ne})),b=T||`answer-${Date.now()}-${Math.random().toString(36).slice(2)}`;W.current=b,Ce.current=b;let Z="",J=!1,ae=!1;_(T?d=>d.map(ne=>ne.id===T?{id:T,role:"assistant",text:"",checking:!0,error:!1,stopped:!1,questionText:s}:ne):d=>[...d,{role:"user",text:s,voice:m},{id:b,role:"assistant",text:"",checking:!0,questionText:s}]),te(!0);const ie=new AbortController;$.current=ie;let me=window.setTimeout(()=>ie.abort(),45e3);const je=()=>{window.clearTimeout(me),me=window.setTimeout(()=>ie.abort(),45e3)};try{const d=await museumApi.chat(Se,{artifact_id:n.id,question:s,history:H,session_id:(n.id+"-"+K.current).slice(0,96),allow_web:!1,language:p,input_mode:m?"voice":"text"},ie.signal);if(!d.ok||!d.body){(d.status>=500||d.status===503||d.status===504)&&pe(!1);let ue="Could not start an answer.";try{const Y=await d.json();Y!=null&&Y.message&&(ue=Y.message)}catch{}throw new Error(ue)}pe(!0);const ne=d.body.getReader(),oe=new TextDecoder;let ce="",ke=!1;for(;!ke;){const ue=await ne.read();je(),ke=ue.done,ce+=oe.decode(ue.value||new Uint8Array,{stream:!ke});let Y;for(;(Y=ce.indexOf(`

`))>=0;){const Le=ce.slice(0,Y);ce=ce.slice(Y+2);const le=(ge=Le.match(/^event: (.+)$/m))==null?void 0:ge[1],Re=(C=Le.match(/^data: (.+)$/m))==null?void 0:C[1];if(!Re)continue;const S=JSON.parse(Re);if(le==="token")Z+=S,_(de=>de.map(L=>L.id===b?{...L,text:L.text+S,statusText:void 0}:L));else if(le==="sources"||le==="status")_(de=>de.map(L=>L.id===b?{...L,pages:le==="status"?S.pages:S,statusText:le==="status"&&S.branch==="searching_web"?"Searching the web...":le==="status"&&S.branch==="queued"?S.position?`Waiting in queue (#${S.position})...`:"Waiting in queue...":L.statusText}:L));else if(le==="result"){z.authorize(b,S);_(de=>de.map(L=>L.id===b?{...L,result:S}:L))}else if(le==="done")J=!0,ae&&R("Answer ready. Source check complete."),_(de=>de.map(L=>{var Ae;return L.id===b?{...L,pipeline:S.pipeline,verify:((Ae=S.groundedness)==null?void 0:Ae.ok)===!1,complete:!0}:L})),W.current===b&&(W.current=null,A.current=!1,te(!1));else if(le==="scores")ae=!0,J&&R("Answer ready. Source check complete."),_(de=>de.map(L=>L.id===b?{...L,scores:S,checking:!1}:L)),m&&he.current.readVoice&&Ce.current===b&&J&&!(typeof S?.faithfulness==="number"&&S.faithfulness<72)&&z.speak(b,Z);else if(le==="error")throw new Error(typeof S=="string"?S:(S==null?void 0:S.message)||"Could not complete the answer.")}}if(!J)throw new Error("The answer stream was interrupted before completion.");ae||(m&&he.current.readVoice&&Ce.current===b&&z.speak(b,Z),_(ue=>ue.map(Y=>Y.id===b?{...Y,checking:!1,scores:{status:"unavailable",reason:"missing_scores_event"}}:Y)),R("Answer ready. The source check is unavailable."))}catch(d){if(R(V.current?"Answer stopped.":"The answer could not be completed. You can try again."),V.current)_(ne=>ne.map(oe=>oe.id===b?{...oe,text:oe.text.trim()?oe.text+" (stopped)":"Stopped.",checking:!1,stopped:!0,complete:!1}:oe));else{d instanceof TypeError&&pe(!1);const ne=d instanceof Error&&d.name==="AbortError"?"The answer timed out. Please try again.":d instanceof Error?d.message:"Something went wrong.";_(oe=>oe.map(ce=>ce.id===b?{...ce,text:ne,error:!0,checking:!1}:ce))}}finally{window.clearTimeout(me),$.current===ie&&($.current=null),W.current===b&&(W.current=null,A.current=!1,te(!1))}}if(l)return e.jsxs("div",{className:"empty",role:"alert",children:[e.jsx("p",{children:l}),e.jsx(Ie,{to:"/",children:"← Scan another artifact"})]});if(!n)return e.jsx("div",{className:"skeleton","aria-label":"Loading artifact",role:"status"});const ve=Object.entries(n.details||{}),Be=x?ve:ve.slice(0,8),De=n.summary.trim().length>70;return e.jsxs("div",{className:"artifact-page",children:[e.jsx(RecordView,{item:n,open:()=>j(!0)},n.id),e.jsxs(We,{open:c,onClose:()=>j(!1),label:`Larger image of ${n.name}`,className:"visitor-lightbox",children:[e.jsx("button",{type:"button",className:"visitor-lightbox-close","aria-label":"Close larger image",onClick:()=>j(!1),children:"Close"}),e.jsx("img",{src:n.image_url,alt:n.name}),e.jsx("p",{children:n.name})]}),e.jsxs("section",{className:"chat",id:"chat",children:[e.jsx(GuideIntro,{item:n,ask:ye}),e.jsxs("div",{className:"conversation",children:[e.jsxs("div",{className:"chat-heading",children:[e.jsxs("div",{children:[e.jsx(Icon,{name:"museum",size:26}),e.jsxs("span",{children:[e.jsx("b",{children:"Museum guide"}),e.jsx("small",{children:"Here to help you explore"})]})]}),e.jsxs("span",{className:`online visitor-connection visitor-connection-${E}`,role:"status",children:[e.jsx("span",{"aria-hidden":"true",children:"●"})," ",E==="checking"?"CHECKING":E==="online"?"ONLINE":"OFFLINE"]})]}),e.jsxs("div",{className:"messages",children:[e.jsxs("div",{className:"bubble assistant",children:["Hello! What would you like to know about ",n.name,"?"]}),Q.map((s,m)=>{var T,H,b,Z,J;return e.jsxs("div",{className:"bubble "+s.role+(((T=s.pipeline)==null?void 0:T.path)==="corrective_rag_web"?" internet-answer":""),children:[s.voice&&e.jsxs("span",{className:"voice-mark","aria-label":"Voice question",children:["🎙"," "]}),s.text?e.jsx("span",{className:"bubble-text",children:e.jsx(Je,{text:displayAnswer(s,n.id),sentences:(H=s.scores)==null?void 0:H.sentence_support})}):e.jsx("span",{className:"typing",children:s.statusText||e.jsxs(e.Fragment,{children:["Thinking",e.jsx("span",{children:"..."})]})}),(b=s.pages)!=null&&b.length&&!s.scores&&((Z=s.pipeline)==null?void 0:Z.path)!=="corrective_rag_web"&&s.statusText!=="Searching the web..."?e.jsx("div",{className:"sources",children:pageChips(n.id,s,n)}):null,s.role==="user"&&interpretation(Q[m+1]?.pipeline?.query,ye),s.role==="assistant"&&e.jsx(nt,{message:s,artifactId:n.id,record:n}),s.role==="assistant"&&((J=s.scores)==null?void 0:J.qa_id)&&e.jsx(Ze,{qaId:s.scores.qa_id}),s.role==="assistant"&&!s.error&&!s.stopped&&Ee(s.id||String(m),s.text,!!(s.text&&s.result?.audio_ready)),s.verify&&!s.scores&&e.jsx("div",{className:"verify-note",children:"Please verify with museum staff."}),s.error&&e.jsx("button",{type:"button",className:"retry",onClick:()=>void ye(s.questionText||q,!1,s.id),children:"Retry"})]},s.id||m)}),e.jsx("div",{ref:v})]}),z.hint&&e.jsx("p",{className:"voice-hint",role:"status",children:z.hint}),e.jsx(VoicePanel,{mic:F,speaker:z,busy:M,draft:U}),e.jsxs("details",{className:"voice-settings",children:[e.jsx("summary",{children:"Voice settings"}),e.jsxs("label",{children:[e.jsx("input",{type:"checkbox",checked:we,onChange:s=>{Ne(s.target.checked),localStorage.setItem("museum-auto-voice",String(s.target.checked))}})," ","Auto-send voice questions"]}),e.jsxs("label",{children:[e.jsx("input",{type:"checkbox",checked:be,onChange:s=>{Te(s.target.checked),!s.target.checked&&z.stop()}})," ","Read replies to voice questions aloud"]}),e.jsxs("label",{children:["Speech language"," ",e.jsxs("select",{value:p,onChange:s=>X(s.target.value),children:[e.jsx("option",{value:"en-IN",children:"English (India)"}),e.jsx("option",{value:"en-US",children:"English (United States)"})]})]}),e.jsx("p",{className:"voice-privacy",children:F.usingBrowser?"Browser speech recognition may send audio to its provider.":"Server speech recognition stays on this computer."})]}),e.jsxs("form",{onSubmit:s=>{s.preventDefault(),ye(U,xe)},className:"chat-form",children:[e.jsx("label",{className:"sr-only",htmlFor:"question",children:"Your question"}),e.jsx("input",{id:"question",maxLength:2e3,placeholder:"Ask a question…",value:U,onChange:s=>ee(s.target.value)}),e.jsx("button",{type:"button",className:"mic-button "+(F.listening?"listening":""),"aria-label":"Speak your question","aria-pressed":F.listening,title:F.reason||(F.listening?"Stop recording and transcribe":"Speak your question"),disabled:!F.canListen||F.starting||M,onClick:()=>F.listening?F.stop():void F.start(U),children:F.listening?"■":e.jsx(et,{})}),e.jsx("button",{type:M?"button":"submit",className:M?"send-button stop-button":"send-button",disabled:!M&&!U.trim(),"aria-label":M?"Stop generating":"Send question",title:M?"Stop generating":"Send question",onClick:M?Pe:void 0,children:M?"■":"↑"})]}),e.jsx("span",{className:"sr-only",role:"status","aria-live":"polite","aria-atomic":"true",children:O}),e.jsx("div",{className:"voice-status",role:"status","aria-live":"polite",children:[F.status,!window.isSecureContext&&window.location.protocol==="http:"&&e.jsx("a",{href:"http://127.0.0.1:"+(window.location.port||"8000")+window.location.pathname+window.location.search+window.location.hash,children:"Open this artwork on the museum PC to enable the microphone"})]}),e.jsx("p",{className:"chat-foot",children:"Answers are based on the museum’s available records."}),N&&e.jsx("p",{className:"privacy-note",children:"Questions are stored anonymously to improve the guide."})]})]})]})}export{it as default};

// Injected in the existing artifact module with its own JSX runtime and React.
// Relocate an exact backend citation to its matching source control. Keep
// unmatched references, unverified answers and all visitor input verbatim.
function displayAnswer(message,id){
  const scope=message.pipeline?.document_scope
  let text=message.text
  if(message.role!=='assistant'||message.error||message.stopped||message.scores?.refusal?.refused||
     !scope?.verified||scope.artifact_id!==id)return text
  const sources=Object.values(scope.sources||{})
  for(const ref of message.result?.citations||[]){
    if(sources.some(source=>source.file===ref.filename&&source.page===ref.page)){
      text=text.replaceAll(' ['+ref.filename+' p. '+ref.page+']','')
    }
  }
  return text
}
function PageButton({id,page,source,passages=[],fields=[]}) {
  const [visible,setVisible]=a.useState(false)
  return e.jsxs(e.Fragment,{children:[
    e.jsx("small",{className:"qr-evidence-file",children:fields.length?"Catalogue · "+fields.map(([name])=>name).join(", "):source.file}),
    e.jsx("button",{type:"button",className:"page-chip","aria-haspopup":"dialog",title:source.file+" · Page "+source.page,
      onClick:()=>setVisible(true),children:"p. "+source.page}),
    visible&&e.jsx(SourceDialog,{id,page,source,passages,fields,close:()=>setVisible(false)})
  ]})
}
function pageChips(id,message,record){
  if(message.error||message.stopped||message.scores?.refusal?.refused||message.pipeline?.path==="corrective_rag_web")return null
  const scope=message.pipeline?.document_scope
  if(!scope?.verified || !scope.sources || scope.artifact_id!==id)return null
  const refs=message.pipeline?.citations||{}
  const cited=Object.keys(scope.sources).filter(key=>(message.result?.citations||[]).some(ref=>
    scope.sources[key].file===ref.filename&&scope.sources[key].page===ref.page))
  const pages=[...new Set([...(message.pages||[]),...(message.scores?.sources?.museum||[]),...Object.keys(refs),...cited].map(Number))]
  if(!pages.length)return null
  return pages.filter(page=>scope.sources[page]).map(page=>{
    const source=scope.sources[page]
    // Some facts come from catalogue fields absent from the PDF text. Keep
    // these distinct from verbatim passages and scoped to this exact record.
    const keys=new Set((message.result?.citations||[])
      .filter(c=>c.filename===source.file&&c.page===source.page&&c.section?.startsWith('metadata.'))
      .map(c=>c.section.split('.')[1]))
    const fields=record?.id===id?Object.entries({Title:record.name,...record.details})
      .filter(([name])=>keys.has(name.toLowerCase().replace(/[^a-z0-9]+/g,'_'))):[]
    return e.jsx(PageButton,{id,page,source,passages:refs[page],fields},page)
  })
}
function highlightText(text,passages) {
  const slices=[]
  const lower=text.toLowerCase()
  for(const value of passages){
    const phrase=value.trim().replace(/\s+/g," ")
    const offset=lower.indexOf(phrase.toLowerCase())
    if(offset>=0&&phrase)slices.push([offset,offset+phrase.length])
  }
  let pos=0
  const parts=[]
  for(const [start,end] of slices.sort((x,y)=>x[0]-y[0])){
    if(start<pos)continue
    parts.push(text.slice(pos,start),e.jsx("mark",{children:text.slice(start,end)},start))
    pos=end
  }
  return [...parts,text.slice(pos)]
}
function SourceDialog({id,page,source,passages,fields,close}){
  const ref=a.useRef(null)
  const [data,setData]=a.useState(null)
  const [failed,setFailed]=a.useState(false)
  a.useEffect(()=>{
    const dialog=ref.current, abort=new AbortController()
    dialog.showModal()
    museumApi.source(id,page,abort.signal).then(d=>{if(!abort.signal.aborted)setData(d)})
      .catch(()=>{if(!abort.signal.aborted)setFailed(true)})
    return ()=>{abort.abort();dialog.close()}
  },[id,page])
  a.useEffect(()=>{if(data)ref.current?.querySelector("mark")?.scrollIntoView({block:"center"})},[data])
  return e.jsxs("dialog",{className:"record-source",ref,"aria-label":"Source",onCancel:close,
    onClick:event=>{if(event.target===ref.current)close()},children:[
      e.jsxs("header",{children:[
        e.jsxs("div",{children:[e.jsx("small",{children:"SOURCE   /   "+id+"   /   PAGE "+page}),e.jsx("h2",{children:data?.title||"Source"})]}),
        e.jsx("button",{type:"button",className:"page-chip",onClick:close,children:"Close"})]}),
      e.jsxs("article",{children:[
        fields.length>0&&e.jsxs("section",{className:"mg-source-fields",children:[
          e.jsx("h3",{children:"Museum catalogue"}),
          ...fields.map(([name,value])=>e.jsxs("p",{children:[name," · ",e.jsx("mark",{children:value})]},name))
        ]}),
        e.jsx("h3",{children:"PDF text · "+source.file+" · Page "+source.page}),
        failed?"This page is unavailable. Close and try again.":data?highlightText(data.text,passages):"Loading source…"
      ]}),
    ]})
}

function interpretation(q,ask){if(!q?.interpreted_as&&!q?.alternatives?.length)return null;return e.jsxs("div",{className:"interpreted",children:[q.interpreted_as&&e.jsx("small",{children:"Understood as: "+q.interpreted_as}),...q.alternatives.map(v=>e.jsx("button",{type:"button",className:"page-chip",onClick:()=>ask(v),children:v},v))]})}
import { r as React, L as Link, c as useLocation } from "./index-EerCaxE5-c6bdbeaca1.js";
import { Icon, SaveButton } from "./gallery-c6bdbeaca1.js";
function RecordView({ item, open }) {
    const qr = React.useRef();
    const previous = useLocation().state?.fromList;
    React.useEffect(() => { document.title = item.name + ' · Museum Guide'; }, [item.name]);
    const back = previous === '/saved' || previous?.startsWith('/collection?') ? previous : '/collection';
    const [failed, fail] = React.useState(false);
    const details = item.details || {};
    const uploaded = item.source === 'uploaded';
    const primary = ['Date', 'Culture or place', 'Materials and technique', 'Accession number'].filter(k => details[k]);
    const other = Object.keys(details).filter(k => !primary.includes(k) && k !== 'Maker' && k !== 'Object type');
    const summary = item.summary?.trim();
    const generated = summary?.startsWith('The catalogue lists ');
    const rows = keys => React.createElement("dl", null, keys.map(key => React.createElement("div", { key: key },
        React.createElement("dt", null, key === 'Materials and technique' ? 'Medium' : key),
        React.createElement("dd", null, details[key]))));
    return React.createElement("div", { className: "mg-object" },
        React.createElement("div", { className: "mg-breadcrumbs" },
            React.createElement(Link, { className: "mg-link", to: back },
                React.createElement(Icon, { name: "left", size: 18 }),
                back === '/saved' ? 'Saved' : 'Collection'),
            React.createElement(Link, { className: "mg-link", to: "/" },
                React.createElement(Icon, { name: "scan", size: 18 }),
                "Scan another")),
        React.createElement("section", { className: "mg-record" },
            React.createElement("div", { className: "mg-mat" }, failed ? React.createElement("span", null, "Image temporarily unavailable") : React.createElement("button", { type: "button", className: "visitor-image-open", onClick: open, "aria-label": 'View a larger image of ' + item.name },
                React.createElement("img", { src: item.image_url, alt: item.name, onError: () => fail(true) }),
                React.createElement("span", { className: "mg-circle" },
                    React.createElement(Icon, { name: "expand" })))),
            React.createElement("div", { className: "mg-info" },
                React.createElement("div", { className: "mg-category" }, [details['Object type'], item.id].filter(Boolean).join('   /   ')),
                React.createElement("h1", null, item.name),
                details.Maker && React.createElement("p", { className: "mg-maker" }, details.Maker),
                uploaded && React.createElement("p", null,
                    "Community contribution ",
                    item.uploaded_at && ' · ' + new Date(item.uploaded_at * 1000).toLocaleDateString()),
                summary && !generated && React.createElement("p", { className: "mg-summary" }, summary),
                primary.length > 0 && rows(primary),
                (other.length > 0 || generated) && React.createElement("details", null,
                    React.createElement("summary", null, "More about this object"),
                    generated && React.createElement("p", { className: "mg-summary" }, summary),
                    rows(other)),
                React.createElement("div", { className: "mg-actions" },
                    React.createElement("button", { className: "mg-action", onClick: () => {
                            document.getElementById('chat')?.scrollIntoView({ block: 'start' });
                            document.getElementById('question')?.focus({ preventScroll: true });
                        } },
                        React.createElement(Icon, { name: "chat" }),
                        "Ask the guide"),
                    React.createElement(SaveButton, { item: item, label: true }),
                    item.qr_url && React.createElement("button", { type: "button", className: "mg-action mg-secondary", "aria-label": "Show QR code", title: "Show QR code", onClick: () => qr.current.showModal() },
                        React.createElement(Icon, { name: "scan" }))))),
        React.createElement("dialog", { ref: qr, "aria-labelledby": "qr-title", className: "mg-dialog mg-qr" },
            React.createElement("div", { className: "mg-title-row" },
                React.createElement("h2", { id: "qr-title" }, "Artwork QR code"),
                React.createElement("button", { className: "mg-circle", onClick: () => qr.current.close(), "aria-label": "Close QR code" },
                    React.createElement(Icon, { name: "close" }))),
            React.createElement("img", { loading: "lazy", src: item.qr_url, alt: 'QR code for ' + item.name }),
            React.createElement("p", null,
                "Scan this code in Museum Guide to open ",
                React.createElement("em", null, item.name),
                "."),
            React.createElement("a", { className: "mg-link", href: item.qr_url, download: item.id + '.png' }, "Download QR code")));
}
function GuideIntro({ item, ask }) {
    const prompts = [];
    const details = item.details || {};
    if (details.Date)
        prompts.push('When was this made?');
    if (details['Materials and technique'])
        prompts.push('What materials were used?');
    if (details['Culture or place'])
        prompts.push('Where was this created?');
    return React.createElement("div", { className: "mg-guide-intro" },
        React.createElement("h2", null, "Ask the guide"),
        React.createElement("p", null,
            "Explore ",
            React.createElement("em", null, item.name),
            " with answers drawn from the museum\u2019s records."),
        React.createElement("div", { className: "mg-prompts" }, prompts.map(q => React.createElement("button", { type: "button", key: q, onClick: () => ask(q, false) }, q))));
}
