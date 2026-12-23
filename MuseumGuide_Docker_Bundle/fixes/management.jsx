import {r as React,L as Link,u as useNavigate} from './index-EerCaxE5.js'
import {Picture} from './gallery.js'
import {Glyph, dateLabel as time, useListing} from './desk.js'

const {useEffect, useRef, useState} = React
const api = '/api/manager/'
const statuses = {new: 'New', in_progress: 'In progress', resolved: 'Resolved'}
const roles = {CURATOR: 'Curator', AUDIENCE: 'Audience', MANAGER: 'Manager'}
const pretty = value => String(value ?? '—').replaceAll('_', ' ')
const options = choices => Object.entries(choices).map(([key, label]) => <option key={key} value={key}>{label}</option>)
function useResource(path, request, revision) {
  const [version, setVersion] = useState(0)
  const {data, error, busy} = useListing(request, api + path, [revision, version].join('/'))
  return {data:error ? null : data, error, loading:busy, reload:() => setVersion(v => v + 1)}
}

function State({resource, notice}) {
  if (resource.error) return <div className="ds-error ds-row" role="alert">
    {resource.error} <button className="ds-button" onClick={resource.reload}>Retry</button>
  </div>
  if (resource.loading || notice) return <div className="ds-muted" role="status">{resource.loading ? 'Loading…' : notice}</div>
  return null
}

