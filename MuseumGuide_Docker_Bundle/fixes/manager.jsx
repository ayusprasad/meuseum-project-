import {r as React,L as Link,c as useLocation,u as useNavigate} from "./index-EerCaxE5.js"
import {StaffOnly,AddDocument,Refresh,Notice,Glyph,useListing,Fold,SimpleTable,count,dateLabel} from "./desk.js"
import {Uploads} from "./uploads.js"
import {Documents} from "./documents.js"
import {Folders} from "./folders.js"
import {Reports,Users,AskDashboard} from "./management.js"
import {museumApi} from "./museum-api.js"

const sections=[
  ['overview','Overview','overview'],['questions','Questions','chat'],
  ['documents','Folders','documents'],['reports','Reports','reports'],
  ['users','Users','users'],['knowledge','Knowledge','knowledge'],
  ['ask','Ask the dashboard','analytics']
]
const downloads={
  overview:[['visitors_per_day','Daily visitors'],['scan_feed','Recent scans'],['recent_questions','Questions and answers'],['unattended_artifacts','Least visited exhibits']],
  questions:[['failed_questions','Questions for review'],['top_questions','Common questions'],['recent_questions','Questions and answers']],
  documents:[['new_documents','Documents'],['upload_outcomes','Upload outcomes']]
}
const day=86400000
const iso=value=>new Date(value).toISOString().slice(0,10)
const number=value=>Number(value)||0
export default function ManagerPage(){return <StaffOnly manager component={Manager}/>}

function Sections({current,choose}){
  const drawer=React.useRef()
  const toggle=React.useRef()
  function arrows(e){
    const list=[...e.currentTarget.querySelectorAll('button')]
    const i=list.indexOf(e.target)
    const next={ArrowDown:i+1,ArrowUp:i-1,Home:0,End:list.length-1}[e.key]
    if(next!=null){e.preventDefault();list[(next+list.length)%list.length].focus()}
  }
  const links=<nav aria-label="Manager sections" onKeyDown={arrows}>
    {sections.map(([key,label,icon])=><button key={key} data-manager-tab={key} aria-current={current===key?'page':undefined}
      onClick={()=>{drawer.current.close();choose(key)}}><Glyph name={icon}/>{label}</button>)}
  </nav>
  return <aside className="ds-sidebar">
    <div className="ds-desktop"><p>Management</p>{links}</div>
    <button ref={toggle} className="ds-menu" aria-label="Open manager sections" aria-haspopup="dialog"
      onClick={()=>{drawer.current.showModal();drawer.current.querySelector('[aria-current]')?.focus()}}>
      <Glyph name="menu"/>Manager menu<Glyph name="down" size={16}/>
    </button>
    <dialog className="ds-drawer" aria-label="Manager sections" ref={drawer} onClose={()=>toggle.current?.focus()}>
      <div className="ds-row"><strong>Management</strong>
        <button className="ds-icon" aria-label="Close menu" onClick={()=>drawer.current.close()}><Glyph name="close"/></button>
      </div>
      {links}
    </dialog>
  </aside>
}

function Export({section,query}){
  const menu=React.useRef()
  React.useEffect(()=>{
    const close=e=>{if(!menu.current.contains(e.target))menu.current.open=false}
    document.addEventListener('pointerdown',close)
    return ()=>document.removeEventListener('pointerdown',close)
  },[])
  return <details className="ds-export" ref={menu} onKeyDown={e=>{
    if(e.key==='Escape'){menu.current.open=false;menu.current.querySelector('summary').focus()}
  }}>
    <summary className="ds-button" aria-label="Export CSV"><Glyph name="download" size={17}/>Export<Glyph name="down" size={15}/></summary>
    <div className="ds-pop"><strong>Download CSV</strong>
      {downloads[section].map(([id,label])=><a key={id} href={'/api/manager/export?section='+id+'&'+query}
        onClick={()=>{menu.current.open=false}}>{label}</a>)}
    </div>
  </details>
}

