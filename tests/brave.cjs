const path=require('node:path'),{chromium}=require('playwright'),assert=require('node:assert/strict')
;(async()=>{
const base=process.env.QR_PREVIEW==='1'?'http://127.0.0.1:8001':'http://127.0.0.1:8000'
const browser=await chromium.launch({headless:true,executablePath:path.join(process.env.LOCALAPPDATA,'BraveSoftware/Brave-Browser/Application/brave.exe'),args:['--use-fake-device-for-media-stream','--use-fake-ui-for-media-stream','--use-file-for-fake-video-capture='+path.join(process.env.QR_TEST,'hurd.y4m')]})
try{
const p=await browser.newPage()
p.setDefaultTimeout(9000)
p.on('pageerror',e=>console.log('error',e.message))
await p.addInitScript(()=>{const real=navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices)
window.trackList=[];window.calls=0;navigator.mediaDevices.getUserMedia=async o=>{calls++;const s=await real(o);trackList.push(...s.getTracks());return s}})
let offline=true
await p.route('**/api/health',r=>offline?r.abort():r.continue())
await p.goto(base+'/#scan')
await p.getByText('Guide offline. Reconnecting automatically…').waitFor()
offline=false
await p.getByText('Guide offline. Reconnecting automatically…').waitFor({state:'hidden'})
assert.equal(await p.evaluate(()=>calls),0)
console.log('PASS offline banner and automatic health retry')
await p.locator('.camera-action').click()
await p.waitForURL('**/artifact/CMA-94979')
await p.locator('.chat-form').waitFor()
assert.equal(await p.evaluate(()=>calls),1)
assert(await p.evaluate(()=>trackList.every(t=>t.readyState==='ended')))
console.log('PASS Brave',browser.version(),'one fake camera request and tracks ended')
let tries=0
await p.route('**/api/chat',r=>++tries===1?r.fulfill({status:503,body:'unavailable'}):r.continue())
const box=p.locator('.chat-form textarea,.chat-form input').first()
await box.fill('What date does the museum record give?');await box.press('Enter')
await p.locator('.score-sources .page-chip').first().waitFor()
assert.equal(tries,2)
console.log('PASS transient 503 then one successful SSE retry')
const q=await browser.newPage();q.setDefaultTimeout(6500)
await q.route('**/api/**',r=>{
 const pathname=new URL(r.request().url()).pathname
 if(pathname==='/api/auth/me')return r.fulfill({json:{role:'MANAGER',guest:false,auth_enabled:true,username:'test-fixture'}})
 if(['/api/diagnostics','/api/health'].includes(pathname))return r.continue()
 return r.fulfill({status:503,json:{message:'Fixture'}})
})
await q.goto(base+'/manager')
await q.getByRole('button',{name:'Check pipeline'}).click()
await q.locator('.pipeline-result').getByText(/retrieval PASS/).waitFor()
console.log('PASS manager UI fixture, live diagnostics')
}finally{await browser.close()}
})().catch(e=>{console.error(e.stack.slice(0,600));process.exitCode=1})
