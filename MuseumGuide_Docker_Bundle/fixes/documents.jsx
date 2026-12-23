import {r as React,L as Link} from './index-EerCaxE5.js'
import {Picture} from './gallery.js'
import {Dialog, Glyph, Notice, useListing, dateLabel, count, folderLink} from './desk.js'
import {documentPath} from './museum-api.js'

const documentsApi='/api/curator/documents'
const statusLabel={pending:'Pending approval',approved:'Approved',rejected:'Rejected'}
const indexLabel={queued:'Queued',processing:'Processing',indexed:'Indexed',failed:'Indexing failed'}
const pipelineLabel={searchable:'Searchable',graph_ready:'Graph ready'}

function Alerts({data,request,reload,open}){
  const [saving,setSaving]=React.useState(null)
  const [error,fail]=React.useState('')
  const [onlyUnread,toggle]=React.useState(false)
  const list=(data.notifications||[]).filter(n=>!onlyUnread||!n.read_at)
  async function read(id){
    if(saving!==null)return
    setSaving(id);fail('')
    try{
      await request(documentsApi+'/notifications/'+encodeURIComponent(id)+'/read',{method:'POST',body:{}})
      reload()
    }catch(e){fail(e.message)}
    finally{setSaving(null)}
  }
  return <details className="ds-panel ds-fold dc-alerts">
    <summary>Notifications <span className="ds-tag" data-tone={data.unread?'warn':''}>{count(data.unread)} unread</span><Glyph name="down"/></summary>
    <div>
      {error&&<p role="alert" className="ds-error">{error}</p>}
      <div className="ds-row">
        <label><input type="checkbox" checked={onlyUnread} onChange={()=>toggle(!onlyUnread)}/>Unread only</label>
        <button className="ds-inline" disabled={!data.unread||saving!==null} onClick={()=>read(0)}>Mark all as read</button>
      </div>
      <div className="ds-scroll" tabIndex={0} role="region" aria-label="Document notifications">
        {!list.length&&<p className="ds-muted ds-blank">{onlyUnread?'No unread notifications.':'No notifications yet.'}</p>}
        {list.map(n=><article className="ds-row dc-alert" key={n.id} data-new={!n.read_at}>
          <div><p>{n.message}</p><small>{dateLabel(n.created_at)} · Request #{n.request_id}</small></div>
          <div className="ds-actions">
            {data.items.some(row=>row.id===n.request_id)&&<button type="button" className="ds-inline" onClick={()=>open(n.request_id)}>View request</button>}
            {!n.read_at&&<button type="button" className="ds-button" disabled={saving!==null} onClick={()=>read(n.id)}>Mark as read</button>}
          </div>
        </article>)}
      </div>
    </div>
  </details>
}


const actions={
  retry:['Retry indexing?','The guide will rebuild the index from the source document.','Retry now'],
  cancel:['Cancel indexing?','This document will be hidden from search until indexing resumes.','Stop indexing'],
  approve:['Approve document?','The PDF will be queued for indexing. Once indexed, it can be used in answers for this folder.','Confirm approval'],
  reject:['Reject document?','The PDF will be removed. The uploader will see your reason.','Confirm rejection'],
  delete:['Delete document?','This permanently removes the PDF and its indexed text.','Confirm deletion']
}

function Decision({row,action,request,close,done}){
  const [reason,explain]=React.useState('')
  const [busy,setBusy]=React.useState(false)
  const [error,fail]=React.useState('')
  const [title,message,submit]=action==='delete'&&row.origin==='watch'
    ? ['Delete document?','The original file stays in the watched folder. Remove it there to prevent reimport.','Confirm deletion']
    : actions[action]
  const reject=action==='reject'
  async function confirm(event){
    event.preventDefault()
    if(busy||reject&&!reason.trim())return
    setBusy(true);fail('')
    try{
      const path=documentPath(row.folder_id,row.doc_id)
      if(action==='delete')await request(path,{method:'DELETE'})
      else await request(path+'/'+action,{method:'POST',body:reject?{reason:reason.trim()}:{}})
      done()
    }catch(e){fail(e.message)}
    finally{setBusy(false)}
  }
  return <Dialog title={title} busy={busy} close={close}>
    <form className="ds-stack dc-form" onSubmit={confirm}>
      <p><strong>{row.original_filename}</strong><br/>{row.stored_filename}</p>
      <p>{message}</p>
      {reject&&<label>Rejection reason
        <textarea rows="4" required maxLength={1000} value={reason} onChange={e=>explain(e.target.value)} disabled={busy}/>
      </label>}
      {error&&<p role="alert" className="ds-error">{error}</p>}
      <div className="ds-actions dm-footer">
        <button type="button" className="ds-button" disabled={busy} onClick={close}>Cancel</button>
        <button className={'ds-button ds-primary'+(action==='approve'?'':' dc-reject')}
          disabled={busy||reject&&!reason.trim()}>{busy?'Saving…':submit}</button>
      </div>
    </form>
  </Dialog>
}

