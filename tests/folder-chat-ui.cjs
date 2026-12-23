// Browser contract test for scanning, missing images and same-page citations across PDFs.
const {run,open,origin}=require('./folder-browser.cjs')
const assert=require('node:assert/strict')
const token='a'.repeat(43)
const payload=origin+'/f/'+token
const folder={id:'id_a',folder_id:'id_a',name:'Folder A',summary:'',details:{},image_url:null,source:'uploaded'}
const citations=['1','2'].map(doc_id=>({doc_id,doc_name:'doc-'+doc_id+'-folder_a.pdf',page:1,text:'Excerpt\n'+doc_id}))
const event=(name,data)=>'event: '+name+'\ndata: '+JSON.stringify(data)+'\n\n'
async function test(browser){
  const {ctx,page:p,fit,button,errors}=await open(browser,{viewport:{width:390,height:810}})
  const pages=[]
  await ctx.route('**/api/**',route=>{
    const r=route.request(),url=new URL(r.url()),path=url.pathname
    const ok=json=>route.fulfill({json})
    if(path==='/api/auth/me')return ok({role:'AUDIENCE',guest:true})
    if(path==='/api/artifacts')return ok({total:1,items:[folder]})
    if(path==='/api/decode-qr')return ok({payload})
    if(path==='/api/scan'){
      if(r.postDataJSON().payload!==payload)errors.push('Wrong scan payload')
      return ok(folder)
    }
    if(path==='/api/artifacts/id_a')return ok(folder)
    if(path==='/api/folders/id_a/qr')return route.fulfill({contentType:'image/svg+xml',body:'<svg xmlns="http://www.w3.org/2000/svg"/>'})
    if(path==='/api/chat'){
      const body=r.postDataJSON()
      if(body.folder_id!==folder.id||body.artifact_id||body.allow_web)errors.push('Wrong chat scope')
      const answer='The documents contain two excerpts.'
      return route.fulfill({contentType:'text/event-stream',body:
        event('token',answer)+event('result',{answer,citations,audio_ready:false})+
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
    await p.getByText('No picture available').waitFor()
    await p.getByLabel('Choose QR image').setInputFiles({name:'folder.png',mimeType:'image/png',buffer:Buffer.from('decode via fallback')})
    await p.waitForURL('**/artifact/id_a')
    await p.locator('.mg-mat').getByText('No picture available').waitFor()
    await button('Show QR code').click()
    assert.equal(await p.locator('.mg-qr img').getAttribute('src'),'/api/folders/id_a/qr')
    await p.keyboard.press('Escape')
    await p.locator('#question').fill('What do the documents contain?')
    await button('Send question').click()
    await p.locator('.score-sources .page-chip').nth(1).waitFor()
    for(const ref of citations){
      await button(ref.doc_name+' · Page 1').click()
      await p.locator('.record-source mark').filter({hasText:ref.text}).waitFor()
      await fit()
      await button('Close').click()
    }
    assert.deepEqual(pages,citations.map(ref=>'/api/folders/id_a/documents/'+ref.doc_id+'/source?page=1'))
    assert.deepEqual(errors,[])
    console.log('PASS folder scan, missing image, folder-scoped chat and two distinct page 1 citations')
  }catch(e){console.error(errors,await p.locator('body').innerText());throw e}
  finally{await ctx.close()}
}
run(test).catch(e=>{console.error(e);process.exitCode=1})
