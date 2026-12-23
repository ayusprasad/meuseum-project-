"""Inspect private values in memory and fail without printing them."""
import os, subprocess, tarfile, json, hashlib, re,sys
from pathlib import Path as P
directory=P(sys.argv[1])
patterns=[]
for cname in ('museum_guide-app-1','museum_guide-db-1','museum_guide-postgres-1','museum-visitor-integration-worker_bridge-1'):
 for row in json.loads(subprocess.check_output(['docker','inspect',cname]))[0]['Config']['Env']:
  k,v=row.split('=',1)
  if re.search('PASSWORD|SECRET|TOKEN|SESSION_SALT|API_KEY',k) and len(v)>8:patterns.append(v.encode())
for f in [P('context/seed/data.tar'),*P('context/live').rglob('*'),*P('context/visitor').rglob('*'),*P('context/glue').rglob('*')]:
 if not f.is_file():continue
 forbidden=patterns+[b'-----BEGIN PRIVATE KEY-----',b'-----BEGIN RSA PRIVATE KEY-----',b'$argon2id$v=']
 overlap=max(map(len,forbidden))-1
 with f.open('rb') as reader:
  tail=b''
  for block in iter(lambda:reader.read(1024*1024),b''):
   segment=tail+block
   assert not any(p in segment for p in forbidden),f.name
   tail=segment[-overlap:]
with tarfile.open('context/seed/data.tar') as t:
 assert not any('password' in n or 'recovery-code' in n or '/logs/' in n or 'traces.jsonl' in n or 'before-launch' in n for n in t.getnames())
 assert not any(n.startswith(('knowledge/','state/qrs/','state/document-reviews/')) for n in t.getnames())
 data=json.load(t.extractfile('mysql.json'))
 assert 'user_sessions' not in data and 'password_recovery_codes' not in data
 assert all('password_hash' not in u and not u['email'] for u in data['users'])
 print('Seed',len(data['artifact_catalog']),'catalogue rows',len(data['qa_log']),'Q&A rows')
print('No source credential values detected in packaged inputs')
with tarfile.open(directory/'museum-guide.tar') as t:
 tags=[s for m in json.load(t.extractfile('manifest.json')) for s in (m.get('RepoTags') or [])]
 print('Archive image tags',tags)
 assert len(tags)==5 and all(any(t.endswith(k) for t in tags) for k in ['museum-share-app:1','museum-share-frontend:1','museum-share-ollama:1','mysql:8.4.7','pgvector/pgvector:1.0.0-pg16-trixie'])
with (directory/'SHA256SUMS.txt').open('w',encoding='ascii',newline='\n') as sums:
 for f in sorted(directory.rglob('*')):
  if f.is_file() and f.name not in ('SHA256SUMS.txt','.env') and not f.name.endswith('.log'):
   with f.open('rb') as h:sha=hashlib.file_digest(h,'sha256').hexdigest()
   print(sha,'',f.relative_to(directory).as_posix(),file=sums)
   if f.suffix=='.tar':print(f.name,f.stat().st_size,sha)
