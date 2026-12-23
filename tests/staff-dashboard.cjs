// Browser-only staff fixtures. All API requests stay in this fresh profile.
const {open,origin:base,run}=require('./folder-browser.cjs')
const assert=require('node:assert/strict')
const dashboard={date_range:{from:'2026-12-06',to:'2026-12-12'},visitors_per_day:[{day:'2026-12-08',visitors:5,scans:7}],
  chatbot:{total:10,answered:9,refused:1},scan_count:7,problem_reports:0,new_documents:[],
  failed_questions:[{id:'2',artifact_id:'UPL-501',question:'Who is the artist?',answer_status:'refused'}]}
async function test(browser,role){
  const {ctx,page:p,errors}=await open(browser)
  const writes=[]
  p.setDefaultTimeout(8000)
  const button=name=>p.getByRole('button',{name,exact:true})
  const responses={
    '/api/auth/me':{role,id:3,username:'demo',auth_enabled:true,guest:false,csrf_token:'fixture'},
    '/api/health':{status:'ok'},'/api/manager/dashboard':dashboard,'/api/folders':{items:[]},
    '/api/manager/users':{items:[{username:'demo',id:3,role,display_name:'Demo',is_active:true}]},
    '/api/manager/knowledge':{status:'Ready',documents:[]},'/api/manager/ask/status':{ready:true},
    '/api/manager/ask':{status:'answered',answer:'Seven artwork scans.'}
  }
  await ctx.route('**/api/**',route=>{
    const req=route.request(),path=new URL(req.url()).pathname
    if(req.method()!=='GET')writes.push([path,req.headers()['x-csrf-token']])
    if(path.endsWith('/stream'))return route.fulfill({contentType:'text/event-stream',body:'retry: 60000\n\n'})
    return route.fulfill({json:responses[path]||{items:[]}})
  })
  try{
    await p.goto(base+'/'+(role==='MANAGER'?'manager':'curator'))
    if(role==='MANAGER'){
      await p.locator('.ds-stats').waitFor()
      assert.equal(await p.locator('.ds-bar-slot').count(),7)
      assert.equal(await p.locator('.ds-ring strong').innerText(),'90%')
      await button('Scans').click()
      await p.locator('.ds-export summary').click()
      assert.match(await p.getByText('Daily visitors').getAttribute('href'),/period=7d/)
      await p.keyboard.press('Escape')
      await p.setViewportSize({width:375,height:800})
      for(const section of ['questions','reports','users','knowledge','ask','documents']){
        await button('Open manager sections').click()
        await p.locator('dialog[open] [data-manager-tab="'+section+'"]').click()
        await p.waitForURL('**/manager?section='+section)
        assert(await p.evaluate(()=>document.body.scrollWidth<=innerWidth))
        if(section==='ask'){
          await p.locator('#dashboard-question').fill('How many scans?')
          await button('Ask').click()
          await p.getByText('Seven artwork scans.').waitFor()
        }
      }
      await button('New folder').waitFor()
      assert.deepEqual(writes,[['/api/manager/ask','fixture']])
    }else{
      await p.getByLabel('Search folders').fill('folder_a')
      await button('New folder').click()
      await button('Cancel').click()
      assert.deepEqual(writes,[])
      await p.goto(base+'/manager')
      await p.getByRole('heading',{name:'Manager access'}).waitFor()
      assert.equal(await p.locator('.ds-stats').count(),0)
    }
    assert.deepEqual(errors,[])
    console.log('PASS',role,'navigation, controls and permissions')
  }finally{await ctx.close()}
}
run(browser=>test(browser,'MANAGER'),browser=>test(browser,'CURATOR')).catch(e=>{console.error(e);process.exitCode=1})
