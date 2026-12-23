// Legacy seed archive preparation only. Upgrade the live catalogue with upgrade-folders.ps1.
const fs=require('fs'),p=require('path'),crypto=require('crypto')
const base=p.resolve(__dirname,'..'),bundle=p.join(base,'MuseumGuide_Docker_Bundle')
const root=p.resolve(bundle,process.env.KNOWLEDGE_DIR||'knowledge')
const manifest=p.join(bundle,'docker','knowledge-manifest.json')
const originals=new Map(fs.readFileSync(p.join(base,'docs/pdf-audit.jsonl'),'utf8').trim().split('\n').map(s=>{const r=JSON.parse(s);return [r.pdf,r]}))
const sha=f=>crypto.createHash('sha256').update(fs.readFileSync(f)).digest('hex')
const write=process.argv.includes('--copy'), items=[],used=new Set()
function check(f){if(fs.existsSync(f)&&fs.lstatSync(f).isSymbolicLink())throw Error('Refusing symbolic link: '+f)}
check(root)
for(const name of fs.readdirSync(p.join(base,'dataset')).filter(n=>/\.pdf$/i.test(n)).sort()){
 const src=p.join(base,'dataset',name),r=originals.get(name)
 check(src)
 const title=r?.title||p.parse(name).name
 const stub=title.normalize('NFKD').toLowerCase().replace(/[\u0300-\u036f]/g,'').replace(/[^a-z0-9]+/g,'-').slice(0,80).replace(/^-|-$/g,'')||'document'
 let slug=stub,serial=1
 while(used.has(slug))slug=stub.slice(0,72).replace(/-$/,'')+'-'+(++serial)
 used.add(slug)
 const folder=p.join(root,slug),dest=p.join(folder,name),sum=sha(src)
 check(folder);check(dest)
 if(fs.existsSync(dest)&&sha(dest)!==sum)throw Error('Conflict: '+dest)
 items.push({original:'dataset/'+name,path:slug+'/'+name,sha256:sum,artifact:r?.id})
}
if(write){
 for(const item of items){
  const dst=p.join(root,item.path)
  fs.mkdirSync(p.dirname(dst),{recursive:true})
  if(!fs.existsSync(dst))fs.copyFileSync(p.join(base,item.original),dst,fs.constants.COPYFILE_EXCL)
  if(sha(dst)!==item.sha256)throw Error('Copy mismatch '+dst)
 }
 fs.writeFileSync(manifest,JSON.stringify(items,null,2)+'\n')
}
console.log(write?'Verified':'Dry run',items.length,used.size,'unique folders')