function Dialog({title, close, submit, children, action, disabled}) {
  const ref = useRef(null)
  const pending = useRef(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  useEffect(() => {
    const element = ref.current
    element.showModal()
    return () => {
      element.close()
      pending.current?.abort()
    }
  }, [])
  async function save(event) {
    event.preventDefault()
    if (pending.current || !submit || disabled) return
    const controller = pending.current = new AbortController()
    const fields = Object.fromEntries(new FormData(event.currentTarget))
    setBusy(true)
    setError('')
    try {
      await submit(fields, controller.signal)
    } catch (err) {
      if (!controller.signal.aborted) setError(err.message || 'Unable to save changes.')
    } finally {
      pending.current = null
      if (!controller.signal.aborted) setBusy(false)
    }
  }
  return <dialog ref={ref} className="dm-dialog" aria-labelledby="dm-title"
    onCancel={e => {e.preventDefault(); if (!busy) close()}}>
    <form onSubmit={save} className="ds-stack" aria-busy={busy}>
      <h2 id="dm-title">{title}</h2>
      <fieldset disabled={busy} className="ds-stack">{children}</fieldset>
      {error && <div role="alert" className="ds-error">{error}</div>}
      <div className="ds-actions dm-footer">
        <button type="button" className="ds-button" disabled={busy} onClick={close}>{submit ? 'Cancel' : 'Done'}</button>
        {submit && <button type="submit" className="ds-button ds-primary" disabled={busy || disabled}>{busy ? 'Saving…' : action}</button>}
      </div>
    </form>
  </dialog>
}

function ReportEditor({row, request, close, saved}) {
  const [reply, setReply] = useState(false)
  const [note, setNote] = useState(row.resolution_note || '')
  async function submit({status}, signal) {
    const body = {status, resolution_note:note, assigned_to:row.assigned_to, reply}
    const result = await request(api + 'reports/' + encodeURIComponent(row.id), {method:'PATCH', body, signal})
    if (!signal.aborted) saved(!reply ? 'Report saved.' : result.email_queued ? 'Report saved and reply queued.' : 'Report saved. Email could not be queued. Check the mail configuration.')
  }
  return <Dialog title="Review report" close={close} submit={submit} disabled={reply && !note.trim()}
    action={reply ? 'Save and reply by email' : 'Save changes'}>
    <div className="dm-note">
      <strong>{pretty(row.category)}</strong>
      <div className="ds-muted">{[row.name || 'Anonymous', row.email, time(row.created_at)].filter(Boolean).join(' · ')}</div>
      <p>{row.message}</p>
      {row.page_url && <small>{row.page_url}</small>}
      {row.screenshot_path && <a href={api + 'reports/' + encodeURIComponent(row.id) + '/screenshot'} target="_blank" rel="noopener noreferrer">View screenshot</a>}
    </div>
    <label>Status<select name="status" defaultValue={row.status}>{options(statuses)}</select></label>
    <label>Resolution note<textarea name="resolution_note" rows="4" maxLength={4000} required={reply}
      value={note} onChange={event => setNote(event.target.value)} /></label>
    {row.email && <label className="dm-reply"><input type="checkbox" checked={reply} onChange={e => setReply(e.target.checked)}/>
      Email this note to {row.email}</label>}
  </Dialog>
}

export function Reports({request, revision}) {
  const reports = useResource('reports', request, revision)
  const [filter, setFilter] = useState('')
  const [active, setActive] = useState(null)
  const [notice, setNotice] = useState('')
  const rows = (reports.data?.items || []).filter(row => !filter || row.status === filter)
  return <section className="ds-panel ds-stack">
    <div className="ds-row">
      <h2>Visitor inbox</h2>
      <select className="dm-fit" aria-label="Filter reports by status" value={filter} onChange={e => setFilter(e.target.value)}>
        <option value="">All statuses</option>{options(statuses)}
      </select>
    </div>
    <State resource={reports} notice={notice}/>
    {reports.data && (rows.length ? <div className="dm-inbox">
      {rows.map(row => <article key={row.id} className="ds-row">
        <div>
          <div className="ds-actions"><strong>{pretty(row.category)}</strong>
            <span className="ds-tag" data-tone={row.status === 'resolved' ? 'good' : row.status === 'new' ? 'warn' : undefined}>{statuses[row.status]||pretty(row.status)}</span>
          </div>
          <p>{row.message}</p>
          <small className="ds-muted">{row.name || 'Anonymous'} · {time(row.created_at)}{row.screenshot_path && ' · Screenshot attached'}</small>
        </div>
        <button className="ds-button" onClick={() => {setActive(row); setNotice('')}}>Review</button>
      </article>)}
    </div> : <p className="ds-muted">{filter ? 'No reports with this status.' : 'No visitor reports yet.'}</p>)}
    {active && <ReportEditor row={active} request={request} close={() => setActive(null)}
      saved={message => {setNotice(message); setActive(null); reports.reload()}}/>}
  </section>
}

function AccountEditor({user, self, request, refresh, close, saved}) {
  const navigate = useNavigate()
  const [mode, setMode] = useState(user ? 'edit' : 'create')
  const [code, setCode] = useState(null)
  const [role, setRole] = useState(user?.role || 'CURATOR')
  const [active, setActive] = useState(Boolean(user?.is_active))
  const create = mode === 'create'
  const actions = {create:'Create account', edit:'Save changes', reset:'Save new password', recover:'Issue recovery code'}
  const target = api + 'users' + (user ? '/' + user.id : '')
  async function save(fields, signal) {
    if (mode === 'recover') {
      const result = await request(target + '/recovery-code', {method:'POST', signal})
      if (!signal.aborted) setCode(result)
      return
    }
    let body = fields
    if (mode === 'edit') {
      body = {}
      if (role !== user.role) body.role = role
      if (active !== Boolean(user.is_active)) body.is_active = active
      if (fields.display_name.trim() !== user.display_name) body.display_name = fields.display_name.trim()
      if (!Object.keys(body).length) return close()
    }
    if ('display_name' in body && !body.display_name.trim()) throw new Error('Enter a display name.')
    const result = await request(target, {method:create ? 'POST' : 'PATCH', signal, body})
    if (signal.aborted) return
    if (self && mode === 'reset') {
      try { await refresh() } finally { navigate('/login', {replace:true}) }
      return
    }
    saved(create ? 'Account created.' + (result.must_change_password ? ' A new password is required at first sign-in.' : '') :
      mode === 'reset' ? 'Password updated.' : 'Account updated.')
  }
  if (code) return <Dialog key="issued" title={'Recovery code for ' + user.username} close={close}>
    <code className="dm-code">{code.code}</code>
    <p>Share this code privately. It works once within {code.expires_in_minutes || 15} minutes and won’t be shown again.</p>
  </Dialog>
  return <Dialog key={mode} title={create ? 'Create account' : user.username} close={close} submit={save} action={actions[mode]}>
    {!create && <label>Action<select value={mode} onChange={e => {setRole(user.role); setActive(Boolean(user.is_active)); setMode(e.target.value)}}>
      <option value="edit">Edit account</option>
      <option value="reset">Reset password</option>
      {user.is_active && ['MANAGER','CURATOR'].includes(user.role) && <option value="recover">Issue recovery code</option>}
    </select></label>}
    {create && <label>Username<input id="new-username" name="username" required minLength={3} maxLength={80}
      pattern="[A-Za-z][A-Za-z0-9_.\-]{2,79}" title="Start with a letter and use 3–80 letters, numbers, dots, underscores or hyphens" autoComplete="off" /></label>}
    {(create || mode === 'edit') && <>
      <label>Display name<input name="display_name" id="new-display" required maxLength={160} defaultValue={user?.display_name || ''}/></label>
      {create && <label>Email (optional)<input id="new-email" type="email" name="email" maxLength={255}/></label>}
      <div className="dm-pair">
        <label>Role<select id="new-role" name="role" disabled={self} value={role} onChange={e => setRole(e.target.value)}>{options(roles)}</select></label>
        {!create && <label>Status<select disabled={self} value={active ? 'active':'disabled'} onChange={e => setActive(e.target.value === 'active')}>
          <option value="active">Active</option><option value="disabled">Disabled</option>
        </select></label>}
      </div>
      {!create && (role !== user.role || (!active && user.is_active)) && <p className="ds-muted">Saving will sign this user out and invalidate existing recovery codes.</p>}
    </>}
    {(create || mode === 'reset') && <label>{create ? 'Password' : 'New password'}
      <input type="password" id={create ? 'new-user-password' : 'reset-user-password'} name="password" maxLength={1024} required autoComplete="new-password" />
    </label>}
    {mode === 'reset' && <p className="ds-muted">{self ? 'You will need to sign in again.' : 'Resetting the password signs this user out.'}</p>}
    {mode === 'recover' && <p className="ds-muted">A new one-time code will replace any previous code for this account.</p>}
  </Dialog>
}

function Records({title, rows}) {
  const columns = Object.keys(rows[0])
  return <div className="ds-scroll dm-records" tabIndex={0} aria-label={title}>
    <table className="ds-table" aria-label={title}>
      <thead><tr>{columns.map(key => <th scope="col" key={key}>{pretty(key)}</th>)}</tr></thead>
      <tbody>{rows.map((row,i) => <tr key={i}>{columns.map(key => <td key={key} data-label={pretty(key)}>{String(row[key] ?? '—')}</td>)}</tr>)}</tbody>
    </table>
  </div>
}

export function Users({identity, refresh, request, revision}) {
  const users = useResource('users', request, revision)
  const [editor, setEditor] = useState(null)
  const [search, setSearch] = useState('')
  const [notice, setNotice] = useState('')
  const rows = (users.data?.items || []).filter(row =>
    [row.username, row.display_name, row.email, row.role].join(' ').toLowerCase().includes(search.trim().toLowerCase()))
  const logins = (users.data?.recent_logins || []).map(row => ({
    Time:time(row.created_at), Username:row.target, Role:roles[row.role] || row.role, Outcome:pretty(row.result)
  }))
  return <div className="ds-stack">
    <section className="ds-panel ds-stack">
      <div className="ds-row">
        <h2>Accounts</h2>
        <div className="ds-actions">
          <input className="dm-fit" value={search} onChange={e => setSearch(e.target.value)} type="search" placeholder="Search accounts" aria-label="Search accounts"/>
          <button className="ds-button ds-primary" onClick={() => setEditor({})}><Glyph name="plus" size={17}/>Create account</button>
        </div>
      </div>
      <State resource={users} notice={notice}/>
      {users.data && (rows.length ? <div className="ds-scroll dm-records" tabIndex={0}>
        <table className="ds-table dm-accounts" aria-label="Accounts and status">
          <thead><tr>{['Account','Role','Status','Last sign-in','Actions'].map(label => <th scope="col" key={label}>{label}</th>)}</tr></thead>
          <tbody>{rows.map(row => <tr key={row.id}>
            <td><strong>{row.display_name}</strong><div className="ds-muted">{row.username}{row.id === identity.id && ' · You'}</div></td>
            <td>{roles[row.role] || row.role}</td>
            <td><span className="ds-tag" data-tone={row.is_active ? 'good':'bad'}>{row.is_active ? 'Active':'Disabled'}</span></td>
            <td data-label="Last sign-in">{row.last_login_at ? time(row.last_login_at) : 'Never'}</td>
            <td><button className="ds-button" aria-label={'Manage ' + row.username} onClick={() => setEditor({user:row})}>Manage</button></td>
          </tr>)}</tbody>
        </table>
      </div> : <p className="ds-muted">No matching accounts.</p>)}
    </section>
    {users.data && <details className="ds-panel ds-fold">
      <summary>Recent sign-ins<Glyph name="down"/></summary>
      <div>{logins.length ? <Records title="Recent login attempts and outcomes" rows={logins}/> : <p className="ds-muted">No recent sign-ins.</p>}</div>
    </details>}
    {editor && <AccountEditor user={editor.user} self={!!editor.user && editor.user.id === identity.id}
      close={() => setEditor(null)} request={request} refresh={refresh}
      saved={message => {setEditor(null); setNotice(message); users.reload()}}/>}
  </div>
}

function exportCSV(rows) {
  const keys = Object.keys(rows[0])
  const quote = value => {
    const text = String(value ?? '')
    const guard = typeof value === 'string' && /^\s*[=+@-]/.test(text) ? "'" : ''
    return '"' + guard + text.replaceAll('"','""') + '"'
  }
  const csv = [keys,...rows.map(row => keys.map(key => row[key]))].map(row => row.map(quote).join(',')).join('\r\n')
  const link = document.createElement('a')
  link.href = URL.createObjectURL(new Blob(['\ufeff', csv], {type:'text/csv;charset=utf-8'}))
  link.download = 'museum-records.csv'
  link.click()
  setTimeout(() => URL.revokeObjectURL(link.href), 1000)
}

function Artifact({item}) {
  const facts = item.facts
  const usage = item.usage
  return <article className="dm-artifact">
    <Picture src={item.image_url} loading="lazy"/>
    <div>
      <small className="ds-muted">{[item.artifact_no && 'Artifact ' + item.artifact_no, item.accession_no].filter(Boolean).join(' · ')}</small>
      <h3><Link to={'/artifact/' + encodeURIComponent(item.artifact_id)}>{item.name}</Link></h3>
      {item.value != null && <p>{String(item.value)} {item.unit}</p>}
      {facts && <p>{[facts.period, facts.origin, facts.material, facts.dimensions].filter(Boolean).join(' · ')}</p>}
      {item.summary && <p>{item.summary}</p>}
      {usage && <p>{usage.scans ?? '—'} scans · {usage.questions ?? '—'} questions{usage.avg_faithfulness != null && ' · ' + usage.avg_faithfulness + '% average faithfulness'}</p>}
      <Link to={'/manager?section=documents&folder='+encodeURIComponent(item.artifact_id)}>Open folder</Link>
      {item.source_pdf && <small className="ds-muted">{item.source_pdf}{item.source_page && ' · Page ' + item.source_page}</small>}
    </div>
  </article>
}

function Answer({result, ask}) {
  const [notice, setNotice] = useState('')
  const rows = result.table?.length ? result.table : result.rows
  const answer = result.headline || result.answer
  const evidence = result.evidence
  const query = evidence?.sql || result.query
  const params = evidence?.params || result.parameters
  async function copy() {
    try {
      await navigator.clipboard.writeText(answer)
      setNotice('Answer copied.')
    } catch {
      setNotice('Copy is unavailable in this browser.')
    }
  }
  return <section className="ds-panel ds-stack dm-answer">
    <div className="ds-row">
      <span className="ds-tag" data-tone={result.status === 'answered' ? 'good':'warn'}>{pretty(result.status || 'answered')}</span>
      {answer && <button onClick={copy} className="ds-button">Copy answer</button>}
    </div>
    {notice && <span role="status">{notice}</span>}
    {result.artifact_id ? <div className="ds-actions">
      <small>{result.label || 'Museum record'}</small>
      <Link className="ds-button" to={'/artifact/' + encodeURIComponent(result.artifact_id)}>{result.artifact_title || 'Open artifact'}</Link>
    </div> : result.label && <small>{result.label}</small>}
    {answer?.length > 170 ? <p className="dm-long-answer">{answer}</p> : <h2>{answer}</h2>}
    {(result.interpretation?.label || result.coverage?.note || result.date_range) && <div className="ds-muted">
      {result.interpretation?.label && <div>Interpreted as {result.interpretation.label}</div>}
      {result.date_range && <div>{result.date_range.from} to {result.date_range.to}</div>}
      {result.coverage?.note}
    </div>}
    {(result.alternatives?.length > 0 || result.suggestions?.length > 0) && <div className="ds-actions">
      {result.alternatives?.map((choice,i) => <button key={i} className="ds-button" disabled={choice.available === false || !choice.question}
        onClick={() => ask(choice.question)}>{choice.label}</button>)}
      {result.suggestions?.map(text => <button key={text} className="ds-button" onClick={() => ask(text)}>{text}</button>)}
    </div>}
    {rows?.length > 0 && <div className="ds-stack">
      <div className="ds-row"><h3>Matching records</h3>
        <button className="ds-button" onClick={() => exportCSV(rows)}><Glyph name="download" size={17}/>Export CSV</button>
      </div>
      <Records title="Matching records" rows={rows}/>
    </div>}
    {result.artifacts?.slice(0,10).map(item => <Artifact key={item.artifact_id} item={item}/>)}
    {(evidence || query) && <details>
      <summary>Query details and sources</summary>
      {query && <pre><code>{query}</code></pre>}
      {params?.length > 0 && <p>Parameters · {params.map(String).join(', ')}</p>}
      {evidence?.row_count != null && <p>{evidence.row_count} rows</p>}
      {evidence?.data_as_of && <p>Data as of {evidence.data_as_of}</p>}
      {evidence?.sources?.length > 0 && <p>Sources · {evidence.sources.map(source => source.name).join(', ')}</p>}
    </details>}
  </section>
}

const examples = ['How many scans today?', 'What is the least visited artifact?', 'What is the most common material?', 'Which artifact has the longest recorded physical dimension?']

export function AskDashboard({request, revision}) {
  const connection = useResource('ask/status', request, revision)
  const [question, setQuestion] = useState('')
  const [busy, setBusy] = useState(false)
  const [result, setResult] = useState(null)
  const [error, setError] = useState('')
  const pending = useRef(null)
  useEffect(() => () => pending.current?.abort(), [])
  async function ask(value) {
    const text = value.trim()
    if (!text || pending.current) return
    const controller = pending.current = new AbortController()
    setQuestion(text)
    setBusy(true)
    setResult(null)
    setError('')
    try {
      const reply = await request(api + 'ask', {method:'POST', body:{question:text}, signal:controller.signal})
      if (!controller.signal.aborted) setResult(reply)
    } catch (err) {
      if (!controller.signal.aborted) setError(err.message || 'Unable to answer this question. Try again.')
    } finally {
      pending.current = null
      if (!controller.signal.aborted) setBusy(false)
    }
  }
  return <div className="ds-stack">
    <section className="ds-panel ds-stack">
      <div className="ds-row">
        <h2>Explore museum data</h2>
        {connection.data && <span className="ds-tag" data-tone={connection.data.ready ? 'good':'warn'}>
          {connection.data.ready ? 'Read-only analytics connected' : 'Analytics unavailable'}
        </span>}
      </div>
      <State resource={connection}/>
      {connection.data && !connection.data.ready && <p className="ds-muted">{connection.data.message} You can still ask about the collection.</p>}
      <form className="dm-question" onSubmit={e => {e.preventDefault(); ask(question)}} aria-busy={busy}>
        <input id="dashboard-question" aria-label="Your question" placeholder="Ask about exhibits, visits or questions…" value={question}
          onChange={e => setQuestion(e.target.value)} maxLength={500} required disabled={busy}/>
        <button className="ds-button ds-primary" disabled={busy || !question.trim()}>{busy ? 'Asking…':'Ask'}</button>
      </form>
      <div className="ds-actions dm-examples" aria-label="Example questions">
        {examples.map(text => <button key={text} className="ds-button" onClick={() => ask(text)} disabled={busy}>{text}</button>)}
      </div>
      {busy && <p role="status">Checking museum records…</p>}
      {error && <p className="ds-error" role="alert">{error}</p>}
    </section>
    {result && <div aria-live="polite"><Answer result={result} ask={ask}/></div>}
  </div>
}
