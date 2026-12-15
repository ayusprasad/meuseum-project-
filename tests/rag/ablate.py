"""Cumulative calibration attribution. Reuse answers, replay deterministic routing only."""
from analysis import *
import os,sqlite3
from backend.app import kg
from backend.app.rag import query
from backend.app.knowledge import storage
path='/state/museum.db'
db=sqlite3.connect(path);db.row_factory=sqlite3.Row
versions=storage.initialize(db)
graphs=kg.load(db)
base=index('base-cal');final=index('v2-cal')
arms=[[],[],[]];ids=defaultdict(list)
for i,x in index('cal').items():
    a=x['artifact'];q=x['question'];g=graphs[a]
    title=db.execute('select title from artifacts where id=?',(a,)).fetchone()[0]
    def direct(flag):
        os.environ['RAG_FIELD_ALIASES']=flag
        return query.understand(q,g,title)[2]
    old=direct('false');new=direct('true')
    cs=[dict(r) for r in db.execute('select * from chunks where artifact_id=? order by rowid',(a,))]
    quote=query.evidence.section_quote(path,a,versions[a],cs,g,q)
    b,e=base[i],final[i]
    if quote:assert quote['answer']==e['answer']
    group='quotes' if quote else 'aliases' if new and not old else 'other'
    if e['ok']!=b['ok']:ids[group].append(i)
    for arm,val in zip(arms,[b['ok'],e['ok'] if new and not old and not quote else b['ok'],e['ok'] if quote or new and not old else b['ok']]):arm.append(val)
assert not ids['other'],ids
results=dict(correct=list(map(sum,arms)),intervals=[boot(a,b) for a,b in zip(arms,arms[1:])],changed=ids)
print(results['correct'],results['intervals'])
for rows in [[e for e in final.values() if e['score']!=None]]+[[e for e in read('thresholds') if e['high']==h] for h in [.004,.00001]]:
    print(len(rows),sum(e['ok'] for e in rows),sum(e['refused'] for e in rows),sum(bool(e['unsupported']) for e in rows),sum(e['calls'] for e in rows))
save('attribution.json',results)
