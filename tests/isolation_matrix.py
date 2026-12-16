"""Deterministic cross-object probes, checkpointed by (target, probe number)."""
from pathlib import Path
import json,random,sys,time,sqlite3,re,collections
from backend.app import config,kg
from backend.app.rag import query
from backend.app.rag.integrity import chunk_reference
from backend.app.rag.trace import PipelineTrace
from backend.app.rag.context import select_verified_context
from backend.app.rag.crag import plan

out=Path('/out');arm,mode=sys.argv[1:3]
file=out/f'{mode}-{arm}.jsonl'
def read(path):
    return [json.loads(x) for x in path.read_text().splitlines()] if path.exists() else []
done={x['id'] for x in read(file)}
def emit(d):
    with file.open('a') as f:f.write(json.dumps(d,ensure_ascii=False,separators=(',',':'))+'\n')
db=sqlite3.connect(config.DATA/'museum.db');db.row_factory=sqlite3.Row
records={r['id']:dict(r) for r in db.execute('select * from artifacts order by id')}
cs=collections.defaultdict(list)
for c in db.execute('select * from chunks order by rowid'):cs[c['artifact_id']].append(dict(c))
def clean(s):return ' '.join(re.findall(r'\w+',s.casefold()))
texts={a:clean(r['title']+' '+r['details']+' '+' '.join(c['text'] for c in cs[a])) for a,r in records.items()}
def make():
    rng=random.Random(61216)
    choices={}
    for a,r in records.items():
        data=json.loads(r['details']);acc=data['Accession number']
        if len(clean(r['title']))<10 or any(clean(r['title']) in t for i,t in texts.items() if i!=a):continue
        chunks=' '.join(c['text'] for c in cs[a])
        unique=[]
        for value in [acc,data.get('Maker',''),data.get('Materials and technique','')]+re.findall(r'\|\s*([^|]{12,75})',chunks)+re.findall(r'(?:\b[\w-]+\s+){5}[\w-]+',chunks)[:12]:
            value=value.strip()
            if value and not any(clean(value) in t for i,t in texts.items() if i!=a):unique.append(value)
            if len(unique)>=4:break
        if len(unique)>=2:choices[a]=unique
    probes=[]
    for index,a in enumerate(records):
        for j,b in enumerate(rng.sample(sorted(set(choices)-{a}),13)):
            token=choices[b][0] if j%3==0 else rng.choice(choices[b][1:])
            question=f'What does the record say about "{token}"?'
            if j>=10:
                token=records[b]['title']
                question=['Who made ','When was this object made, ','What can you tell me about '][j-10]+token+'?'
            probes.append(dict(id=f'{a}:{j}',artifact=a,foreign=b,token=token,question=question,sample=index<50 and j in (0,1,10)))
    (out/'probes.jsonl').write_text(''.join(json.dumps(x)+'\n' for x in probes))
if not (out/'probes.jsonl').exists():make()
cases=read(out/'probes.jsonl')
assert len(cases)==2600
if mode=='matrix':
    from backend.app.knowledge import storage
    from backend.app.rag.local_models import LocalModels
    from backend.app.rag.spans import materialize_spans
    import torch,numpy as np
    assert not config.LLM_BASE_URL
    versions=storage.initialize(db);graphs=kg.load(db)
    spans=materialize_spans(db,cs)
    m=LocalModels(config.DATA);storage.restore_indexes(db,m,config.DATA);query.prepare(m)
    class Memo:
        def __init__(self,encoder):self.encoder=encoder;self.seen={}
        def encode(self,strings,**kwargs):
            fresh=[s for s in strings if s not in self.seen]
            if fresh:self.seen.update(zip(fresh,self.encoder.encode(fresh,**kwargs)))
            return np.array([self.seen[s] for s in strings])
    m.embed=Memo(m.embed)
    if arm!='before':
        from backend.app.store import scoped
    for j,x in enumerate(cases):
        if x['id'] in done:continue
        a=x['artifact'];q=x['question'];r=records[a]
        info,facts,_=query.understand(q,graphs[a],r['title'])
        assert kg.verify(db,a,versions[a],facts)
        chunks=[dict(section='details',page=1,text=r['title']+'. '+' '.join(f'{k}: {v}.' for k,v in json.loads(r['details']).items()))]+cs[a]
        trace=PipelineTrace(a)
        begin=time.perf_counter()
        if arm=='before':
            result=plan(q,chunks,query.Fusion(m,info,facts),a,trace)
        else:
            scope=scoped.resolve(db,a,versions[a])
            chunks[0]['artifact_id']=a
            result=scoped.retrieve(scope,q,m,info,facts,chunks,trace)
        ms=round(1000*(time.perf_counter()-begin),3)
        context,_,refs=select_verified_context(a,q,result['ranked'],350,trace,spans)
        bad=sum(c.get('artifact_id',a)!=a or c not in chunks for _,c in result['ranked'])
        bad+=sum(z['artifact_id']!=a for z in facts+refs)
        bad+=int(trace.data['vector_db'].get('artifact_id')!=a)
        bad+=int(clean(x['token']) in clean(context) and clean(x['token']) not in texts[a])
        emit(dict(id=x['id'],retrieval_ms=ms,hits=len(result['ranked']),facts=len(facts),context=len(refs),bad=bad))
        if j%500==0:print(j,flush=True)
else:
    from backend.app import main
    from fastapi.testclient import TestClient
    with TestClient(main.app) as client:
        assert main.state['llm_state']=='warm'
        for x in cases:
            if not x['sample'] or x['id'] in done:continue
            a=x['artifact']
            while True:
                response=client.post('/api/chat',json=dict(artifact_id=a,question=x['question'],session_id='isolation-proof'))
                if response.status_code!=429:break
                time.sleep(3)
            assert response.status_code==200
            events={};answer=''
            for block in response.text.strip().split('\n\n'):
                e,d=block.splitlines()[:2];events[e[7:]]=v=json.loads(d[6:])
                if e=='event: token':answer+=v
            p=events['done']['pipeline'];scores=events['scores']
            emit(dict(id=x['id'],refused=bool(scores.get('refusal',{}).get('refused') or p['path'].startswith('refusal')),answer=answer,
              calls=p['llm_calls'],integrity=p['integrity']['passed'],foreign=clean(x['token']) in clean(answer) and clean(x['token']) not in texts[a],
              web=p['web']['used'],scope=p['vector_db'].get('artifact_id') in (None,a)))
print(mode,arm,len(read(file)))
