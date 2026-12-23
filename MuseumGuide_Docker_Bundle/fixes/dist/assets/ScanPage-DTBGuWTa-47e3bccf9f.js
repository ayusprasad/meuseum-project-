import {museumApi} from "./museum-api-47e3bccf9f.js";
const __vite__mapDeps=(i,m=__vite__mapDeps,d=(m.f||(m.f=["assets/jsQR-T29J025B-47e3bccf9f.js","assets/index-EerCaxE5-47e3bccf9f.js","assets/index-B73ZzwGl.css"])))=>i.map(i=>d[i]);
import{u as B,r as i,j as e,L as ee,a as Y,_ as te}from"./index-EerCaxE5-47e3bccf9f.js";let D=null;async function z(){return D||(D=(await te(async()=>{const{default:s}=await import("./jsQR-T29J025B-47e3bccf9f.js").then(L=>L.j);return{default:s}},__vite__mapDeps([0,1,2]))).default),D}// Embedded by build-ui.cjs. No permission prompt or camera open during mount.
function useScanner(React, loadDecoder, request, navigate, onBackendState) {
  const video = React.useRef(null), capture = React.useRef(null), upload = React.useRef(null)
  const active = React.useRef(null), clicked = React.useRef(0)
  const [phase,setPhase] = React.useState('idle')
  const [status,setStatus] = React.useState('Choose Scan QR code to start.')
  const [problem,setProblem] = React.useState('')
  const [permission,setPermission] = React.useState('')
  const [devices,setDevices] = React.useState([])
  const [torch,setTorch] = React.useState(null)
  const [offline,setOffline] = React.useState(false)
  const touch = !!navigator.maxTouchPoints || /Android|iPhone|iPad|Mobile/i.test(navigator.userAgent)
  const policy = document.permissionsPolicy || document.featurePolicy
  const blocked = policy?.allowsFeature?.('camera') === false
  const insecure = !window.isSecureContext
  const messages = {
    NotAllowedError:'Camera access was denied. Allow the camera for this site and try again.',
    PermissionDeniedError:'Camera access was denied. Allow the camera for this site and try again.',
    NotFoundError:'No camera was found. Connect a webcam or upload a QR image.',
    DevicesNotFoundError:'No camera was found. Connect a webcam or upload a QR image.',
    NotReadableError:'Camera unavailable. Close other apps or tabs using the camera, then retry.',
    TrackStartError:'The camera is busy. Close other apps or tabs using it.',
    OverconstrainedError:'This camera cannot use the requested settings. Try another camera or upload an image.',
    SecurityError:'Browser security settings blocked camera access. Check this site’s permissions.',
    PolicyError:'Camera blocked by site policy (Permissions-Policy). Contact museum staff or upload a QR image.',
    InsecureContext:'Live video is blocked on this HTTP address. Use localhost on the museum PC or choose a QR image.',
    TimeoutError:'The camera timed out. Check the permission prompt and try again.',
    NoCode:'No QR code was detected. Keep the code centered and well lit.',
    BadImage:'Could not read this image. Choose a clear QR photo.',
    Cancelled:'No picture was taken. Try again or upload a QR image.',
    UnknownQR:"This QR isn't in the museum's collection",
    Offline:'The guide is unavailable. Check the connection and retry.',
    Pending:'This artifact is still being prepared. Please try again shortly.',
    NoSupport:'This browser has no live camera support. Upload a QR image instead.',
    Interrupted:'Camera disconnected. Reconnect it and try again.'
  }
  function stop() {
    const task = active.current
    active.current = null
    if (!task) return
    clearTimeout(task.timer)
    cancelAnimationFrame(task.frame)
    task.abort.abort()
    task.worker?.terminate()
    for (const track of task.stream?.getTracks() || []) {
      track.onended = null
      track.stop()
    }
    if (video.current) video.current.srcObject = null
  }
  function begin(mode,message,timeout,error) {
    stop()
    const task = {abort:new AbortController(),mode}
    active.current = task
    task.timer = setTimeout(()=>fail(task,error),timeout)
    setPhase(mode); setStatus(message); setProblem(''); setTorch(null); setDevices([])
    return task
  }
  function fail(task,name='CameraError') {
    if (active.current !== task) return
    stop()
    setPhase('failed'); setProblem(name)
    setStatus(messages[name] || 'The camera could not start. Try again or upload a QR image.')
  }
  function cancel(paused=false) {
    stop()
    setProblem('')
    setPhase(paused?'paused':'idle')
    setStatus(paused?'Camera paused. Tap to resume.':'Scanning stopped.')
  }
  // Resolve decoded text through our own published catalogue, never as a redirect.
  async function match(task,payload,source) {
    if (active.current!==task || task.matching) return
    task.matching=true
    setPhase('matching')
    setStatus('Finding this artifact…')
    try {
      const response=await museumApi.scan(request,{payload,source},task.abort.signal)
      if (active.current!==task) return
      onBackendState?.(response.status<500)
      if (!response.record) return fail(task,response.status===404?'UnknownQR':response.status===409?'Pending':'Offline')
      const record=response.record
      if (active.current!==task) return
      if (!record.artifact_id) return fail(task,'UnknownQR')
      setPhase('success'); setStatus('Artwork found. Opening…')
      await new Promise(resolve=>setTimeout(resolve,220))
      if(active.current!==task)return
      stop()
      try { sessionStorage.removeItem('museum-chat-'+record.artifact_id) } catch {}
      navigate('/artifact/'+encodeURIComponent(record.artifact_id),{state:{fromScan:true}})
    } catch { fail(task,'Offline') }
    finally { task.matching=false }
  }
  function draw(canvas,source,width,height,limit) {
    const scale=Math.min(1,limit/Math.max(width,height))
    const w=Math.round(width*scale), h=Math.round(height*scale)
    if (canvas.width!==w || canvas.height!==h) {canvas.width=w;canvas.height=h}
    const ctx=canvas.getContext('2d',{willReadFrequently:true})
    ctx.drawImage(source,0,0,w,h)
    return ctx
  }
  async function decode(task,canvas,ctx) {
    if (task.native===undefined) {
      try {task.native=new BarcodeDetector({formats:['qr_code']})} catch {task.native=null}
    }
    if (task.native) {
      try {return (await task.native.detect(canvas))[0]?.rawValue} catch {task.native=null}
    }
    if (!task.worker) task.worker=new Worker(new URL('./qr-worker-47e3bccf9f.js',import.meta.url))
    const {width,height}=canvas
    const {data}=ctx.getImageData(0,0,width,height)
    return new Promise((resolve,reject)=>{
      task.worker.onmessage=event=>resolve(event.data)
      task.worker.onerror=()=>reject(new Error('Decoder unavailable'))
      task.worker.postMessage({width,height,data},[data.buffer])
    })
  }
  async function photo(file,source='upload') {
    if (!file) return
    const task=begin('reading','Reading QR code…',20000,'BadImage')
    try {
      if (!file.size||file.size>32*1024*1024||!file.type.startsWith('image/')||file.type==='image/svg+xml') return fail(task,'BadImage')
      let code
      try {
        const image=await createImageBitmap(file)
        try {
          if (active.current!==task) return
          const canvas=document.createElement('canvas')
          code=await decode(task,canvas,draw(canvas,image,image.width,image.height,2048))
        } finally {image.close()}
      } catch { /* Explicit uploads can use the server image decoder. */ }
      if (active.current!==task) return
      if (code) return match(task,code,source)
      if (source==='camera'||file.size>8*1024*1024) return fail(task,'BadImage')
      const form=new FormData()
      form.append('file',file)
      const response=await museumApi.decode(request,form,task.abort.signal)
      if (!response.ok) return fail(task,response.status>=500?'Offline':'BadImage')
      const result=await response.json()
      if (result.payload) return match(task,result.payload,source)
      fail(task,'BadImage')
    } catch {fail(task,'Offline')}
  }
  async function scan(deviceId) {
    if (active.current?.mode==='starting' || (phase!=='failed' && Date.now()-clicked.current<350)) return
    if (/MuseumLens\/2/.test(navigator.userAgent) && insecure) {
      location.assign('/_lens/scan')
      return
    }
    clicked.current=Date.now()
    const task=begin('starting','Starting camera…',20000,'TimeoutError')
    if (insecure) {
      fail(task,'InsecureContext')
      if (touch) {
        try {capture.current.value='';capture.current.click()} catch {}
      }
      return
    }
    if (blocked) return fail(task,'PolicyError')
    if (!navigator.mediaDevices?.getUserMedia) return fail(task,'NoSupport')
    try {
      let stream
      try {
        const constraints=deviceId?{deviceId:{exact:deviceId}}:{facingMode:{ideal:'environment'}}
        stream=await navigator.mediaDevices.getUserMedia({audio:false,video:constraints})
      } catch(error) {
        if (active.current!==task||!['ConstraintNotSatisfiedError','OverconstrainedError'].includes(error.name)) throw error
        stream=await navigator.mediaDevices.getUserMedia({video:true,audio:false})
      }
      if (active.current!==task) {stream.getTracks().forEach(t=>t.stop());return}
      task.stream=stream
      const track=stream.getVideoTracks()[0]
      if (!track) return fail(task,'NotFoundError')
      track.onended=()=>fail(task,'Interrupted')
      const preview=video.current
      preview.srcObject=stream
      await preview.play()
      if (active.current!==task) return
      clearTimeout(task.timer)
      task.timer=setTimeout(()=>fail(task,'NoCode'),45000)
      task.mode='live';setPhase('live');setStatus('Point the camera at an artifact QR code.')
      try {
        if (track.getCapabilities?.().torch) setTorch(false)
        navigator.mediaDevices.enumerateDevices?.().then(list=>{
          const cams=list.filter(d=>d.kind==='videoinput' && d.deviceId)
          if (active.current===task && cams.length>1 && track.getSettings?.().deviceId) setDevices(cams)
        }).catch(()=>{})
      } catch {}
      const canvas=document.createElement('canvas')
      let next=0
      async function frame(now) {
        if (active.current!==task) return
        if (now>=next&&!task.matching&&preview.readyState>=2&&preview.videoWidth&&preview.videoHeight) {
          next=now+130
          try {
            const code=await decode(task,canvas,draw(canvas,preview,preview.videoWidth,preview.videoHeight,1024))
            if(code) await match(task,code,'camera')
          } catch {return fail(task,'DecoderError')}
        }
        if (active.current===task) task.frame=requestAnimationFrame(frame)
      }
      task.frame=requestAnimationFrame(frame)
    } catch(error) {fail(task,error.name)}
  }
  async function toggleTorch(){
    const task=active.current
    try {
      await task.stream.getVideoTracks()[0].applyConstraints({advanced:[{torch:!torch}]})
      if (active.current===task) setTorch(!torch)
    } catch { if(active.current===task){setTorch(null);setStatus('Torch unavailable. Continue scanning.')} }
  }
  function changeCamera(){
    const current=active.current?.stream?.getVideoTracks()[0]?.getSettings().deviceId
    const next=devices[(devices.findIndex(d=>d.deviceId===current)+1)%devices.length]
    if(next) scan(next.deviceId)
  }
  React.useEffect(()=>{
    const input=capture.current
    let alive=true, result, timer
    const controller=new AbortController()
    function update(){if(alive)setPermission(result.state)}
    try {
      navigator.permissions?.query({name:'camera'}).then(value=>{
        if (!alive) return
        result=value;update();result.addEventListener?.('change',update)
      }).catch(()=>{})
    } catch {}
    async function ping(){
      let ok=false
      try {ok=(await museumApi.health(request,controller.signal)).ok} catch {}
      if (alive) {setOffline(!ok);timer=setTimeout(ping,ok?18000:3500)}
    }
    ping()
    function cancelled(){if (!active.current) fail(null,'Cancelled')}
    function pause(){if(active.current)cancel(true)}
    function visibility(){if(document.hidden)pause()}
    function paste(event){
      const file=Array.from(event.clipboardData?.files||[]).find(f=>f.type.startsWith('image/'))
      if(file)photo(file,'paste')
    }
    input.addEventListener('cancel',cancelled)
    document.addEventListener('visibilitychange',visibility)
    window.addEventListener('pagehide',pause)
    window.addEventListener('paste',paste)
    return ()=>{
      alive=false;controller.abort();clearTimeout(timer)
      result?.removeEventListener?.('change',update)
      stop()
      input.removeEventListener('cancel',cancelled)
      document.removeEventListener('visibilitychange',visibility)
      window.removeEventListener('pagehide',pause)
      window.removeEventListener('paste',paste)
    }
  },[])
  return {video,upload,capture,phase,status,photo,scan,cancel,problem,blocked,insecure,touch,offline,
          permission,torch,toggleTorch,changeCamera,multiple:devices.length>1,known:!!messages[problem]}
}

