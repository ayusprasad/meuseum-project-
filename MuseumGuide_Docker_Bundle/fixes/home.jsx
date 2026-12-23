import {r as React,L as Link} from "./index-EerCaxE5.js"
import {GalleryGrid, Icon, credit, catalogue, Picture} from "./gallery.js"

function se({onBackendState}){
  const {video,upload,photo,phase,status,scan,cancel,capture,permission,problem,
    insecure,touch,offline,torch,toggleTorch,changeCamera,multiple}=useScanner(React,z,Y,B(),onBackendState)
  const dialog=React.useRef(null)
  const [index,select]=React.useState(0)
  const [catalog,setCatalog]=React.useState(null)
  const [failed,setFailed]=React.useState(false)
  const [attempt,retry]=React.useState(0)
  React.useEffect(()=>{
    const req=new AbortController()
    setFailed(false)
    catalogue({limit:12},req.signal)
      .then(({items})=>setCatalog(items))
      .catch(()=>{if(!req.signal.aborted)setFailed(true)})
    return ()=>req.abort()
  },[attempt])
  React.useEffect(()=>{
    const box=dialog.current
    if(phase==='idle')box.close()
    else if(!box.open)box.showModal()
  },[phase])
  const slides=(catalog||[]).filter(item=>item.image_url?.trim()).slice(0,4)
  const current=index%Math.max(1,slides.length)
  const work=slides[current]
  const id=work?.id
  const cards=(catalog||[]).slice(0,4)
  const live=phase==='live'
  function choose(event){
    const file=event.target.files?.[0]
    event.currentTarget.value=''
    if(file)photo(file,event.target===capture.current?'camera':'upload')
  }
  const pick=()=>{upload.current.value='';upload.current.click()}
  function drop(event){
    event.preventDefault()
    const file=event.dataTransfer.files[0]
    if(file)photo(file)
  }
  return <div className="mg-home" onDragOver={event=>event.preventDefault()} onDrop={drop}>
    {offline&&phase==='idle'&&<div className="status-banner" role="alert">Guide offline. Reconnecting automatically…</div>}
    <section className="mg-hero" aria-label="Featured artworks">
      {id&&<Picture className="mg-scene" src={work.image_url} data-work={id} key={id} fetchpriority="high"/>}
      <div className="mg-hero-content">
        <div className="mg-copy">
          <h1>Every object<br/><em>has a story.</em></h1>
          <p>Scan or upload the QR code beside an artwork to explore its history and ask the museum guide.</p>
          <div className="mg-actions">
            <button type="button" className="mg-action mg-scan" onClick={()=>scan()}><Icon name="scan" size={22}/>Scan QR code</button>
            <button type="button" className="mg-action mg-upload" onClick={pick}><Icon name="upload"/>Upload QR image</button>
          </div>
        </div>
        <div className="mg-hero-foot">
          {slides.length>1&&<div className="mg-pager">
            {[-1,1].map(dir=><button type="button" aria-label={dir===1?'Next artwork':'Previous artwork'} key={dir}
              onClick={()=>select((current+dir+slides.length)%slides.length)}><Icon name={dir===1?'right':'left'} size={19}/></button>)}
            <span>0{current+1}</span><div className="mg-track">{slides.map((item,i)=><i key={item.id} className={i===current?'active':''}/>)}</div>
            <span>0{slides.length}</span>
          </div>}
          <div aria-live="polite" aria-atomic="true" className="mg-credit">
            {work&&<Link to={'/artifact/'+encodeURIComponent(id)}><div><em>{work.name}</em><span>{credit(work)}</span></div><Icon name="diag" size={19}/></Link>}
          </div>
        </div>
      </div>
    </section>
    <section className="mg-section mg-highlights" aria-labelledby="highlight-title">
      <div className="mg-title-row">
        <h2 id="highlight-title">Collection highlights</h2>
        <Link className="mg-link" to="/collection">View collection <Icon name="right" size={19}/></Link>
      </div>
      {failed?<p role="alert">Highlights could not load. <button className="mg-link" onClick={()=>retry(n=>n+1)}>Try again</button></p>:
        !catalog?<div className="mg-grid" aria-label="Loading highlights" role="status">{[0,1,2,3].map(i=><div className="mg-thumb" key={i}/>)}</div>:
        cards.length?<GalleryGrid items={cards}/>:<p>There are no featured objects available right now.</p>}
    </section>
    <input hidden type="file" ref={upload} accept="image/*" onChange={choose} aria-label="Choose QR image"/>
    <input hidden type="file" ref={capture} accept="image/*" capture="environment" onChange={choose} aria-label="Take QR photo"/>
    <dialog className="mg-dialog" ref={dialog} aria-labelledby="scanner-title" onCancel={()=>cancel()}>
      <div className="mg-title-row">
        <h2 id="scanner-title">Scan QR code</h2>
        <button className="mg-circle" aria-label="Close scanner" type="button" onClick={()=>cancel()}><Icon name="close"/></button>
      </div>
      <div className="mg-preview" hidden={!live}>
        <video ref={video} autoPlay playsInline muted aria-label="Camera preview"/>
      </div>
      {offline&&phase!=='idle'&&<p role="alert">Guide offline. Reconnecting automatically…</p>}
      <p className="scan-status" role={problem?'alert':'status'}>{status}</p>
      {!insecure&&(problem==='NotAllowedError'||permission==='denied')&&<details open>
        <summary>Allow camera access</summary>
        <p>In Chrome, Edge or Brave, open the site controls beside the address bar, allow camera access and try again.</p>
      </details>}
      <div className="mg-actions">
        {live&&torch!==null&&<button className="mg-action" onClick={toggleTorch}>{torch?'Turn torch off':'Turn torch on'}</button>}
        {live&&multiple&&<button className="mg-action" onClick={changeCamera}>Switch camera</button>}
        {live&&<button className="mg-action" onClick={()=>cancel()}>Stop</button>}
        {['paused','failed'].includes(phase)&&<>
          {insecure&&touch&&<button className="mg-action" onClick={()=>capture.current.click()}>Take QR photo</button>}
          {!insecure&&<button className="mg-action" onClick={()=>scan()}>{phase==='paused'?'Resume scanning':'Try again'}</button>}
          <button className="mg-action mg-secondary" onClick={pick}><Icon name="upload"/>Upload QR image</button>
          {insecure&&!touch&&<Link className="mg-link" to="/collection">Browse collection</Link>}
        </>}
      </div>
    </dialog>
  </div>
}
