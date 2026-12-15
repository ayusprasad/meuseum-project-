// Embedded by build-ui.cjs. No permission prompt or camera open during mount.
function useScanner(React, loadDecoder, request, navigate, onBackendState) {
  const video = React.useRef(null), capture = React.useRef(null), upload = React.useRef(null)
  const active = React.useRef(null), last = React.useRef({}), clicked = React.useRef(0)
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
    InsecureContext:'Live camera needs HTTPS or localhost. Use a QR photo on this connection.',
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
    if (task.stream && last.current.payload===payload && Date.now()-last.current.at<3000) return
    last.current={payload,at:Date.now()}
    task.matching=true
    if (!task.stream) setPhase('matching')
    setStatus('Finding this artifact…')
    try {
      const response=await request('/api/match',{method:'POST',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({payload,source}),signal:task.abort.signal})
      if (active.current!==task) return
      onBackendState?.(response.status<500)
      if (response.status===404 && task.stream) {
        setStatus(messages.UnknownQR)
        return
      }
      if (!response.ok) return fail(task,response.status===404?'UnknownQR':response.status===409?'Pending':'Offline')
      const record=await response.json()
      if (active.current!==task) return
      if (!record.artifact_id) return fail(task,'UnknownQR')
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
    if (!task.worker) task.worker=new Worker(new URL('./qr-worker.js',import.meta.url))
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
      const response=await request('/api/decode-qr',{method:'POST',body:form,signal:task.abort.signal})
      if (!response.ok) return fail(task,response.status>=500?'Offline':'BadImage')
      const result=await response.json()
      if (result.payload) return match(task,result.payload,source)
      fail(task,'BadImage')
    } catch {fail(task,'Offline')}
  }
  async function scan(deviceId) {
    if (active.current?.mode==='starting' || (phase!=='failed' && Date.now()-clicked.current<350)) return
    clicked.current=Date.now()
    const task=begin('starting','Starting camera…',20000,'TimeoutError')
    if (blocked) return fail(task,'PolicyError')
    if (insecure) {
      fail(task,'InsecureContext')
      if (touch) {
        try {capture.current.value='';capture.current.click()} catch {}
      }
      return
    }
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
      try {ok=(await request('/api/health',{cache:'no-store',signal:controller.signal})).ok} catch {}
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
  return {video,upload,capture,phase,status,photo,scan,cancel,problem,blocked,insecure,offline,
          permission,torch,toggleTorch,changeCamera,multiple:devices.length>1,known:!!messages[problem]}
}
