// Seed precisely the two facts that the scanner and voice checks ask for, only in the test project.
// Run in PowerShell with node tests/folder-scan-proof.cjs --project museum_foldertest
const {owner,origin,pdf,nonce,Client}=require('./document-workflow.cjs')
const {execFileSync}=require('node:child_process')
const path=require('node:path')

async function test(){
  const manager=new Client()
  await manager.login(owner())
  const folder=await manager.post('/api/folders',{display_name:'Folder A '+nonce})
  const route='/api/folders/'+folder.folder_id
  try{
    for(const text of ['The artifact was created in 1892.','The artifact is made of violet glass.']){
      const row=await manager.upload(route,pdf(text),null,201)
      await manager.post(route+'/documents/'+row.doc_id+'/approve',{})
      await manager.indexed(route,row.doc_id)
    }
    const env={...process.env,MUSEUM_URL:origin,MUSEUM_FOLDER_ID:folder.folder_id}
    const args=['-NoProfile','-File',path.join(__dirname,'served.ps1'),'-Project',process.argv.at(-1)]
    if(process.env.TEST_BRAVE==='1')args.push('-WithBrave')
    execFileSync('pwsh',args,{env,stdio:'inherit'})
    if(process.env.TEST_VOICE==='1'){
      env.MUSEUM_EXPECTED_DATE='1892'
      env.MUSEUM_VOICE_LOG=path.join(require('node:os').tmpdir(),'museum-voice-proof','folder-voice.json')
      execFileSync(process.execPath,[path.join(__dirname,'voice-proof.cjs')],{env,stdio:'inherit'})
    }
  }finally{
    for(const row of (await manager.request(route+'/documents')).items)
      await manager.request(route+'/documents/'+row.doc_id,{method:'DELETE'})
    await manager.request(route,{method:'DELETE'})
  }
}
test().catch(error=>{console.error(error);process.exitCode=1})
