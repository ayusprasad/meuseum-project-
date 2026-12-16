"""Private SQLite catalogue and FAISS boundary. Each index is one tenant."""
from dataclasses import dataclass
from pathlib import PurePosixPath
import json,logging,hashlib,os,time
from contextlib import closing
from ..db.sqlite_util import connect_db

log=logging.getLogger('museum.scope')
class ScopeError(ValueError):pass

def all_rows(db):
    return db.execute('select * from chunks order by rowid').fetchall()

def by_id(db,a):
    return db.execute('select * from chunks where artifact_id=? order by rowid',(a,)).fetchall()

def parts(db,a):
    return db.execute('select page,section,text from chunks where artifact_id=? order by rowid',(a,)).fetchall()

def first(db,a,page):
    return db.execute('select text from chunks where artifact_id=? and page=? order by rowid limit 1',(a,page)).fetchone()

def dashboard(db):
    return db.execute('select artifact_id,page,text from chunks order by artifact_id,page').fetchall()

def count(db):
    return db.execute('select count(*) from chunks').fetchone()[0]

def missing(db):
    return db.execute('select 1 from knowledge_state s left join chunks c on c.artifact_id=s.artifact_id where c.artifact_id is null limit 1').fetchone()

def unmapped(db):
    return {a for a, in db.execute("""select distinct c.artifact_id from chunks c left join artifact_pages p
      on c.artifact_id=p.artifact_id and c.page=p.page where p.page is null or c.section='shared'""")}

def clear(db,a):
    db.execute('delete from artifact_pages where artifact_id=?',(a,))
    db.execute('delete from chunks where artifact_id=?',(a,))

def put(db,a,x):
    db.executemany('insert into chunks values(:artifact_id,:page,:section,:text)',x['chunks'])
    for page,(name,original,sha) in x['pages'].items():
        db.execute('insert into artifact_pages values(?,?,?,?,?)',(a,page,x['folder']+'/'+name,original,sha))

def init(db):
    db.execute("""create table if not exists artifact_pages(
       artifact_id text,page integer,path text,source_page integer,sha text,primary key(artifact_id,page))""")
    # Never assign a legacy note to the primary file. The watcher must reconcile it.
    with db:
        db.execute("""insert or ignore into artifact_pages
            select c.artifact_id,c.page,s.folder||'/'||a.pdf,c.page,a.hash from chunks c
            join knowledge_state s on c.artifact_id=s.artifact_id join artifacts a on a.id=c.artifact_id
            where c.section='catalogue'""")

def load_index(path):
    import faiss
    return faiss.read_index(str(path))

def append_vectors(index,vectors):
    import faiss
    if index is None:index=faiss.IndexFlatIP(vectors.shape[1])
    index.add(vectors)
    return index

def write(index,path):
    import faiss
    faiss.write_index(index,str(path))

def search(index,vec,n):
    return index.search(vec,n)

@dataclass(frozen=True)
class ArtifactScope:
    artifact_id:str
    doc_ids:tuple
    index_version:int
    folder:str
    pages:tuple
    hashes:tuple
    root_id:str
    primary:str
    title:str
    details:str
    normalized:str
    source_hash:str

    def source(self,page):
        for n,path,original,sha in self.pages:
            if n==page and PurePosixPath(path).parts==(self.folder,PurePosixPath(path).name) and '\\' not in path and self.folder not in ('.','..') and not path.startswith('/'):
                return dict(file=PurePosixPath(path).name,path=path,page=original,doc_id=doc_id(path,sha))
        raise ScopeError('unmapped page')

    def verify(self,c):
        if c.get('artifact_id')!=self.artifact_id or c.get('section') not in ('catalogue','note','details'):
            raise ScopeError('foreign hit')
        source=self.source(c['page'])
        if c.get('file',source['path'])!=source['path'] or c.get('doc_id',source['doc_id'])!=source['doc_id']:
            raise ScopeError('foreign file')
        if c.get('index_version',self.index_version)!=self.index_version:
            raise ScopeError('stale index')
        if c.get('kind')!='span' and fingerprint(c) not in self.hashes:
            raise ScopeError('unknown parent')
        return source

def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()

def doc_id(path,sha):
    return digest(path+'\0'+sha)[:24]

def fingerprint(c):
    return (c['page'],c['section'],digest(c['text']))

