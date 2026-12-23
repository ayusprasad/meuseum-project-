// End-to-end browser review on an isolated Compose project. See document-workflow.cjs for volume safeguards.
const {origin,owner,nonce,pdf}=require('./document-workflow.cjs')
const {run}=require('./folder-browser.cjs')
const assert=require('node:assert/strict')

async function review(browser){
  const ctx=await browser.newContext({serviceWorkers:'block',viewport:{width:1300,height:900}})
  const login=await ctx.request.post(origin+'/api/auth/login',{data:owner()})
  assert(login.ok(),'Test manager sign-in failed')
  const user=await login.json()
  assert.equal(user.role,'MANAGER')
  const headers={'X-CSRF-Token':user.csrf_token}
  const p=await ctx.newPage()
  p.setDefaultTimeout(17000)
  const button=name=>p.getByRole('button',{name,exact:true})
  const errors=[]
  p.on('pageerror',e=>errors.push(e.message))
  const name='Folder A '+nonce
  const source=pdf()
  let path
  try{
    await p.goto(origin+'/manager?section=documents')
    await button('New folder').click()
    await p.getByLabel('Folder name').fill(name)
    const [created]=await Promise.all([
      p.waitForResponse(r=>r.url()===origin+'/api/folders'&&r.request().method()==='POST'),
      button('Create folder').click()
    ])
    assert.equal(created.status(),201)
    const folder=await created.json()
    path=origin+'/api/folders/'+folder.folder_id
    await p.getByRole('heading',{name}).waitFor()
    const image=p.locator('.dc-code img')
    await image.waitFor()
    await p.waitForFunction(()=>document.querySelector('.dc-code img')?.naturalWidth>0)
    await p.getByRole('link',{name:'Add document',exact:true}).click()
    assert.equal(await p.getByLabel('Artifact folder').inputValue(),folder.folder_id)
    await p.locator('#document-files').setInputFiles({name:'shared_doc.pdf',mimeType:'application/pdf',buffer:source})
    const [submitted]=await Promise.all([
      p.waitForResponse(r=>r.url()===path+'/documents'&&r.request().method()==='POST'),
      button('Submit for approval').click()
    ])
    assert.equal(submitted.status(),201)
    const row=await submitted.json()
    assert.equal(row.status,'pending')
    assert.equal(row.folder_id,folder.folder_id)
    assert.equal(row.submitter_id,user.id)
    await p.getByRole('link',{name:'View folder',exact:true}).click()
    await p.getByText(row.stored_filename,{exact:true}).waitFor()
    assert.equal(await p.locator('.dc-doc .mg-folder-code').count(),0)
    const preview=new URL(await p.getByRole('link',{name:'View PDF'}).getAttribute('href'),origin).href
    assert.equal(preview,path+'/documents/'+row.doc_id+'/pdf')
    const response=await ctx.request.get(preview)
    assert.equal(response.status(),200)
    assert.deepEqual(await response.body(),source)
    await button('Reject').click()
    await p.getByLabel('Rejection reason').fill('  ')
    assert(await button('Confirm rejection').isDisabled())
    await p.getByLabel('Rejection reason').fill('Check the page order.')
    await button('Confirm rejection').click()
    // Wait for the refreshed row. The dialog still contains the same text while the request is in flight.
    await p.locator('.dc-doc').getByText('Check the page order.').waitFor()
    assert.equal((await ctx.request.get(preview)).status(),404)
    await button('Delete').click()
    await button('Confirm deletion').click()
    await p.getByText('No documents yet.').waitFor()
    await button('Delete folder').click()
    await p.getByRole('dialog').getByText('Delete folder',{exact:true}).click()
    await button('New folder').waitFor()
    assert.equal((await ctx.request.get(path)).status(),404)
    path=null
    assert.deepEqual(errors,[])
    console.log('PASS Edge folder creation, QR display, pending upload, unstamped PDF, rejection and deletion')
  }catch(error){console.error(errors,await p.locator('.ds-error').allTextContents());throw error}
  finally{
    if(path){
      const docs=await ctx.request.get(path+'/documents')
      if(docs.ok()){
        for(const row of (await docs.json()).items)await ctx.request.delete(path+'/documents/'+row.doc_id,{headers})
        await ctx.request.delete(path,{headers})
      }
    }
    await ctx.close()
  }
}
run(review).catch(error=>{console.error(error);process.exitCode=1})
