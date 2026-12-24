// Browser contract test for scanning, missing images and same-page citations across PDFs.
const {run,open,origin}=require('./folder-browser.cjs')
const {scanLabel}=require('./qr-frame.cjs')
const assert=require('node:assert/strict')
const token='a'.repeat(43)
const payload=origin+'/f/'+token
// Generated once from the local fixture URL with qrcode.make(payload, box_size=4).
const label=Buffer.from('iVBORw0KGgoAAAANSUhEUgAAALQAAAC0AQAAAAAVtjufAAABnklEQVR4nO2XUYrkQAxDn5v+l2/Q9z9WbiCfQPtRM8PCNjuQNezPmIQQE5SKSqVSKryrebxtw09/vV9V3XTPdE9TVb2HT6JzOEGKlCjewn8CJQq14eqB0g2cb/oW5uWX9W84f9TzXDTmBXS+ef4m/3JASj6mY43/CgX6rTMgr61fkiSxOQJC536R/8aVMkxDetR4k/9IX2sAi3iRfxIUBbAgWNLu/E4bQJQw9KVFfyYxEghFFsib+nwAsiVgBvB9nLeVkMjE50Rs8k8Cts9bLDn2ov5JFCPJ4Ghbn0+gJ0NLaG7j/NUfJETAmOzqn2OeCZaiyPKm/zyAq7sqL66+eoC5ifO2EpPkGITDsv8/AFXTcbh6KKZv4rytBGTkOFHOV6yOX6ahiyk6atPb+szZtwQWq/wf/yFgC0yyrf/k7Lk5AWJX/yQQjFHkACzrMyEvt5kBKep7OO8rASSEOUa6On4+g0MU+WSJTf1/5GeYKaCvLui9/POZbzMCDQotr+fnQgzTLl0s57fD/4f/R2Zd/4ggWY60m3/q5//6v/Z/Adi2ZguZNh1hAAAAAElFTkSuQmCC','base64')
const folder={id:'id_a',folder_id:'id_a',name:'Folder A',summary:'',details:{},image_url:null,source:'uploaded',documents:[{doc_id:'1',original_filename:'A.pdf',chunk_count:1,search_status:'searchable'}]}
const citations=['1','2'].map(doc_id=>({doc_id,doc_name:'doc-'+doc_id+'-folder_a.pdf',page:1,text:'Excerpt\n'+doc_id}))
const event=(name,data)=>'event: '+name+'\ndata: '+JSON.stringify(data)+'\n\n'
async function test(browser){
  const {ctx,page:p,fit,button,errors}=await open(browser,{viewport:{width:390,height:810},hasTouch:true})
  const pages=[]
  const scans=[]
  // Run the same text cleanup used by the local speech synthesizer.
  const voice=require('node:fs').readFileSync(require('node:path').join(__dirname,
    '../MuseumGuide_Docker_Bundle/fixes/voice.js'),'utf8')
  const clean=require('node:vm').runInNewContext(voice.slice(voice.indexOf('function Ke('),voice.indexOf('function Ye('))+';Ke')
  assert.equal(clean('It was made in 1950. [1]\n\nSources\n[1] File.pdf p. 1'),'It was made in 1950.')
  await ctx.route('**/api/**',async route=>{
    const r=route.request(),url=new URL(r.url()),path=url.pathname
    const ok=json=>route.fulfill({json})
    if(path==='/api/auth/me')return ok({role:'AUDIENCE',guest:true})
    if(path==='/api/artifacts')return ok({total:1,items:[folder]})
    if(path==='/api/scan'){
      scans.push(r.postDataJSON().payload)
      if(r.postDataJSON().payload!==payload||r.postDataJSON().source!=='camera')errors.push('Wrong scan payload')
      return ok(folder)
    }
    if(r.method()==='POST'&&path!=='/api/chat')errors.push('Unexpected POST '+path)
    if(path==='/api/artifacts/id_a')return ok(folder)
    if(path==='/api/folders/id_a/qr')return route.fulfill({contentType:'image/png',body:label})
    if(path==='/api/chat'){
      const body=r.postDataJSON()
      if(body.folder_id!==folder.id||body.artifact_id!==folder.id||"document_id" in body||body.allow_web)errors.push('Wrong chat scope')
      const partial=body.question==='Where did the painter study?'
      const answer=partial?'Mira painted the mural.':'The documents contain two excerpts.'
      const blocks=[{text:answer,refs:[1]},{text:'Second account',refs:[2]}]
      if(partial)blocks[1]={text:"I couldn't find where Mira studied.",refs:[]}
      await new Promise(resolve=>setTimeout(resolve,500))
      return route.fulfill({contentType:'text/event-stream',body:
        event('token',answer)+event('result',{answer,blocks,citations,partial,verified:true,audio_ready:false})+
        event('done',{pipeline:{citations,folder_id:folder.id,integrity:{passed:true}}})+
        event('scores',{status:'ready',hallucination_check:'Passed',sources:{museum:[1]}})})
    }
    if(path.endsWith('/source')){
      pages.push(path+url.search)
      const doc_id=path.split('/').at(-2)
      return ok({folder_id:folder.id,doc_id,page:1,title:'Source '+doc_id,text:'Excerpt\n'+doc_id})
    }
    return ok({status:'ok'})
  })
  try{
    await p.goto(origin)
    await p.getByText('No picture available').waitFor({timeout:30000})
    assert.equal(await p.locator('.mg-home input[type=file]:not([capture])').count(),0)
    await scanLabel(p,label)
    await p.waitForURL('**/artifact/id_a')
    await p.locator('.mg-mat').getByText('No picture available').waitFor()
    await button('Show QR code').click()
    assert.equal(await p.locator('.mg-qr img').getAttribute('src'),'/api/folders/id_a/qr')
    await p.keyboard.press('Escape')
    assert.equal(await p.getByLabel('Prioritize a document').count(),0)
    await p.locator('#question').fill('What do the documents contain?')
    await button('Send question').click()
    await p.getByText('Searching approved documents and checking the answer…').waitFor()
    await p.locator('.guide-answer li').getByText('Second account').waitFor()
    await p.locator('.score-sources .page-chip').nth(1).waitFor()
    for(const ref of citations){
      await button(ref.doc_name+' · Page 1').click()
      await p.locator('.record-source mark').filter({hasText:ref.text}).waitFor()
      await fit()
      await button('Close').click()
    }
    assert.deepEqual(pages,citations.map(ref=>'/api/folders/id_a/documents/'+ref.doc_id+'/source?page=1'))
    await p.locator('#question').fill('Where did the painter study?')
    await button('Send question').click()
    await p.getByText('Partial answer · See sources').waitFor()
    await p.getByText("I couldn't find where Mira studied.").waitFor()
    await fit()
    // HTTP on touch devices still allows the native camera. Its frame stays in the browser.
    await p.addInitScript(()=>Object.defineProperty(window,'isSecureContext',{value:false}))
    await p.goto(origin)
    await button('Scan QR code').click()
    await button('Take QR photo').waitFor()
    await p.locator('input[capture=environment]').setInputFiles({name:'frame.png',mimeType:'image/png',buffer:label})
    await p.waitForURL('**/artifact/id_a')
    assert.deepEqual(scans,[payload,payload])
    assert.deepEqual(errors,[])
    console.log('PASS live camera and phone capture scans, missing image, folder-scoped chat and two distinct page 1 citations')
  }catch(e){console.error(errors,await p.locator('body').innerText());throw e}
  finally{await ctx.close()}
}
run(test).catch(e=>{console.error(e);process.exitCode=1})
