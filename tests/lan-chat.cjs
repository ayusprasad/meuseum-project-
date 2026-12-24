// Run on the supplied collection after the first bird studies manuscript is indexed.
// The two questions generate ordinary anonymous museum Q&A history.
const assert = require('node:assert/strict')
const {readFileSync} = require('node:fs')
const {parseEnv} = require('node:util')
const {networkInterfaces} = require('node:os')
const path = require('node:path')
const ip = parseEnv(readFileSync(path.join(__dirname, '..', '.env'), 'utf8')).MUSEUM_LAN_IP
assert(Object.values(networkInterfaces()).flat().some(n => n.family === 'IPv4' && !n.internal && n.address === ip))
const site = 'http://' + ip + ':8000'
const folder = 'DOC-706579267322'

async function ask(origin, question) {
  const response = await fetch(origin + '/api/chat', {
    method: 'POST', headers: {'Content-Type':'application/json', Origin:origin},
    redirect: 'error', signal: AbortSignal.timeout(265000),
    body: JSON.stringify({folder_id: folder, question})
  })
  assert.equal(response.status, 200)
  return response
}

async function main() {
  const stream = await ask(site, 'Who made this object?')
  assert.match(stream.headers.get('content-type'), /text\/event-stream/)
  const events = {}
  let answer = ''
  for (const part of (await stream.text()).split(/\r?\n\r?\n/)) {
    const match = part.match(/^event: (\w+)\r?\ndata: (.+)/)
    if (!match) continue
    const value = JSON.parse(match[2])
    if (match[1] === 'token') answer += value
    else events[match[1]] = value
  }
  assert(!events.error, events.error)
  assert.equal(events.done.groundedness.ok, true)
  assert.equal(events.done.pipeline.integrity.passed, true)
  assert.equal(events.scores.hallucination_check, 'Passed')
  assert.match(events.scores.qa_id, /^[a-f0-9]{32}$/)
  assert.equal(events.result.answer, answer)
  assert.match(answer, /Makino Sadamoto/i)
  const refs = events.done.pipeline.citations
  assert(refs.length > 0)
  for (const ref of refs) {
    assert.equal(ref.folder_id, folder)
    assert.match(ref.doc_id, /^[A-Za-z0-9]+$/)
    assert(Number.isInteger(ref.page) && ref.page > 0)
    const source = await fetch(site + '/api/folders/' + folder + '/documents/' + ref.doc_id +
      '/source?page=' + ref.page, {redirect:'error', signal:AbortSignal.timeout(30000)})
    assert.equal(source.status, 200)
    const page = await source.json()
    assert.equal(page.doc_id, ref.doc_id)
    assert.equal(page.folder_id, folder)
    assert(page.text.includes(ref.text) && ref.text.length > 0)
  }
  console.log('PASS streamed answer, manuscript attribution and source pages', {qa_id:events.scores.qa_id})
  const visitor = await (await ask('http://' + ip + ':8767', 'What is the material?')).json()
  assert.equal(visitor.outcome, 'answered')
  assert.match(visitor.answer, /paper/i)
  assert(visitor.sources.length && visitor.sources.every(s => refs.some(r => s.doc_id === r.doc_id)))
  console.log('PASS visitor answer and document references')
}

main().catch(error => {console.error(error); process.exitCode = 1})
