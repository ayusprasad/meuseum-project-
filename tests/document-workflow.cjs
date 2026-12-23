// Node 20+ acceptance test. Only a dedicated test stack and its disposable volumes are allowed.
// node tests/document-workflow.cjs --project museum_foldertest
const assert=require('node:assert/strict')
const crypto=require('node:crypto')
const {execFileSync}=require('node:child_process')
const {parseArgs}=require('node:util')
const {setTimeout:sleep}=require('node:timers/promises')
const {values:{project}}=parseArgs({options:{project:{type:'string',default:'museum_reviewtest'}}})
assert(/^museum_[a-z0-9_]*(?:test|fixture|proof)[a-z0-9_]*$/.test(project), 'A disposable test project is required')
const app=project+'-app-1'
const docker = (...args) => execFileSync('docker', args, { encoding: 'utf8', timeout: 120000, maxBuffer: 8 * 1024 * 1024 }).trim()
function inspect(name, field) {
  return JSON.parse(docker('inspect', '--format', '{{json .' + field + '}}', name))
}
function isolatedService(service, dataDir) {
  const name = project + '-' + service + '-1'
  const labels = inspect(name, 'Config.Labels')
  assert.equal(labels['com.docker.compose.project'], project)
  assert.equal(labels['com.docker.compose.service'], service)
  const mounts = inspect(name, 'Mounts')
  const volume = mounts.find(m => m.Destination === dataDir)
  assert(volume && volume.Type === 'volume' && volume.Name.startsWith(project + '_'), 'Dedicated data volume required for ' + service)
  return mounts
}
const mounts = isolatedService('app', '/state')
isolatedService('db', '/var/lib/mysql')
isolatedService('postgres', '/var/lib/postgresql/data')
assert(!mounts.some(m=>m.Destination==='/state/storage'),'Use isolated /state/storage')
const binding = inspect(app, 'NetworkSettings.Ports')['8000/tcp']
assert.equal(binding.length, 1)
assert.equal(binding[0].HostIp, '127.0.0.1')
assert(!['8000', '8001'].includes(binding[0].HostPort))
const origin = 'http://127.0.0.1:' + binding[0].HostPort
const py=(script,...args)=>docker('exec',app,'python','-B','-c',script,...args)
const nonce=crypto.randomBytes(4).toString('hex')
const base='/api/folders'
function owner(){
  // Bootstrap over the test container loopback. Credentials never leave the test process and volume.
  return JSON.parse(py(String.raw`import json, os, secrets, httpx
from pathlib import Path
p = Path('/state/.workflow-test.json')
if not p.exists():
    u = dict(username='manager_'+secrets.token_hex(4),password=secrets.token_urlsafe(24))
    r = httpx.post('http://127.0.0.1:8000/api/auth/bootstrap',json=u,timeout=25,trust_env=False)
    r.raise_for_status()
    with os.fdopen(os.open(p, os.O_CREAT|os.O_EXCL|os.O_WRONLY, 0o600),'w') as f:
        json.dump(u,f)
print(p.read_text())
`))
}
function pdf(text='The shared document describes an object made of violet glass.'){
  return Buffer.from(py(`
import pymupdf,base64,sys
doc=pymupdf.open()
doc.new_page().insert_text((50,80),sys.argv[1])
print(base64.b64encode(doc.tobytes()).decode())
`,text),'base64')
}

class Client {
  async request(route,{body,method=body===undefined?'GET':'POST',expected=[200,201,202,204],csrf=true,raw=false}={}){
    const headers={}
    if(this.cookie)headers.Cookie=this.cookie
    if(method!=='GET'&&csrf&&this.me)headers['X-CSRF-Token']=this.me.csrf_token
    if(body!==undefined&&!(body instanceof FormData)){
      headers['Content-Type']='application/json'
      body=JSON.stringify(body)
    }
    const response=await fetch(origin+route,{method,headers,body,redirect:'error',signal:AbortSignal.timeout(180000)})
    if(![expected].flat().includes(response.status)){
      const detail=route.startsWith('/api/auth/')?'':(await response.text()).slice(0,240)
      throw Error(route+' returned '+response.status+' (expected '+expected+') '+detail)
    }
    if(raw)return response
    if(response.status!==204)return response.json()
  }
  post(route,body,expected){return this.request(route,{body,expected})}
  async login(user){
    const r=await this.request('/api/auth/login',{body:user,raw:true})
    this.cookie=r.headers.getSetCookie().find(s=>s.startsWith('museum_session=')).split(';')[0]
    this.me=await r.json()
    assert(this.me.csrf_token&&this.me.id)
    if(this.me.must_change_password)await this.post('/api/auth/password',{current_password:user.password,new_password:user.password})
  }
  upload(folder,bytes,id,expected){
    const body=new FormData()
    body.set('file',new Blob([bytes],{type:'application/pdf'}),'shared_doc.pdf')
    if(id)body.set('doc_id',id)
    return this.request(folder+'/documents',{body,expected})
  }
  async indexed(path,id){
    const end=Date.now()+360000
    while(Date.now()<end){
      const row=(await this.request(path+'/documents')).items.find(item=>item.doc_id===id)
      assert(row&&row.status==='approved')
      if(row.index_status==='indexed')return row
      assert.notEqual(row.index_status,'failed',row.error)
      await sleep(2500)
    }
    throw Error('Indexing timed out for '+id)
  }
}

