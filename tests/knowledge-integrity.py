"""Run in a fresh offline container, never against a live database."""
import json,shutil,sqlite3
from pathlib import Path
from fastapi.testclient import TestClient
from backend.app import main,kg,config
dbpath=config.DATA/'museum.db'
assert not dbpath.exists() and not config.MYSQL_ENABLED
shutil.copy('/opt/museum/content/museum.db',dbpath)
def check(client,ident,q,ok=False):
    r=client.post('/api/chat',json=dict(artifact_id=ident,question=q))
    assert r.status_code==200,(r.status_code,r.text[:100])
    p=next(json.loads(b.split('\n')[1][6:])['pipeline'] for b in r.text.split('\n\n') if b.startswith('event: done'))
    assert p['integrity']['passed']==ok and p['llm_calls']==0 and not p['web']['used'],q
    return p
with TestClient(main.app) as c:
    a='CMA-94979';q='when was this made'
    g=main.state['graphs'][a]
    e=next(x for x in kg.facts(g) if x['rel']=='dated_to')
    assert check(c,a,q,True)['graph']['used']
    with sqlite3.connect(dbpath) as db:
        db.execute('update edges set span_start=span_start+1 where src=? and rel=?',(a,'dated_to'))
        db.commit()
        check(c,a,q)
        db.rollback()
        db.execute('update edges set span_start=span_start-1 where src=? and rel=?',(a,'dated_to'))
        db.commit()
    old=e.copy()
    other=next(x for x in kg.facts(main.state['graphs']['CMA-142560']) if x['rel']=='dated_to')
    e.update(other)
    check(c,a,q)
    e.update(old)
    e['version']-=1
    check(c,a,q)
    e.update(old)
    with sqlite3.connect(dbpath) as db:
        db.execute("update chunks set text=text || ' altered' where artifact_id=?",(a,))
        db.commit()
        check(c,a,q)
    print('4/4 gate failures, 0 model calls including span, scope, version and hash')

