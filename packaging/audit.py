"""Inventory deployed files and versions without serializing any secrets."""
from pathlib import Path
import re,json,subprocess,ast
root=Path("context/live")
bundle=Path("../MuseumGuide_Docker_Bundle")
def run(*a):return subprocess.check_output(['docker',*a],text=True,encoding='utf8')
def exe(*a):return run("exec","museum_guide-app-1",*a)
env=set()
routes=[]
refs=[]
for f in [*root.rglob("*.py"),Path('../github-source/integration/bridge.py'),*bundle.glob("*.yaml"),*bundle.glob("docker/*.sh"),*bundle.glob("scripts/*.py"),*bundle.glob("scripts/*.ps1"),*bundle.glob("fixes/*.jsx"),*bundle.glob("fixes/*.ts"),*root.glob('frontend/dist/assets/*.js')]:
 s=f.read_text('utf-8-sig',errors='replace')
 env.update(re.findall(r'(?:getenv\(|environ(?:\.get\(|\[))["\x27]([A-Z0-9_]+)',s))
 env.update(re.findall(r'\$\{([A-Z0-9_]+)',s))
 for m in re.finditer(r'https?://(?:localhost|127\.0\.0\.1)(?::\d+)?|(?:localhost|127\.0\.0\.1)|(?<!\w)/(?:app|usr|state|opt|knowledge|scan-status|models|tmp|integration|var|root|etc)(?:/[\w./-]*)?',s):
  refs.append(f'{f}:{s.count(chr(10),0,m.start())+1} {m[0]}')
 if f.suffix=='.py':
  # Resolve static route constants (for example DOCS = FOLDER + '/documents').
  names={}
  def route(node):
   if isinstance(node,ast.Constant) and isinstance(node.value,str):return node.value
   if isinstance(node,ast.Name):return names.get(node.id)
   if isinstance(node,ast.BinOp) and isinstance(node.op,ast.Add):
    left=route(node.left);right=route(node.right)
    if left is not None and right is not None:return left+right
  for node in ast.parse(s).body:
   if isinstance(node,ast.Assign) and len(node.targets)==1 and isinstance(node.targets[0],ast.Name):
    names[node.targets[0].id]=route(node.value)
   if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)):
    for dec in node.decorator_list:
     if not isinstance(dec,ast.Call) or not isinstance(dec.func,ast.Attribute) or not dec.args:continue
     if dec.func.attr not in ('get','post','put','patch','delete','head','options'):continue
     path=route(dec.args[0])
     if path is not None:routes.append(f'{f.name} {ast.unparse(dec.func.value)} {dec.func.attr.upper()} {path}')
for f in bundle.glob('.env*'):
 env.update(re.findall(r'^([A-Z0-9_]+)=',f.read_text('utf-8-sig'),re.M))
for c in ['museum_guide-app-1','museum_guide-ollama-1','museum_guide-db-1','museum_guide-postgres-1','museum-visitor-integration-worker_bridge-1']:
 env.update(row.split('=',1)[0] for row in json.loads(run("inspect",c))[0]['Config']['Env'])
files={'environment':sorted(env),'route-declarations':sorted(routes),'path-references':sorted(set(refs)),
'python-source':exe('pip','list','--format=freeze').splitlines(),'system-source':exe('dpkg-query','-W').splitlines(),
'models':exe('sh','-c','du -sb /state/models/hub/*/snapshots/* /usr/local/lib/python3.12/site-packages/en_core_web_sm /usr/share/tesseract-ocr/5/tessdata/*').splitlines(),
'sqlite':exe('python','-c',"""import sqlite3
c=sqlite3.connect('file:/state/museum.db?mode=ro',uri=True)
for n,s in c.execute("select name,sql from sqlite_master where type='table'"):
 print(n,c.execute("select count(*) from "+n).fetchone()[0],s)""").splitlines(),
'mysql':run('exec','museum_guide-db-1','sh','-c','MYSQL_PWD=$MYSQL_PASSWORD mysql -u "$MYSQL_USER" -N -e "select table_name,group_concat(column_name order by ordinal_position) from information_schema.columns where table_schema=database() group by table_name" museum_logs').splitlines(),
'postgres':run('exec','museum_guide-postgres-1','psql','-U','museum_owner','museum_vectors','-Atc',"select table_name,string_agg(column_name,',' order by ordinal_position) from information_schema.columns where table_schema='public' group by table_name").splitlines()}
for k,v in files.items():Path('docs',k+'.txt').write_text('\n'.join(v)+'\n',encoding='utf8')
print([(k,len(v)) for k,v in files.items()])
