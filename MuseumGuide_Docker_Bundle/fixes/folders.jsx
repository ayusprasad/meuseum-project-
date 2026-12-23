import {r as React,L as Link,c as useLocation,u as useNavigate} from './index-EerCaxE5.js'
import {Dialog, Glyph, Notice, useListing, folderLink, count} from './desk.js'
import {FolderQR, Picture} from './gallery.js'
import {foldersPath,folderPath,documentsPath} from './museum-api.js'
import {Documents, DocumentList} from './documents.js'

const actions={
  create:['Create folder','Create folder'],
  edit:['Edit folder','Save changes'],
  rotate:['Regenerate QR code?','Regenerate','Printed codes and links for this folder will stop working. Replace the labels after saving.'],
  reindex:['Reindex this folder?','Reindex','The guide will process all approved PDFs in this folder again.'],
  remove:['Delete empty folder?','Delete folder','The folder and its QR code will be permanently removed.']
}

export function FolderEditor({action,folder,request,done,close}){
  const [busy,setBusy]=React.useState(false)
  const [error,fail]=React.useState('')
  const [name,rename]=React.useState(folder?.display_name||'')
  const [description,describe]=React.useState(folder?.description||'')
  const [title,submit,message]=actions[action]
  const editing=action==='create'||action==='edit'
  async function save(event){
    event.preventDefault()
    if(busy||editing&&!name.trim())return
    setBusy(true);fail('')
    const body=editing?{display_name:name.trim(),description:description.trim()}:undefined
    const path=folder?folderPath(folder.folder_id):foldersPath
    const suffix={rotate:'/qr/regenerate',reindex:'/reindex'}[action]||''
    const method={edit:'PATCH',remove:'DELETE'}[action]||'POST'
    try{
      const result=await request(path+suffix,{method,body})
      done(result)
    }catch(e){fail(e.message)}
    finally{setBusy(false)}
  }
  return <Dialog title={title} close={close} busy={busy}>
    <form className="ds-stack dc-form" onSubmit={save}>
      {editing?<><label>Folder name
        <input required maxLength={255} value={name} onChange={e=>rename(e.target.value)} disabled={busy}/>
      </label>
      <label>Description (optional)
        <textarea rows="3" maxLength={10000} value={description} onChange={e=>describe(e.target.value)} disabled={busy}/>
      </label></>:<><b>{folder.display_name}</b><p>{message}</p></>}
      {error&&<p role="alert" className="ds-error">{error}</p>}
      <div className="ds-actions dm-footer">
        <button type="button" className="ds-button" disabled={busy} onClick={close}>Cancel</button>
        <button className={'ds-button ds-primary'+(action==='remove'?' dc-reject':'')} disabled={busy||editing&&!name.trim()}>{busy?'Saving…':submit}</button>
      </div>
    </form>
  </Dialog>
}

function FolderList({manager,request,revision,reload}){
  const list=useListing(request,foldersPath,revision,30000)
  const [query,search]=React.useState('')
  const [showAll,expand]=React.useState(false)
  const [creating,create]=React.useState(false)
  const navigate=useNavigate()
  const rows=(list.data?.items||[]).filter(folder=>
    [folder.display_name,folder.description,folder.folder_name,folder.folder_id].join(' ').toLowerCase().includes(query.trim().toLowerCase()))
  return <section className="ds-stack" aria-label="Artifact folders">
    <div className="ds-row dc-search">
      <label className="du-search"><Glyph name="search" size={17}/>
        <input type="search" placeholder="Search folders" aria-label="Search folders" value={query}
          onChange={event=>{search(event.target.value);expand(false)}}/>
      </label>
      <button className="ds-button" onClick={()=>create(true)}><Glyph name="plus" size={16}/>New folder</button>
    </div>
    <Notice state={list}/>
    {list.data&&!rows.length&&<p className="ds-panel ds-muted">{query?'No matching folders.':'Create a folder for the first artifact to start adding PDFs.'}</p>}
    <div className="dc-folders">
      {rows.slice(0,showAll?rows.length:12).map(folder=>
        <Link key={folder.folder_id} className="ds-panel dc-card" to={folderLink(manager,folder.folder_id)}>
          <Picture src={folder.image_url} loading="lazy"/>
          <div>
            <h3>{folder.display_name}</h3>
            <small>{folder.folder_name}</small>
            <span>{count(folder.document_count)} {folder.document_count===1?'document':'documents'}</span>
          </div>
          <Glyph name="next" size={16}/>
        </Link>)}
    </div>
    {rows.length>12&&<button className="ds-button" onClick={()=>expand(!showAll)}>{showAll?'Show fewer':'Show all '+count(rows.length)+' folders'}</button>}
    {creating&&<FolderEditor action="create" request={request} close={()=>create(false)}
      done={result=>{create(false);reload();navigate(folderLink(manager,result.folder_id))}}/>}
  </section>
}