function vectors(docId){
  return JSON.parse(py(`
import json,sys
from backend.app.store import pgvector
with pgvector.connect() as db:
    print(json.dumps(db.execute("""
        SELECT DISTINCT folder_id,folder_name,doc_id,doc_name,page,vector_dims(embedding),
               chunk_index IS NOT NULL AND tsv IS NOT NULL
          FROM folder_chunks WHERE doc_id=%s
    """,(sys.argv[1],)).fetchall()))
`,docId))
}
async function run(){
  const visitor=new Client(),curator=new Client(),manager=new Client()
  await manager.login(owner())
  assert.equal(manager.me.role,'MANAGER')
  const user={username:'curator_'+nonce,password:crypto.randomBytes(24).toString('hex')}
  await manager.post('/api/manager/users',{...user,display_name:'Curator '+nonce,role:'CURATOR'})
  await curator.login(user)
  assert.equal(curator.me.role,'CURATOR')
  await visitor.request(base,{expected:401})
  await curator.request(base,{body:{display_name:'folder_a'},csrf:false,expected:403})
  const created=[]
  async function create(label){
    const row=await curator.post(base,{display_name:label+' '+nonce},201)
    created.push(base+'/'+row.folder_id)
    return row
  }
  async function code(folder){
    const png=await visitor.request(folder+'/qr',{raw:true})
    const body=new FormData()
    body.set('file',await png.blob(),'folder_qr.png')
    const {payload}=await visitor.post('/api/decode-qr',body)
    assert.match(payload,/\/f\/[a-zA-Z0-9_-]{43}$/)
    return payload
  }
  try{
    const a=await create('Folder A'),b=await create('Folder B')
    const [pa,pb]=created
    const codeA=await code(pa),codeB=await code(pb)
    assert.notEqual(codeA,codeB)
    await curator.post(pa+'/qr/regenerate',{},403)
    await manager.post(pa+'/qr/regenerate',{})
    await visitor.request('/api/qr/resolve?code='+encodeURIComponent(codeA),{expected:404})
    const current=await code(pa)
    assert.notEqual(current,codeA)
    assert.equal((await visitor.post('/api/scan',{payload:current,source:'upload'})).folder_id,a.folder_id)
    console.log('PASS roles, CSRF, distinct tokens, revocation and QR scan')

    const bytes=pdf()
    await curator.upload(pa,bytes,'invalid_id',422)
    const shared=await curator.upload(pa,bytes,nonce,201)
    assert.equal(shared.status,'pending')
    assert.equal(shared.index_status,null)
    assert.equal(shared.stored_filename,'doc-'+nonce+'-'+a.folder_name+'.pdf')
    await curator.upload(pb,bytes,nonce,409)
    const copy=await curator.upload(pb,bytes,null,201)
    assert.notEqual(shared.doc_id,copy.doc_id)
    const first=pa+'/documents/'+shared.doc_id
    const other=pb+'/documents/'+copy.doc_id
    await curator.post(first+'/approve',{},403)
    await visitor.request(first+'/pdf',{expected:401})
    const preview=await manager.request(first+'/pdf',{raw:true})
    assert.deepEqual(Buffer.from(await preview.arrayBuffer()),bytes)
    assert.deepEqual(vectors(shared.doc_id),[])
    // A large legal PDF comment before startxref leaves the xref offsets untouched.
    const split=bytes.lastIndexOf('startxref')
    assert(split>0)
    const large=Buffer.concat([bytes.subarray(0,split),Buffer.from('%'+'x'.repeat(42*1024*1024)+'\n'),bytes.subarray(split)])
    const reject=await curator.upload(pa,large,null,201)
    assert.equal(reject.size,large.length)
    const second=pa+'/documents/'+reject.doc_id
    await manager.post(second+'/reject',{reason:'Review needed'})
    await manager.request(second+'/pdf',{expected:404})
    assert.deepEqual(vectors(reject.doc_id),[])
    const summary=await manager.request('/api/manager/dashboard')
    assert.equal(summary.public_base_url,new URL(current).origin)
    assert(summary.new_documents.some(row=>row.doc_id===shared.doc_id&&row.status==='pending'))
    assert(summary.new_documents.some(row=>row.doc_id===reject.doc_id&&row.status==='rejected'))
    assert(summary.upload_outcomes.some(row=>row.status==='rejected'&&row.count>0))
    console.log('PASS manager overview includes current folder reviews and label origin')
    console.log('PASS shared names, global IDs, unstamped PDF bytes, 42 MiB upload and rejection')

    for(const route of [first,other])assert.equal((await manager.post(route+'/approve',{})).index_status,'queued')
    for(const [path,folder,row] of [[pa,a,shared],[pb,b,copy]]){
      const item=await manager.indexed(path,row.doc_id)
      assert.equal(item.image_url,null)
      assert.equal(item.page_count,1)
      assert.deepEqual(vectors(row.doc_id),[[folder.folder_id,folder.folder_name,row.doc_id,row.stored_filename,1,384,true]])
    }
    const source=await visitor.request(first+'/source?page=1')
    assert.match(source.text,/violet glass/)
    await visitor.request(pb+'/documents/'+shared.doc_id+'/source?page=1',{expected:404})
    assert.equal((await manager.post(pa+'/reindex',{})).queued,1)
    await manager.indexed(pa,shared.doc_id)
    await manager.request(first,{method:'DELETE'})
    assert.deepEqual(vectors(shared.doc_id),[])
    assert.equal(vectors(copy.doc_id).length,1)
    await visitor.request(first+'/source?page=1',{expected:404})
    console.log('PASS approval, pgvector metadata, folder isolation, reindex and selective deletion')
  }finally{
    for(const path of created){
      for(const row of (await manager.request(path+'/documents')).items){
        await manager.request(path+'/documents/'+row.doc_id,{method:'DELETE'})
      }
      await manager.request(path,{method:'DELETE'})
    }
  }
}
if(require.main===module)run().catch(error=>{console.error(error);process.exitCode=1})
module.exports={owner,origin,pdf,nonce,Client}
