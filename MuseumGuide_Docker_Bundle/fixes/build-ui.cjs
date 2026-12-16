// The supplied Docker export contains Vite output only. Fail on a different
// build instead of silently producing a mix of old and new frontend code.
const fs = require('node:fs')
const path = require('node:path')
const {createHash} = require('node:crypto')
const {execFileSync} = require('node:child_process')
const root = path.resolve(__dirname, '../../docker-image-source/frontend/dist')
const out = path.join(__dirname, 'dist')
const assets = fs.readdirSync(path.join(root, 'assets')).filter(f => f.endsWith('.js'))
const files = new Map()
const ts=require(path.resolve(__dirname,'../../github-source/app/mobile/node_modules/typescript'))
const program=ts.createProgram([path.join(__dirname,'museum-api.ts')],{
  module:ts.ModuleKind.ESNext,target:ts.ScriptTarget.ES2022,types:[],strict:true,skipLibCheck:true
})
const diagnostics=ts.getPreEmitDiagnostics(program)
if(diagnostics.length)throw Error(diagnostics.map(d=>ts.flattenDiagnosticMessageText(d.messageText,' ')).join('\n'))
program.emit(undefined,(_,code)=>files.set('assets/museum-api.js',code))
files.set('assets/sources.css',fs.readFileSync(path.join(__dirname,'sources.css'),'utf8'))
// Reuse the shipped jsQR decoder without importing the DOM-only React entry in a worker.
const decoder=fs.readFileSync(path.join(root,'assets',assets.find(n=>n.startsWith('jsQR-'))),'utf8')
const core=decoder.slice(decoder.indexOf('var E0={exports:'),decoder.indexOf('var B0=E0.exports'))
if(!core.startsWith('var E0=')||!core.endsWith('})(E0);'))throw Error('Unexpected jsQR build')
files.set('assets/qr-worker.js','const A0=self;'+core+`
  self.onmessage=({data:{data,width,height}})=>{
    self.postMessage(E0.exports(data,width,height,{inversionAttempts:'attemptBoth'})?.data||null)
  }`)
