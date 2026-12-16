// Injected in the existing artifact module with its own JSX runtime and React.
function PageButton({id,page,source,passages=[]}) {
  const [visible,setVisible]=a.useState(false)
  return e.jsxs(e.Fragment,{children:[
    e.jsx("small",{className:"qr-evidence-file",children:source.file}),
    e.jsx("button",{type:"button",className:"page-chip","aria-haspopup":"dialog",
      onClick:()=>setVisible(true),children:"p. "+source.page}),
    visible&&e.jsx(SourceDialog,{id,page,passages,close:()=>setVisible(false)})
  ]})
}
function pageChips(id,message){
  if(message.error||message.stopped||message.scores?.refusal?.refused||message.pipeline?.path==="corrective_rag_web")return null
  const scope=message.pipeline?.document_scope
  if(!scope?.verified || !scope.sources || scope.artifact_id!==id)return null
  const refs=message.pipeline?.citations||{}
  const pages=[...new Set([...(message.pages||[]),...(message.scores?.sources?.museum||[]),...Object.keys(refs).map(Number)])]
  if(!pages.length)return null
  return pages.filter(page=>scope.sources[page]).map(page=>e.jsx(PageButton,{id,page,source:scope.sources[page],passages:refs[page]},page))
}
function highlightText(text,passages) {
  const slices=[]
  const lower=text.toLowerCase()
  for(const value of passages){
    const phrase=value.trim().replace(/\s+/g," ")
    const offset=lower.indexOf(phrase.toLowerCase())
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
function SourceDialog({id,page,passages,close}){
  const ref=a.useRef(null)
  const [data,setData]=a.useState(null)
  const [failed,setFailed]=a.useState(false)
  a.useEffect(()=>{
    const dialog=ref.current, abort=new AbortController()
    dialog.showModal()
    museumApi.source(id,page,abort.signal).then(d=>{if(!abort.signal.aborted)setData(d)})
      .catch(()=>{if(!abort.signal.aborted)setFailed(true)})
    return ()=>{abort.abort();dialog.close()}
  },[id,page])
  a.useEffect(()=>{if(data)ref.current?.querySelector("mark")?.scrollIntoView({block:"center"})},[data])
  return e.jsxs("dialog",{className:"record-source",ref,"aria-label":"Source",onCancel:close,
    onClick:event=>{if(event.target===ref.current)close()},children:[
      e.jsxs("header",{children:[
        e.jsxs("div",{children:[e.jsx("small",{children:"SOURCE   /   "+id+"   /   PAGE "+page}),e.jsx("h2",{children:data?.title||"Source"})]}),
        e.jsx("button",{type:"button",className:"page-chip",onClick:close,children:"Close"})]}),
      e.jsx("article",{children:failed?"This page is unavailable. Close and try again.":data?highlightText(data.text,passages):"Loading source…"}),
    ]})
}
