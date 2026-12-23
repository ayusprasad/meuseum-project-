// Load the built app from disk in a clean browser profile. Keep all API calls in the fixture.
const path=require('node:path')
const fs=require('node:fs')
const assert=require('node:assert/strict')
const {chromium}=require(require.resolve('playwright',{paths:[__dirname,path.dirname(process.execPath)]}))
const dist=path.join(__dirname,'..','MuseumGuide_Docker_Bundle','fixes','folder-dist')
const origin='http://127.0.0.1:18089'
async function open(browser,options={}){
  const ctx=await browser.newContext({serviceWorkers:'block',...options})
  const page=await ctx.newPage()
  page.setDefaultTimeout(8000)
  const errors=[]
  page.on('pageerror',error=>errors.push(error.message))
  await ctx.route('**/*',async route=>{
    const url=new URL(route.request().url())
    if(url.origin!==origin||url.pathname.startsWith('/api/'))return route.abort()
    const disk=path.join(dist,url.pathname)
    if(!disk.startsWith(dist+path.sep))return route.abort()
    if(fs.existsSync(disk)&&fs.statSync(disk).isFile())return route.fulfill({path:disk})
    if(!route.request().isNavigationRequest())return route.fulfill({status:404})
    return route.fulfill({path:path.join(dist,'index.html')})
  })
  async function fit(){
    assert(await page.evaluate(()=>document.body.scrollWidth<=innerWidth &&
      Array.from(document.querySelectorAll('dialog[open]')).every(node=>node.scrollWidth<=node.clientWidth+1)), 'Layout too wide')
  }
  const button=name=>page.getByRole('button',{name,exact:true})
  const link=name=>page.getByRole('link',{name,exact:true})
  return {ctx,page,errors,fit,button,link}
}
async function run(...tests){
  const browser=await chromium.launch({channel:process.platform==='win32'?'msedge':undefined,headless:true,args:['--mute-audio']})
  try{for(const test of tests)await test(browser)}
  finally{await browser.close()}
}
module.exports={open,run,origin}
