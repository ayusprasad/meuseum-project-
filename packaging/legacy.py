"""Only for the disposable acceptance stack. Modern uploads are reviewed documents."""
import os,httpx
from pathlib import Path
assert os.environ['MUSEUM_STACK']=='museum_packtest'
base='http://frontend:8000'
cli=httpx.Client(base_url=base,timeout=60)
asset=next(Path('/app/frontend/dist/assets').glob('index-*.js'))
path='/assets/'+asset.name
for origin in (base,'http://127.0.0.1:8000'):
 assert cli.get(origin+path).raise_for_status().content==asset.read_bytes()
print('PASS direct and proxied asset bytes')
who=cli.post('/api/auth/login',json=dict(username='manager',password=Path('/run/keys/MANAGER_PASSWORD').read_text())).raise_for_status().json()
cli.headers['X-CSRF-Token']=who['csrf_token']
health=cli.get('/api/health/deep').raise_for_status().json()
assert health['mysql']['schema_version']==10 and health['ollama']['reachable']
print('PASS MySQL v10, SQLite and Ollama diagnostics',health['sqlite']['ok'])
ident=cli.get('/api/artifacts?limit=1').raise_for_status().json()['items'][0]['folder_id']
assert cli.get('/api/artifacts/'+ident+'/qr').status_code in (403,404)
assert cli.get('/media/qrs/'+ident+'.png').status_code==404
assert cli.get('/api/qr/resolve',params={'code':ident}).status_code==404
assert cli.get('/api/folders/'+ident+'/qr').raise_for_status().headers['content-type']=='image/png'
assert cli.post('/api/upload').status_code in (403,404)
print('PASS retired per-PDF routes and active folder PNG')
cli.post('/api/auth/logout').raise_for_status()