function FolderDetail({id,manager,request,revision,reload}){
  const folder=useListing(request,folderPath(id),revision)
  const docs=useListing(request,documentsPath(id),revision,6000)
  const [action,choose]=React.useState('')
  const [qrVersion,setQR]=React.useState(0)
  const [notice,tell]=React.useState('')
  const navigate=useNavigate()
  const back=folderLink(manager)
  const item=folder.data
  function done(){
    choose('');reload()
    if(action==='remove'){navigate(back,{replace:true});return}
    if(action==='rotate')setQR(Date.now())
    tell({rotate:'The new QR code is ready to download.',reindex:'Approved documents queued for indexing.',edit:'Folder saved.'}[action])
  }
  return <>
    <Link to={back} className="ds-back"><Glyph name="left" size={16}/>All folders</Link>
    <Notice state={folder}/>
    {item&&<>
      <section className="ds-panel dc-folder">
        <div className="ds-stack">
          <div>
            <p className="ds-muted">{item.folder_name}</p>
            <h2>{item.display_name}</h2>
          </div>
          {item.description&&<p>{item.description}</p>}
          <div className="ds-actions">
            <Link className="ds-inline" to={'/artifact/'+encodeURIComponent(id)}>Open guide <Glyph name="diag" size={16}/></Link>
          </div>
          {manager&&<div className="ds-actions">
            <button className="ds-button" onClick={()=>choose('edit')}>Edit folder</button>
            <button className="ds-button" onClick={()=>choose('reindex')}>Reindex folder</button>
            {docs.data?.items?.length===0&&<button className="ds-button dc-bad" onClick={()=>choose('remove')}>Delete folder</button>}
          </div>}
          {notice&&<p role="status" className="dm-note">{notice}</p>}
        </div>
        <div className="dc-code">
          <FolderQR id={id} name={item.display_name} revision={qrVersion}/>
          {manager&&<button className="ds-button" onClick={()=>choose('rotate')}><Glyph name="refresh" size={16}/>Regenerate QR code</button>}
        </div>
      </section>
      {action&&<FolderEditor action={action} folder={item} request={request} close={()=>choose('')} done={done}/>}
      <Notice state={docs}/>
      {docs.data&&<DocumentList items={docs.data.items} manager={manager} request={request} reload={reload} folderId={id}/>}
    </>}
  </>
}

export function Folders(props){
  const params=new URLSearchParams(useLocation().search)
  const id=params.get('folder')
  const queue=params.has('requests')
  const back=folderLink(props.manager)
  React.useEffect(()=>{window.scrollTo(0,0)},[id,queue])
  if(id)return <FolderDetail key={id} id={id} {...props}/>
  return <>
    <nav className="ds-segment dc-tabs" aria-label="Document views">
      <Link aria-current={!queue?'page':undefined} to={back}>Artifact folders</Link>
      <Link aria-current={queue?'page':undefined} to={back+(props.manager?'&':'?')+'requests=all'}>{props.manager?'Approval queue':'My uploads'}</Link>
    </nav>
    {queue?<Documents {...props}/>:<FolderList {...props}/>}
  </>
}
