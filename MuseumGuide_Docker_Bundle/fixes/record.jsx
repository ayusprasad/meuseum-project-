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
  const summary=item.description_verified&&item.summary?.trim()
  const rows=keys=><dl>{keys.map(key=><div key={key}><dt>{key==='Materials and technique'?'Medium':key}</dt><dd>{details[key]}</dd></div>)}</dl>
  return <div className="mg-object">
    <div className="mg-breadcrumbs">
      <Link className="mg-link" to={back}><Icon name="left" size={18}/>{back==='/saved'?'Saved':'Collection'}</Link>
      <Link className="mg-link" to="/"><Icon name="scan" size={18}/>Scan another</Link>
    </div>
    <section className="mg-record">
      <figure className="mg-figure">
        <div className="mg-mat">
        {failed||!item.image_url?.trim()?<NoPicture/>:<button type="button" className="visitor-image-open"
          onClick={open} aria-label={'View a larger image of '+item.name}>
          <img src={item.image_url} alt={item.name} onError={()=>fail(true)}/>
          <span className="mg-circle"><Icon name="expand"/></span>
        </button>}
        </div>
        {summary&&<figcaption className="mg-summary">{summary}</figcaption>}
      </figure>
      <div className="mg-info">
        <div className="mg-category">{[details['Object type'],item.id].filter(Boolean).join('   /   ')}</div>
        <h1>{item.name}</h1>
        {details.Maker&&<p className="mg-maker">{details.Maker}</p>}
        {uploaded&&<p>Community contribution {item.uploaded_at&&' · '+new Date(item.uploaded_at*1000).toLocaleDateString()}</p>}
        {primary.length>0&&rows(primary)}
        {other.length>0&&<details><summary>More about this object</summary>
          {rows(other)}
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

function AnswerBody({message}){
  const blocks=message.result?.blocks
  if(!blocks?.length||message.error||message.stopped)return <span className="bubble-text">{message.text}</span>
  const line=block=><>{block.text}{block.refs?.map(n=><sup key={n}> [{n}]</sup>)}</>
  return <div className="bubble-text guide-answer">
    <p>{line(blocks[0])}</p>
    {blocks.length>1&&<ul>{blocks.slice(1).map((block,i)=><li key={i}>{line(block)}</li>)}</ul>}
  </div>
}

function GuideIntro({item,ask}){
  const prompts=[]
  const details=item.details||{}
  if(details.Date)prompts.push('When was this made?')
  if(details['Materials and technique'])prompts.push('What materials were used?')
  if(details['Culture or place'])prompts.push('Where was this created?')
  return <div className="mg-guide-intro">
    <h2>Ask the guide</h2>
    <p>Explore <em>{item.name}</em> with answers from this folder’s approved documents.</p>
    <div className="mg-prompts">{prompts.map(q=><button type="button" key={q} onClick={()=>ask(q,false)}>{q}</button>)}</div>
  </div>
}
