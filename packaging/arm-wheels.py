"""Check for Python 3.12 Linux AArch64 wheels matching the installed release."""
import urllib.request,concurrent.futures,json,re,sys,time
from pathlib import Path
def get(url):
 for n in range(3):
  try:
   with urllib.request.urlopen(url,timeout=35) as r:return r.read()
  except OSError:
   if n==2:raise
   time.sleep(1)
def check(item):
 name,version=item.split('==')
 try:
  if name=='torch':
   s=get("https://download.pytorch.org/whl/cpu/torch/").decode()
   files=re.findall('href="([^"]+)"',s)
   links=[u for u in files if 'torch-'+version.replace('+','%2B')+'-cp312-cp312-' in u and 'aarch64.whl' in u]
   if links:return item,links[0]
  data=json.loads(get('https://pypi.org/pypi/'+name+'/'+version.split('+')[0]+'/json'))
  wheels=[f for f in data['urls'] if re.search(r'-(py[23][\d.]*|py2\.py3|cp312|cp3[789]|cp310|cp311)-(none|abi3|cp312)-(any|manylinux[^/]+aarch64)\.whl$',f['filename']) and ('cp312' in f['filename'] or 'abi3' in f['filename'] or '-none-' in f['filename'])]
  if wheels:return item,wheels[0]['url']+'#sha256='+wheels[0]['digests']['sha256']
  return item,'Source build needed'
 except Exception as e:return item, str(e)[:105]
deps=[s for s in Path('docs/python-source.txt').read_text().splitlines() if s.split('==')[0] not in ['pip','pytest','iniconfig','pluggy','en_core_web_sm']]
with concurrent.futures.ThreadPoolExecutor(10) as pool:
 out=dict(pool.map(check,deps))
Path('arm-wheel-index.json').write_text(json.dumps(out,indent=2))
print('Matched wheels',sum(v.startswith("https:") for v in out.values()),'of',len(out))
for k,v in out.items():
 if not v.startswith("https:") or k.startswith('torch=='):print(k,v[:130])
