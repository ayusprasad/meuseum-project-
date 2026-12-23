// Run against the LAN bundle using a fresh, muted browser profile.
const {chromium}=require(require.resolve('playwright',{paths:[__dirname,require('node:path').dirname(process.execPath)]}))
const assert=require('node:assert/strict')
const base=process.env.MUSEUM_URL||'http://127.0.0.1:8000'

const button=(page,name)=>page.getByRole('button',{name,exact:true})
async function verify(){
  const {items,total}=await (await fetch(base+'/api/artifacts?limit=12')).json()
  assert(items.length,'At least one public folder required')
  const {id,name}=items[0]
  const browser=await chromium.launch({headless:true,channel:'msedge',args:['--mute-audio']})
  try {
    const page=await browser.newPage({viewport:{width:1366,height:850}})
    page.setDefaultTimeout(13000)
    const errors=[],requests=[]
    page.on('pageerror',e=>errors.push(e.message))
    page.on('request',r=>requests.push(new URL(r.url()).pathname))
    await page.addInitScript(()=>{
      window.soundCount=0
      localStorage.setItem('museum-read-voice','true')
      if(window.speechSynthesis)window.speechSynthesis.speak=()=>soundCount++
      document.addEventListener('play',e=>{if(!e.target.muted)soundCount++},true)
      document.addEventListener('securitypolicyviolation',e=>console.error(e.violatedDirective))
    })
    await page.goto(base)
    await page.locator('.mg-card').last().waitFor()
    assert.equal(await page.locator('.mg-card').count(),Math.min(4,total))
    if(await button(page,'Next artwork').count()){
      const start=await page.locator('.mg-scene').getAttribute('data-work')
      await button(page,'Next artwork').click()
      assert.notEqual(await page.locator('.mg-scene').getAttribute('data-work'),start)
      await button(page,'Previous artwork').click()
      assert.equal(await page.locator('.mg-scene').getAttribute('data-work'),start)
    }
    await page.locator('.mg-card .mg-save').first().click()
    await page.locator('.topbar>.mg-nav a[href="/saved"]').click()
    await page.reload()
    await page.locator('.mg-card').waitFor()
    assert.equal(await page.locator('.mg-card').count(),1)
    await page.locator('.mg-card .mg-save').first().click()
    await page.getByText('No saved artworks yet').waitFor()
    await page.getByText('Browse collection').click()
    await page.locator('.mg-card').first().waitFor()
    assert.equal(await page.locator('.mg-card').count(),Math.min(24,total))
    if(total>24){
      await button(page,'Show more artworks').click()
      await page.locator('.mg-card').nth(24).waitFor()
    }
    const field=page.getByRole('searchbox')
    await field.fill('No match 00584794')
    await page.getByText('No artworks found').waitFor()
    await page.getByLabel('Clear search').click()
    await field.fill(id)
    await page.locator('.mg-card a[href="/artifact/'+id+'"]').waitFor()
    assert(!requests.some(p=>p==='/api/scan'||p.startsWith('/api/artifacts/')))
    await page.locator('.mg-card a').first().click()
    await button(page,'Show QR code').click()
    const qr=page.locator('.mg-qr img')
    await qr.waitFor()
    assert.equal(await qr.getAttribute('src'),'/api/folders/'+id+'/qr')
    await page.keyboard.press('Escape')
    if(items[0].image_url){
      await button(page,'View a larger image of '+name).click()
      await page.getByRole('dialog',{name:/Larger image/}).waitFor()
      await page.keyboard.press('Escape')
    }else await page.locator('.mg-mat').getByText('No picture available').waitFor()
    await page.locator('.mg-breadcrumbs a').first().click()
    assert.equal(await field.inputValue(),id)
    assert.equal(await page.evaluate(()=>soundCount),0)
    console.log('PASS home, bookmarks, catalogue, pagination, search, QR display and lightbox')
    await page.locator('.brand').click()
    const file=await (await page.request.get(base+'/api/folders/'+id+'/qr')).body()
    const picker=page.waitForEvent('filechooser')
    await button(page,'Upload QR image').click()
    await (await picker).setFiles({name:'museum.png',mimeType:'image/png',buffer:file})
    await page.waitForURL('**/artifact/'+id)
    await page.locator('.mg-info h1').filter({hasText:name}).waitFor()
    await button(page,'Ask the guide').click()
    assert(await page.locator('#question').evaluate(el=>el===document.activeElement))
    await page.locator('#question').fill('What material is this object made of?')
    await button(page,'Send question').click()
    const source=page.locator('button.page-chip[aria-haspopup=dialog]').first()
    await source.or(page.locator('.bubble.assistant .bubble-text').filter({hasText:/not available/i})).first().waitFor({timeout:260000})
    if(await source.isVisible()){
      await source.click()
      await page.locator('.record-source article mark').first().waitFor()
      await button(page,'Close').click()
    }
    assert.equal(await page.evaluate(()=>soundCount),0)
    assert.equal(requests.filter(p=>p==='/api/scan').length,1)
    assert.equal(requests.filter(p=>p==='/api/chat').length,1)
    console.log('PASS uploaded QR → correct object → museum answer → cited source, no audio')
    await button(page,'Toggle color theme').click()
    for(const width of [320,360,390,430,731,768,900,1280,1920]){
      await page.setViewportSize({width,height:800})
      assert(await page.evaluate(()=>document.body.scrollWidth<=window.innerWidth),'Record overflow at '+width)
    }
    await page.setViewportSize({width:390,height:800})
    await button(page,'Open navigation menu').click()
    await page.locator('#site-nav-drawer a[href="/"]').click()
    await button(page,'Scan QR code').waitFor()
    await page.reload()
    await page.locator('.mg-card').first().waitFor()
    assert.equal(await page.locator('html').getAttribute('data-theme'),'dark')
    for(const width of [320,360,390,430,731,768,900,1280,1920]){
      await page.setViewportSize({width,height:800})
      assert(await page.evaluate(()=>document.body.scrollWidth<=window.innerWidth),'Home overflow at '+width)
    }
    await page.getByRole('link',{name:'Staff sign in'}).click()
    await page.locator('input[type=password]').first().waitFor()
    assert.deepEqual(errors,[])
    console.log('PASS dark theme, phone navigation, sign-in page, 320–1920px')
  }finally{await browser.close()}
}
verify().catch(error=>{console.error(error);process.exitCode=1})
