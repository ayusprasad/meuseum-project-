const {chromium}=require('playwright')
const assert=require('node:assert/strict')
const fs=require('node:fs')
const path=require('node:path')
const base='http://127.0.0.1:8000',id='CMA-94979'
const picture=async(p,name)=>{if(!fs.existsSync('docs/'+name+'.png'))await p.screenshot({path:'docs/'+name+'.png'})}
const btn=(p,name)=>p.getByRole('button',{name,exact:true})
const calls=p=>p.evaluate(()=>window.probe.calls)
const checkTracks=async p=>assert(await p.evaluate(()=>probe.tracks.length>0&&probe.tracks.every(t=>t.readyState==='ended')))
async function page(browser,mode=''){
  const p=await browser.newPage({viewport:{width:1376,height:900}})
  p.setDefaultTimeout(9500)
  p.on('pageerror',e=>console.error('page error',e.message))
  if(mode==='deny')await p.context().grantPermissions([],{origin:base})
  if(mode==='policy')await p.route(base+'/',async route=>{
    const response=await route.fetch()
    await route.fulfill({response,headers:{...response.headers(),'permissions-policy':'camera=(), microphone=(self)'}})
  })
  await p.addInitScript(mode=>{
    const media=navigator.mediaDevices, real=media.getUserMedia.bind(media)
    window.probe={calls:0,tracks:[],violations:[]}
    document.addEventListener('securitypolicyviolation',e=>probe.violations.push(e.violatedDirective))
    media.getUserMedia=async options=>{
      probe.calls++
      if(['NotFoundError','NotReadableError','SecurityError','UnknownError'].includes(mode))throw new DOMException('fixture',mode)
      if(mode==='constraints'&&options.video!==true)throw new DOMException('fixture','OverconstrainedError')
      const stream=await real(options)
      probe.tracks.push(...stream.getTracks())
      if(mode==='late')await new Promise(resolve=>setTimeout(resolve,750))
      return stream
    }
  },mode)
  await p.goto(base+(mode==='hash'?'/#scan':'/'))
  await btn(p,'Scan QR code').waitFor()
  assert.equal(await calls(p),0)
  return p
}
async function headers(){
  const response=await fetch(base)
  const html=await response.text()
  const bundle=html.match(/src="(\/assets\/index-[^"]+\.js)"/)[1]
  const csp=response.headers.get('content-security-policy')
  assert.match(csp,/media-src 'self' blob:/)
  assert.match(csp,/connect-src 'self'; script-src 'self'; object-src 'none'; base-uri 'self'/)
  assert.equal(csp,require('../docs/before.json')['/'].headers['content-security-policy'])
  for(const res of [response,await fetch(base+bundle),await fetch(base+'/api/health')]){
    assert.equal(res.headers.get('permissions-policy'),'camera=(self), microphone=(self)')
    assert.equal(res.headers.get('x-frame-options'),'DENY')
    assert.equal(res.headers.get('x-content-type-options'),'nosniff')
    assert.equal(res.headers.get('referrer-policy'),'strict-origin-when-cross-origin')
  }
  const schema=await (await fetch(base+'/openapi.json')).json()
  assert(schema.paths['/api/scan'].post.responses[200].content['application/json'].schema.$ref.endsWith('/ArtifactPayload'))
  const qr=await fetch(base+'/media/qrs/'+id+'.png')
  assert.equal(qr.status,200)
  const pdf=await fetch(base+'/api/artifacts/'+id+'/pdf')
  assert.equal(pdf.headers.get('content-type'),'application/pdf')
  assert.equal(Buffer.from(await pdf.arrayBuffer()).compare(fs.readFileSync('dataset/CMA-94979_Nathaniel_Hurd.pdf')),0)
  for(const n of [0,3,10001])assert([404,422].includes((await fetch(base+'/api/artifacts/'+id+'/source?page='+n)).status))
  assert.equal((await (await fetch(base+'/api/diagnostics')).json()).scan_to_chat.status,'PASS')
  console.log('PASS headers, schema, PDF bytes, page bounds, pipeline')
}
async function chain(browser){
  const p=await page(browser,'hash')
  const requests=[]
  p.on('request',r=>{if(r.url().includes('/api/'))requests.push(new URL(r.url()).pathname)})
  await p.route('**/api/scan',async route=>{
    const json=route.request().postDataJSON()
    assert.equal(json.source,'camera')
    assert(json.payload.endsWith('/artifact/'+id))
    await picture(p,'scanning')
    await route.continue()
  })
  await btn(p,'Scan QR code').dblclick()
  await p.waitForURL('**/artifact/'+id)
  await p.getByText('Source documents',{exact:true}).waitFor()
  assert.equal(await calls(p),1)
  await checkTracks(p)
  assert.equal(requests.filter(s=>s==='/api/scan').length,1)
  assert(!requests.some(s=>s.endsWith('/warm')||s.endsWith('/match')||s.endsWith('/artifacts/'+id)))
  const card=p.locator('.record-documents')
  await btn(card,'p. 2').click()
  await p.locator('.record-source article').getByText(/Page 2/).waitFor()
  await btn(p,'Close').click()
  for(const [i,question] of ['What date does the museum record give?','What is unusual about this portrait?'].entries()){
    const box=p.locator('.chat-form input,.chat-form textarea').first()
    await box.fill(question);await box.press('Enter')
    const chip=p.locator('.score-sources .page-chip').nth(i)
    await chip.waitFor({timeout:60000})
    assert.equal(await chip.innerText(),'p. 1')
    await chip.click()
    const panel=p.locator('.record-source')
    await panel.locator('mark').first().waitFor()
    assert.match(await panel.innerText(),/CMA-94979/)
    if(!i)assert.match(await panel.locator('mark').first().innerText(),/1765/)
    else await picture(p,'source')
    await btn(p,'Close').click()
  }
  assert.deepEqual(await p.evaluate(()=>probe.violations),[])
  console.log('PASS single scan, tracks ended, document, field and narrative highlights, no CSP violations')
  await p.context().close()
}
async function failures(browser){
  const cases={policy:/site policy/i,NotFoundError:/no camera/i,NotReadableError:/other apps/i,SecurityError:/security/i,UnknownError:/could not start/i}
  for(const [mode,expected] of Object.entries(cases)){
    const p=await page(browser,mode)
    await btn(p,'Scan QR code').click()
    await btn(p,'Try again').waitFor()
    assert.match(await p.locator('.scan-status').last().innerText(),expected)
    assert.equal(await calls(p),mode==='policy'?0:1)
    await p.context().close()
  }
  const p=await page(browser,'deny')
  await p.getByText(/Camera blocked for this site/).waitFor()
  await btn(p,'Scan QR code').click()
  await btn(p,'Try again').waitFor()
  assert.match(await p.locator('details').innerText(),/Chrome[\s\S]+Edge[\s\S]+Brave/)
  await picture(p,'error')
  const bytes=await (await p.request.get(base+'/media/qrs/'+id+'.png')).body()
  await p.locator('input[type=file]:not([capture])').setInputFiles({name:'qr.png',mimeType:'image/png',buffer:bytes})
  await p.waitForURL('**/artifact/'+id)
  assert.equal(await calls(p),1)
  await p.context().close()
  console.log('PASS policy, missing, busy, security, generic, permission hint and denied upload')
}
async function lifecycle(browser){
  const p=await page(browser,'constraints')
  let hits=0
  await p.route('**/api/scan',async route=>{
    hits++
    const r=route.request()
    await route.continue({postData:JSON.stringify({...r.postDataJSON(),payload:'unknown-qr-fixture'})})
  })
  await btn(p,'Scan QR code').click()
  await p.getByText(/isn.t in the museum.s collection/i).waitFor()
  await p.waitForTimeout(600)
  assert.equal(hits,1);assert.equal(await calls(p),2)
  assert.equal(await p.evaluate(()=>probe.tracks[0].readyState),'live')
  await btn(p,'Stop').click();await checkTracks(p)
  await p.context().close()
  const late=await page(browser,'late')
  await btn(late,'Scan QR code').click()
  assert(await btn(late,'Starting camera…').isDisabled())
  await late.getByText('Browse the collection').click()
  await late.waitForTimeout(1100);await checkTracks(late)
  await late.context().close()
  for(const type of ['drop','paste']){
    const q=await page(browser)
    await q.evaluate(async({type,id})=>{
      const transfer=new DataTransfer()
      transfer.items.add(new File([await (await fetch('/media/qrs/'+id+'.png')).blob()],'qr.png',{type:'image/png'}))
      if(type==='drop')document.querySelector('.scan-card').dispatchEvent(new DragEvent('drop',{dataTransfer:transfer,bubbles:true}))
      else window.dispatchEvent(new ClipboardEvent('paste',{clipboardData:transfer}))
    },{type,id})
    await q.waitForURL('**/artifact/'+id)
    assert.equal(await calls(q),0)
    await q.context().close()
  }
  console.log('PASS constraints fallback, unknown QR stays live, stop, late unmount, drop and paste')
}
;(async()=>{
  await headers()
  for(const mode of ['chain','errors']){
    const args=['--use-fake-device-for-media-stream','--use-file-for-fake-video-capture='+path.join(process.env.QR_TEST,'hurd.y4m')]
    if(mode==='chain')args.push('--use-fake-ui-for-media-stream')
    const b=await chromium.launch({channel:'msedge',headless:true,args})
    try{
      if(mode==='chain'){await chain(b);await lifecycle(b)}
      else await failures(b)
    }finally{await b.close()}
  }
})().catch(e=>{console.error(e.stack.slice(0,850));process.exitCode=1})
