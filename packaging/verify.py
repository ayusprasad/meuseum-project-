"""Destructive acceptance checks only for an isolated museum_packtest stack."""
import os,sys,time,json,secrets,re
from pathlib import Path
import httpx,pymupdf
assert os.environ.get('MUSEUM_STACK')=='museum_packtest'
def key(n):return Path('/run/keys/'+n).read_text()
base='http://frontend:8000'
def client():return httpx.Client(base_url=base,timeout=130,trust_env=False)
guest=client()
manager=client()
curator=client()
def call(c,method,url,ok=(200,201,202),**kw):
 r=c.request(method,url,**kw)
 print(method,url.split('?')[0] if '/f/' not in url else '/f/{token}',r.status_code,flush=True)
 assert r.status_code in ok,(r.status_code,r.text[:280])
 return r
def get(url,c=manager,**kw):return call(c,'GET',url,**kw)
def post(url,c=manager,**kw):return call(c,'POST',url,**kw)
def login(c,u,p):
 j=post('/api/auth/login',c,json=dict(username=u,password=p)).json()
 c.headers['X-CSRF-Token']=j['csrf_token']
 return j['role']
def events(r):
 return [(kind,json.loads(data)) for kind,data in re.findall(r'event: (\w+)\ndata: (.+)',r.text)]
def chat(ident,q):
 rows=events(post('/api/chat',guest,json=dict(folder_id=ident,question=q,session_id=secrets.token_hex(12))))
 t=dict(rows)
 answer=''.join(s for k,s in rows if k=='token')
 assert 'error' not in t and answer and 'done' in t,(list(t),t.get('error'))
 p=t['done']['pipeline']
 assert p['folder_id']==ident
 assert all(c['folder_id']==ident and c['doc_id'] and c['doc_name'] and c['page']>=1 for c in p['citations'])
 print('Chat',p.get('path'),'citations',len(p['citations']))
 return answer,t
def pdf(text):
 with pymupdf.open() as doc:
  doc.new_page().insert_text((50,80),text)
  return doc.tobytes()

def label(folder_id):
 card=get('/api/folders/'+folder_id+'/qr',guest).content
 url=post('/api/decode-qr',guest,files={'file':('card.png',card,'image/png')}).json()['payload']
 assert re.fullmatch(re.escape(os.environ['PUBLIC_BASE_URL'].rstrip('/'))+r'/f/[A-Za-z0-9_-]{43}',url)
 return card,url.rsplit('/',1)[-1]

def upload(path,text):
 data=pdf(text)
 row=post(path+'/documents',curator,files={'file':('shared_doc.pdf',data,'application/pdf')}).json()
 assert row['status']=='pending' and 'qr_url' not in row
 detail=path+'/documents/'+row['doc_id']
 assert get(detail+'/pdf').content==data
 return detail,row

def wait_index(path):
 for _ in range(120):
  rows=get(path+'/documents').json()['items']
  assert all(row['index_status']!='failed' for row in rows)
  if rows and all(row['index_status']=='indexed' for row in rows):return rows
  time.sleep(2)
 raise TimeoutError('Indexing incomplete')

A='/api/artifacts/'
F='/api/folders'
catalog=get('/api/artifacts?limit=1',guest).json()
assert catalog['total']>0
I=catalog['items'][0]['folder_id']
card,token=label(I)
D='/api/curator/documents'
U='/api/manager/users'
R='/api/manager/reports'
M='/api/manager/'
uid=secrets.token_hex(5)
if 'guest' in sys.argv:
 for path in ['/','/collection','/saved','/scan','/login','/curator','/manager','/add-document','/change-password','/setup','/artifact/'+I,'/manifest.webmanifest']:
  get(path,guest)
 r=get('/f/'+token,guest,ok=(302,307))
 assert r.headers['location']=='/artifact/'+I
 for path in ['health','artifacts','voice/config','diagnostics','auth/me','auth/setup']:
  data=get('/api/'+path,guest).json()
  if path=='health':assert data['llm_state']=='warm' and data['readiness']['indexes']=='ready' and data['artifacts']==catalog['total']
  if path=='artifacts':assert data['total']==catalog['total']
  if path=='diagnostics':print(str(data)[:400])
  if path=='voice/config':assert data['server_available']
 obj=get(A+I,guest).json()
 if obj['image_url']:get(obj['image_url'],guest)
 assert obj['folder_id']==I and 'qr_url' not in obj
 post(A+I+'/warm',guest,ok=(200,202,204))
 assert get('/api/qr/resolve',guest,params={'code':token}).json()['folder_id']==I
 for endpoint in ('match','scan'):
  assert post('/api/'+endpoint,guest,json={'payload':token}).json()['folder_id']==I
 stt=post('/api/stt',guest,headers={'Content-Type':'audio/wav'},content=Path('/tmp/speech.wav').read_bytes()).json()
 print('Spoken question',stt)
 assert 'sculpture' in str(stt).lower()
 get(U,guest,ok=(401,403))
 post('/api/auth/bootstrap',guest,json=dict(username='teststaff',password=secrets.token_urlsafe(23)),ok=(403,409))
