"""Run only on the disposable copy used by the offline evaluation."""
from analysis import *
import sqlite3
from backend.app import kg,config
from backend.app.dashboard_semantics import load_artifact_facts
from backend.app.knowledge import storage,seed_v2
from backend.app.rag import query
from backend.app.rag.query import evidence
from types import SimpleNamespace
path=config.DATA/'museum.db'
db=sqlite3.connect(path);db.row_factory=sqlite3.Row
assert not db.execute("select 1 from sqlite_master where name='knowledge_state'").fetchone()
def snapshot():
    return (list(map(tuple,db.execute('select id,details from artifacts order by id'))),load_artifact_facts(config.DATA)[0])
original=snapshot()
m=json.loads((seed_v2.ROOT/'manifest.json').read_text())
seed_v2.check_models(config.DATA)
summary=dict(build=m['seconds'],single=next(iter(m['records'].values()))['seconds'],median=quant([v['seconds'] for v in m['records'].values()],.5))
def stage(flag,v,key):
    os.environ['RAG_SEED_V2']=flag
    start=time.monotonic()
    versions=storage.initialize(db)
    summary[key]=round(time.monotonic()-start,4)
    assert len(versions)==200 and set(versions.values())=={v}
    assert db.execute("select count(*) from knowledge_state where vector_path<>''").fetchone()[0]==(200 if flag=='true' else 0)
    assert original==snapshot()
    return versions
stage('false',1,'initial')
stage('true',2,'install')
stage('true',2,'repeat')
stage('false',3,'rollback')
stage('true',4,'reapply')
graphs=kg.load(db)
summary['edges']=db.execute('select count(*) from edges').fetchone()[0]
summary['chunks']=db.execute('select count(*) from chunks').fetchone()[0]
for a,g in graphs.items():assert kg.verify(db,a,4,kg.facts(g))
assert len(graphs)==200
cases=index('cal')
changed=json.loads((OUT/'attribution.json').read_text())['changed']
for group,ids in changed.items():
    for i in ids:
        x=cases[i];a=x['artifact'];q=x['question'];g=graphs[a]
        cs=[dict(c) for c in db.execute('select * from chunks where artifact_id=? order by rowid',(a,))]
        if group=='quotes':
            quote=evidence.section_quote(path,a,4,cs,g,q)
            assert quote and credit(x['gold'],quote['answer'])==1,i
            assert evidence.section_quote(path,a,3,cs,g,q) is False
            assert evidence.section_quote(path,a,4,cs+[cs[0]],g,q) is False
        else:
            t=db.execute('select title from artifacts where id=?',(a,)).fetchone()[0]
            _,facts,direct=query.understand(q,g,t)
            assert direct and kg.verify(db,a,4,facts) and credit(x['gold'],' '.join(f['statement'] for f in facts))==1,i
summary['regressions']=sum(map(len,changed.values()))
assert evidence.field_question('When was 0000.999 made?',g)=='When was 0000.999 made?'
assert not evidence.quote_request('What was the first exhibition on Mars?')
show_id='CMA-130708'
show_chunks=[dict(c) for c in db.execute('select * from chunks where artifact_id=? order by rowid',(show_id,))]
def show(q):return evidence.section_quote(path,show_id,4,show_chunks,graphs[show_id],q)
excerpt=show('What 1962 Nelson-Atkins exhibition included this plaque?')
assert excerpt and 'The Imagination of Primitive Man' in excerpt['answer'] and '1954' not in excerpt['answer']
assert not show('Which 1962 Chicago exhibition featured this plaque?')
assert not show('Which 1954 Nelson-Atkins exhibition featured this plaque?')
class Stub:
    ntotal=6
    def encode(self,s,**kw):
        assert all(q.startswith('Represent this sentence for searching relevant passages: ') for q in s) and kw['normalize_embeddings']
        return np.ones((len(s),4))
    def search(self,v,n):
        assert n==6
        return np.ones((len(v),n)),np.tile(np.arange(n),(len(v),1))
    def predict(self,pairs):
        assert len(pairs)==3
        return [.1,.08,.06]
s=Stub()
models=SimpleNamespace(embed=s,reranker=s,corpora={},indexes={a:s},rerank_top_n=3)
cs=[dict(artifact_id=a,section='catalogue',page=1,text=str(i)+' '+('Conservation' if i==1 else 'record')) for i in range(6)]
rank=query.Fusion(models,dict(intent='conservation',variants=['record']),[]).ranked(a,'conservation',cs)
assert len(rank)==3 and rank[0][1]==cs[1]
print(summary)
save('reindex.json',summary)
