import {r as React,L as Link,c as useLocation,u as useNavigate} from "./index-EerCaxE5.js"
import {GalleryGrid,Icon,useSaved,removeSaved,catalogue,selectedWorks} from "./gallery.js"

export default function Collection(){
  const location=useLocation()
  const saved=location.pathname==='/saved'
  const ids=useSaved()
  const key=saved?ids.join(','):''
  const navigate=useNavigate()
  const query=(new URLSearchParams(location.search).get('search')||'').slice(0,200)
  const [search,setSearch]=React.useState(query)
  const [result,show]=React.useState({items:[],total:0})
  const [offset,more]=React.useState(0)
  const [busy,loading]=React.useState(true)
  const [error,fail]=React.useState(false)
  const [attempt,retry]=React.useState(0)
  const field=React.useRef()
  // Keep typing synchronous even while a router transition is pending.
  const latest=React.useRef(query)
  React.useEffect(()=>{
    if(query!==latest.current&&query===(new URLSearchParams(window.location.search).get('search')||'')){
      latest.current=query
      setSearch(query)
      more(0)
    }
  },[query])
  React.useEffect(()=>{
    loading(true)
    fail(false)
    const req=new AbortController()
    const timeout=setTimeout(async()=>{
      try{
        if(saved){
          const items=await selectedWorks(key?key.split(','):[],req.signal)
          if(!req.signal.aborted)show({items,total:items.length})
        }else{
          const page=await catalogue({search:search.trim(),offset,limit:24},req.signal)
          if(!req.signal.aborted)show(last=>offset?{...page,items:last.items.concat(page.items)}:page)
        }
      }catch{if(!req.signal.aborted)fail(true)}
      finally{if(!req.signal.aborted)loading(false)}
    },!saved&&search&&!offset?250:0)
    return ()=>{clearTimeout(timeout);req.abort()}
  },[offset,search,saved,key,attempt])
  // Revalidate the visible range together so inserts cannot shift page boundaries.
  React.useEffect(()=>{
    if(busy||saved)return
    const req=new AbortController()
    let checking=false
    async function refresh(){
      if(checking||document.hidden)return
      checking=true
      try{
        const items=[]
        let total=0
        for(let start=0;start<=offset;start+=24){
          const page=await catalogue({search:search.trim(),offset:start,limit:24},req.signal)
          items.push(...page.items)
          total=page.total
          if(items.length>=total)break
        }
        if(req.signal.aborted)return
        fail(false)
        show(old=>old.total===total&&JSON.stringify(old.items)===JSON.stringify(items)?old:{items,total})
      }catch{/* Keep the last successful page while offline. */}
      finally{checking=false}
    }
    const timer=setInterval(refresh,12000)
    window.addEventListener('focus',refresh)
    document.addEventListener('visibilitychange',refresh)
    return ()=>{
      clearInterval(timer);req.abort()
      window.removeEventListener('focus',refresh)
      document.removeEventListener('visibilitychange',refresh)
    }
  },[busy,saved,offset,search])
  function change(value){
    latest.current=value
    setSearch(value)
    navigate({pathname:'/collection',search:value?'?search='+encodeURIComponent(value):''},{replace:true})
    more(0)
    show({items:[],total:0})
  }
  const {items,total}=result
  const unavailable=saved&&!busy&&!error?ids.filter(id=>!items.some(item=>item.id===id)):[]
  return <section className="mg-section mg-collection">
    <div className="mg-title-row">
      <div>
        <h1>{saved?'Saved artworks':'Collection'}</h1>
        <p aria-live="polite">{saved?'Bookmarks are stored in this browser.':busy&&!items.length?'Looking up artworks…':error?'':total.toLocaleString()+' '+(total===1?'artwork':'artworks')}</p>
      </div>
      {!saved&&<div className="mg-search" role="search">
        <Icon name="search" size={22}/>
        <input type="search" ref={field} aria-label="Search the collection" autoComplete="off" placeholder="Search by title, artist, place or ID" value={search} maxLength={200} onChange={event=>change(event.target.value)}/>
        {search&&<button type="button" aria-label="Clear search" onClick={()=>{change('');field.current.focus()}}><Icon name="close" size={18}/></button>}
      </div>}
    </div>
    {unavailable.length>0&&<p className="mg-unavailable">
      {unavailable.length} unavailable. <button className="mg-link" onClick={()=>removeSaved(unavailable)}>Remove unavailable bookmarks</button>
    </p>}
    {items.length>0&&<GalleryGrid items={items}/>}
    {busy&&!items.length&&<div className="mg-grid" aria-label="Loading artworks" role="status">{[1,2,3,4].map(i=><div className="mg-thumb" key={i}/>)}</div>}
    {!error&&!busy&&!items.length&&<div className="mg-empty">
      <Icon name={saved?'bookmark':'search'} size={32}/>
      <h2>{saved?(ids.length?'Saved works are unavailable':'No saved artworks yet'):'No artworks found'}</h2>
      <p>{saved?'Use the bookmark on an artwork to find it here later.':'Try another title, artist, place or ID.'}</p>
      {saved?<Link to="/collection" className="mg-action">Browse collection <Icon name="right"/></Link>:
        search&&<button className="mg-action" onClick={()=>change('')}>Clear search</button>}
    </div>}
    {error?<div role="alert" className="mg-empty"><p>We couldn’t load the collection.</p><button className="mg-action" onClick={()=>retry(n=>n+1)}>Try again</button></div>:
      !saved&&total>items.length&&<div className="mg-more">
        <button className="mg-action mg-secondary" disabled={busy} onClick={()=>more(items.length)}>{busy?'Loading…':'Show more artworks'}</button>
        <p>{items.length} of {total}</p>
      </div>}
  </section>
}