function ScanReport({row,base,request}){
  const [pages,show]=React.useState(null)
  const [error,fail]=React.useState('')
  async function load(event){
    if(!event.currentTarget.open)return
    fail('')
    try{show((await request(base+'/status')).ocr_pages||[])}
    catch(e){fail(e.message)}
  }
  if(!row.ocr_count)return null
  return <details className="dc-report" onToggle={load}>
    <summary className={row.retake_count?'dc-bad':''}>
      OCR read {count(row.ocr_count)} {row.ocr_count===1?'page':'pages'}
      {row.retake_count>0&&' · Retake '+count(row.retake_count)}
    </summary>
    {error?<p role="alert">{error}</p>:!pages?<small>Loading…</small>:
      <div tabIndex={0} aria-label="OCR results">
        {pages.map(p=><small key={p.page} className={p.retake?'dc-bad':''}>
          Page {p.page} · {p.engine}{p.confidence!=null&&' · '+Math.round(p.confidence)+'% confidence'}
          {p.blur&&' · Blurred'}{p.split&&' · Spread'}{p.retake&&' · Photograph again'}
        </small>)}
      </div>}
  </details>
}

function DocumentRow({row,manager,folderId,choose,request}){
  const base=documentPath(row.folder_id,row.doc_id)
  const pending=row.status==='pending'
  const rejected=row.status==='rejected'
  const failed=row.index_status==='failed'
  const active=row.status==='approved'&&['queued','processing'].includes(row.index_status)
  return <article className="dc-doc">
    <Picture src={row.image_url} loading="lazy"/>
    <div>
      <h3>{row.original_filename}</h3>
      {row.replaces_doc_id&&<p>{pending?'Approval will replace':'Replaces'} document {row.replaces_doc_id}</p>}
      <small>{row.stored_filename}{row.page_count>0?' · '+count(row.page_count)+' pages':''}</small>
      {!folderId&&<Link className="ds-inline" to={folderLink(manager,row.folder_id)}>{row.folder_name} <Glyph name="next" size={14}/></Link>}
      <p>Uploaded by {row.uploaded_by} · {dateLabel(row.created_at)}</p>
      {row.approved_by&&<p>Approved by {row.approved_by} · {dateLabel(row.approved_at||row.updated_at)}</p>}
      {row.rejection_reason&&<p className="dc-bad">{row.rejection_reason}</p>}
      {row.error&&<p className="dc-bad">{row.error}</p>}
      <ScanReport {...{row,base,request}}/>
    </div>
    <div className="dc-status">
      <span className="ds-tag" data-tone={pending?'warn':rejected?'bad':'good'}>{statusLabel[row.status]||row.status}</span>
      {row.status==='approved'&&<small className={failed?'dc-bad':''}>{indexLabel[row.index_status]}</small>}
      {pipelineLabel[row.pipeline_status]&&<small>{pipelineLabel[row.pipeline_status]}</small>}
      {active&&row.progress?.current>0&&<small>Page {row.progress.current}
        {row.progress.total>0&&' of '+row.progress.total}{row.chunk_count>0&&' · Searchable'}</small>}
      {row.retry_at>0&&failed&&<small>Retry at {new Date(row.retry_at*1000).toLocaleTimeString()}</small>}
      {row.graph_status==='failed'&&<small className="dc-bad">{row.graph_error||'Graph failed'}</small>}
    </div>
    <div className="ds-actions">
      {!rejected&&row.has_pdf!==false&&<a className="ds-button" href={base+'/pdf'} target="_blank" rel="noopener noreferrer">{/\.pdf$/i.test(row.original_filename||'')?'View PDF':'View file'} <Glyph name="diag" size={15}/></a>}
      {manager&&active&&<button className="ds-button" disabled={Boolean(row.cancel_requested)} onClick={()=>choose(row,'cancel')}>{row.cancel_requested?'Stopping…':'Cancel indexing'}</button>}
      {manager&&failed&&<button className="ds-button" onClick={()=>choose(row,'retry')}>Retry indexing</button>}
      {rejected&&<Link className="ds-button" to={'/add-document?folder='+encodeURIComponent(row.folder_id)}>Resubmit</Link>}
      {manager&&pending&&<>
        <button className="ds-button ds-primary" onClick={()=>choose(row,'approve')}>Approve</button>
        <button className="ds-button dc-bad" onClick={()=>choose(row,'reject')}>Reject</button>
      </>}
      {manager&&<button className="ds-button dc-bad" onClick={()=>choose(row,'delete')}>Delete</button>}
    </div>
  </article>
}

