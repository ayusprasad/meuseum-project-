// Exercise ingestion controls and page-level feedback in a clean, offline Edge profile.
const assert=require('node:assert/strict')
const {open,run,origin}=require('./folder-browser.cjs')
async function ingestion(browser){
  const {ctx,page,errors,fit,button}=await open(browser,{viewport:{width:375,height:840}})
  const folder={folder_id:'A',folder_name:'books',display_name:'Books',document_count:4}
  const docs=['processing','indexed','indexed','failed'].map((index_status,i)=>({
    ...folder,doc_id:String(i),stored_filename:'scan'+i+'.pdf',original_filename:'scan'+i+'.pdf',
    uploaded_by:'watcher',status:'approved',origin:'watch',index_status,progress:{current:24,total:600},
    pipeline_status:['processing','searchable','graph_ready','failed'][i],has_pdf:i!==1,chunk_count:3,
    ocr_count:i===0?1:0,retake_count:i===0?1:0,created_at:'2026-12-21T00:00:00Z'
  }))
  const actions=[]
  await ctx.route('**/api/**',route=>{
    const req=route.request(),path=new URL(req.url()).pathname
    const ok=json=>route.fulfill({json})
    if(req.method()==='POST'){
      assert.equal(req.headers()['x-csrf-token'],'fixture')
      actions.push(path)
      return ok({})
    }
    if(path==='/api/auth/me')return ok({role:'MANAGER',id:1,username:'manager',auth_enabled:true,guest:false,csrf_token:'fixture'})
    if(path.endsWith('/stream'))return route.fulfill({contentType:'text/event-stream',body:'retry: 60000\n\n'})
    if(path.endsWith('/documents'))return ok({items:docs})
    if(path.endsWith('/status'))return ok({ocr_pages:[{page:24,engine:'tesseract',confidence:38,blur:true,retake:true}]})
    if(path.endsWith('/A'))return ok(folder)
    if(path.endsWith('/qr'))return route.fulfill({contentType:'image/svg+xml',body:'<svg xmlns="http://www.w3.org/2000/svg"/>'})
    return ok({items:[folder],date_range:{from:'2026-12-20',to:'2026-12-21'},visitors_per_day:[],chatbot:{}})
  })
  try{
    await page.goto(origin+'/manager?section=documents&folder=A')
    await page.getByText('Page 24 of 600 · Searchable').waitFor()
    await page.locator('.dc-status').getByText('Graph ready').waitFor()
    await page.getByText(/OCR read 1 page/).click()
    await page.getByText(/38% confidence.*Photograph again/).waitFor()
    assert.equal(await page.getByRole('link',{name:'View PDF'}).count(),3)
    await fit()
    await button('Cancel indexing').click()
    await button('Stop indexing').click()
    await page.getByText('Cancellation requested.').waitFor()
    await button('Retry indexing').click()
    await button('Retry now').click()
    await page.getByText('Indexing queued.').waitFor()
    assert.deepEqual(actions,['/api/folders/A/documents/0/cancel','/api/folders/A/documents/3/retry'])
    await page.getByLabel('Document status').selectOption('failed')
    assert.equal(await page.locator('.dc-doc').count(),1)
    assert.deepEqual(errors,[])
    console.log('PASS mobile ingestion status, OCR report, CSRF, cancel, retry and failure filter')
  }finally{await ctx.close()}
}
run(ingestion).catch(e=>{console.error(e);process.exitCode=1})
