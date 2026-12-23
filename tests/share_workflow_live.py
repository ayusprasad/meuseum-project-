"""End-to-end staff workflows on the isolated acceptance stack only.

docker run --rm --user 0 --network rag1222_museum -e ACCEPTANCE_PROJECT=rag1222 \
  -v rag1222_keys:/run/keys:ro -v "$PWD/tests:/tests:ro" --entrypoint python \
  museum-share-app:3 -B /tests/share_workflow_live.py
"""
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
import os
from pathlib import Path
import re
import secrets
import time

import httpx
from PIL import Image
import pymupdf


assert os.environ['ACCEPTANCE_PROJECT'] == 'rag1222' and __debug__
routes = Path(__file__).with_name('rag_operations.txt').read_text().splitlines()
seen = set()
started = time.monotonic()
uid = secrets.token_hex(7)
username = 'exercise' + uid
name = 'Workflow ' + uid
M = '/api/manager/'
F = '/api/folders'
C = '/api/curator/documents'
U = M + 'users'
R = M + 'reports'
A = '/api/auth/'


def client():
    return httpx.Client(base_url='http://frontend:8000', timeout=45, trust_env=False)


def record(method, path, status, expected):
    op = next(op for op in routes if re.fullmatch(re.sub(r'\{[^}]+\}', '[^/]+', op), method + ' ' + path))
    if op not in seen or status >= 400:
        print(op, status, flush=True)
    assert status in expected, (op, status, expected)
    seen.add(op)


def call(c, path, method='GET', ok=(200,), **kwargs):
    response = c.request(method, path, **kwargs)
    record(method, path, response.status_code, ok)
    return response


def post(c, path, **kwargs):
    return call(c, path, method='POST', **kwargs)


def signin(c, user, password, role):
    result = post(c, A + 'login', json=dict(username=user, password=password)).json()
    assert result['role'] == role
    c.headers['X-CSRF-Token'] = result['csrf_token']
    assert call(c, A + 'me').json()['role'] == role


def wait_for(read, timeout=80):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        result = read()
        if result:
            return result
        time.sleep(1)
    raise TimeoutError('State transition timed out')


def models_and_management():
    assert call(guest, '/api/health').json()['status'] == 'ok'
    assert call(guest, A + 'me').json()['guest']
    assert not call(guest, A + 'setup').json()['available']
    post(guest, A + 'bootstrap', json=dict(username=username, password=secrets.token_urlsafe(24)), ok=(403,404))
    call(guest, U, ok=(401,403))
    deep = call(manager, '/api/health/deep').json()
    assert deep['mysql']['connected'] and deep['sqlite']['ok']
    print('ollama reachable', deep['ollama']['reachable'])
    for path in ('/api/metrics', M+'ask/status', M+'dashboard', M+'knowledge', '/api/voice/config'):
        assert call(manager, path).json()
    assert call(manager, M+'export').content
    call(manager, M+'export', params={'section': 'bogus'}, ok=(422,))
    call(manager, '/api/trace/' + uid, ok=(404,))
    print('diagnostics', call(manager, '/api/diagnostics').json()['scan_to_chat']['status'])
    with manager.stream('GET', M+'scans/stream') as r:
        record('GET', M+'scans/stream', r.status_code, (200,))
        assert 'retry' in next(r.iter_lines())


def curator_access(account):
    url = U + '/' + str(account['id'])
    assert any(r['username'] == username for r in call(manager, U).json()['items'])
    call(manager, url, 'PATCH', json=dict(display_name=name))
    code = post(manager, url + '/recovery-code').json()['code']
    password = secrets.token_urlsafe(26)
    post(guest, A+'recover', json=dict(username=username, code=code, new_password=password))
    signin(curator, username, password, 'CURATOR')
    post(curator, A+'password', json=dict(current_password=password, new_password=password+'X'))
    call(curator, U, ok=(403,))
    post(curator, M+'knowledge/rescan', ok=(403,))
    call(curator, M+'dashboard', ok=(403,))
    post(curator, F, headers={'X-CSRF-Token':''}, json=dict(display_name=name), ok=(403,))


def qr(folder, ident):
    def code():
        png = call(guest, folder + '/qr').content
        return post(guest, '/api/decode-qr', files={'file':('qr.png', png, 'image/png')}).json()['payload']

    old = code()
    assert call(guest, '/api/qr/resolve', params={'code':old}).json()['folder_id'] == ident
    link = '/f/' + old.rsplit('/', 1)[-1]
    assert call(guest, link, ok=(302,)).headers['location'] == '/artifact/'+ident
    for method in ('match', 'scan'):
        assert post(guest, '/api/'+method, json={'payload':old}).json()['folder_id'] == ident
    post(manager, folder+'/qr/regenerate')
    call(guest, link, ok=(404,))
    assert code() != old


