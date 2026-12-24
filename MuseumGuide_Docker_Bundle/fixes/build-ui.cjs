// The supplied Docker export contains Vite output only. Fail on a different
// build instead of silently producing a mix of old and new frontend code.
const fs = require('node:fs')
const path = require('node:path')
const {createHash} = require('node:crypto')
const {execFileSync} = require('node:child_process')
const root = path.resolve(__dirname, '../../docker-image-source/frontend/dist')
// A separate release directory keeps the superseded upload UI out of the new image.
const out = path.join(__dirname, 'folder-dist')
const assets = fs.readdirSync(path.join(root, 'assets')).filter(f => f.endsWith('.js'))
const files = new Map()
const compiler=path.resolve(__dirname,'../../app/mobile/node_modules/typescript')
const ts=require(fs.existsSync(compiler)?compiler:'typescript')
const program=ts.createProgram([path.join(__dirname,'museum-api.ts')],{
  module:ts.ModuleKind.ESNext,target:ts.ScriptTarget.ES2022,types:[],strict:true,skipLibCheck:true
})
const diagnostics=ts.getPreEmitDiagnostics(program)
if(diagnostics.length)throw Error(diagnostics.map(d=>ts.flattenDiagnosticMessageText(d.messageText,' ')).join('\n'))
program.emit(undefined,(_,code)=>files.set('assets/museum-api.js',code))
function jsx(name) {
  const source=fs.readFileSync(path.join(__dirname,name+'.jsx'),'utf8')
  const result=ts.transpileModule(source,{fileName:name+'.jsx',reportDiagnostics:true,
    compilerOptions:{jsx:ts.JsxEmit.React,jsxFactory:'React.createElement',
      target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.ESNext}})
  if(result.diagnostics.length)throw Error(result.diagnostics.map(d=>ts.flattenDiagnosticMessageText(d.messageText,' ')).join('\n'))
  return result.outputText
}
const shared=['gallery','desk','management','uploads','documents','folders']
for(const file of shared) files.set('assets/'+file+'.js',jsx(file))
files.set('assets/sources.css',['sources','gallery','staff','desk','management','uploads','documents'].map(file=>fs.readFileSync(path.join(__dirname,file+'.css'),'utf8')).join('\n'))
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
  if(name==='index.html') {
    edit('initial-scale=1.0','initial-scale=1.0, viewport-fit=cover')
    edit('<title>Museum Artifact Guide</title>','<title>Museum Guide</title>')
    edit('</head>','<link rel="stylesheet" href="/assets/sources.css"></head>')
  }
  if(/^assets\/(ScanPage|ArtifactPage)-/.test(name))
    text='import {museumApi} from "./museum-api.js";\n'+text
  if (name.startsWith('assets/ScanPage-')) {
    const controller = fs.readFileSync(path.join(__dirname,'scan-controller.js'),'utf8')
    replace('const re=8*1024*1024,ae=2500;', 'export{se as default}', controller + '\n' + jsx('home'))
  }
  if (name.startsWith('assets/CollectionPage-')) text=jsx('collection')
  if (name.startsWith('assets/ArtifactPage-')) {
    replace('function Ge(r){','function Ze(',fs.readFileSync(path.join(__dirname,'voice.js'),'utf8')+'\n')
    edit('e.jsxs("details",{className:"voice-settings"', 'e.jsx(VoicePanel,{mic:F,speaker:z,busy:M,draft:U}),e.jsxs("details",{className:"voice-settings"')
    edit('!!(s.complete&&s.scores)','!!(s.text&&s.result?.audio_ready)')
    edit('localStorage.getItem("museum-read-voice")!=="false"','false')
    edit('Te(s.target.checked),localStorage.setItem("museum-read-voice",String(s.target.checked))','Te(s.target.checked),!s.target.checked&&z.stop()')
    edit('"Read answers aloud"','"Read replies to voice questions aloud"')
    edit('placeholder:"Ask anything about this object…"','placeholder:"Ask a question…"')
    edit('S.status==="ready"&&typeof S.faithfulness=="number"&&S.faithfulness>=72&&z.speak(b,Z)','!(typeof S?.faithfulness==="number"&&S.faithfulness<72)&&z.speak(b,Z)')
    edit('ae||(_(ue=>ue.map','ae||(m&&he.current.readVoice&&Ce.current===b&&z.speak(b,Z),_(ue=>ue.map')
    edit('A.current=!1,W.current=null,F.cleanup()', 'A.current=!1,W.current=null,Ce.current=null,F.cleanup()')
    edit('y(!1),_(((ae=t.state)', 'y(!1),ee(""),g(!1),_(((ae=t.state)')
    text+='\n'+fs.readFileSync(path.join(__dirname,'source-panel.js'),'utf8')
    replace('fetch("/api/artifacts/"+encodeURIComponent(i||"")', '.then(async C=>{pe(!0);', 'museumApi.artifact(i||"",je&&b===0,ie.signal)')
    cut(',a.useEffect(()=>{if(!n)return;const s=new AbortController,m=window.setTimeout(()=>s.abort(),5e3)', ';function Ee(s,m,T)')
    replace('await Se("/api/chat",', 'artifact_id:n.id,question:s,history:H', 'await museumApi.chat(Se,{')
    // The API verifies source excerpts before streaming tokens. Allow its
    // 240-second CPU deadline, including after the initial status event.
    edit('let me=window.setTimeout(()=>ie.abort(),45e3)', 'let me=window.setTimeout(()=>ie.abort(),250e3)')
    edit('me=window.setTimeout(()=>ie.abort(),45e3)}', 'me=window.setTimeout(()=>ie.abort(),250e3)}')
    edit('artifact_id:n.id,question:s,history:H','artifact_id:n.id,folder_id:n.folder_id,question:s,history:H')
    edit('({role:d,text:ne})=>({role:d,text:ne})','({role:d,text:ne,result:r})=>({role:d,text:(r?.blocks?.map(x=>x.text).join(" ")||ne).slice(0,4000)})')
    replace('s.text?e.jsx("span",{className:"bubble-text"', ',(b=s.pages)!=null&&b.length',
      's.text?e.jsx(AnswerBody,{message:s}):e.jsx("span",{className:"typing",role:"status",children:"Searching approved documents and checking the answer…"})')
    edit('input_mode:m?"voice":"text"}),signal:ie.signal});if(!d.ok||!d.body)', 'input_mode:m?"voice":"text"},ie.signal);if(!d.ok||!d.body)')
    edit('s.role==="assistant"&&e.jsx(nt,{message:s})',
         's.role==="user"&&interpretation(Q[m+1]?.pipeline?.query,ye),s.role==="assistant"&&e.jsx(nt,{message:s})')
    edit('children:F.status}),e.jsx("p",{className:"chat-foot"',
         'children:!window.isSecureContext&&window.location.protocol==="http:"?"Type your question here. Microphone access requires a trusted HTTPS connection.":F.status}),e.jsx("p",{className:"chat-foot"')
    edit('className:"check-body",children:[e.jsx("p",{children:"These automatic checks',
         'className:"check-body",children:[...(r.pipeline?.citations||[]).map((c,i)=>e.jsx("p",{children:c.doc_name+" · p. "+c.page},i)),e.jsx("p",{children:"These automatic checks')
    text+='\nfunction interpretation(q,ask){if(!q?.interpreted_as&&!q?.alternatives?.length)return null;return e.jsxs("div",{className:"interpreted",children:[q.interpreted_as&&e.jsx("small",{children:"Understood as: "+q.interpreted_as}),...q.alternatives.map(v=>e.jsx("button",{type:"button",className:"page-chip",onClick:()=>ask(v),children:v},v))]})}'
    edit('C&&m&&s===G.current&&(u(""),o(C))','C&&m&&s===G.current&&(C.id===i&&C.folder_id===i?(u(""),o(C)):u("Scan this object again."))')
    edit('!s||A.current||M||!n)return;', '!s||A.current||M||!n||n.id!==i)return;')
    edit('sessionStorage.getItem("museum-session")', 'sessionStorage.getItem("museum-session:"+i)')
    edit('sessionStorage.setItem("museum-session",K.current)', 'sessionStorage.setItem("museum-session:"+i,K.current)')
    edit('session_id:K.current,allow_web:', 'session_id:(n.id+"-"+K.current).slice(0,96),allow_web:')
    edit('else if(le==="done")J=!0', 'else if(le==="result"){z.authorize(b,S);_(de=>de.map(L=>L.id===b?{...L,result:S}:L))}else if(le==="done")J=!0')
    edit('_(((ae=t.state)==null?void 0:ae.uploadConversation)||[])','_([])')
    // Page numbers alone are ambiguous once several PDFs share a folder.
    cut('function nt({message:r})','function it({onBackendState:r})')
    cut(',(b=s.pages)!=null&&b.length',',s.role==="assistant"&&e.jsx(nt,{message:s})')
    edit('e.jsx(nt,{message:s})','e.jsx(FolderSources,{message:s,folderId:n.folder_id})')
    text=text.replaceAll('.integrity.passed','.integrity?.passed')
    edit('if(!t&&r.checking)return"Checking the answer";',
      'if(!t&&r.checking)return"Checking the answer";if(r.result?.partial&&r.result?.verified)return"Partial answer · See sources";')
    edit('children:"👍"','children:e.jsx(Icon,{name:"like",size:17})')
    edit('children:"👎"','children:e.jsx(Icon,{name:"dislike",size:17})')
    // Keep the verdict and cited pages visible, with technical metrics inside the existing disclosure.
    const start=text.indexOf('!r.error&&!r.stopped&&e.jsxs(e.Fragment,{children:[e.jsxs("span",{className:"visitor-inline-metric"')
    const end=text.indexOf(',!r.error&&!r.stopped&&!i&&e.jsxs("details"',start)
    if(start<0||end<0)throw Error('Unexpected answer evaluation layout')
    const metrics=text.slice(start,end)
    edit(metrics+',','')
    edit('className:"check-body",children:[','className:"check-body",children:[e.jsx("div",{className:"mg-metrics",children:'+metrics+'}),')
    cut('function st(r){', 'function Fe({urls:r})')
    edit(',_e=st(n)', '')
    cut('const ve=Object.entries(n.details||{})','return e.jsxs("div",{className:"artifact-page"')
    cut(',Q.length===0&&_e.length>0&&e.jsx("div",{className:"suggestions"', ',z.hint&&e.jsx(')
    cut(',!k&&e.jsxs("label",{className:"web-consent"', ',e.jsxs("form",{onSubmit')
    edit('allow_web:k?!1:se', 'allow_web:!1')
    replace('e.jsx(Ie,{className:"back",to:"/",onClick:', 'e.jsxs(We,{open:c,onClose:()=>j(!1)',
      'e.jsx(RecordView,{item:n,open:()=>j(!0)},n.id),')
    replace('e.jsxs("div",{className:"chat-intro"', 'e.jsxs("div",{className:"conversation"',
      'e.jsx(GuideIntro,{item:n,ask:ye},n.id),')
    replace('e.jsx("span",{className:"avatar","aria-hidden":"true"', ',e.jsxs("span",{children:[e.jsx("b",{children:"Museum guide"})',
      'e.jsx(Icon,{name:"museum",size:26})')
    cut(',Ee("greeting",', ']}),Q.map((s,m)=>')
    text+='\n'+jsx('record')
  }
  if (name.startsWith('assets/ManagerPage-')) text=jsx('manager')
  if (name.startsWith('assets/CuratorPage-')) text=jsx('curator')
  if (name.startsWith('assets/AddDocumentPage-')) text=jsx('add-document')
  if (name.startsWith('assets/ReportPage-')) edit('Screenshot (optional, under 2 MB)','Screenshot (optional)')
  if (name.startsWith('assets/index-')) {
    edit('to:"/curator",children:"My uploads"','to:"/curator",children:"Folders"')
    edit('g.useState(localStorage.theme==="dark")','g.useState(localStorage.theme?localStorage.theme==="dark":matchMedia("(max-width: 880px)").matches)')
    text='import {Icon,VisitorNav,StaffHeader} from "./gallery.js";\n'+text
    edit('function Qh(){const e=kn(),{identity:t,loading:n,logout:r}=Mh(),',
      'function Qh(){const e=kn(),{identity:t,loading:n,logout:r}=Mh(),staffView=["/manager","/curator","/add-document"].includes(e.pathname)&&["CURATOR","MANAGER"].includes(t?.role),')
    edit('E.jsxs("header",{className:"topbar"', 'staffView?E.jsx(StaffHeader,{identity:t,dark:l,toggle:()=>o(!l),logout:r}):E.jsxs("header",{className:"topbar"')
    edit('E.jsxs("footer",{children:[E.jsx("span",{children:v.toUpperCase()})','!staffView&&E.jsxs("footer",{children:[E.jsx("span",{children:v.toUpperCase()})')
    replace('E.jsx("span",{className:"brand-icon"', 'E.jsx("button",{type:"button",className:"mobile-nav-trigger"',
      'E.jsx(Icon,{name:"museum",size:33}),E.jsx("span",{children:v})]}),E.jsx(VisitorNav,{}),')
    edit('E.jsx("nav",{className:"site-nav-links"', 'E.jsx(VisitorNav,{onNavigate:()=>s.current?.close()}),E.jsx("nav",{className:"site-nav-links"')
    edit('children:l?"☀":"☾"','children:E.jsx(Icon,{name:l?"sun":"moon"})')
    edit('!n&&E.jsx("span",{className:"role-badge"', '!n&&!t?.guest&&E.jsx("span",{className:"role-badge"')
    edit('E.jsx(ye,{path:"/collection",element:E.jsx(Fh,{})})',
      'E.jsx(ye,{path:"/collection",element:E.jsx(Fh,{},"collection")}),E.jsx(ye,{path:"/saved",element:E.jsx(Fh,{},"saved")})')
    edit('E.jsx("span",{children:v.toUpperCase()})','E.jsx("span",{children:v})')
    edit('E.jsx("span",{children:"Art, a little closer."})','E.jsx(ot,{to:"/collection",children:"Collection"})')
    edit('function Qh(){const e=kn(),','function Qh(){const e=kn();g.useLayoutEffect(()=>{window.scrollTo(0,0);const title={"/collection":"Collection","/saved":"Saved artworks","/login":"Staff sign in","/manager":"Dashboard","/curator":"Folders","/report":"Report a problem","/add-document":"Add document"}[e.pathname];document.title=title?title+" · Museum Guide":"Museum Guide"},[e.pathname]);const ')
    // A normal navigation lets the secondary stack redirect before any
    // credentials are typed. Never redirect an authentication POST.
    edit('E.jsx(ot,{onClick:r,to:"/login",children:"Staff sign in"})',
         'E.jsxs("a",{onClick:r,href:"/login",className:"mg-staff-login",children:[E.jsx(Icon,{name:"user",size:18}),"Staff sign in"]})')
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
  for (const asset of [...assets,'qr-worker.js','museum-api.js',...shared.map(n=>n+'.js')]) text = text.replaceAll(asset, asset.slice(0,-3) + '-' + version + '.js')
  return text.replaceAll('sources.css','sources-'+version+'.css')
}
for (const [name,source] of files) {
  if (name.endsWith('.js')) execFileSync(process.execPath,['--input-type=module','--check'],{input:versioned(source)})
}
if(process.argv.includes('--check')){console.log('Checked',version);process.exit(0)}
fs.cpSync(root,out,{recursive:true,filter:src=>!src.endsWith('.js')&&!src.endsWith('index.html')})
// The immutable base still ships the discarded picker hint in its scanner CSS.
for (const name of fs.readdirSync(path.join(out,'assets')).filter(n=>/^ScanPage-.*\.css$/.test(n))) {
  const sheet = path.join(out,'assets',name)
  fs.writeFileSync(sheet,fs.readFileSync(sheet,'utf8').replace(/\.upload-hint\{[^}]*\}/g,''))
}
// Match the browser and install icons to the wordmark in the page header.
for(const maskable of [false,true]){
  const svg='<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128">\n'+
    '<rect width="128" height="128" rx="'+(maskable?0:24)+'" fill="#154942"/>\n'+
    '<path transform="translate('+(maskable?'22 20) scale(3.5)':'16 14) scale(4)')+
    '" d="M2 8 12 3l10 5v1H2ZM3 19h18M1 22h22M5 11v6m4-6v6m6-6v6m4-6v6" fill="none" stroke="#efd19a" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>\n</svg>\n'
  fs.writeFileSync(path.join(out,'icons','museum-guide'+(maskable?'-maskable':'')+'.svg'),svg)
}
// Write the entry point last so a refresh never references missing modules.
for (const [name,source] of [...files].reverse()) fs.writeFileSync(path.join(out,versioned(name)),versioned(source))
// This directory is copied into each image. Exclude obsolete generated bundles from the release.
for(const file of process.argv.includes('--keep-assets')?[]:fs.readdirSync(path.join(out,'assets'))){
  const match=file.match(/-([a-f0-9]{10})\.(?:js|css)$/)
  if(match&&match[1]!==version&&files.has('assets/'+file.replace('-'+match[1]+'.','.'))){
    fs.unlinkSync(path.join(out,'assets',file))
  }
}
console.log('Verified and built', [...files.keys()].filter(name=>name.endsWith('.js')).length, 'modules', version)