assert login(manager,'manager',key('MANAGER_PASSWORD'))=='MANAGER'
assert login(curator,'curator',key('CURATOR_PASSWORD'))=='CURATOR'
if 'staff' in sys.argv:
 get(U,curator,ok=(403,))
 for path in ['health/deep','metrics','manager/users','manager/dashboard','manager/export','manager/tasks','manager/ask/status','manager/knowledge','folders','curator/documents']:
  r=get('/api/'+path)
  if path=='health/deep':assert r.json()['mysql']['connected'] and r.json()['ollama']['reachable'],r.text
  if path=='manager/ask/status':assert r.json()['ready'],r.text
 get('/api/trace/'+uid,ok=(404,))
 post(M+'tasks',json=dict(artifact_id=I,note='Check the document title'))
 post(M+'ask',json={'question':'How many questions were asked today?'})
 with manager.stream('GET',M+'scans/stream') as resp:
  assert resp.status_code==200 and 'retry' in next(resp.iter_lines())
  print('PASS manager scan stream')
 user='check'+uid
 pw=secrets.token_urlsafe(24)
 who=post(U,json=dict(username=user,display_name='Package Test',password=pw,role='CURATOR')).json()
 url=U+'/'+str(who['id'])
 call(manager,'PATCH',url,json={'display_name':'QA'})
 code=post(url+'/recovery-code').json()['code']
 post('/api/auth/recover',guest,json=dict(username=user,code=code,new_password=pw+'A'))
 account=client()
 login(account,user,pw+'A')
 post('/api/auth/password',account,json=dict(current_password=pw+'A',new_password=pw+'B'))
 post('/api/auth/logout',account,ok=(200,204,401,403))
 rid=post('/api/reports',guest,data=dict(category='other',message='Package smoke test report'),files={'screenshot':('sample.png',card,'image/png')}).json()['id']
 for attempt in range(30):
  if any(x['id']==rid for x in get(R).json()['items']):break
  time.sleep(.25)
 get(R+'/'+rid+'/screenshot')
 call(manager,'PATCH',R+'/'+rid,json=dict(status='resolved',resolution_note='Checked'))
 folder=post(F,curator,json={'display_name':'Folder A '+uid}).json()
 path=F+'/'+folder['folder_id']
 call(manager,'PATCH',path,json={'display_name':'Folder A '+uid,'description':'Review queue'})
 _,before=label(folder['folder_id'])
 post(path+'/qr/regenerate')
 _,after=label(folder['folder_id'])
 assert before!=after
 get('/api/qr/resolve',guest,params={'code':before},ok=(404,))
 detail,row=upload(path,'This is a temporary review.')
 post(detail+'/approve',curator,ok=(403,))
 post(detail+'/reject',json={'reason':'Temporary package test'})
 get(detail+'/pdf',ok=(404,))
 info=get(D,curator).json()
 post(D+'/notifications/'+str(info['notifications'][0]['id'])+'/read',curator)
 call(manager,'DELETE',detail)
 call(manager,'DELETE',path)
if 'rag' in sys.argv:
 folder=post(F,curator,json={'display_name':'Folder B '+uid}).json()
 ident=folder['folder_id']
 path=F+'/'+ident
 for text in ('The prism was made from violet glass.', 'The prism was made in 1892.'):
  detail,row=upload(path,text)
  post(detail+'/approve')
 rows=wait_index(path)
 assert len(rows)==2 and all(r['image_url'] is None for r in rows)
 assert get(A+ident,guest).json()['image_url'] is None
 post(path+'/reindex')
 wait_index(path)
 answer,t=chat(ident,'What material was the prism made from and in which year was it made?')
 assert 'violet glass' in answer.lower() and '1892' in answer
 refs=t['done']['pipeline']['citations']
 assert {c['doc_id'] for c in refs}=={r['doc_id'] for r in rows}
 for ref in refs:
  page=get(path+'/documents/'+ref['doc_id']+'/source',guest,params={'page':ref['page']}).json()
  assert ref['text'] in page['text']
 qa=t['scores']['qa_id']
 time.sleep(2)
 post('/api/feedback',guest,json=dict(qa_id=qa,rating=1))
 post(M+'failed/'+qa+'/review')
 for row in rows:call(manager,'DELETE',path+'/documents/'+row['doc_id'])
 answer,t=chat(ident,'What material was the prism made from?')
 assert 'not available' in answer.lower() and not t['done']['pipeline']['citations']
 call(manager,'DELETE',path)
if 'visitor' in sys.argv:
 v='http://visitor:8767'
 w='http://worker:8766'
 for path in ['/','/api/config','/api/health']:get(v+path,guest)
 get(w+'/health',guest,ok=(401,))
 h={'Authorization':'Bearer '+key('MUSEUM_RAG_TOKEN')}
 get(w+'/health',guest,headers=h)
 body=dict(folder_id=I,question='What does this record describe?')
 for origin,endpoint,headers in [(v,'/api/chat',{}),(w,'/chat',h)]:
  folder=get(origin+'/api/qr/resolve',guest,params={'code':token},headers=headers).json()
  assert folder['folder_id']==I
  if folder['image_url']:get(origin+folder['image_url'],guest,headers=headers)
  answer=post(origin+endpoint,guest,headers=headers,json=body).json()
  assert answer.get('sources') or answer.get('outcome')=='unknown' or answer.get('status')=='grounding_check_rejected'
post('/api/auth/logout',manager,ok=(200,204))
print('PASS',sys.argv[1:])
