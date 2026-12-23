import {r as React,L as Link,c as useLocation} from "./index-EerCaxE5.js"
import {Icon,SaveButton,NoPicture,FolderQR} from "./gallery.js"

function RecordView({item,open}){
  const qr=React.useRef()
  const previous=useLocation().state?.fromList
  React.useEffect(()=>{document.title=item.name+' · Museum Guide'},[item.name])
  const back=previous==='/saved'||previous?.startsWith('/collection?')?previous:'/collection'
  const [failed,fail]=React.useState(false)
  const details=item.details||{}
  const uploaded=item.source==='uploaded'
  const primary=['Date','Culture or place','Materials and technique','Accession number'].filter(k=>details[k])
  const other=Object.keys(details).filter(k=>!primary.includes(k)&&k!=='Maker'&&k!=='Object type')
  const summary=item.summary?.trim()
  const generated=summary?.startsWith('The catalogue lists ')
  const rows=keys=><dl>{keys.map(key=><div key={key}><dt>{key==='Materials and technique'?'Medium':key}</dt><dd>{details[key]}</dd></div>)}</dl>
  return <div className="mg-object">
    <div className="mg-breadcrumbs">
      <Link className="mg-link" to={back}><Icon name="left" size={18}/>{back==='/saved'?'Saved':'Collection'}</Link>
      <Link className="mg-link" to="/"><Icon name="scan" size={18}/>Scan another</Link>
    </div>
    <section className="mg-record">
      <div className="mg-mat">
        {failed||!item.image_url?.trim()?<NoPicture/>:<button type="button" className="visitor-image-open"
          onClick={open} aria-label={'View a larger image of '+item.name}>
          <img src={item.image_url} alt={item.name} onError={()=>fail(true)}/>
          <span className="mg-circle"><Icon name="expand"/></span>
        </button>}
      </div>
      <div className="mg-info">
        <div className="mg-category">{[details['Object type'],item.id].filter(Boolean).join('   /   ')}</div>
        <h1>{item.name}</h1>
        {details.Maker&&<p className="mg-maker">{details.Maker}</p>}
        {uploaded&&<p>Community contribution {item.uploaded_at&&' · '+new Date(item.uploaded_at*1000).toLocaleDateString()}</p>}
        {summary&&!generated&&<p className="mg-summary">{summary}</p>}
        {primary.length>0&&rows(primary)}
        {(other.length>0||generated)&&<details><summary>More about this object</summary>
          {generated&&<p className="mg-summary">{summary}</p>}{rows(other)}
        </details>}
        <div className="mg-actions">
          <button className="mg-action" onClick={()=>{
            document.getElementById('chat')?.scrollIntoView({block:'start'})
            document.getElementById('question')?.focus({preventScroll:true})
          }}><Icon name="chat"/>Ask the guide</button>
          <SaveButton item={item} label/>
          <button type="button" className="mg-action mg-secondary" aria-label="Show QR code" title="Show QR code"
            onClick={()=>qr.current.showModal()}><Icon name="scan"/></button>
        </div>
      </div>
    </section>
    <dialog ref={qr} aria-labelledby="qr-title" className="mg-dialog mg-qr">
      <div className="mg-title-row"><h2 id="qr-title">Folder QR code</h2>
        <button className="mg-circle" onClick={()=>qr.current.close()} aria-label="Close QR code"><Icon name="close"/></button>
      </div>
      <FolderQR id={item.folder_id} name={item.name}/>
      <p>Scan this code in Museum Guide to open <em>{item.name}</em>.</p>
    </dialog>
  </div>
}

function GuideIntro({item,ask,focus,busy,change}){
  const [docs,update]=React.useState(item.documents||[])
  const [stale,warn]=React.useState(false)
  React.useEffect(()=>{
    const ctl=new AbortController()
    let timer
    async function refresh(){
      try{
        const result=await fetch('/api/artifacts/'+encodeURIComponent(item.id)+'?via=refresh',{cache:'no-store',signal:ctl.signal})
        if(!result.ok)throw Error()
        const row=await result.json()
        if(row.folder_id!==item.folder_id)throw Error()
        if(!ctl.signal.aborted){update(row.documents);warn(false)}
      }catch{if(!ctl.signal.aborted)warn(true)}
      if(!ctl.signal.aborted)timer=setTimeout(refresh,15000)
    }
    timer=setTimeout(refresh,15000)
    return ()=>{ctl.abort();clearTimeout(timer)}
  },[item.id])
  React.useEffect(()=>{
    if(focus&&!busy&&!docs.some(d=>d.doc_id===focus))change('')
  },[docs,focus,busy])
  const prompts=[]
  const details=item.details||{}
  if(details.Date)prompts.push('When was this made?')
  if(details['Materials and technique'])prompts.push('What materials were used?')
  if(details['Culture or place'])prompts.push('Where was this created?')
  return <div className="mg-guide-intro">
    <h2>Ask the guide</h2>
    <p>Explore <em>{item.name}</em> with answers from this folder’s approved documents.</p>
    {docs.length>0&&<label className="mg-focus">Prioritize a document
      <select disabled={busy} value={focus} onChange={event=>change(event.target.value)}>
        <option value="">All approved documents</option>
        {docs.map(d=><option key={d.doc_id} value={d.doc_id} disabled={!d.chunk_count||d.search_status==='failed'}>
          {d.original_filename} · {d.search_status.replace('_',' ')}{d.index_status==='processing'?' ('+d.progress_current+' / '+(d.progress_total||'…')+' pages)':''}
        </option>)}
      </select>
    </label>}
    {stale&&<small role="status">Could not refresh document status. Retrying…</small>}
    <div className="mg-prompts">{prompts.map(q=><button type="button" key={q} onClick={()=>ask(q,false)}>{q}</button>)}</div>
  </div>
}
