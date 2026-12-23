// Test a dynamically chosen public folder's QR against MUSEUM_URL.
const {chromium}=require(require.resolve('playwright',{paths:[__dirname,require('node:path').dirname(process.execPath)]}))
const assert=require('node:assert/strict')
const url=process.env.MUSEUM_URL||'http://127.0.0.1:8000'
const scan='Scan QR code'
async function verify(){
  const folder=(await (await fetch(url+'/api/artifacts?limit=1')).json()).items[0]
  assert(folder,'At least one published folder is required')
  const target='/artifact/'+folder.id
  const image=Buffer.from(await (await fetch(url+'/api/folders/'+folder.id+'/qr')).arrayBuffer())
  const browser=await chromium.launch({channel:'msedge',args:['--use-fake-device-for-media-stream']})
  try{
    const ctx=await browser.newContext({viewport:{width:390,height:844},isMobile:true,hasTouch:true})
    const page=await ctx.newPage()
    page.setDefaultTimeout(12000)
    const button=name=>page.getByRole('button',{name,exact:true})
    const errors=[]
    page.on('pageerror',e=>errors.push(e.message))
    await page.goto(url)
    await page.locator('.mg-card').first().waitFor()
    assert.equal(await page.locator('html').getAttribute('data-theme'),'dark')
    if(await button('Next artwork').count()){
      await button('Next artwork').click()
      await page.locator('.mg-pager span').filter({hasText:'02'}).first().waitFor()
    }
    for(const w of [320,360,390,430,768]){
      await page.setViewportSize({width:w,height:844})
      assert(await page.evaluate(()=>document.body.scrollWidth<=innerWidth))
      assert(await page.locator('.topbar>.mg-nav').evaluate(el=>el.getBoundingClientRect().bottom===innerHeight))
      for(const item of await page.locator('.mg-hero button,.topbar>.mg-nav a,.theme,.mg-save').all()){
        const box=await item.boundingBox()
        assert(box.width>=44&&box.height>=44)
      }
    }
    await page.setViewportSize({width:390,height:844})
    await ctx.grantPermissions([])
    await button(scan).click()
    await page.locator('.scan-status').filter({hasText:/denied/i}).waitFor()
    await page.getByRole('dialog').getByText('Upload QR image').waitFor()
    await button('Close scanner').click()
    console.log('PASS mobile dark theme, slide counter, bottom navigation, tap targets and denied camera')
    await page.getByLabel('Choose QR image').setInputFiles({name:'folder_qr.png',mimeType:'image/png',buffer:image})
    await page.waitForURL('**'+target)
    await button('Show QR code').click()
    const download=page.waitForEvent('download')
    await page.getByText('Download QR code').click()
    assert.equal((await download).suggestedFilename(),folder.id+'.png')
    await page.evaluate(()=>window.print=()=>{window.printed=!!document.querySelector('.mg-print-card')})
    await button('Print QR code').click()
    await page.waitForFunction(()=>window.printed)
    await page.emulateMedia({media:'print'})
    assert(await page.locator('.mg-print-card').isVisible())
    await page.emulateMedia({media:'screen'})
    await page.evaluate(()=>window.dispatchEvent(new Event('afterprint')))
    console.log('PASS folder QR upload → '+target+', Download and print-only layout')
    await page.goto(url)
    await page.evaluate(()=>{navigator.mediaDevices.getUserMedia=async()=>{throw new DOMException('Missing','NotFoundError')}})
    await button(scan).click()
    await page.getByText(/No camera was found/).waitFor()
    await button('Close scanner').click()
    await page.evaluate(async b64=>{
      const im=new Image()
      im.src='data:image/png;base64,'+b64
      await im.decode()
      const canvas=document.createElement('canvas')
      canvas.width=im.width;canvas.height=im.height
      const draw=()=>canvas.getContext('2d').drawImage(im,0,0)
      draw()
      navigator.mediaDevices.getUserMedia=async()=>{setInterval(draw,100);return canvas.captureStream(10)}
    },image.toString('base64'))
    await button(scan).click()
    await page.waitForURL('**'+target).catch(async e=>{console.log(await page.locator('body').innerText(),errors);throw e})
    await page.locator('.mg-info h1').filter({hasText:folder.name}).waitFor()
    assert.deepEqual(errors,[])
    console.log('PASS missing camera fallback and simulated live frames → '+target)
    if(process.env.MUSEUM_LAN){
      await page.goto(process.env.MUSEUM_LAN)
      await button(scan).click()
      await page.getByText(/Live video is blocked/).waitFor()
      await page.getByRole('dialog').getByText('Upload QR image').waitFor()
      console.log('PASS insecure LAN upload fallback')
    }
  }finally{await browser.close()}
}
verify().catch(e=>{console.error(e);process.exitCode=1})
