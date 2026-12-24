// Injected in the existing artifact module with its own JSX runtime and React.
function PageButton({id,source}) {
  const [visible,setVisible]=a.useState(false)
  const title=source.doc_name+' · Page '+source.page
  return e.jsxs(e.Fragment,{children:[
    e.jsx("small",{className:"qr-evidence-file",children:(source.ref?"["+source.ref+"] ":"")+source.doc_name}),
    e.jsx("button",{type:"button",className:"page-chip","aria-haspopup":"dialog",title,"aria-label":title,
      onClick:()=>setVisible(true),children:"p. "+source.page}),
    visible&&e.jsx(SourceDialog,{id,source,close:()=>setVisible(false)})
  ]})
}
function FolderSources({folderId,message}){
  const pages=new Map()
  const pipeline=message.pipeline
  if(!message.error&&!message.stopped&&!message.scores?.refusal?.refused&&
     (!pipeline?.folder_id||pipeline.folder_id===folderId)){
    for(const ref of pipeline?.citations||[]){
      if(!ref.doc_id||!ref.page||(ref.folder_id&&ref.folder_id!==folderId))continue
      const key=ref.doc_id+':'+ref.page
      if(!pages.has(key))pages.set(key,{...ref,doc_name:ref.doc_name||ref.doc_id,passages:[]})
      if(ref.text)pages.get(key).passages.push(ref.text)
    }
  }
  return e.jsxs("div",{className:"answer-check",children:[
    e.jsx(qe,{message}),
    pages.size>0&&e.jsx("strong",{className:"guide-source-heading",children:message.result?.source_heading||"Sources"}),
    pages.size>0&&e.jsx("div",{className:"score-sources","aria-label":"Answer sources",
      children:Array.from(pages,([key,source])=>e.jsx(PageButton,{id:folderId,source},key))})
  ]})
}
function highlightText(text,passages) {
  const slices=[]
  for(const value of passages){
    // The index returns verbatim excerpts. Keep PDF line breaks when locating them.
    const phrase=value.trim()
    const offset=text.indexOf(phrase)
    if(offset>=0&&phrase)slices.push([offset,offset+phrase.length])
  }
  let pos=0
  const parts=[]
  for(const [start,end] of slices.sort((x,y)=>x[0]-y[0])){
    if(start<pos)continue
    parts.push(text.slice(pos,start),e.jsx("mark",{children:text.slice(start,end)},start))
    pos=end
  }
  return [...parts,text.slice(pos)]
}
function SourceDialog({id,source,close}){
  const {page,doc_id,passages}=source
  const ref=a.useRef(null)
  const [data,setData]=a.useState(null)
  const [failed,setFailed]=a.useState(false)
  a.useEffect(()=>{
    const dialog=ref.current, abort=new AbortController()
    dialog.showModal()
    museumApi.source(id,doc_id,page,abort.signal).then(d=>{if(!abort.signal.aborted)setData(d)})
      .catch(()=>{if(!abort.signal.aborted)setFailed(true)})
    return ()=>{abort.abort();dialog.close()}
  },[id,doc_id,page])
  a.useEffect(()=>{if(data)ref.current?.querySelector("mark")?.scrollIntoView({block:"center"})},[data])
  return e.jsxs("dialog",{className:"record-source",ref,"aria-label":"Source",onCancel:close,
    onClick:event=>{if(event.target===ref.current)close()},children:[
      e.jsxs("header",{children:[
        e.jsxs("div",{children:[e.jsx("small",{children:"SOURCE   /   "+doc_id+"   /   PAGE "+page}),e.jsx("h2",{children:data?.title||"Source"})]}),
        e.jsx("button",{type:"button",className:"page-chip",onClick:close,children:"Close"})]}),
      e.jsxs("article",{children:[
        e.jsx("h3",{children:"PDF text · "+source.doc_name+" · Page "+source.page}),
        failed?"This page is unavailable. Close and try again.":data?highlightText(data.text,passages):"Loading source…"
      ]}),
    ]})
}
