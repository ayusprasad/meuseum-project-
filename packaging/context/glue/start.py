"""Idempotent first-start stages. Only 'keys', 'seed' and model imports need root."""
import hashlib, io, json, os, re, secrets, shutil, sqlite3, sys, tarfile, time, urllib.request, zipfile
from pathlib import Path as P
E=os.environ
K=P('/run/keys')
S=P('/state')
M=S/'models'
G=P('/glue')
V=P('/vectors')
O=P('/models')
OFF=P('/offline')
LLM='gemma4:e2b-it-q4_K_M'
DIGEST='b37049369adfe3d2b653af0ab301a062ca5cbe96ace6aa0d3f2559ee9b563fc2'
APP_KEYS='MYSQL_PASSWORD MYSQL_READONLY_PASSWORD MYSQL_SESSION_SALT VECTOR_DB_PASSWORD'.split()
def key(n):return (K/n).read_text()
def atomic(f,data):
 tmp=f.with_name(f.name+'.new')
 tmp.write_bytes(data)
 tmp.replace(f)
def keys():
 os.umask(0o077)
 for n in APP_KEYS+'MYSQL_ROOT_PASSWORD VECTOR_DB_ADMIN_PASSWORD MUSEUM_RAG_TOKEN MANAGER_PASSWORD CURATOR_PASSWORD'.split():
  p=K/n
  val=E.get(n,'')
  if p.exists():
   if val and key(n)!=val:raise ValueError('Existing volume has different '+n+'. Restore your original .env.')
  else:
   if val and (len(val)<(40 if n=='MUSEUM_RAG_TOKEN' else 16) or not re.fullmatch('[A-Za-z0-9._~-]+',val)):
    raise ValueError('Use 16+ safe characters for '+n+' (40+ for token)')
   atomic(p,(val or secrets.token_urlsafe(36)).encode())
  if n in APP_KEYS+['MUSEUM_RAG_TOKEN']:os.chown(p,10001,10001)
 print('Runtime credentials ready')
def db_env():
 for n in APP_KEYS:E[n]=key(n)