// The snapshot is the sole authority for all counters. Several stream events can
// describe one scan. Coalesce them, and never increment a historical period.
function useLive(active,reload){
  const [status,set]=React.useState('Connecting')
  React.useEffect(()=>{
    if(!active)return
    if(!window.EventSource){set('Periodic updates');return}
    let timer,reconnecting=false
    set('Connecting')
    const events=new EventSource('/api/manager/scans/stream')
    function change(){
      if(!timer)timer=setTimeout(()=>{timer=null;reload()},2000)
    }
    const online=()=>{set('Live');if(reconnecting)change();reconnecting=false}
    events.onopen=online
    events.onerror=()=>{set('Reconnecting');reconnecting=true}
    events.addEventListener('status',e=>{
      try{if(JSON.parse(e.data).connected)online();else events.onerror()}catch{}
    })
    for(const event of ['documents','scan','qa'])events.addEventListener(event,change)
    return ()=>{events.close();clearTimeout(timer)}
  },[active,reload])
  return status
}

function Manager({identity,request,refresh}){
  const location=useLocation()
  const navigate=useNavigate()
  const params=new URLSearchParams(location.search)
  const [section,title]=sections.find(([id])=>id===params.get('section'))||sections[0]
  const period=['today','7d','30d','custom'].includes(params.get('period'))?params.get('period'):'7d'
  const from=params.get('from')||iso(Date.now()-6*day),to=params.get('to')||iso(Date.now())
  const [revision,reload]=React.useReducer(n=>n+1,0)
  const [events,updateSnapshot]=React.useReducer(n=>n+1,0)
  const folderId=params.get('folder')
  const ranged=Boolean(downloads[section])&&(section!=='documents'||params.has('requests'))
  const historical=period==='custom'&&(to<iso(Date.now())||from>iso(Date.now()))
  const invalid=period==='custom'&&(!Number.isFinite(Date.parse(from)+Date.parse(to))||to<from||Date.parse(to)-Date.parse(from)>364*day)
  const query=new URLSearchParams({period,...(period==='custom'?{from,to}:{})}).toString()
  const list=useListing(request,ranged&&!invalid?'/api/manager/dashboard?'+query:null,revision+'/'+events,historical?0:30000)
  const live=useLive(ranged&&!invalid&&!historical,updateSnapshot)
  function update(changes,replace=true){
    for(const [key,value] of Object.entries(changes))params.set(key,value)
    navigate({pathname:'/manager',search:params.toString()},{replace})
  }
  function choose(next){
    if(next!==section||folderId||params.has('requests')){
      params.delete('folder');params.delete('requests')
      update({section:next},false)
    }
  }
  React.useEffect(()=>{document.title=title+' · Museum Guide';window.scrollTo(0,0)},[title])
  const data=list.data
  const props={request,identity,refresh,revision}
  const [range,rangeEnd]=[data?.date_range?.from,data?.date_range?.to]
  return <div className="desk">
    <div className="ds-shell">
      <Sections current={section} choose={choose}/>
      <div className="ds-content ds-stack">
        <div className="ds-heading">
          <div>
            <h1>{title}</h1>
            {ranged&&list.updated&&<p className="ds-stamp">
              {!historical&&<span data-live={!list.error&&live==='Live'}>{list.error?'Offline':live}</span>}
              Updated {list.updated.toLocaleTimeString('en-GB',{hour:'2-digit',minute:'2-digit'})}
            </p>}
          </div>
          <div className="ds-actions">
            {ranged&&<label className="ds-period">
              <Glyph name="calendar" size={17}/>
              <select aria-label={section==='documents'?'Upload log date range':'Date range'} value={period} onChange={e=>update({period:e.target.value})}>
                <option value="today">Today</option><option value="7d">Last 7 days</option>
                <option value="30d">Last 30 days</option><option value="custom">Custom dates</option>
              </select>
            </label>}
            {ranged&&data&&!invalid&&<Export key={section} section={section} query={query}/>}
            <Refresh onClick={reload} busy={ranged&&!invalid&&list.busy}/>
            {section==='documents'&&<AddDocument folderId={folderId}/>}
          </div>
        </div>
        {ranged&&period==='custom'&&<div className="ds-actions ds-custom">
          <label>From<input type="date" value={from} onChange={e=>e.target.value&&update({from:e.target.value})}/></label>
          <label>To<input type="date" value={to} onChange={e=>e.target.value&&update({to:e.target.value})}/></label>
          <span className="ds-muted">UTC dates</span>
          {invalid&&<p className="ds-error" role="alert">Select a valid range of up to 365 days.</p>}
        </div>}
        {ranged&&!invalid&&<Notice state={list}/>}
        {section==='overview'&&<>
          {data&&<Overview data={data} start={range} end={rangeEnd} choose={choose}/>}
          <Documents manager overview request={request} revision={revision} reload={reload}/>
          {data&&<Activity data={data}/>}
        </>}
        {section==='questions'&&data&&<Questions data={data} request={request} revision={revision} reload={reload}/>}
        {section==='documents'&&<Folders manager request={request} revision={revision} reload={reload}/>}
        {section==='documents'&&ranged&&data&&<>
          {!!data.new_documents?.length&&<Fold title="Upload history" total={data.new_documents.length}>
            <Uploads items={data.new_documents}/>
          </Fold>}
          <Fold title="Upload outcomes"><SimpleTable caption="Upload outcomes" items={data.upload_outcomes}
            columns={[['status','Result'],['reason','Reason'],['count','Files']]}/>
            {data.public_base_url&&<p className="ds-muted">QR address · {data.public_base_url}</p>}
          </Fold>
        </>}
        {section==='knowledge'&&<Knowledge request={request} revision={revision} reload={reload}/>}
        {section==='ask'&&<AskDashboard {...props}/>}
        {section==='reports'&&<Reports {...props}/>}
        {section==='users'&&<Users {...props}/>}
      </div>
    </div>
  </div>
}