export function DocumentList({items=[],manager,folderId,request,reload,notifications}){
  const [query,search]=React.useState('')
  const [group,filter]=React.useState(!folderId&&manager?'pending':'all')
  const [decision,set]=React.useState(null)
  const [notice,tell]=React.useState('')
  const [page,go]=React.useState(0)
  const text=query.trim().toLowerCase()
  const list=items.filter(row=>(!folderId||row.folder_id===folderId)&&(group==='all'||row.status===group||row.index_status===group||row.pipeline_status===group||
    (group==='searchable'&&(row.index_status==='indexed'||(row.index_status==='processing'&&row.chunk_count>0&&!row.cancel_requested))))&&
    [row.original_filename,row.stored_filename,row.doc_id,row.folder_name,row.uploaded_by,row.approved_by].join(' ').toLowerCase().includes(text))
  const pageSize=12
  const last=Math.max(0,Math.ceil(list.length/pageSize)-1)
  const current=Math.min(page,last)
  const target=decision&&items.find(row=>row.doc_id===decision.id&&row.status===decision.status)
  function choose(row,action){set({id:row.doc_id,status:row.status,action})}
  function done(){
    tell({approve:'Document approved and queued for indexing.',reject:'Document rejected.',delete:'Document deleted.',retry:'Indexing queued.',cancel:'Cancellation requested.'}[decision.action])
    set(null);reload()
  }
  function show(id){
    filter('all');go(0);search(items.find(row=>row.id===id)?.doc_id||'')
  }
  return <>
    {notifications&&<Alerts data={notifications} request={request} open={show} reload={reload}/>}
    <section className="ds-panel dc-requests">
      <div className="ds-row">
        <h2>{manager&&group==='pending'?'Approval queue':'Documents'} <span className="ds-total">{count(list.length)}</span></h2>
        <div className="ds-actions">
          <label className="du-search"><Glyph name="search" size={17}/>
            <input type="search" aria-label="Search documents" placeholder="Search documents" value={query}
              onChange={e=>{search(e.target.value);go(0)}}/>
          </label>
          <select aria-label="Document status" value={group} onChange={e=>{filter(e.target.value);go(0)}}>
            {Object.entries({all:'All statuses',...statusLabel,...indexLabel,...pipelineLabel}).map(([key,label])=><option key={key} value={key}>{label}</option>)}
          </select>
        </div>
      </div>
      {notice&&<p role="status" className="dm-note">{notice}</p>}
      {!list.length&&<p className="ds-blank ds-muted">{!items.length?'No documents yet.':group==='pending'&&!text?'No documents awaiting approval.':'No matching documents.'}</p>}
      {list.slice(current*pageSize,(current+1)*pageSize).map(row=>
        <DocumentRow key={row.doc_id} {...{row,manager,folderId,choose,request}}/>)}
      {last>0&&<div className="ds-row du-pages">
        <span role="status">Page {current+1} of {last+1}</span>
        <div className="ds-actions">
          <button className="ds-button" disabled={!current} onClick={()=>go(current-1)}>Previous</button>
          <button className="ds-button" disabled={current===last} onClick={()=>go(current+1)}>Next</button>
        </div>
      </div>}
    </section>
    {target&&<Decision row={target} action={decision.action} request={request} close={()=>set(null)} done={done}/>}
  </>
}

export function Documents({manager,request,revision,overview=false,reload}){
  const listing=useListing(request,documentsApi,revision,overview?30000:6000)
  const {data}=listing
  const summary=data?.summary
  if(!data)return <Notice state={listing}/>
  return <>
    <Notice state={listing}/>
    {overview?summary&&<section className="ds-panel dc-summary">
      <div className="ds-row"><h2>Collection documents <span className="ds-total">All dates</span></h2>
        <Link to="/manager?section=documents&requests=all" className="ds-inline">Approval queue ({count(summary.pending)}) <Glyph name="right"/></Link>
      </div>
      <dl className="dc-totals" aria-label="Document summary">
        {Object.entries({pending:'Pending approval',processing:'Processing',ready:'Indexed',failed:'Failed jobs'})
          .map(([key,label])=><div key={key}><dt>{label}</dt><dd className={key==='failed'&&summary[key]?'dc-bad':''}>{count(summary[key])}</dd></div>)}
      </dl>
    </section>:<DocumentList items={data.items} manager={manager} notifications={data} request={request} reload={reload}/>}
  </>
}
