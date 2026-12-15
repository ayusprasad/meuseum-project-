"""Build immutable indexes offline. Install only over an exact match for a shipped source."""
from pathlib import Path
from contextlib import closing
import json, os, shutil, sqlite3, time, uuid
from . import digest
from .. import kg

ROOT=Path('/opt/rag-v2')
BASE=Path('/opt/museum/content')
EMBED='5c38ec7c405ec4b44b94cc5a9bb96e735b38267a'
RERANK='233902d25c440f23af6f7d6e94d2946bac0bee0a'


def check_models(data):
    hub=data/'models'/'hub'
    for prefix,revision in [('BAAI--bge-small-en-v1.5',EMBED),('cross-encoder--ms-marco-MiniLM-L-6-v2',RERANK)]:
        path=hub/('models--'+prefix)/'snapshots'/revision
        if not all((path/f).is_file() for f in ('model.safetensors','tokenizer.json','config.json')):
            raise RuntimeError('Pinned local weights missing for '+prefix)


def build():
    from . import storage
    from sentence_transformers import SentenceTransformer
    import torch
    torch.set_num_threads(4)
    started=time.monotonic()
    check_models(BASE)
    model=SentenceTransformer('BAAI/bge-small-en-v1.5',revision=EMBED,local_files_only=True,trust_remote_code=False)
    model.encode(['warm up'],normalize_embeddings=True)
    with closing(sqlite3.connect('file:/opt/museum/content/museum.db?mode=ro',uri=True)) as db:
        db.row_factory=sqlite3.Row
        manifest={}
        for row in db.execute('select * from artifacts order by id'):
            a=row['id']
            chunks=[dict(r) for r in db.execute('select * from chunks where artifact_id=? order by rowid',(a,))]
            doc=digest(row['normalized'])[:24]
            start=time.monotonic()
            path,idx,corpus=storage.stage(ROOT,doc,2,a,chunks,row,model,lambda:None,None)
            folder=ROOT/path
            assert idx.ntotal==len(chunks)+1
            sha={f:digest((folder/f).read_bytes()) for f in ('vectors.faiss','bm25.json')}
            manifest[a]=dict(doc=doc,path=path,source=row['hash'],hashes=sha,
                contents=digest(json.dumps([row['title'],row['details'],chunks],sort_keys=True)),
                seconds=round(time.monotonic()-start,4))
        (ROOT/'manifest.json').write_text(json.dumps(dict(version=2,embed=EMBED,records=manifest,
            seconds=round(time.monotonic()-started,3))))
        print('Reindexed',len(manifest),'objects in',round(time.monotonic()-started,3),'s')


def activate(db,data):
    """No service is ready yet. Copy new immutable bytes first, then switch all pointers together."""
    from . import storage
    active=os.getenv('RAG_SEED_V2','true').lower() in ('true','1')
    manifest=json.loads((ROOT/'manifest.json').read_text())
    if manifest['version']!=2 or manifest['embed']!=EMBED:raise RuntimeError('Wrong seed revision')
    todo={}
    for a,v,sig,old in db.execute('select artifact_id,version,signature,vector_path from knowledge_state'):
        row=manifest['records'].get(a)
        if not row or sig!=row['source']:continue
        seed='index/'+row['doc']+'/seed-'+digest(json.dumps(row['hashes']))[:20]
        if old and old!=seed:continue  # Never overwrite a watched edit or a curator upload.
        path=seed if active else ''
        if path==old:continue
        title,details=db.execute('select title,details from artifacts where id=?',(a,)).fetchone()
        chunks=[dict(artifact_id=a,page=p,section=h,text=t) for p,h,t in db.execute(
            'select page,section,text from chunks where artifact_id=? order by rowid',(a,))]
        if digest(json.dumps([title,details,chunks],sort_keys=True))!=row['contents']:
            raise ValueError('Seed differs from current catalogue '+a)
        if active:
            destination=data/path
            if not destination.exists():
                destination.parent.mkdir(parents=True,exist_ok=True)
                tmp=destination.with_name('.stage-'+uuid.uuid4().hex)
                shutil.copytree(ROOT/row['path'],tmp)
                tmp.rename(destination)
            if not all(digest((destination/name).read_bytes())==sha for name,sha in row['hashes'].items()):
                raise ValueError('Seed vector integrity mismatch '+a)
        todo[a]=(v+1,path)
    if not todo:return 0
    db.execute('attach database ? as replacement',(str(storage.SEED),))
    try:
        with db:
            db.execute('begin immediate')
            for a,(v,path) in todo.items():
                if db.execute('update knowledge_state set version=?,vector_path=? where artifact_id=? and version=?',
                              (v,path,a,v-1)).rowcount!=1:raise RuntimeError('Concurrent edit')
                db.execute('update knowledge_registry set index_version=? where artifact_id=?',(v,a))
                # Both versions use identical normalized catalogue chunks. The build regenerated this graph.
                kg.clear(db,a)
                db.execute('insert into main.nodes select * from replacement.nodes where artifact_id=?',(a,))
                db.execute('insert into main.aliases select t.* from replacement.aliases t join replacement.nodes n on n.id=t.node_id where n.artifact_id=?',(a,))
                db.execute('insert into main.edges select * from replacement.edges where artifact_id=?',(a,))
                db.execute('update edges set index_version=? where artifact_id=?',(v,a))
            graphs=kg.load(db,todo)
            if set(graphs)!=set(todo):raise ValueError('Incomplete graph activation')
            for a,g in graphs.items():
                if not kg.verify(db,a,todo[a][0],kg.facts(g)):raise ValueError('Invalid replacement evidence '+a)
    finally:
        db.execute('detach database replacement')
    return len(todo)
