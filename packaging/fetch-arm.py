"""Fetch and verify the exact ARM64 Linux Python dependencies."""
import json, urllib.request,urllib.parse,concurrent.futures,hashlib,shutil,time,sys
from pathlib import Path
dest=Path("context/wheels")
dest.mkdir(exist_ok=True)
def fetch(item):
 name,url=item
 if not url.startswith('https://'):raise ValueError(name)
 link,sha=url.split('#sha256=')
 f=dest/urllib.parse.unquote(link.split('/')[-1])
 def valid(p):
  if not p.is_file():return False
  with p.open('rb') as h:return hashlib.file_digest(h,'sha256').hexdigest()==sha
 if valid(f):return
 tmp=f.with_suffix('.partial')
 for attempt in range(4):
  try:
   with urllib.request.urlopen(link,timeout=180) as r,tmp.open('wb') as h:shutil.copyfileobj(r,h,1024*1024)
   if not valid(tmp):raise RuntimeError('Hash mismatch '+name)
   tmp.replace(f)
   print(name,f.stat().st_size,flush=True)
   return
  except Exception as exc:
   print('retry',name,str(exc)[:80],flush=True)
   if attempt==3:raise
   time.sleep(2**attempt)
index=json.loads(Path('arm-wheel-index.json').read_text())
with concurrent.futures.ThreadPoolExecutor(8) as pool:
 list(pool.map(fetch,sorted(index.items(),key=lambda pair:'torch' not in pair[0])))
print('All ARM wheels ready',len(index))