for (const name of ['index.html', ...assets.map(f => 'assets/' + f)]) {
  let text = fs.readFileSync(path.join(root, name), 'utf8')
  function replace(left, right, contents) {
    const start = text.indexOf(left)
    const stop = right ? text.indexOf(right, start + left.length) : start + left.length
    if (start === -1 || stop === -1 || text.indexOf(left, start + 1) >= 0)
      throw new Error('Unexpected build in ' + name + ' at ' + left)
    text = text.slice(0, start) + contents + text.slice(stop)
  }
  const edit = (before, after) => replace(before, null, after)
  const cut = (left, right) => replace(left, right, '')
  if(name==='index.html') edit('</head>','<link rel="stylesheet" href="/assets/sources.css"></head>')
  if(/^assets\/(ScanPage|ArtifactPage|ManagerPage)-/.test(name))
    text='import {museumApi} from "./museum-api.js";\n'+text
  if (name.startsWith('assets/ScanPage-')) {
    const controller = fs.readFileSync(path.join(__dirname,'scan-controller.js'),'utf8')
    replace('const re=8*1024*1024,ae=2500;', 'e.jsxs("div",{className:"scan-layout"', controller + `
      function se({onBackendState:s}){
        const {video:v,upload:_,photo:S,phase,status,scan,cancel,capture,permission,known,problem,blocked,insecure,offline,torch,toggleTorch,changeCamera,multiple}=useScanner(i,z,Y,B(),s)
        const [K,M]=i.useState(false)
        const T=phase==="live"
        const busy=phase==="reading"||phase==="matching"||phase==="starting"
        const label=T?"Stop":phase==="starting"?"Starting camera…":phase==="paused"?"Tap to resume":phase==="failed"?"Try again":"Scan QR code"
        const denied=!blocked&&(permission==="denied"||["NotAllowedError","PermissionDeniedError"].includes(problem))
        return `)
    replace('!T&&e.jsxs("div",{className:"camera-placeholder"', 'e.jsxs("p",{className:`scan-status', `
        !T&&e.jsxs("div",{className:"camera-placeholder",children:[
          e.jsx(J,{}),e.jsx("p",{children:phase==="starting"?"Starting camera…":"Camera preview"})
        ]}),T&&e.jsx("div",{className:"scan-line","aria-hidden":"true"})]}),`)
    replace('e.jsxs("p",{className:`scan-status', 'e.jsxs("button",{type:"button",className:"button dark",onClick:', `
        offline&&e.jsx("p",{role:"alert",className:"scan-status",children:"Guide offline. Reconnecting automatically…"}),
        e.jsx("p",{role:problem?"alert":"status",className:"scan-status",
          children:phase==="idle"&&blocked?"Camera blocked by site policy (Permissions-Policy).":
          phase==="idle"&&denied?"Camera blocked for this site — allow it in the address-bar lock menu.":
          phase==="idle"&&insecure?"Live video needs HTTPS or localhost. On a phone, tap Scan QR code to take a photo.":status}),
        denied&&e.jsxs("details",{open:!!problem,style:{fontSize:"14px",lineHeight:1.5,marginBottom:14},children:[
          e.jsx("summary",{children:"Allow camera access"}),
          e.jsx("p",{children:"Chrome — click the controls icon beside the address → Site settings → Camera → Allow."}),
          e.jsx("p",{children:"Edge — click the lock or site info icon → Permissions for this site → Camera → Allow."}),
          e.jsx("p",{children:"Brave — click the site controls or lock icon → Site settings → Camera → Allow."}),
          e.jsx("p",{children:"Reload this page, then select Scan QR code."})]}),
        problem&&!known&&e.jsxs("details",{children:[e.jsx("summary",{children:"Error details"}),problem]}),
        T&&torch!==null&&e.jsx("button",{type:"button",className:"button",onClick:toggleTorch,children:torch?"Turn torch off":"Turn torch on"}),
        T&&multiple&&e.jsx("button",{type:"button",className:"button",onClick:changeCamera,children:"Switch camera"}),
        e.jsx("input",{ref:capture,type:"file",accept:"image/*",capture:"environment",hidden:true,
          onChange:event=>S(event.target.files?.[0],"camera")}),
        e.jsxs("button",{type:"button",className:"button dark camera-action","aria-controls":"camera-preview",
          "aria-label":label, disabled:busy, onClick:()=>T?cancel():scan(),
          children:[e.jsx(J,{}),label]}),
        `)
    cut(',e.jsxs("form",{className:"scan-paste visitor-scan-paste"', ']}),e.jsxs("div",{className:"scan-bottom"')
  }
  if (name.startsWith('assets/ArtifactPage-')) {
    replace('function Ge(r){','function Ze(',fs.readFileSync(path.join(__dirname,'voice.js'),'utf8')+'\n')
    edit('e.jsxs("details",{className:"voice-settings"', 'e.jsx(VoicePanel,{mic:F,speaker:z,busy:M,draft:U}),e.jsxs("details",{className:"voice-settings"')
    edit('!!(s.complete&&s.scores)','!!s.text')
    edit('S.status==="ready"&&typeof S.faithfulness=="number"&&S.faithfulness>=72&&z.speak(b,Z)','!(typeof S?.faithfulness==="number"&&S.faithfulness<72)&&z.speak(b,Z)')
    edit('ae||(_(ue=>ue.map','ae||(m&&he.current.readVoice&&Ce.current===b&&z.speak(b,Z),_(ue=>ue.map')
    edit('A.current=!1,W.current=null,F.cleanup()', 'A.current=!1,W.current=null,Ce.current=null,F.cleanup()')
    edit('y(!1),_(((ae=t.state)', 'y(!1),ee(""),g(!1),_(((ae=t.state)')
    text+='\n'+fs.readFileSync(path.join(__dirname,'source-panel.js'),'utf8')
    replace('fetch("/api/artifacts/"+encodeURIComponent(i||"")', '.then(async C=>{pe(!0);', 'museumApi.artifact(i||"",je&&b===0,ie.signal)')
    cut(',a.useEffect(()=>{if(!n)return;const s=new AbortController,m=window.setTimeout(()=>s.abort(),5e3)', ';function Ee(s,m,T)')
    replace('await Se("/api/chat",', 'artifact_id:n.id,question:s,history:H', 'await museumApi.chat(Se,{')
    edit('input_mode:m?"voice":"text"}),signal:ie.signal});if(!d.ok||!d.body)', 'input_mode:m?"voice":"text"},ie.signal);if(!d.ok||!d.body)')
    edit('s.role==="assistant"&&e.jsx(nt,{message:s})',
         's.role==="user"&&interpretation(Q[m+1]?.pipeline?.query,ye),s.role==="assistant"&&e.jsx(nt,{message:s})')
    edit('className:"check-body",children:[e.jsx("p",{children:"These automatic checks',
         'className:"check-body",children:[...(r.pipeline?.document_scope?.chunks||[]).map(c=>e.jsx("p",{children:c.file+" · p. "+c.page+" · "+c.chunk_id.slice(0,10)},c.chunk_id)),r.pipeline?.graph?.used&&e.jsxs("section",{children:[e.jsx("strong",{children:"Graph facts used"}),...r.pipeline.graph.facts.map((f,j)=>e.jsx("p",{children:f.statement+" · p."+f.page},j))]}),e.jsx("p",{children:"These automatic checks')
    text+='\nfunction interpretation(q,ask){if(!q?.interpreted_as&&!q?.alternatives?.length)return null;return e.jsxs("div",{className:"interpreted",children:[q.interpreted_as&&e.jsx("small",{children:"Understood as: "+q.interpreted_as}),...q.alternatives.map(v=>e.jsx("button",{type:"button",className:"page-chip",onClick:()=>ask(v),children:v},v))]})}'
    edit('C&&m&&s===G.current&&(u(""),o(C))','C&&m&&s===G.current&&(C.id===i&&C.artifact_id===i?(u(""),o(C)):u("Scan this object again."))')
    edit('!s||A.current||M||!n)return;', '!s||A.current||M||!n||n.id!==i)return;')
    edit('sessionStorage.getItem("museum-session")', 'sessionStorage.getItem("museum-session:"+i)')
    edit('sessionStorage.setItem("museum-session",K.current)', 'sessionStorage.setItem("museum-session:"+i,K.current)')
    edit('session_id:K.current,allow_web:', 'session_id:(n.id+"-"+K.current).slice(0,96),allow_web:')
    edit('_(((ae=t.state)==null?void 0:ae.uploadConversation)||[])','_((((ae=t.state)==null?void 0:ae.uploadConversation)||[]).filter(msg=>msg.pipeline?.document_scope?.artifact_id===i))')
    edit('function nt({message:r})','function nt({message:r,artifactId})')
    replace('!i&&((h=t.sources)', ']}),e.jsx(Fe,{urls:n})', '!i&&pageChips(artifactId,r)')
    edit('e.jsx(nt,{message:s})', 'e.jsx(nt,{message:s,artifactId:n.id})')
    edit('s.pages.map(ae=>e.jsxs("span",{children:["Found it on p.",ae]},ae))','pageChips(n.id,s)')
    edit('!t||t.status==="unavailable"?e.jsxs(e.Fragment,{children:[e.jsx(qe,{message:r}),',
         '!t||t.status==="unavailable"?e.jsxs(e.Fragment,{children:[e.jsx(qe,{message:r}),t?.status==="unavailable"&&pageChips(artifactId,r),')
    cut('function st(r){', 'function Fe({urls:r})')
    edit(',_e=st(n)', '')
    cut(',Q.length===0&&_e.length>0&&e.jsx("div",{className:"suggestions"', ',z.hint&&e.jsx(')
    cut(',!k&&e.jsxs("label",{className:"web-consent"', ',e.jsxs("form",{onSubmit')
    edit('allow_web:k?!1:se', 'allow_web:!1')
    replace('n.pdf_url&&e.jsx("a",{className:"document-download"', ',e.jsx("div",{className:"eyebrow small",children:"THE STORY IN BRIEF"', 'null')
  }
  if (name.startsWith('assets/ManagerPage-')) {
    edit('e.jsx("h1",{children:"Manager dashboard"})','e.jsx("h1",{children:"Manager dashboard"}),e.jsx(CheckPipeline,{}),e.jsx(Knowledge,{})')
    text+=`
      function Knowledge(){
        const [data,set]=i.useState({status:"Loading",documents:[]})
        const [open,toggle]=i.useState(false)
        async function refresh(post=false){
          try{
            const r=await k("/api/manager/knowledge"+(post?"/rescan":""),{method:post?"POST":"GET"})
            if(!r.ok)throw Error()
            const response=await r.json()
            set(old=>({...old,...response}))
          }catch{set(old=>({...old,status:"Unavailable"}))}
        }
        i.useEffect(()=>{refresh();if(open){const t=setInterval(()=>refresh(),5000);return()=>clearInterval(t)}},[open])
        return e.jsxs("details",{className:"pipeline-result",onToggle:x=>toggle(x.currentTarget.open),children:[
          e.jsx("summary",{children:"Knowledge · "+data.documents.length+" folders · "+data.status+(data.errors?" · "+data.errors+" need attention":"")}),
          e.jsx("button",{className:"page-chip",onClick:()=>refresh(true),children:"Rescan now"}),
          open&&e.jsx("div",{style:{maxHeight:"22rem",overflow:"auto"},children:data.documents.map(d=>
            e.jsxs("details",{children:[e.jsx("summary",{children:d.folder+" · "+d.status+" · v"+d.index_version}),
              e.jsx("p",{children:[d.error,d.artifacts.join(", "),d.chunks+" chunks",d.edges+" facts",d.unattributed+" unattributed"].filter(Boolean).join(" · ")}),
              d.files.map(f=>e.jsx("div",{children:f.name+(f.error?" · "+f.error:"")+(f.flagged?" · instructions filtered":"")},f.name))]},d.folder))})]})
      }
      function CheckPipeline(){
        const [busy,setBusy]=i.useState(false),[message,setMessage]=i.useState("")
        const task=i.useRef(null)
        i.useEffect(()=>()=>task.current?.abort(),[])
        async function check(){
          if(busy)return
          const c=task.current=new AbortController()
          const timer=setTimeout(()=>c.abort(),12000)
          setBusy(true)
          try{
            const report=await museumApi.check(c.signal)
            setMessage(report.status+" · "+Object.entries(report.stages).map(([k,v])=>k+" "+v.status+" ("+v.ms+" ms)").join(" · "))
          }catch{setMessage("Pipeline check unavailable. Try again.")}
          finally{clearTimeout(timer);setBusy(false)}
        }
        return e.jsxs("div",{className:"pipeline-result",children:[
          e.jsx("button",{type:"button",className:"page-chip",disabled:busy,onClick:check,children:busy?"Checking…":"Check pipeline"}),
          e.jsx("div",{role:"status",children:message})]})
      }`
    cut('Array.isArray(n.suggestions)&&n.suggestions.length', 'Array.isArray(n.table)&&n.table.length')
  }
  if (name.startsWith('assets/index-')) {
    // A normal navigation lets the secondary stack redirect before any
    // credentials are typed. Never redirect an authentication POST.
    edit('E.jsx(ot,{onClick:r,to:"/login",children:"Staff sign in"})',
         'E.jsx("a",{onClick:r,href:"/login",children:"Staff sign in"})')
    replace('async function o(){try{const s=await fetch("/api/auth/me"', 'return E.jsx(qc.Provider', `
      const revision=g.useRef(0);
      const o=g.useCallback(async function refresh(){
        const rev=++revision.current;
        try {
          const res=await fetch("/api/auth/me",{credentials:"same-origin",cache:"no-store"});
          if(!res.ok) throw new Error("Sign-in status unavailable");
          const user=await res.json();
          if(rev===revision.current){nn=user.csrf_token||""; n(user)}
        }catch{
          if(rev===revision.current){nn=""; n({guest:true,role:"AUDIENCE"})}
        }finally{if(rev===revision.current)l(false)}
      },[]);
      g.useEffect(()=>{o()},[o]);
      async function i(username,password){
        const res=await fetch("/api/auth/login",{method:"POST",headers:{"Content-Type":"application/json"},
          body:JSON.stringify({username:username.trim(),password}),credentials:"same-origin"});
        if(res.status===429) throw new Error("Too many sign-in attempts. Wait a few minutes and try again.");
        if(res.status>=500) throw new Error("Staff sign-in is temporarily unavailable. Please retry shortly.");
        if(!res.ok) throw new Error("Check your username and password. After repeated attempts, wait 15 minutes.");
        const user=await res.json();
        ++revision.current; nn=user.csrf_token||""; n({...user,guest:false,auth_enabled:true}); l(false);
        return user;
      }
      async function u(){
        const res=await Oh("/api/auth/logout",{method:"POST"});
        if(res.ok) nn="";
        await o();
      }
    `)
  }
  files.set(name,text)
}
const version = createHash('sha256').update([...files.values()].join('')).digest('hex').slice(0,10)
function versioned(text) {
  for (const asset of [...assets,'qr-worker.js','museum-api.js']) text = text.replaceAll(asset, asset.slice(0,-3) + '-' + version + '.js')
  return text.replaceAll('sources.css','sources-'+version+'.css')
}
for (const [name,source] of files) {
  if (name.endsWith('.js')) execFileSync(process.execPath,['--input-type=module','--check'],{input:versioned(source)})
}
if(process.argv.includes('--check')){console.log('Checked',version);process.exit(0)}
fs.cpSync(root,out,{recursive:true,filter:src=>!src.endsWith('.js')&&!src.endsWith('index.html')})
// Write the entry point last so a refresh never references missing modules.
for (const [name,source] of [...files].reverse()) fs.writeFileSync(path.join(out,versioned(name)),versioned(source))
console.log('Verified and built', assets.length, 'modules', version)
