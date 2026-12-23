// Run after node MuseumGuide_Docker_Bundle/fixes/build-ui.cjs.
const assert=require('node:assert/strict')
const {open,run,origin}=require('./folder-browser.cjs')
const api='/api/folders'
const shared={name:'shared_doc.pdf',mimeType:'application/pdf',buffer:Buffer.from('%PDF-1.7')}
const stamped='2026-12-14T10:00:00Z'
const folder={folder_id:'id_a',folder_name:'folder_a',display_name:'Folder A',description:'',document_count:2,image_url:null}
const pending={folder_id:'id_a',folder_name:'folder_a',doc_id:'1',original_filename:'shared_doc.pdf',stored_filename:'doc-1-folder_a.pdf',
  uploaded_by:'curator',created_at:stamped,updated_at:stamped,status:'pending',index_status:null,image_url:null}

async function test(browser,role){
  const manager=role==='MANAGER'
  const {ctx,page:p,button,link,fit,errors}=await open(browser,{viewport:{width:manager?1300:375,height:850}})
  const folders=[{...folder}]
  const docs=[{...pending},{...pending,doc_id:'2',stored_filename:'doc-2-folder_a.pdf',image_url:'/missing.png'}]
  const note={id:12,message:'A document is awaiting manager approval.',created_at:stamped}
  const writes=[]
  await ctx.route('**/api/**',route=>{
    const req=route.request(),path=new URL(req.url()).pathname
    const ok=json=>route.fulfill({json})
    const method=req.method()
    if(method!=='GET'){
      writes.push([method,path])
      if(req.headers()['x-csrf-token']!=='fixture')errors.push('Missing CSRF on '+path)
      if(path===api){
        const created={...req.postDataJSON(),folder_name:'folder_b',folder_id:'id_b',document_count:0,image_url:''}
        folders.push(created)
        return ok(created)
      }
      if(path===api+'/id_b'&&method==='PATCH')return ok(Object.assign(folders[1],req.postDataJSON()))
      if(path===api+'/id_b'&&method==='DELETE'){folders.pop();return route.fulfill({status:204})}
      if(path===api+'/id_b/documents'){
        const ident=String(docs.length+1)
        const data=req.postData()
        if(!data.includes('filename="shared_doc.pdf"')||!data.includes('%PDF-'))errors.push('Missing upload')
        if(ident==='3'&&!data.includes('name="doc_id"\r\n\r\n3'))errors.push('Missing custom document ID')
        if(ident==='4'&&data.includes('name="doc_id"'))errors.push('Unexpected document ID')
        const row={...pending,doc_id:ident,folder_name:'folder_b',folder_id:'id_b',stored_filename:'doc-'+ident+'-folder_b.pdf'}
        docs.push(row)
        return ok(row)
      }
      if(path===api+'/id_a/qr/regenerate'||path===api+'/id_a/reindex')return ok({})
      if(path==='/api/curator/documents/notifications/12/read'){note.read_at=stamped;return ok({})}
      const [,id,action]=path.match(/\/id_a\/documents\/(\d+)(?:\/(approve|reject))?$/)||[]
      const row=docs.find(row=>row.doc_id===id)
      if(row){
        if(method==='DELETE'){docs.splice(docs.indexOf(row),1);return route.fulfill({status:204})}
        if(action==='reject')return ok(Object.assign(row,{status:'rejected',rejection_reason:req.postDataJSON().reason}))
        if(action==='approve')return ok(Object.assign(row,{status:'approved',index_status:'queued',approved_by:'manager'}))
      }
      errors.push('Unexpected write '+method+' '+path)
      return route.fulfill({status:404})
    }
    if(path==='/api/auth/me')return ok({role,id:3,username:'curator',auth_enabled:true,guest:false,csrf_token:'fixture'})
    if(path==='/api/manager/dashboard')return ok({date_range:{from:'2026-12-06',to:'2026-12-12'},visitors_per_day:[],chatbot:{}})
    if(path.endsWith('/stream'))return route.fulfill({contentType:'text/event-stream',body:'retry: 60000\n\n'})
    if(path===api)return ok({items:folders})
    if(path==='/api/curator/documents')return ok({items:docs,summary:{pending:2},notifications:[note],unread:note.read_at?0:1})
    if(path.endsWith('/qr'))return route.fulfill({contentType:'image/svg+xml',body:'<svg xmlns="http://www.w3.org/2000/svg" width="150" height="150"/>'})
    const current=folders.find(row=>path.startsWith(api+'/'+row.folder_id))
    if(current)return ok(path.endsWith('/documents')?{items:docs.filter(row=>row.folder_id===current.folder_id)}:current)
    return ok({})
  })
  try{
    await p.goto(origin+(manager?'/manager?section=documents':'/curator'))
    await p.getByText('No picture available').first().waitFor()
    await fit()
    await button('New folder').click()
    await p.getByLabel('Folder name').fill('Folder B')
    await button('Create folder').click()
    await p.getByRole('heading',{name:'Folder B'}).waitFor()
    await fit()
    if(manager){
      await button('Edit folder').click()
      await p.getByLabel('Folder name').fill('Folder B edited')
      await button('Save changes').click()
      await p.getByRole('heading',{name:'Folder B edited'}).waitFor()
      await button('Delete folder').click()
      await p.getByRole('dialog').getByText('Delete folder',{exact:true}).click()
      await p.locator('.dc-card').first().waitFor()
      assert.equal(await p.locator('.dc-card').count(),1)
    }else{
      await link('Add document').click()
      const file=p.locator('#document-files')
      assert.equal(await p.getByLabel('Artifact folder').inputValue(),'id_b')
      await file.setInputFiles({...shared,buffer:Buffer.from('invalid')})
      await p.getByText('Missing PDF header.').waitFor()
      assert(await button('Submit for approval').isDisabled())
      await button('Remove shared_doc.pdf').click()
      await file.setInputFiles([shared,shared])
      await p.getByLabel('Document ID (optional)').first().fill('3')
      await fit()
      await button('Submit for approval').click()
      await p.getByText('2 of 2 submitted for approval.').waitFor()
      await link('View folder').click()
      await p.getByText('doc-4-folder_b.pdf').waitFor()
      await link('All folders').click()
    }
    await p.locator('.dc-card').filter({hasText:'Folder A'}).click()
    await p.getByText('doc-1-folder_a.pdf').waitFor()
    await p.locator('.dc-doc .mg-missing').nth(1).waitFor()
    assert.equal(await p.locator('.dc-doc .mg-folder-code').count(),0)
    assert.equal(await link('Download QR code').getAttribute('href'),api+'/id_a/qr')
    assert.equal(await link('View PDF').first().getAttribute('href'),api+'/id_a/documents/1/pdf')
    await fit()
    if(manager){
      await button('Regenerate QR code').click()
      await button('Regenerate').click()
      await p.getByText('The new QR code is ready to download.').waitFor()
      assert.match(await link('Download QR code').getAttribute('href'),/\/id_a\/qr\?v=\d+/)
      await button('Reindex folder').click()
      await button('Reindex').click()
      await p.getByText('Approved documents queued for indexing.').waitFor()
      await button('Approve').first().click()
      await button('Confirm approval').click()
      await p.locator('.dc-status').getByText('Queued',{exact:true}).waitFor()
      await p.setViewportSize({width:320,height:760})
      await fit()
      await button('Reject').click()
      await p.getByLabel('Rejection reason').fill(' ')
      assert(await button('Confirm rejection').isDisabled())
      await p.getByLabel('Rejection reason').fill('Check the page order')
      await fit()
      await button('Confirm rejection').click()
      await p.locator('.dc-doc').getByText('Check the page order').waitFor()
      await button('Delete').first().click()
      await button('Confirm deletion').click()
      await p.getByText('doc-1-folder_a.pdf',{exact:true}).waitFor({state:'detached'})
      assert.equal(docs.length,1)
    }else{
      for(const name of ['Delete','Reject','Approve','Regenerate QR code','Edit folder'])assert.equal(await button(name).count(),0)
      assert.deepEqual(writes,[['POST',api],['POST',api+'/id_b/documents'],['POST',api+'/id_b/documents']])
    }
    await link('All folders').click()
    await link(manager?'Approval queue':'My uploads').click()
    await p.locator('.dc-alerts summary').click()
    await button('Mark as read').click()
    await p.getByText('0 unread').waitFor()
    await fit()
    if(!manager){
      await p.goto(origin+'/manager')
      await p.getByRole('heading',{name:'Manager access'}).waitFor()
    }
    assert.deepEqual(errors,[])
    console.log('PASS',role,'folder navigation, QR, review permissions, notifications, layout and CSRF')
  }catch(e){console.error(errors,await p.locator('body').innerText());throw e}
  finally{await ctx.close()}
}
run(browser=>test(browser,'CURATOR'),browser=>test(browser,'MANAGER')).catch(e=>{console.error(e);process.exitCode=1})