def resolve(db,a,version):
    row=db.execute("""select s.folder,r.doc_id,a.pdf,a.title,a.details,a.normalized,a.hash
        from knowledge_state s join knowledge_registry r using(artifact_id)
        join artifacts a on a.id=s.artifact_id and a.normalized=r.normalized
        where s.artifact_id=? and r.retired=0 and s.version=? and r.index_version=?
        and a.publication='published' and a.deleted_at is null""",(a,version,version)).fetchone()
    if row:
        folder,key,pdf,title,details,normalized,sha=row
        pages=tuple(tuple(r) for r in db.execute("""select p.page,p.path,p.source_page,p.sha
            from artifact_pages p join knowledge_files f on f.path=p.path and f.sha=p.sha
            where p.artifact_id=? order by p.page""",(a,)))
    elif version==0 and a.startswith('UPL-'):
        row=db.execute("select pdf,title,details,normalized,hash from artifacts where id=? and publication='published' and deleted_at is null",(a,)).fetchone()
        if not row:raise ScopeError('unpublished upload')
        pdf,title,details,normalized,sha=row
        folder=key=a
        pages=tuple((p,a+'/'+pdf,p,sha) for p in sorted({p for p,_,_ in parts(db,a)}))
    else:
        raise ScopeError('unregistered or stale')
    if not pages or pages[0][1]!=folder+'/'+pdf or pages[0][3]!=sha:raise ScopeError('primary file mismatch')
    docs=tuple(sorted({doc_id(path,h) for _,path,_,h in pages}))
    prefix=title+'. '+' '.join(f'{k}: {v}.' for k,v in json.loads(details).items())
    hashes=((1,'details',digest(prefix)),)+tuple((p,s,digest(t)) for p,s,t in parts(db,a))
    scope=ArtifactScope(a,docs,version,folder,pages,hashes,key,pdf,title,details,normalized,sha)
    for page,section,_ in hashes:
        source=scope.source(page)
        if section not in ('details','catalogue','note') or (section!='note')!=(source['file']==pdf):
            raise ScopeError('invalid attribution')
    return scope

def record_event(request_id,ident,kind):
    from .. import config
    log.warning('isolation event=%s request_id=%s artifact_id=%s',kind,request_id,ident)
    try:
        path=config.DATA/'logs'/'isolation-security.jsonl'
        path.parent.mkdir(exist_ok=True,parents=True)
        with path.open('a') as f:f.write(json.dumps(dict(at=time.time(),request_id=request_id,artifact_id=ident,event=kind))+'\n')
    except OSError:log.warning('Could not persist isolation event')

def bind(path,state,a,version):
    with closing(connect_db(path,readonly=True)) as db:
        db.execute('begin')
        s=resolve(db,a,version)
    r=state['records'][a];g=state['graphs'].get(a)
    if (r['id'],r['pdf'],r['hash'],r['title'],r['details'],r['normalized'])!=(a,s.primary,s.source_hash,s.title,s.details,s.normalized):
        raise ScopeError('record mismatch')
    if state['index'].get(s.normalized)!=a:raise ScopeError('QR mismatch')
    if version and (g is None or (g.graph.get('artifact'),g.graph.get('doc'),g.graph.get('version'))!=(a,s.root_id,version)):
        raise ScopeError('graph mismatch')
    cs=state['chunks'].get(a,[])
    if tuple(map(fingerprint,cs))!=s.hashes[1:]:raise ScopeError('stale parents')
    for c in cs:s.verify(c)
    return s

def verify_facts(scope,facts):
    for f in facts:
        if (f['artifact_id'],f['doc'],f['version'])!=(scope.artifact_id,scope.root_id,scope.index_version):
            raise ScopeError('foreign fact')
        scope.source(f['page'])

def retrieve(scope,query,models,info,facts,chunks,trace):
    """No global fallback. Select one physical partition before either retrieval pass."""
    from ..rag.query import Fusion
    from ..rag.crag import plan
    from types import SimpleNamespace
    a=scope.artifact_id
    try:
        verify_facts(scope,facts)
        parents=[dict(chunks[0],artifact_id=a)]+chunks[1:]
        if tuple(map(fingerprint,parents))!=scope.hashes:raise ScopeError('stale corpus')
        for c in parents:scope.verify(c)
        ranking=None
        if models is not None:
            index=models.indexes.get(a);corpus=models.corpora.get(a)
            if index is None or index.ntotal!=len(parents) or not corpus or corpus.get('hashes')!=[h for _,_,h in scope.hashes]:
                raise ScopeError('index mismatch')
            m=SimpleNamespace(indexes={a:index},corpora={a:corpus},embed=models.embed,reranker=models.reranker,rerank_top_n=models.rerank_top_n)
            if hasattr(models,'intent_vectors'):m.intent_vectors=models.intent_vectors
            ranking=Fusion(m,info,facts)
        result=plan(query,parents,ranking,a,trace)
        for _,c in result['ranked']:scope.verify(c)
        return result
    except (ScopeError,IndexError,KeyError) as exc:
        record_event(trace.data['request_id'],a,'retrieval_rejected')
        raise ScopeError('invalid scoped retrieval') from exc
