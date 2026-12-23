"""Run on the source in a one-off Python process. Writes only an allowlisted tar."""
from pathlib import Path
import io,tarfile,tempfile,sys,sqlite3,json,os,pymysql,hashlib,secrets
from backend.app.qa_logging import redact_text
from backend.app.knowledge import storage,engine
issues=engine.check()
if issues:
 raise RuntimeError('Resolve consistency issues before exporting: '+repr(issues[:3]))
s=Path('/state')
def add_tree(tar,base,paths,prefix):
 for path in paths:
  f=base/path
  if f.is_symlink() or not f.resolve().is_relative_to(base):raise ValueError(path)
  if f.is_file():tar.add(f,prefix+'/'+str(path),recursive=False)
  elif f.is_dir():add_tree(tar,base,[p.relative_to(base) for p in sorted(f.iterdir())],prefix)
  else:raise ValueError(path)
env=os.environ
db=pymysql.connect(host=env['MYSQL_HOST'],user=env['MYSQL_USER'],password=env['MYSQL_PASSWORD'],database=env['MYSQL_DB'],charset='utf8mb4',cursorclass=pymysql.cursors.DictCursor)
out={}
salt=secrets.token_bytes(32)
with db.cursor() as cur:
 cur.execute('START TRANSACTION WITH CONSISTENT SNAPSHOT, READ ONLY')
 for table in 'users artifact_catalog conversations qa_log qa_sources feedback audit_log dashboard_ask_log scan_events upload_log curator_tasks'.split():
  cur.execute('SELECT * FROM '+table)
  rows=list(cur.fetchall())
  for r in rows:
   if table=='users':
    assert r['role'] in ('MANAGER','CURATOR') and r['id'] in (1,2)
    r.update(username=r['role'].lower(),display_name=r['role'].title(),email=None,last_login_at=None,failed_logins=0,locked_until=None,must_change_password=0)
    del r['password_hash']
   for k in ('session_id_hash','session_hash'):
    if r.get(k):r[k]=hashlib.sha256(salt+r[k].encode()).hexdigest()
   for k in ('question','question_redacted','answer','note'):
    if r.get(k):r[k]=redact_text(r[k])
   if table=='audit_log' and r['action'] in ('user_create','user_change','login','bootstrap_manager','password_recovery_issued','password_recovery','password_change','logout'):r['target']=None
  out[table]=rows
 for table in ['settings','problem_reports','email_outbox']:
  cur.execute('select count(*) n from '+table)
  assert not cur.fetchone()['n'], 'Review new private settings/reports before exporting'
db.close()
print({k:len(v) for k,v in out.items()},file=sys.stderr)
with tempfile.TemporaryDirectory() as temp,tarfile.open(fileobj=sys.stdout.buffer,mode='w|') as t:
 f=Path(temp)/'museum.db'
 src=sqlite3.connect('file:/state/museum.db?mode=ro',uri=True)
 c=sqlite3.connect(f);src.backup(c);src.close()
 c.execute('pragma journal_mode=delete')
 c.row_factory=sqlite3.Row
 # Preserve workflow provenance without distributing original staff display names.
 roles={r['id']:r['username'] for r in out['users']}
 for r in c.execute('SELECT id,submitter_id,manager_id,approved_by FROM documents').fetchall():
  c.execute('UPDATE documents SET uploaded_by=?,approved_by=? WHERE id=?',
    (roles.get(r['submitter_id'],'migration'),roles.get(r['manager_id'],'manager') if r['approved_by'] else None,r['id']))
 c.execute("UPDATE folders SET created_by='staff' WHERE created_by!='migration'")
 c.execute("UPDATE folder_audit SET actor='staff' WHERE actor NOT IN ('command','migration')")
 # Allowlist only committed labels, approved thumbnails and pending/approved PDFs.
 # No orphan files, SQLite backups, failed uploads or scratch files enter the archive.
 files=[]
 for row in c.execute('SELECT * FROM folders'):
  files.append(storage.qr_path(row))
 for doc in c.execute(storage.DOCS+" WHERE d.status IN ('pending','approved')"):
  path=storage.pdf_path(doc)
  if storage.checksum(path)!=doc['sha256']:raise ValueError('Changed document '+doc['doc_id'])
  files.append(path)
  if doc['has_images']:files.append(storage.picture(doc))
 c.commit();c.execute('vacuum');assert c.execute('pragma integrity_check').fetchone()[0]=='ok';c.close()
 t.add(f,'state/museum.db')
 add_tree(t,storage.ROOT,[p.relative_to(storage.ROOT) for p in files],'state/storage')
 add_tree(t,s,[name for name in ('scoring_calibration.json','BUILD_MANIFEST.json') if (s/name).is_file()],'state')
 data=json.dumps(out,default=str,ensure_ascii=False).encode()
 for secret in [v for k,v in env.items() if any(x in k for x in ('PASSWORD','TOKEN','SALT','SECRET','API_KEY')) and len(v)>8]:
  assert secret.encode() not in data and secret.encode() not in f.read_bytes()
 m=tarfile.TarInfo('mysql.json');m.size=len(data);t.addfile(m,io.BytesIO(data))
