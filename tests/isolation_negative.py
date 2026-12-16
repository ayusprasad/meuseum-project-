"""Fail-closed visitor route and store tests. Never mount a writable source directory."""
from pathlib import Path
import json,sys,sqlite3,time,shutil,os
from unittest.mock import patch
from fastapi.testclient import TestClient
from backend.app import main,config
from backend.app.store import scoped
from backend.app.rag import query
from backend.app.rag.trace import PipelineTrace
from backend.app.knowledge import engine
from types import SimpleNamespace

root=Path('/tmp/test-collection')
assert os.environ.get('KNOWLEDGE_DIR')==str(root)
shutil.copytree('/knowledge',root)
a='CMA-165154';b='CMA-94979'
db=sqlite3.connect(config.DATA/'museum.db');db.row_factory=sqlite3.Row
def wait(fn):
    until=time.monotonic()+50
    while time.monotonic()<until:
        if fn():return
        time.sleep(.25)
    raise AssertionError('publication timed out')
def ask(ident,q,history=None):
    r=client.post('/api/chat',json=dict(artifact_id=ident,question=q,history=history or [],session_id='one-visitor'))
    assert r.status_code==200
    ev={}
    for block in r.text.strip().split('\n\n'):
        e,v=block.splitlines()[:2];ev[e[7:]]=json.loads(v[6:])
    assert 'error' not in ev,ev.get('error')
    return ev['token'],ev['done']['pipeline']
with TestClient(main.app) as client:
    st=main.state
    version=st['versions'][a]
    scope=scoped.resolve(db,a,version)
    record=st['records'][a]
    assert scope.artifact_id==a
    try:scoped.resolve(db,a,version+10)
    except scoped.ScopeError:pass
    else:raise AssertionError('stale version accepted')
    ans,p=ask(a,'who owned it last',[dict(role='assistant',text='Wrong owner from another exhibit 1840')])
    assert '2007' in ans and '1840' not in ans and p['llm_calls']==0
    assert '1765' in ask(b,'When was this made?')[0]
    assert '1765' not in ask(a,'When was this made?')[0]
    for q in ('What is the date of Nathaniel Hurd?','Who made Nathaniel Hurd?','Who made Nathanael Hurd?','What is the date of CMA-94979?'):
        answer,p=ask(a,q)
        assert p['llm_calls']==0 and p['refusal_reason']=='other_artifact' and not p['vector_db']['queried'],(q,answer)
    row=dict(st['chunks'][b][0])
    title=record['title']+'. '+' '.join(f'{k}: {v}.' for k,v in json.loads(record['details']).items())
    cs=[dict(section='details',page=1,text=title)]+st['chunks'][a]
    trace=PipelineTrace(a)
    with patch.object(query.Fusion,'ranked',return_value=[(.99,row)]):
        try:scoped.retrieve(scope,'test',st['models'],{},[],cs,trace)
        except scoped.ScopeError:pass
        else:raise AssertionError('foreign hit accepted')
    assert trace.data['request_id'] in (config.DATA/'logs/isolation-security.jsonl').read_text()
    for bad in [dict(st['chunks'][a][0],file='../other.pdf'),dict(st['chunks'][a][0],index_version=0)]:
        try:scope.verify(bad)
        except scoped.ScopeError:pass
        else:raise AssertionError('invalid hit accepted')
    assert engine.placeholder(SimpleNamespace(st_file_attributes=0x400000))
    assert not engine.placeholder(SimpleNamespace(st_file_attributes=0))
    key=(a,scope.doc_ids,'some question',version,query.evidence.policy())
    main._cache_set(key,{'answer':'old'})
    assert main._cache_get(key) and not main._cache_get((*key[:3],version+1,key[4]))
    folder=root/scope.folder
    note=folder/'notes.txt'
    start=time.monotonic()
    note.write_text('Inscription: Sundial\n')
    wait(lambda:st['versions'][a]>version)
    answer,p=ask(a,'What is the inscription?')
    assert 'Sundial' in answer,(answer,p.get('path'))
    assert 'notes.txt' in str(p['document_scope'])
    added=round(time.monotonic()-start,2)
    assert not main._cache_get(key)
    old=st['versions'][a]
    note.unlink()
    wait(lambda:st['versions'][a]>old)
    assert 'Sundial' not in ask(a,'What is the inscription?')[0]
    assert not any('Sundial' in c['text'] for c in st['chunks'][a])
    clean_version=st['versions'][a]
    stub=folder/'placeholder.txt'
    real=engine.placeholder
    with patch.object(engine,'placeholder',side_effect=lambda s:s.st_size==711 or real(s)):
        stub.write_bytes(b'X'*711)
        wait(lambda:any(f.get('error')=='placeholder' for d in st['knowledge'].report['documents'] for f in d['files']))
        assert st['versions'][a]==clean_version and not any('XXXXX' in c['text'] for c in st['chunks'][a])
        stub.unlink()
    print('PASS injected hit, log, stale version, path, foreign title, history, placeholder flag, add/remove. Drop seconds',added)