function Trend({days,start,end}){
  const [metric,select]=React.useState('visitors')
  const [active,point]=React.useState(null)
  const all=React.useMemo(()=>{
    const known=new Map(days.map(row=>[row.day.slice(0,10),row]))
    const length=1+Math.round((Date.parse(end)-Date.parse(start))/day)
    // The database omits days without scans. Use actual zeroes for those dates.
    if(!(length>0&&length<=366))return days
    return Array.from({length},(_,i)=>{
      const date=iso(Date.parse(start)+i*day)
      return known.get(date)||{day:date,visitors:0,scans:0}
    })
  },[days,start,end])
  const max=Math.max(1,...all.map(item=>number(item[metric])))
  const step=Math.max(1,Math.ceil(max/(max>40?20:4))*(max>40?5:1))
  const columns=[]
  // For long custom ranges plot weekly or monthly totals instead of tiny bars.
  const size=all.length>120?30:all.length>31?7:1
  for(let i=0;i<all.length;i+=size){
    const group=all.slice(i,i+size)
    columns.push({label:dateLabel(group[0].day,false),end:size>1?dateLabel(group.at(-1).day,false):'',
      total:group.reduce((sum,x)=>sum+number(x[metric]),0)})
  }
  const unit=size===1?step:Math.max(1,Math.ceil(Math.max(...columns.map(c=>c.total))/4))
  const selected=columns[active]
  return <section className="ds-panel ds-trend">
    <div className="ds-row">
      <h2>Visitor activity</h2>
      <div className="ds-segment">{['visitors','scans'].map(k=><button key={k} aria-pressed={metric===k}
        onClick={()=>select(k)}>{k==='scans'?'Scans':'Visitors'}</button>)}</div>
    </div>
    <div className="ds-hint" aria-live="polite">{selected?
      selected.label+(selected.end?' – '+selected.end:'')+' · '+count(selected.total)+' '+(metric==='visitors'?'sessions':'scans'):
      dateLabel(start,false)+(end!==start?' – '+dateLabel(end,false):'')+' UTC'+(size>1?' · '+size+'-day totals':'')}</div>
    <div className="ds-plot" onMouseLeave={()=>point(null)}>
      {[4,3,2,1,0].map(n=><div key={n} className="ds-tick"><span>{count(unit*n)}</span></div>)}
      <div className="ds-bars">
        {columns.map((bar,i)=><div key={i} className="ds-bar-slot" tabIndex={0} role="img"
          aria-label={bar.label+(bar.end?' to '+bar.end:'')+', '+bar.total+' '+metric}
          onMouseEnter={()=>point(i)} onFocus={()=>point(i)} onBlur={()=>point(null)} onClick={()=>point(i)}>
          <span className="ds-bar-fill" style={{height:100*bar.total/(unit*4)+'%'}}/>
          {i%Math.ceil(columns.length/7)===0&&<small className={i/Math.ceil(columns.length/7)%2?'ds-minor':''}>{bar.label}</small>}
        </div>)}
      </div>
    </div>
  </section>
}

