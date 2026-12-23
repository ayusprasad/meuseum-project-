"""End-to-end chat with real Ollama, pgvector and session authentication. Disposable test project only."""

import json
import os
from pathlib import Path
import secrets
import time

import httpx
import pymupdf

assert os.environ['MUSEUM_STACK'] == 'museum_foldertest'
base = 'http://127.0.0.1:8000'
guest = httpx.Client(base_url=base, trust_env=False, timeout=150)
staff = httpx.Client(base_url=base, trust_env=False, timeout=90)
account = json.loads(Path('/state/.workflow-test.json').read_text())
login = staff.post('/api/auth/login', json=account).raise_for_status().json()
staff.headers.update({'X-CSRF-Token': login['csrf_token']})
assert login['role'] == 'MANAGER'
created = []


def make(name):
    row = (
        staff.post('/api/folders', json={'display_name': name + ' ' + secrets.token_hex(4)})
        .raise_for_status()
        .json()
    )
    ident = row['folder_id']
    created.append(ident)
    return ident


def upload(ident, data):
    url = f'/api/folders/{ident}/documents'
    doc = (
        staff.post(url, files={'file': ('shared_doc.pdf', data, 'application/pdf')}).raise_for_status().json()
    )
    staff.post(url + '/' + doc['doc_id'] + '/approve', json={}).raise_for_status()
    return doc['doc_id']


def pdf(value):
    with pymupdf.open() as doc:
        doc.new_page().insert_text((60, 60), value)
        return doc.tobytes()


def ask(ident, question):
    response = guest.post('/api/chat', json={'folder_id': ident, 'question': question}).raise_for_status()
    events = {}
    for entry in response.text.strip().split('\n\n'):
        kind, data = entry.split('\n')
        events[kind[7:]] = json.loads(data[6:])
    assert 'error' not in events, events
    result = events['result']
    print(result['answer'], flush=True)
    assert events['done']['pipeline']['citations'] == result['citations']
    assert all(c['folder_id'] == ident and c['page'] == 1 for c in result['citations'])
    assert result['audio_ready'] == bool(result['citations'])
    for c in result['citations']:
        page = (
            guest.get(f"/api/folders/{ident}/documents/{c['doc_id']}/source?page=1").raise_for_status().json()
        )
        assert c['text'] in page['text'] and page['title'] == c['doc_name']
    return result


try:
    a, b = make('folder_a'), make('folder_b')
    shared = pdf('The artifact is made of violet glass.')
    first = upload(a, shared)
    second = upload(a, pdf('The artifact was created in 1892.'))
    other = upload(b, shared)
    upload(b, pdf('The artifact weighs 750 grams.'))
    for ident in created:
        for _ in range(120):
            docs = staff.get(f'/api/folders/{ident}/documents').raise_for_status().json()['items']
            if all(x['index_status'] == 'indexed' for x in docs):
                break
            time.sleep(2)
        else:
            raise TimeoutError('Test indexing did not complete')
    result = ask(a, 'What material is the artifact made of and when was it created?')
    assert {c['doc_id'] for c in result['citations']} == {first, second}
    result = ask(a, 'How much does the artifact weigh?')
    assert not result['citations'] and 'not available' in result['answer']
    assert {c['doc_id'] for c in ask(b, 'What material is the artifact made of?')['citations']} == {other}
    staff.delete(f'/api/folders/{a}/documents/{first}').raise_for_status()
    assert 'not available' in ask(a, 'What material is the artifact made of?')['answer']
    print('PASS real multi-document citations, shared PDF, isolation, refusal and deletion')
finally:
    for ident in created:
        path = '/api/folders/' + ident
        for row in staff.get(path + '/documents').raise_for_status().json()['items']:
            staff.delete(path + '/documents/' + row['doc_id']).raise_for_status()
        staff.delete(path).raise_for_status()
    staff.post('/api/auth/logout').raise_for_status()
    staff.close()
    guest.close()