def seed():
 import pymysql,psycopg
 from psycopg import sql
 from backend.app.qa_logging import apply_migrations
 db_env()
 with psycopg.connect(host='postgres',user='museum_owner',password=key('VECTOR_DB_ADMIN_PASSWORD'),dbname='museum_vectors') as pg:
  pg.execute('CREATE EXTENSION IF NOT EXISTS vector')
  if not pg.execute("select 1 from pg_roles where rolname='museum_app'").fetchone():
   pg.execute(sql.SQL('CREATE ROLE museum_app LOGIN PASSWORD {}').format(sql.Literal(key('VECTOR_DB_PASSWORD'))))
  pg.execute('ALTER DATABASE museum_vectors OWNER TO museum_app')
  pg.execute('GRANT USAGE, CREATE ON SCHEMA public TO museum_app')
  # Never import a new seed into an existing installation. Recovery reindexes
  # missing rows using that installation's own SQLite catalogue and PDFs.
  restore=not (S/'.seeded').exists() and not pg.execute("select to_regclass('public.folder_chunks')").fetchone()[0]
 if restore:shutil.copyfile('/seed/vector.dump',V/'seed.dump')
 args=dict(host='db',database='museum_logs',charset='utf8mb4')
 conn=pymysql.connect(user='museum_app',password=key('MYSQL_PASSWORD'),**args)
 apply_migrations(conn)
 fresh=not (S/'.seeded').exists()
 with conn.cursor() as cur:
  cur.execute('select count(*) from users')
  need_users=cur.fetchone()[0]==0
  if fresh or need_users:
   from argon2 import PasswordHasher
   with tarfile.open('/seed/data.tar') as t:
    if fresh:
     for m in t:
      if m.name.startswith('state/') and m.isfile():
       t.extract(m,'/',filter='data')
       os.chown('/'+m.name,10001,10001)
     with sqlite3.connect(S/'museum.db') as c:
      assert c.execute('pragma integrity_check').fetchone()[0]=='ok'
      from backend.app.knowledge import storage
      c.row_factory=sqlite3.Row
      for row in c.execute("SELECT * FROM folders"):
       (storage.directory(row['folder_name'])/'documents').mkdir(parents=True,exist_ok=True)
       if not storage.qr_path(row).is_file():raise ValueError('Missing folder QR')
      for doc in c.execute(storage.DOCS+" WHERE d.status IN ('pending','approved')"):
       if digest(storage.pdf_path(doc))!=doc['sha256']:raise ValueError('Invalid snapshot PDF')
       if doc['has_images'] and not storage.picture(doc).is_file():raise ValueError('Missing thumbnail')
     for base in (S,):
      for d,dirs,files in os.walk(base):
       if P(d)==M:dirs.clear();continue
       os.chown(d,10001,10001)
       for f in files:os.chown(P(d)/f,10001,10001)
     (S/'.seeded').touch()
    if need_users:
     data=json.load(t.extractfile('mysql.json'))
     ph=PasswordHasher(time_cost=3,memory_cost=65536,parallelism=2)
     for u in data['users']:u['password_hash']=ph.hash(key(u['role']+'_PASSWORD'))
     for table,rows in data.items():
      if not rows:continue
      cols=','.join('"' + k + '"' for k in rows[0]).replace('"',chr(96))
      cur.executemany('INSERT INTO '+table+' ('+cols+') VALUES ('+','.join(['%s']*len(rows[0]))+')',[tuple(r.values()) for r in rows])
     conn.commit()
 conn.close()
 admin=pymysql.connect(user='root',password=key('MYSQL_ROOT_PASSWORD'),**args)
 with admin.cursor() as c:
  c.execute("CREATE USER IF NOT EXISTS 'museum_readonly'@'%%' IDENTIFIED BY %s",(key('MYSQL_READONLY_PASSWORD'),))
  c.execute("SELECT TABLE_NAME FROM information_schema.VIEWS WHERE TABLE_SCHEMA='museum_logs'")
  for view, in c.fetchall():
   if not re.fullmatch(r'\w+',view):raise ValueError('Unsafe view name')
   c.execute("GRANT SELECT ON museum_logs."+view+" TO 'museum_readonly'@'%'")
 admin.close()
 print('Schema v10 ready. SQLite', 'restored' if fresh else 'cached', 'MySQL', 'restored' if need_users else 'cached')
def digest(f):
 with f.open('rb') as h:return hashlib.file_digest(h,'sha256').hexdigest()
def ollama():
 url='http://ollama:11434/api/'
 def present():
  with urllib.request.urlopen(url+'tags',timeout=20) as r:
   return any(m['name']==LLM and m['digest'].removeprefix('sha256:')==DIGEST for m in json.load(r)['models'])
 if present() and (O/DIGEST).is_file():print('Gemma cached');return
 if (OFF/'gemma4.tar').exists():
  print('Importing local Gemma archive')
  with tarfile.open(OFF/'gemma4.tar',copybufsize=4194304) as t:
   for m in t:
    if m.isfile() and m.name.split('/')[0] in ('blobs','manifests','metadata'):
     target=O/m.name
     if target.is_file() and target.stat().st_size==m.size and target.name=='sha256-'+digest(target):continue
     t.extract(m,O,filter='data')
  link=O/'manifests-v2/ollama.com/library/gemma4/e2b-it-q4_K_M'
  link.parent.mkdir(parents=True,exist_ok=True)
  link.unlink(missing_ok=True)
  link.symlink_to('../../../../blobs/sha256-'+DIGEST)
 elif not present():
  print('Pulling',LLM)
  with urllib.request.urlopen(urllib.request.Request(url+'pull',json.dumps(dict(model=LLM,stream=True)).encode(),{'Content-Type':'application/json'}),timeout=1200) as r:
   last=''
   for line in r:
    row=json.loads(line)
    if 'error' in row:raise RuntimeError(row['error'])
    if row['status']!=last:last=row['status'];print(last)
 if not present():raise RuntimeError('Pinned Gemma manifest missing. Use matching offline archive.')
 manifest=next((O/'manifests-v2').glob('*/library/gemma4/e2b-it-q4_K_M'))
 if digest(manifest)!=DIGEST:raise ValueError('Gemma digest mismatch')
 j=json.loads(manifest.read_bytes())
 for layer in [j['config'],*j['layers']]:
  f=O/'blobs'/layer['digest'].replace(':','-')
  if digest(f)!=f.name[7:]:raise ValueError(f'Corrupt Gemma layer {f}')
 (O/DIGEST).touch()
 print('Verified Gemma',DIGEST)