function Responses({stats,choose}){
  const total=number(stats.total),answered=number(stats.answered),refused=number(stats.refused)
  const answeredPct=total?100*answered/total:0
  const refusedPct=total?100*refused/total:0
  return <section className="ds-panel ds-response">
    <div className="ds-row"><h2>Guide responses</h2>
      <button className="ds-icon" aria-label="Review questions" onClick={()=>choose('questions')}><Glyph name="right"/></button>
    </div>
    <div className="ds-ring">
      <svg viewBox="0 0 100 100" aria-hidden="true">
        <circle cx="50" cy="50" r="43" stroke="var(--soft)"/>
        <circle cx="50" cy="50" r="43" stroke="var(--ds-amber)" pathLength="100" strokeDasharray={answeredPct+refusedPct+' 100'}/>
        <circle cx="50" cy="50" r="43" stroke="var(--ds-chart)" pathLength="100" strokeDasharray={answeredPct+' 100'}/>
      </svg>
      <div><strong>{total?Math.round(answeredPct)+'%':'—'}</strong><small>Answered</small></div>
    </div>
    <div className="ds-key"><span>Answered <b>{count(answered)}</b></span><span>Refused <b>{count(refused)}</b></span>
      {total>answered+refused&&<span>Other <b>{count(total-answered-refused)}</b></span>}
    </div>
  </section>
}

function Recent({data}){
  const [kind,set]=React.useState('all')
  const [expanded,expand]=React.useState(false)
  const items=[...(data.scan_feed||[]).map(x=>({...x,kind:'scan'})),
    ...(data.recent_questions||[]).map(x=>({...x,kind:'question'}))]
    .filter(item=>kind==='all'||item.kind===kind)
    .sort((a,b)=>Date.parse(b.created_at)-Date.parse(a.created_at)).slice(0,30)
  return <section className="ds-panel ds-recent">
    <div className="ds-row">
      <h2>Recent activity</h2>
      <select aria-label="Activity type" value={kind} onChange={e=>{set(e.target.value);expand(false)}}>
        <option value="all">All activity</option><option value="scan">Scans &amp; opens</option><option value="question">Questions</option>
      </select>
    </div>
    {!items.length&&<p className="ds-blank ds-muted">No activity recorded for this period.</p>}
    {items.slice(0,expanded?30:5).map(item=>{
      const scanned=item.kind==='scan'
      const source=({camera:'Camera scan',upload:'QR upload',paste:'Pasted QR code',qr:'QR scan',link:'Direct link',collection:'Collection'})[item.source]||'Artwork opened'
      const body=<>
        <span className={'ds-event-icon '+item.kind}><Glyph name={scanned?'scan':'chat'} size={17}/></span>
        <div>
          <b>{scanned?item.artifact_name||item.artifact_id:item.question}</b>
          <small>{scanned?[source,item.artifact_id].filter(Boolean).join(' · '):
            [item.artifact_name||item.artifact_id,item.answer_status].filter(Boolean).join(' · ')}</small>
        </div>
        <time>{dateLabel(item.created_at)}</time>
      </>
      return scanned?<div className="ds-event" key={'s'+item.id}>{body}</div>:
        <details key={'q'+item.id}><summary className="ds-event">{body}<Glyph name="down" size={17}/></summary>
          <p>{item.answer||'No answer was recorded.'}</p></details>
    })}
    {items.length>5&&<button className="ds-inline" onClick={()=>expand(!expanded)}>{expanded?'Show less':'Show all '+items.length}</button>}
  </section>
}

function Overview({data,start,end,choose}){
  const days=data.visitors_per_day||[],stats=data.chatbot||{}
  const totals=[
    ['users','Visitor sessions',days.reduce((total,row)=>total+number(row.visitors),0)],
    ['scan','Scans & opens',data.scan_count],
    ['chat','Questions',stats.total],['reports','Reports',data.problem_reports]
  ]
  return <>
    <div className="ds-stats">
      {totals.map(([icon,label,value])=><div className="ds-panel" key={label}>
          <span><Glyph name={icon} size={21}/></span><div>{label}<strong>{count(value)}{icon==='chat'&&number(value)===5000?'+':''}</strong></div>
      </div>)}
    </div>
    {number(stats.total)===5000&&<p className="ds-muted">Response metrics cover the latest 5,000 questions in this period.</p>}
    <div className="ds-charts">
      <Trend days={days} start={start} end={end}/>
      <Responses stats={stats} choose={choose}/>
    </div>
  </>
}

function Activity({data}){
  return <>
    <Recent data={data}/>
    <Fold title="Least visited exhibits" total={data.unattended_artifacts?.length}>
      <SimpleTable caption="Least visited exhibits" items={data.unattended_artifacts}
        columns={[['title','Exhibit'],['scans','Scans'],['questions','Questions'],['last_scanned','Last scan',v=>dateLabel(v)]]}/>
    </Fold>
  </>
}

