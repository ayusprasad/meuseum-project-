"""Read-only parity checks for a fresh stack. Run inside the isolated backend container."""
import sys,os,sqlite3,subprocess
sys.path.insert(0,'/glue')
import start
start.db_env()
with sqlite3.connect('file:/state/museum.db?mode=ro',uri=True) as c:
 assert c.execute("pragma integrity_check").fetchone()[0]=='ok'
 count,unique=c.execute("SELECT count(*),count(DISTINCT qr_token) FROM folders").fetchone()
 assert count==unique
 expected=c.execute("SELECT count(*),coalesce(sum(chunk_count),0) FROM documents WHERE status='approved'").fetchone()
 assert c.execute("SELECT count(*) FROM documents WHERE index_status IN ('queued','processing','failed') OR cleanup").fetchone()[0]==0
 print('PASS SQLite integrity',count,'folders',expected[0],'approved documents',expected[1],'chunks')
import pymysql
with pymysql.connect(host='db',user='museum_app',password=os.environ['MYSQL_PASSWORD'],database='museum_logs') as db:
 with db.cursor() as cur:
  for t,n in dict(users=2,user_sessions=0,password_recovery_codes=0).items():
   cur.execute('select count(*) from '+t)
   assert cur.fetchone()[0]==n,t
  cur.execute('SELECT count(*) FROM schema_migrations')
  assert cur.fetchone()[0]>0
 print('PASS MySQL roles, migrations and no source sessions')
subprocess.run([sys.executable,'-m','backend.app.knowledge','check'],check=True)