def fetch(url):
 for attempt in range(4):
  try:
   with urllib.request.urlopen(url,timeout=300) as response:return response.read()
  except OSError:
   if attempt==3:raise
   time.sleep(3*(attempt+1))
def download(files):
 wheels={}
 for name,sha in files.items():
  f=M/name
  if f.exists() and digest(f)==sha:continue
  f.parent.mkdir(parents=True,exist_ok=True)
  if name.startswith('hub/'):
   _,repo,kind,part,*tail=name.split('/')
   repo=repo[8:].replace('--','/')
   if kind=='refs':data=next(k.split('/')[3] for k in files if k.startswith(name.split('refs/')[0]+'snapshots/')).encode()
   else:
    print('Fetching',repo,part,'/'.join(tail))
    data=fetch('https://huggingface.co/'+repo+'/resolve/'+part+'/'+'/'.join(tail))
  elif name.startswith('ocr/'):data=fetch('https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/4.1.0/eng.traineddata')
  else:
   if name.startswith('python/'):
    url='https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl'
    entry=name[7:]
   else:
    url=next(a['url'] for a in json.loads(fetch('https://pypi.org/pypi/faster-whisper/1.2.1/json'))['urls'] if a['filename'].endswith('.whl'))
    entry='faster_whisper/assets/'+name
   if url not in wheels:wheels[url]=zipfile.ZipFile(io.BytesIO(fetch(url)))
   data=wheels[url].read(entry)
  if hashlib.sha256(data).hexdigest()!=sha:raise ValueError('Model upstream differs for '+name+'. Use offline archive.')
  atomic(f,data)
def ml():
 files=json.loads((G/'ml.json').read_text())
 marker=M/('.ready-'+digest(G/'ml.json'))
 if marker.exists() and all((M/k).is_file() for k in files):print('ML assets cached');return
 if (OFF/'ml.tar').exists():
  print('Importing local ML archive')
  with tarfile.open(OFF/'ml.tar',copybufsize=4194304) as t:
   for m in t:
    if m.isfile() and m.name in files:t.extract(m,M,filter='data')
 else:download(files)
 for k,v in files.items():
  if digest(M/k)!=v:raise ValueError('Bad asset '+k)
 marker.touch()
 print('Verified',len(files),'ML files')
def health():
 with urllib.request.urlopen('http://127.0.0.1:8000/api/health',timeout=8) as r:h=json.load(r)
 ready=h.get('readiness',{})
 # Keep the dashboard available to repair individual quarantined documents.
 sys.exit(0 if h.get('status')=='ok' and h.get('llm_state')=='warm' and ready.get('indexes')=='ready' and ready.get('knowledge')=='ready' else 1)
def serve(mode):
 if mode=='backend':
  db_env()
  E['MUSEUM_RAG_TOKEN']=key('MUSEUM_RAG_TOKEN')
  app,port='backend.app.main:app','8000'
 else:
  E['BRIDGE_MODE']=mode
  if mode=='worker':E['MUSEUM_RAG_TOKEN']=key('MUSEUM_RAG_TOKEN')
  app,port='integration.bridge:app','8766' if mode=='worker' else '8767'
 os.execv(sys.executable,[sys.executable,'-m','uvicorn',app,'--host','0.0.0.0','--port',port])
if __name__=='__main__':
 task=sys.argv[1]
 if task=='check':
  db_env()
  os.execv(sys.executable,[sys.executable,'-m','backend.app.knowledge','check'])
 elif task in ('backend','worker','web'):serve(task)
 else:dict(keys=keys,seed=seed,ollama=ollama,ml=ml,health=health)[task]()