function Questions({data,request,revision,reload}){
  const tasks=useListing(request,'/api/manager/tasks',revision)
  const [message,tell]=React.useState('')
  const [busy,working]=React.useState('')
  const [filter,select]=React.useState('pending')
  const [page,go]=React.useState(0)
  const rows=(data.failed_questions||[]).filter(q=>filter==='all'||(filter==='reviewed')===Boolean(q.reviewed_at))
  const index=Math.min(page,Math.max(0,Math.ceil(rows.length/8)-1))
  const stats=data.chatbot||{}
  async function change(row,task){
    if(busy)return
    working(row.id)
    tell('')
    try{
      if(task){
        await request('/api/manager/tasks',{method:'POST',body:{qa_id:String(row.id),artifact_id:row.artifact_id,
          note:'Add evidence about: '+row.question.slice(0,900)}})
      }else await request('/api/manager/failed/'+encodeURIComponent(row.id)+'/review',{method:'POST'})
      tell(task?'Curator task created.':'Question marked as reviewed.')
      reload()
    }catch(e){tell(e.message)}
    finally{working('')}
  }
  const metrics=[
    ['Average faithfulness',stats.avg_faithfulness],['Estimated accuracy',stats.avg_est_accuracy],
    ['Hallucination flags',stats.hallucination_flags],['Rating (+ / −)',[stats.thumbs_up,stats.thumbs_down].map(count).join(' / ')],
    ['Voice / text',[stats.voice,stats.text].map(count).join(' / ')],
    ['Response time (p50 / p95, ms)',[stats.latency_p50_ms,stats.latency_p95_ms].map(count).join(' / ')],
    ['Cache hits',stats.cache_hits],['Web answers',stats.roamed],
    ...Object.entries(stats.bands||{}).map(([key,n])=>['Confidence · '+key,n])
  ]
  return <>
    <section className="ds-panel ds-review">
      <div className="ds-row"><h2>Question review <span className="ds-total">{rows.length}</span></h2>
        <select aria-label="Review status" value={filter} onChange={e=>{select(e.target.value);go(0)}}>
          <option value="pending">Needs review</option><option value="reviewed">Reviewed</option><option value="all">All flagged</option>
        </select>
      </div>
      <p className="ds-muted">Refused answers, low support scores and negative feedback.{data.failed_questions?.length===100?' Showing the 100 most recent flagged questions.':''}</p>
      {message&&<p role="status">{message}</p>}
      {!rows.length&&<p className="ds-blank ds-muted">No matching questions.</p>}
      {rows.slice(index*8,index*8+8).map(q=>{
        const task=tasks.data?.items?.find(t=>t.qa_id===q.id&&t.status==='open')
        return <details key={q.id}>
          <summary><div><b>{q.question}</b>
            <small>{q.artifact_name||q.artifact_id} · {dateLabel(q.created_at)}</small></div>
            <span className="ds-tag" data-tone={q.reviewed_at?'good':'warn'}>{q.reviewed_at?'Reviewed':q.answer_status}</span><Glyph name="down" size={16}/>
          </summary>
          <p>{q.answer||'No answer recorded.'}</p>
          <p className="ds-muted">Faithfulness {q.faithfulness??'—'} · Negative ratings {count(q.thumbs_down)} · {q.artifact_id}</p>
          <div className="ds-actions">
            {!q.reviewed_at&&<button className="ds-button ds-primary" disabled={!!busy} onClick={()=>change(q,false)}>Mark reviewed</button>}
            <button className="ds-button" disabled={!!busy||!!task} onClick={()=>change(q,true)}>{task?'Task created':'Create curator task'}</button>
          </div>
        </details>
      })}
      <Pager page={index} go={go} pages={Math.ceil(rows.length/8)}/>
    </section>
    <Fold title="Curator tasks" total={tasks.data?.items?.length}>
      <Notice state={tasks}/>
      {tasks.data&&<SimpleTable caption="Curator tasks" items={tasks.data.items} columns={[['artifact_id','Artwork'],['note','Task'],['status','Status'],['created_at','Created',v=>dateLabel(v)]]}/>}
    </Fold>
    <Fold title="Common questions"><SimpleTable caption="Common questions" items={data.top_questions}
      columns={[['question','Question'],['artifact_id','Artwork'],['count','Times asked']]}/></Fold>
    <Fold title="Questions by artwork"><SimpleTable caption="Questions by artwork" items={data.questions_per_artifact}
      columns={[['artifact_id','Artwork'],['count','Questions']]}/></Fold>
    <Fold title="Guide performance">
      <dl className="ds-facts">{metrics.map(([name,value])=><div key={name}><dt>{name}</dt><dd>{value??'—'}</dd></div>)}</dl>
    </Fold>
  </>
}

