"""Map temporary ARM build tags to the normal release tags, preserving all content digests."""
import hashlib,io,json,sys,tarfile
from pathlib import Path
NAMES={'museum-share-'+n+':arm64':'museum-share-'+n+':1' for n in ['frontend','app','ollama']}
NAMES.update({'museum-share-mysql:arm64':'mysql:8.4.7','museum-share-pgvector:arm64':'pgvector/pgvector:1.0.0-pg16-trixie'})
def full(tag):
 return 'docker.io/'+('' if '/' in tag else 'library/')+tag
def dump(t,name,data):
 b=json.dumps(data,separators=(',',':')).encode()
 m=tarfile.TarInfo(name);m.size=len(b);t.addfile(m,io.BytesIO(b))
def transform(src,dst,mapping):
 with tarfile.open(src) as f,tarfile.open(dst,'w',copybufsize=4194304) as out:
  def read(n):return json.load(f.extractfile(n))
  index,manifest=read('index.json'),read('manifest.json')
  refkeys={full(k):full(v) for k,v in mapping.items()}
  images=[a for a in index['manifests'] if 'io.containerd.image.name' in a['annotations']]
  assert set(a['annotations']['io.containerd.image.name'] for a in images)==set(refkeys)
  assert len(images)==len(manifest)==len(mapping)
  for d in images:
   meta=d['annotations']
   ref=refkeys[meta['io.containerd.image.name']]
   meta.update({'io.containerd.image.name':ref,'org.opencontainers.image.ref.name':ref.split(':')[-1]})
   img=read('blobs/'+d['digest'].replace(':','/'))
   conf=read('blobs/'+img['config']['digest'].replace(':','/'))
   assert conf['architecture']=='arm64' and conf['os']=='linux'
   d['platform']={'os':'linux','architecture':'arm64'}
   print(ref,d['digest'])
  for d in manifest:d['RepoTags']=[mapping[k] for k in d['RepoTags']]
  for member in f.getmembers():
   if member.name in ('index.json','manifest.json'):continue
   if not (member.isfile() or member.isdir()):raise ValueError(member.name)
   if member.isfile() and member.name.startswith('blobs/sha256/'):
    with f.extractfile(member) as stream:assert hashlib.file_digest(stream,'sha256').hexdigest()==Path(member.name).name,member.name
   out.addfile(member,f.extractfile(member) if member.isfile() else None)
  dump(out,'index.json',index);dump(out,'manifest.json',manifest)
if __name__=='__main__':
 src,dst=map(Path,sys.argv[1:3])
 assert src.resolve()!=dst.resolve()
 transform(src,dst,NAMES if len(sys.argv)==3 else {v:k for k,v in NAMES.items()})