def management_work(ident):
    task = post(manager, M+'tasks', json=dict(artifact_id=ident,note=name)).json()['id']
    assert any(x['id'] == task for x in call(manager, M+'tasks').json()['items'])
    buf = BytesIO()
    Image.new('RGB', (64, 64), 'navy').save(buf, 'PNG')
    ticket = post(guest, '/api/reports', data=dict(category='other', message=name), ok=(202,),
                  files={'screenshot':('generated.png',buf.getvalue(),'image/png')}).json()['id']
    wait_for(lambda: any(x['id']==ticket for x in call(manager, R).json()['items']))
    url = R + '/' + ticket
    assert call(manager, url+'/screenshot').content.startswith(b'\xff\xd8')
    update = call(manager, url, 'PATCH', json=dict(status='resolved',resolution_note='Demo',reply=False))
    assert not update.json()['email_queued']


def upload_pdf(number):
    with pymupdf.open() as doc:
        page = doc.new_page()
        page.insert_text((25,40), 'The generated exhibit in this catalogue is a violet prism. Reference '+str(number))
        buf = BytesIO()
        Image.new('RGB', (48,48), 'violet').save(buf, 'PNG')
        page.insert_image((40,60,88,108), stream=buf.getvalue())
        return doc.tobytes()


def documents(folder):
    url = folder+'/documents'
    call(guest, url, ok=(401,403))
    post(curator, url, files=dict(file=('bad.pdf',b'invalid','application/pdf')), ok=(422,))
    payloads = [upload_pdf(i) for i in range(3)]

    def submit(i):
        res = post(curator, url, files=dict(file=(f'record{i}.pdf',payloads[i],'application/pdf')), ok=(201,))
        row = res.json()
        assert row['status']=='pending' and row['folder_id']==folder.split('/')[-1]
        assert 'file_path' not in row
        return url+'/'+row['doc_id']

    begin = time.monotonic()
    with ThreadPoolExecutor(max_workers=3) as pool:
        first, second, third = list(pool.map(submit, range(3)))
    print('concurrent uploads 3 elapsed_s', round(time.monotonic() - begin,3), flush=True)
    assert len(call(manager,url).json()['items']) == 3
    assert call(curator,first+'/pdf').content == payloads[0]
    call(guest, first+'/pdf', ok=(401,403))
    call(guest, first+'/source', params={'page':1}, ok=(404,))
    post(curator,first+'/approve',ok=(403,))
    post(manager,second+'/reject',json=dict(reason='Synthetic duplicate'))
    post(manager,second+'/approve',ok=(409,))
    note = call(curator,C).json()['notifications'][0]
    post(curator,C+'/notifications/'+str(note['id'])+'/read')
    post(manager,third+'/approve')
    post(manager,third+'/cancel',ok=(202,))
    wait_for(lambda: call(manager, third+'/status').json()['index_status']=='failed')
    post(manager,third+'/retry',ok=(202,))
    post(manager,first+'/approve')
    call(manager,folder,'DELETE',ok=(409,))
    wait_for(lambda: call(manager,third+'/status').json()['index_status']=='indexed')
    assert 'violet prism' in call(guest, third+'/source', params={'page':1}).json()['text']
    assert call(guest, third+'/image').content.startswith(b'\x89PNG')
    post(manager, folder+'/reindex', ok=(202,))
    for doc in (first, second, third):
        call(manager,doc,'DELETE')
        call(guest,doc+'/source',params={'page':1},ok=(404,))
    assert not call(manager,url).json()['items']


def run():
    signin(manager, 'manager', Path('/run/keys/MANAGER_PASSWORD').read_text(), 'MANAGER')
    models_and_management()
    account = post(manager,U,json=dict(username=username,display_name=name,role='CURATOR',
                                       password=secrets.token_urlsafe(25))).json()
    assert account['username']==username
    try:
        curator_access(account)
        ident = post(curator,F,json=dict(display_name=name),ok=(201,)).json()['folder_id']
        print('synthetic folder', ident, flush=True)
        assert any(r['folder_id']==ident for r in call(manager,F).json()['items'])
        folder = F+'/'+ident
        assert call(curator,folder).json()['display_name']==name
        call(manager,folder,'PATCH',json=dict(display_name=name,description='Generated'))
        assert call(manager,folder).json()['description']=='Generated'
        assert call(guest,'/api/artifacts',params={'ids':ident}).json()['items'][0]['name']==name
        assert call(guest,'/api/artifacts/'+ident).json()['folder_id']==ident
        post(guest,'/api/artifacts/'+ident+'/warm',ok=(202,))
        qr(folder, ident)
        management_work(ident)
        documents(folder)
        call(manager,folder,'DELETE')
        call(manager,folder,ok=(404,))
        post(curator,A+'logout')
    finally:
        call(manager,U+'/'+str(account['id']),'PATCH',json=dict(is_active=False))
        post(manager,A+'logout')


with client() as manager, client() as curator, client() as guest:
    run()
print('PASS HTTP operations',len(seen),'of',len(routes),'elapsed_s',round(time.monotonic()-started,2))
print('Untested',sorted(set(routes)-seen))