function Pager({page,go,pages}){
  return pages>1&&<div className="ds-row ds-pager">
    <button className="ds-button" disabled={!page} onClick={()=>go(page-1)}>Previous</button>
    <span>{page+1} of {pages}</span>
    <button className="ds-button" disabled={page>=pages-1} onClick={()=>go(page+1)}>Next</button>
  </div>
}

function Knowledge({request,revision,reload}){
  const list=useListing(request,'/api/manager/knowledge',revision,10000)
  const [page,go]=React.useState(0)
  const [busy,start]=React.useState(false)
  const [result,set]=React.useState(null)
  const [notice,tell]=React.useState('')
  const [search,type]=React.useState('')
  const [issues,filter]=React.useState(false)
  const active=React.useRef()
  React.useEffect(()=>()=>active.current?.abort(),[])
  const docs=list.data?.documents||[]
  const alert=d=>!!(d.error||d.files?.some(f=>f.error||f.flagged)||/failed|error|attention|invalid/i.test(d.status))
  const rows=docs.filter(d=>(!issues||alert(d))&&[d.folder,...(d.artifacts||[]),...(d.files||[]).map(f=>f.name)]
    .join(' ').toLowerCase().includes(search.trim().toLowerCase()))
  const index=Math.min(page,Math.max(0,Math.ceil(rows.length/10)-1))
  async function check(rescan){
    if(busy)return
    const ctl=active.current=new AbortController()
    const timer=setTimeout(()=>ctl.abort(),20000)
    start(true);tell('');set(null)
    try{
      if(rescan){
        await request('/api/manager/knowledge/rescan',{method:'POST',signal:ctl.signal})
        tell('Rescan queued. Folder status updates automatically.')
        reload()
      }else set(await museumApi.check(ctl.signal))
    }catch(e){tell(ctl.signal.aborted?'The check timed out. Please retry.':e.message)}
    finally{clearTimeout(timer);start(false)}
  }
  return <>
    <section className="ds-panel ds-system">
      <div className="ds-row"><h2>Knowledge base</h2>
        <div className="ds-actions">
          <button className="ds-button" disabled={busy} onClick={()=>check(false)}>Check pipeline</button>
          <button className="ds-button ds-primary" disabled={busy} onClick={()=>check(true)}>Rescan now</button>
        </div>
      </div>
      <div className="pipeline-result" role="status">
        {busy?'Working…':notice}
        {result&&<><strong>Pipeline · {result.status}</strong>
          <div className="ds-actions">{Object.entries(result.stages||{}).map(([name,v])=>
            <span key={name} className="ds-tag" data-tone={v.status==='PASS'?'good':'bad'}>{name} {v.status} · {v.ms} ms</span>)}</div>
        </>}
      </div>
      <Notice state={list}/>
      {list.data&&<p className="ds-muted">{docs.length} folders · {list.data.status} · {list.data.errors||0} errors</p>}
    </section>
    <section className="ds-panel ds-folders">
      <div className="ds-row">
        <input type="search" placeholder="Search folders, files or IDs" aria-label="Search knowledge" value={search} onChange={e=>{type(e.target.value);go(0)}}/>
        <label><input type="checkbox" checked={issues} onChange={e=>{filter(e.target.checked);go(0)}}/> Needs attention</label>
      </div>
      {!rows.length&&list.data&&<p className="ds-blank ds-muted">No matching folders.</p>}
      {rows.slice(index*10,index*10+10).map(d=><details key={d.folder}>
        <summary><div>{d.folder}</div><span className="ds-tag" data-tone={alert(d)?'warn':d.status?.toLowerCase()==='ready'?'good':''}>{d.status}</span><Glyph name="down" size={16}/></summary>
        {d.error&&<p className="ds-error">{d.error}</p>}
        <p className="ds-muted">{count(d.chunks)} chunks · {count(d.files?.length)} files</p>
        {d.files?.map(f=><p key={f.name}>{f.name} {f.error||f.flagged&&' · Instructions filtered'}</p>)}
      </details>)}
      <Pager page={index} go={go} pages={Math.ceil(rows.length/10)}/>
    </section>
  </>
}
