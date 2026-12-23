// Run only on a disposable Compose project. See document-workflow.cjs for the volume guards.
const {origin,owner,nonce}=require('./document-workflow.cjs')
const {run}=require('./folder-browser.cjs')
const assert=require('node:assert/strict')

async function refresh(browser){
  const manager=await browser.newContext()
  const visitor=await browser.newContext({viewport:{width:390,height:844}})
  const login=await manager.request.post(origin+'/api/auth/login',{data:owner()})
  assert(login.ok())
  const headers={'X-CSRF-Token':(await login.json()).csrf_token}
  const name='Folder A '+nonce
  let path
  const errors=[]
  try{
    const collection=await visitor.newPage()
    await collection.goto(origin+'/collection?search='+encodeURIComponent(name))
    await collection.getByText('No artworks found').waitFor()
    const result=await manager.request.post(origin+'/api/folders',{data:{display_name:name},headers})
    assert.equal(result.status(),201)
    const {folder_id:id}=await result.json()
    path=origin+'/api/folders/'+id
    assert.match(id,/^F-[a-f0-9]{32}$/)
    const label=await visitor.request.get(path+'/qr')
    assert(label.ok())
    const image=await label.body()
    const decoded=await visitor.request.post(origin+'/api/decode-qr',{
      multipart:{file:{name:'folder_qr.png',mimeType:'image/png',buffer:image}}
    })
    const {payload}=await decoded.json()
    const url=new URL(payload)
    assert.match(url.pathname,/^\/f\/[a-zA-Z0-9_-]{43}$/)
    assert(!payload.includes(id))
    const token=url.pathname.slice(3)
    const match=await visitor.request.get(origin+'/api/qr/resolve?code='+token)
    assert.equal((await match.json()).folder_id,id)
    await collection.evaluate(()=>window.dispatchEvent(new Event('focus')))
    await collection.locator('.mg-card a[href="/artifact/'+id+'"]').waitFor({timeout:5000})
    const guide=await visitor.newPage()
    guide.on('pageerror',e=>errors.push(e.message))
    await guide.goto(origin+url.pathname)
    assert.equal(guide.url(),origin+'/artifact/'+id)
    await guide.getByRole('heading',{name,exact:true}).waitFor()
    await guide.locator('.mg-mat').getByText('No picture available').waitFor()
    const box=guide.locator('#question')
    await box.fill('Which material was used?')
    const [post]=await Promise.all([guide.waitForRequest('**/api/chat'),box.press('Enter')])
    assert.equal(post.postDataJSON().folder_id,id)
    await guide.getByText(/not available in the documents of this folder/i).first().waitFor()
    assert.equal(await guide.locator('.score-sources .page-chip').count(),0)
    await guide.goto(origin)
    await guide.getByLabel('Choose QR image').setInputFiles({name:'folder_qr.png',mimeType:'image/png',buffer:image})
    await guide.waitForURL('**/artifact/'+id)
    await box.waitFor()
    await guide.close()
    await collection.bringToFront()
    const removed=await manager.request.delete(path,{headers})
    assert(removed.ok())
    assert.equal((await visitor.request.get(path+'/qr')).status(),404)
    assert.equal((await visitor.request.get(origin+url.pathname)).status(),404)
    path=null
    await collection.getByText('No artworks found').waitFor({timeout:17000})
    assert.deepEqual(errors,[])
    console.log('PASS new folder appears on focus, token and image open scoped chat, absent evidence refused, deletion refreshes collection and invalidates token')
  }finally{
    if(path)await manager.request.delete(path,{headers})
    await manager.close()
    await visitor.close()
  }
}
run(refresh).catch(e=>{console.error(e);process.exitCode=1})
