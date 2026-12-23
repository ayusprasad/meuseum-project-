import {r as React,L as Link,c as useLocation} from './index-EerCaxE5.js'
import {StaffOnly, Glyph, Notice, useListing, folderLink} from './desk.js'
import {foldersPath,documentsPath} from './museum-api.js'
import {FolderEditor} from './folders.js'

export default function AddDocumentPage(){return <StaffOnly component={Intake}/>}

function Intake({identity,request}){
  const manager=identity.role==='MANAGER'
  const initial=new URLSearchParams(useLocation().search).get('folder')||''
  const [target,choose]=React.useState(initial)
  const [revision,reload]=React.useReducer(x=>x+1,0)
  const catalog=useListing(request,foldersPath,revision)
  const [creating,create]=React.useState(false)
  const [busy,working]=React.useState(false)
  const [items,set]=React.useState([])
  const [dragging,highlight]=React.useState(false)
  const running=React.useRef(false)
  const pending=items.filter(item=>!item.result)
  const submitted=items.length-pending.length
  const full=items.length>0&&!pending.length
  const folders=catalog.data?.items||[]
  const current=folders.find(row=>row.folder_id===target)
  const listing=useListing(request,current?documentsPath(target):null,revision)
  const approved=(listing.data?.items||[]).filter(d=>d.folder_id===target&&d.status==='approved'&&d.origin!=='watch')
  const back=folderLink(manager,initial)
  const ready=current&&pending.length>0&&pending.every(row=>!row.problem&&!row.checking)

  function patch(item,edits){
    set(rows=>rows.map(row=>row.file===item.file?{...row,...edits}:row))
  }

  function pick(files){
    if(!files.length||running.current)return
    const added=Array.from(files,file=>({file,id:'',checking:true}))
    set(rows=>rows.concat(added))
    // The browser reads only the signature. FormData passes each File to fetch directly.
    const allowedExt=/\.(pdf|docx|pptx|xlsx|csv|txt|md|jpe?g|png)$/i
    for(const item of added){
      const file=item.file
      if(!allowedExt.test(file.name.trim())){
        patch(item,{checking:false,problem:'Choose a supported document (.pdf, .docx, .pptx, .xlsx, .csv, .txt, .md, .jpg, .png).'})
        continue
      }
      if(/\.pdf$/i.test(file.name.trim())){
        file.slice(0,5).text().then(header=>patch(item,{checking:false,problem:header==='%PDF-'?'':'Missing PDF header.'}))
          .catch(()=>patch(item,{checking:false,problem:'Could not read the file.'}))
      }else{
        patch(item,{checking:false,problem:file.size>0?'':'Empty file.'})
      }
    }
  }

  async function submit(event){
    event.preventDefault()
    if(!ready||running.current)return
    running.current=true
    working(true)
    try{
      for(const item of pending){
        const body=new FormData()
        body.set('file',item.file)
        if(item.replaces)body.set('replaces_doc_id',item.replaces)
        if(item.id.trim())body.set('doc_id',item.id.trim())
        patch(item,{saving:true,error:''})
        try{
          const result=await request(documentsPath(target),{method:'POST',body})
          patch(item,{result,saving:false})
        }catch(e){
          patch(item,{saving:false,error:e.message})
          if([401,403,429].includes(e.status))break
        }
      }
    }finally{
      running.current=false
      working(false)
    }
  }

  return <div className="desk">
    <div className="ds-curator ds-stack dc-intake">
      <Link to={back} className="ds-back"><Glyph name="left" size={16}/>{initial?'Back to folder':'All folders'}</Link>
      <div><h1>Add a document</h1>
        <p className="ds-muted">Choose a folder and add the documents that describe this artifact. A manager reviews each file.</p></div>
      <Notice state={catalog}/>
      {catalog.error&&<button className="ds-button" onClick={reload}>Retry</button>}
      {catalog.data&&<form className="ds-stack ds-panel dc-form" onSubmit={submit} aria-busy={busy}>
        <div className="ds-row">
          <label className="dc-target">Artifact folder
            <select required disabled={busy||!!submitted} value={target} onChange={e=>{choose(e.target.value);set(rows=>rows.map(row=>({...row,replaces:''})))}}>
              <option value="">{folders.length?'Select a folder':'Create a folder first'}</option>
              {folders.map(row=><option key={row.folder_id} value={row.folder_id}>{row.display_name} · {row.folder_name}</option>)}
            </select>
          </label>
          {!submitted&&<button className="ds-button" type="button" disabled={busy} onClick={()=>create(true)}>New folder</button>}
        </div>
        <div hidden={full} className="dc-drop" data-active={dragging}
          onDragOver={event=>{event.preventDefault();highlight(true)}}
          onDragLeave={()=>highlight(false)}
          onDrop={event=>{event.preventDefault();highlight(false);pick(event.dataTransfer.files)}}>
          <Glyph name="upload" size={25}/>
          <label className="ds-button" htmlFor="document-files">Select files</label>
          <input type="file" id="document-files" accept=".pdf,.docx,.pptx,.xlsx,.csv,.txt,.md,.jpg,.jpeg,.png,application/pdf" multiple disabled={busy}
            aria-describedby="document-file-help" onChange={event=>{pick(event.target.files);event.target.value=''}}/>
          <p className="ds-muted" id="document-file-help">Or drop PDF, Office, text, CSV, or image files here. Leave IDs blank to generate them automatically.</p>
        </div>
        {items.map((item,i)=><div key={i} className="ds-row dc-entry">
          <div>
            <strong>{item.file.name}</strong>
            {!!approved.length&&!item.result&&!item.problem&&<label>After approval
              <select disabled={busy} value={item.replaces||''} onChange={e=>patch(item,{replaces:e.target.value,error:''})}>
                <option value="">Add as a new document</option>
                {approved.map(d=><option key={d.doc_id} value={d.doc_id}>Replace {d.original_filename} ({d.doc_id})</option>)}
              </select>
            </label>}
            <small>{item.result?.stored_filename||(item.saving?'Uploading…':item.checking?'Checking file…':Math.ceil(item.file.size/1024).toLocaleString()+' KB')}</small>
            {(item.problem||item.error)&&<p role="alert" className="dc-bad">{item.problem||item.error}</p>}
          </div>
          {item.result?<span className="ds-tag" data-tone="warn">Pending approval</span>:
            <div className="ds-actions">
              {!item.problem&&<label>Document ID (optional)
                <input value={item.id} pattern="[A-Za-z0-9]{1,64}" title="Use up to 64 letters or digits." disabled={busy}
                  onChange={e=>patch(item,{id:e.target.value,error:''})}/>
              </label>}
              <button type="button" className="ds-icon" aria-label={'Remove '+item.file.name} disabled={busy}
                onClick={()=>set(rows=>rows.filter(row=>row!==item))}><Glyph name="close"/></button>
            </div>}
        </div>)}
        {busy&&<div role="status" className="ds-actions">Submitting for review… <progress aria-label="Uploading PDF"/></div>}
        {submitted>0&&<div className="dm-note" role="status">
          <strong>{submitted} of {items.length} submitted for approval.</strong>
          <div className="ds-actions">
            <Link className="ds-button ds-primary" to={folderLink(manager,target)}>View folder</Link>
            {full&&<button type="button" className="ds-button" onClick={()=>set([])}>Add more documents</button>}
          </div>
        </div>}
        {!full&&<div className="ds-actions dm-footer">
          <button type="submit" className="ds-button ds-primary" disabled={!ready||busy}>{busy?'Submitting…':'Submit for approval'}</button>
        </div>}
      </form>}
      {creating&&<FolderEditor action="create" request={request} close={()=>create(false)}
        done={result=>{create(false);reload();choose(result.folder_id)}}/>}
    </div>
  </div>
}
