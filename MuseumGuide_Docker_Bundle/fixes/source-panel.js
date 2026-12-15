// Injected in the existing artifact module with its own JSX runtime and React.
function SourceDocuments({record}) {
  if(!record.documents?.length)return null
  return e.jsxs("section",{className:"record-documents",children:[
    e.jsx("h2",{children:"Source documents"}),
    ...record.documents.map(doc=>e.jsxs("div",{children:[
      e.jsx("strong",{children:doc.title}),
      e.jsxs("div",{className:"page-links",children:[
        ...doc.pages.map(page=>e.jsx(PageButton,{id:record.id,page},page)),
        doc.view_url&&e.jsx("a",{href:doc.view_url,target:"_blank",rel:"noopener noreferrer",children:"Open source PDF ↗"})
      ]})
    ]},doc.pdf||doc.title))
  ]})
}
function PageButton({id,page,passages=[]}) {
  const [visible,setVisible]=a.useState(false)
  return e.jsxs(e.Fragment,{children:[
    e.jsx("button",{type:"button",className:"page-chip","aria-haspopup":"dialog",
      onClick:()=>setVisible(true),children:"p. "+page}),
    visible&&e.jsx(SourceDialog,{id,page,passages,close:()=>setVisible(false)})
  ]})
}
function pageChips(id,message){
  if(message.error||message.stopped||message.scores?.refusal?.refused||message.pipeline?.path==="corrective_rag_web")return null
  const refs=message.pipeline?.citations||{}
  const pages=[...new Set([...(message.pages||[]),...(message.scores?.sources?.museum||[]),...Object.keys(refs).map(Number)])]
  return pages.map(page=>e.jsx(PageButton,{id,page,passages:refs[page]},page))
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
      data?.pdf_url&&e.jsx("footer",{children:e.jsx("a",{href:data.pdf_url+"#page="+page,target:"_blank",rel:"noopener noreferrer",children:"Open original PDF · page "+page+" ↗"})})
    ]})
}
