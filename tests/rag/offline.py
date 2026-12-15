"""Run without network or Ollama. Use the actual ranker and capture reusable per-scope rankings."""
from common import *
import numpy as np,sqlite3
from backend.app import config,kg
from backend.app.knowledge import storage
from backend.app.rag import query
from backend.app.rag.local_models import LocalModels
from backend.app.rag.spans import materialize_spans
from backend.app.rag.trace import PipelineTrace
from backend.app.rag.context import select_verified_context,is_broad,token_count
from backend.app.rag.integrity import chunk_reference
from backend.app.rag.crag import plan
assert not config.LLM_BASE_URL
version=sys.argv[1]
db=sqlite3.connect('/state/museum.db');db.row_factory=sqlite3.Row
versions=storage.initialize(db)
graphs=kg.load(db)
docs={a:dict(title=n,details=json.loads(d)) for a,n,d in db.execute('select id,title,details from artifacts')}
chunks=defaultdict(list)
for c in db.execute('select * from chunks order by rowid'):chunks[c['artifact_id']].append(dict(c))
spans=materialize_spans(db,chunks)
for a,r in docs.items():
    chunks[a].insert(0,dict(section='details',page=1,text=r['title']+'. '+' '.join(f'{k}: {v}.' for k,v in r['details'].items())))
m=LocalModels(config.DATA)
storage.restore_indexes(db,m,config.DATA)
query.prepare(m)
pages={r['artifact']:r['pages'] for r in read('pages')}
if not (OUT/'parents.json').exists():(OUT/'parents.json').write_text(json.dumps(chunks,ensure_ascii=False))
class Cached:
    def __init__(self,model):
        self.model=model;self.v={};self.embed_ms=[]
    def encode(self,queries,**kw):
        missing=list(dict.fromkeys(s for s in queries if s not in self.v))
        if missing:
            t=time.perf_counter()
            self.v.update(zip(missing,self.model.encode(missing,**kw)))
            self.embed_ms.append(1000*(time.perf_counter()-t))
        return np.array([self.v[s] for s in queries])
m.embed=Cached(m.embed)
for split in sys.argv[2:]:
    key=version+'-rank-'+split
    done={r['id'] for r in read(key)}
    for j,x in enumerate(read(split)):
        if x['id'] in done or not x['spans']:continue
        a=x['artifact'];q=x['question'];cs=chunks[a]
        trace=PipelineTrace(a)
        start=time.perf_counter()
        info,facts,direct=query.understand(q,graphs[a],docs[a]['title'])
        assert not facts or kg.verify(db,a,versions[a],facts)
        result=plan(q,cs,query.Fusion(m,info,facts),a,trace)
        ordered=[cs.index(c) for _,c in result['ranked']]
        budget=config.BROAD_CONTEXT_BUDGET if is_broad(q) else config.CONTEXT_BUDGET
        block=('Verified facts:\n'+'\n'.join(f"[page {z['page']}] {z['statement']}" for z in facts)+'\n') if facts else ''
        context,_,refs=select_verified_context(a,q,result['ranked'],max(0,budget-token_count(block)),trace,spans)
        elapsed=(time.perf_counter()-start)*1000
        labels=[hits(x,c,pages) for c in cs]
        # Capture independent features for offline sweeps only. Never pass labels to retrieval.
        features={}
        if split=='cal' and version=='base':
            variants=[q]+info['variants']
            vec=m.embed.encode(['Represent this sentence for searching relevant passages: '+s for s in variants],normalize_embeddings=True).astype('float32')
            ds,idx=m.indexes[a].search(vec,len(cs))
            allscores=[None]*len(cs)
            for i,(v,c) in zip(ordered,result['ranked']):allscores[i]=v
            missing=[i for i,v in enumerate(allscores) if v==None]
            if missing:
                for i,s in zip(missing,m.reranker.predict([(q,cs[i]['text']) for i in missing])):
                    allscores[i]=1/(1+math.exp(-float(s)))
            boosts=[i for i,c in enumerate(cs) if i and any(f['chunk_id']==chunk_reference(a,c)['id'] for f in facts)]
            features=dict(queries=variants,dense=idx.tolist(),boosts=boosts,logits=allscores,
                          embed_ms=m.embed.embed_ms[-1] if m.embed.embed_ms else None)
        append(key,dict(id=x['id'],order=ordered,labels=labels,ms=round(elapsed,3),raw_context=credit(x['gold'],context),
             context=credit(x['gold'],block+context),score=result['score'],**metrics(x,ordered,labels),**features))
        if not j%50:print(j,flush=True)