import { r as React, L as Link } from "./index-EerCaxE5-47e3bccf9f.js";
import { GalleryGrid, Icon, credit, selectedWorks } from "./gallery-47e3bccf9f.js";
const features = ['CMA-141639', 'CMA-102578', 'CMA-136510', 'CMA-151904'];
const highlights = ['CMA-135299', 'CMA-169267', 'CMA-131671', 'CMA-136510'];
function se({ onBackendState }) {
    const { video, upload, photo, phase, status, scan, cancel, capture, permission, problem, insecure, touch, offline, torch, toggleTorch, changeCamera, multiple } = useScanner(React, z, Y, B(), onBackendState);
    const dialog = React.useRef(null);
    const [index, select] = React.useState(0);
    const [catalog, setCatalog] = React.useState(null);
    const [failed, setFailed] = React.useState(false);
    const [attempt, retry] = React.useState(0);
    React.useEffect(() => {
        const req = new AbortController();
        setFailed(false);
        selectedWorks([...new Set([...features, ...highlights])], req.signal)
            .then(items => setCatalog(new Map(items.map(it => [it.id, it]))))
            .catch(() => { if (!req.signal.aborted)
            setFailed(true); });
        return () => req.abort();
    }, [attempt]);
    React.useEffect(() => {
        const box = dialog.current;
        if (phase === 'idle')
            box.close();
        else if (!box.open)
            box.showModal();
    }, [phase]);
    const slides = catalog ? features.filter(id => catalog.has(id)) : features;
    const current = index % Math.max(1, slides.length);
    const id = slides[current];
    const work = catalog?.get(id);
    const cards = highlights.map(id => catalog?.get(id)).filter(Boolean);
    const local = new URL('/', location.href);
    local.hostname = '127.0.0.1';
    const live = phase === 'live';
    function choose(event) {
        const file = event.target.files?.[0];
        event.currentTarget.value = '';
        if (file)
            photo(file, event.target === capture.current ? 'camera' : 'upload');
    }
    const pick = () => { upload.current.value = ''; upload.current.click(); };
    function drop(event) {
        event.preventDefault();
        const file = event.dataTransfer.files[0];
        if (file)
            photo(file);
    }
    return React.createElement("div", { className: "mg-home", onDragOver: event => event.preventDefault(), onDrop: drop },
        offline && phase === 'idle' && React.createElement("div", { className: "status-banner", role: "alert" }, "Guide offline. Reconnecting automatically\u2026"),
        React.createElement("section", { className: "mg-hero", "aria-label": "Featured artworks" },
            id && React.createElement("img", { className: "mg-scene", src: work?.image_url || '/media/images/' + id + '.webp', "data-work": id, key: id, alt: "", fetchpriority: "high", onError: e => e.currentTarget.hidden = true }),
            React.createElement("div", { className: "mg-hero-content" },
                /MuseumLens\/2/.test(navigator.userAgent) && React.createElement("a", { href: "/_lens/settings", className: "mg-settings" }, "Server settings"),
                React.createElement("div", { className: "mg-copy" },
                    React.createElement("h1", null,
                        "Every object",
                        React.createElement("br", null),
                        React.createElement("em", null, "has a story.")),
                    React.createElement("p", null, "Scan or upload the QR code beside an artwork to explore its history and ask the museum guide."),
                    React.createElement("div", { className: "mg-actions" },
                        React.createElement("button", { type: "button", className: "mg-action mg-scan", onClick: () => scan() },
                            React.createElement(Icon, { name: "scan", size: 22 }),
                            "Scan QR code"),
                        React.createElement("button", { type: "button", className: "mg-action mg-upload", onClick: pick },
                            React.createElement(Icon, { name: "upload" }),
                            "Upload QR image"))),
                React.createElement("div", { className: "mg-hero-foot" },
                    slides.length > 1 && React.createElement("div", { className: "mg-pager" },
                        [-1, 1].map(dir => React.createElement("button", { type: "button", "aria-label": dir === 1 ? 'Next artwork' : 'Previous artwork', key: dir, onClick: () => select((current + dir + slides.length) % slides.length) },
                            React.createElement(Icon, { name: dir === 1 ? 'right' : 'left', size: 19 }))),
                        React.createElement("span", null,
                            "0",
                            current + 1),
                        React.createElement("div", { className: "mg-track" }, slides.map((key, i) => React.createElement("i", { key: key, className: i === current ? 'active' : '' }))),
                        React.createElement("span", null,
                            "0",
                            slides.length)),
                    React.createElement("div", { "aria-live": "polite", "aria-atomic": "true", className: "mg-credit" }, work && React.createElement(Link, { to: '/artifact/' + id },
                        React.createElement("div", null,
                            React.createElement("em", null, work.name),
                            React.createElement("span", null, credit(work))),
                        React.createElement(Icon, { name: "diag", size: 19 })))))),
        React.createElement("section", { className: "mg-section mg-highlights", "aria-labelledby": "highlight-title" },
            React.createElement("div", { className: "mg-title-row" },
                React.createElement("h2", { id: "highlight-title" }, "Collection highlights"),
                React.createElement(Link, { className: "mg-link", to: "/collection" },
                    "View collection ",
                    React.createElement(Icon, { name: "right", size: 19 }))),
            failed ? React.createElement("p", { role: "alert" },
                "Highlights could not load. ",
                React.createElement("button", { className: "mg-link", onClick: () => retry(n => n + 1) }, "Try again")) :
                !catalog ? React.createElement("div", { className: "mg-grid", "aria-label": "Loading highlights", role: "status" }, highlights.map(id => React.createElement("div", { className: "mg-thumb", key: id }))) :
                    cards.length ? React.createElement(GalleryGrid, { items: cards }) : React.createElement("p", null, "There are no featured objects available right now.")),
        React.createElement("input", { hidden: true, type: "file", ref: upload, accept: "image/*", onChange: choose, "aria-label": "Choose QR image" }),
        React.createElement("input", { hidden: true, type: "file", ref: capture, accept: "image/*", capture: "environment", onChange: choose, "aria-label": "Take QR photo" }),
        React.createElement("dialog", { className: "mg-dialog", ref: dialog, "aria-labelledby": "scanner-title", onCancel: () => cancel() },
            React.createElement("div", { className: "mg-title-row" },
                React.createElement("h2", { id: "scanner-title" }, "Scan QR code"),
                React.createElement("button", { className: "mg-circle", "aria-label": "Close scanner", type: "button", onClick: () => cancel() },
                    React.createElement(Icon, { name: "close" }))),
            React.createElement("div", { className: "mg-preview", hidden: !live },
                React.createElement("video", { ref: video, autoPlay: true, playsInline: true, muted: true, "aria-label": "Camera preview" })),
            offline && phase !== 'idle' && React.createElement("p", { role: "alert" }, "Guide offline. Reconnecting automatically\u2026"),
            React.createElement("p", { className: "scan-status", role: problem ? 'alert' : 'status' }, status),
            insecure && !touch && React.createElement("p", null,
                "Using the museum PC? ",
                React.createElement("a", { href: local.href }, "Open the local camera page"),
                "."),
            !insecure && (problem === 'NotAllowedError' || permission === 'denied') && React.createElement("details", { open: true },
                React.createElement("summary", null, "Allow camera access"),
                React.createElement("p", null, "In Chrome, Edge or Brave, open the site controls beside the address bar, allow camera access and try again.")),
            React.createElement("div", { className: "mg-actions" },
                live && torch !== null && React.createElement("button", { className: "mg-action", onClick: toggleTorch }, torch ? 'Turn torch off' : 'Turn torch on'),
                live && multiple && React.createElement("button", { className: "mg-action", onClick: changeCamera }, "Switch camera"),
                live && React.createElement("button", { className: "mg-action", onClick: () => cancel() }, "Stop"),
                ['paused', 'failed'].includes(phase) && React.createElement(React.Fragment, null,
                    (!insecure || touch) && React.createElement("button", { className: "mg-action", onClick: () => scan() }, phase === 'paused' ? 'Resume scanning' : insecure && problem === 'InsecureContext' ? 'Take QR photo' : 'Try again'),
                    React.createElement("button", { className: "mg-action mg-secondary", onClick: pick },
                        React.createElement(Icon, { name: "upload" }),
                        "Upload QR image")))));
}
export{se as default};
