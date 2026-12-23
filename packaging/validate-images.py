"""Validate both container archives, including layer digests and native CPU targets."""
from pathlib import Path
import tarfile,json,sys,hashlib,re
releases={'museum-guide.tar':'amd64','museum-guide-arm64.tar':'arm64'}
tags={'museum-share-frontend:1','museum-share-app:1','museum-share-ollama:1','mysql:8.4.7','pgvector/pgvector:1.0.0-pg16-trixie'}
def verify(path,arch):
 with tarfile.open(path) as t:
  def read(name):return json.load(t.extractfile(name))
  def loc(desc):return 'blobs/'+desc['digest'].replace(':','/')
  manifests=read('manifest.json')
  assert len(manifests)==5
  assert set(tag for m in manifests for tag in m['RepoTags'])==tags
  index=read('index.json')
  images={d['digest'] for d in index['manifests'] if 'io.containerd.image.name' in d.get('annotations',{})}
  assert len(images)==5
  sizes={m.name:m.size for m in t.getmembers() if m.isfile()}
  seen=set()
  for item in index['manifests']:
   if 'io.containerd.manifest.subject' in item['annotations']:
    assert item['annotations']['io.containerd.manifest.subject'] in images
    attestation=read(loc(item))
    assert all(layer['mediaType']=='application/vnd.in-toto+json' for layer in attestation['layers'])
    seen.update(loc(d) for d in [item,attestation['config'],*attestation['layers']])
    continue
   tag=item['annotations']['io.containerd.image.name'].removeprefix('docker.io/').removeprefix('library/')
   img=read(loc(item))
   conf=read(loc(img['config']))
   assert conf['architecture']==arch and conf['os']=='linux'
   descs=[item,img['config'],*img['layers']]
   assert all(sizes[loc(d)]==d['size'] for d in descs)
   seen.update(loc(d) for d in descs)
   row,=[m for m in manifests if tag in m['RepoTags']]
   assert row['Config']==loc(img['config'])
   assert row['Layers']==[loc(d) for d in img['layers']]
   assert not any(re.match(r'^[^=]*(PASSWORD|API_KEY|SESSION_SALT|MUSEUM_RAG_TOKEN)=.+',var) for var in conf['config'].get('Env',[]))
   print(arch,tag,item['digest'],flush=True)
  assert seen=={n for n in sizes if n.startswith('blobs/sha256/')}
  for name in seen:
   with t.extractfile(name) as f:assert hashlib.file_digest(f,'sha256').hexdigest()==Path(name).name,name
  print('PASS',arch,len(seen),'verified blobs',flush=True)
if __name__=='__main__':
 for name,arch in releases.items():
  if len(sys.argv)>2 and arch!=sys.argv[2]:continue
  verify(Path(sys.argv[1])/name,arch)
