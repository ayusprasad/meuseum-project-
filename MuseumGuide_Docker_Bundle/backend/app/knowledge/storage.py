"""SQLite is the publication pointer for immutable staged vectors and evidence."""
import json, os, sqlite3, shutil, base64, uuid
from pathlib import Path
from collections import defaultdict
from . import schema, normalize, digest
from ..rag.spans import materialize_spans
from ..rag.retrieve import terms
from ..db.sqlite_util import connect_db
from .. import kg

SEED=Path('/opt/knowledge-seed.db')

def build_seed():
    # Build from the already verified catalogue in the supplied Docker image.
    base=sqlite3.connect('file:/opt/museum/content/museum.db?mode=ro',uri=True)
    base.row_factory=sqlite3.Row
    db=sqlite3.connect(SEED)
    schema(db);kg.schema(db)
    db.execute('create table seed_info(version integer)')
    db.execute('insert into seed_info values(1)')
    entries=json.loads(Path('/app/knowledge-manifest.json').read_text())
    for seq,item in enumerate(sorted(entries,key=lambda x:x['artifact']),1):
        key=item['artifact']
        row=dict(base.execute('select * from artifacts where id=?',(key,)).fetchone())
        if item['sha256']!=row['hash']:raise ValueError('catalogue hash mismatch '+key)
        doc=digest(row['normalized'])[:24]
        chunks=[dict(c) for c in base.execute('select * from chunks where artifact_id=? order by rowid',(key,))]
        fields=json.loads(row['details'])
        db.execute('insert into knowledge_registry values(?,?,?,?,?,1,0)',(row['normalized'],key,fields.get('Accession number',key),doc,seq))
        raw={'title':row['title'],'details':fields,'payload':row['payload'],'chunks':chunks}
        db.execute('insert into knowledge_files values(?,?,?,?,?)',(item['path'],item['sha256'],doc,json.dumps(raw),''))
        db.execute('insert into knowledge_state values(?,?,?,?,?)',(key,1,item['path'].split('/')[0],item['sha256'],''))
        kg.store(db,key,doc,1,kg.extract(key,row['title'],fields,chunks,[]))
    db.commit()
    db.close()

def initialize(db):
    schema(db);kg.schema(db)
    if not db.execute("select 1 from knowledge_control where id=1").fetchone():
        db.execute("attach database ? as seed",(str(SEED),))
        if db.execute('select version from seed.seed_info').fetchone()[0]!=1:raise RuntimeError('invalid knowledge seed')
        with db:
            for table in ('knowledge_registry','knowledge_files','knowledge_state','nodes','aliases','edges'):
                db.execute(f'insert into main.{table} select * from seed.{table}')
            db.execute("insert into knowledge_control values(1,'')")
        db.execute('detach database seed')
    if Path('/opt/rag-v2/manifest.json').is_file():
        from .seed_v2 import activate
        activate(db,Path(db.execute('pragma database_list').fetchone()[2]).parent)
    # Do not recompute summaries or facts for unchanged records after startup.
    versions={}
    for row in db.execute('select artifact_id,version from knowledge_state'):
        versions[row[0]]=row[1]
    return versions

def read_graphs(db):
    return kg.load(db)

def restore_indexes(db,models,data):
    import faiss
    for ident,path in db.execute("select artifact_id,vector_path from knowledge_state where vector_path<>''"):
        root=data/path
        models.indexes[ident]=faiss.read_index(str(root/'vectors.faiss'))
        models.corpora[ident]=json.loads((root/'bm25.json').read_text())
        models.manifest[ident]={'hash':'managed'}

def stage(data,doc,version,ident,chunks,record,embed,idle,thumb):
    import faiss
    parent=data/'index'/doc
    parent.mkdir(exist_ok=True,parents=True)
    token=f'{version}-{uuid.uuid4().hex[:12]}'
    tmp=parent/('.stage-'+token)
    tmp.mkdir()
    texts=[record['title']+'. '+' '.join(f'{k}: {v}.' for k,v in json.loads(record['details']).items())]+[c['text'] for c in chunks]
    index=None
    for offset in range(0,len(texts),3):
        idle()
        vectors=embed.encode(texts[offset:offset+3],normalize_embeddings=True,show_progress_bar=False).astype('float32')
        if index is None:index=faiss.IndexFlatIP(vectors.shape[1])
        index.add(vectors)
    corpus={'tokens':[terms(t) for t in texts],'hashes':[digest(t) for t in texts]}
    faiss.write_index(index,str(tmp/'vectors.faiss'))
    (tmp/'bm25.json').write_text(json.dumps(corpus))
    if thumb:
        from PIL import Image
        from io import BytesIO
        im=Image.open(BytesIO(base64.b64decode(thumb)))
        im.thumbnail((1100,1100));im.save(tmp/'image.webp','WEBP')
    tmp.rename(parent/token)
    return str((parent/token).relative_to(data)),index,corpus

def publish(db,changes,removed,files,previous):
    # Commit all affected records, versions, chunks, graph edges and paths together.
    db.execute('begin immediate')
    try:
        for p in previous.keys()-files.keys():db.execute('delete from knowledge_files where path=?',(p,))
        for p,x in files.items():
            if previous.get(p) is x:continue
            db.execute('insert or replace into knowledge_files values(?,?,?,?,?)',
                       (p,x['sha'],x['doc'],json.dumps(x['raw']),x['stamp']))
        for ident in sorted(set(removed)|changes.keys()):
            db.execute('delete from chunks where artifact_id=?',(ident,))
            db.execute('delete from evidence_spans where artifact_id=?',(ident,))
            kg.clear(db,ident)
            if ident in removed:
                db.execute("update artifacts set publication='retired' where id=?",(ident,))
                db.execute('update knowledge_registry set retired=1,index_version=index_version+1 where artifact_id=?',(ident,))
                db.execute('delete from knowledge_state where artifact_id=?',(ident,))
                continue
            x=changes[ident];r=x['record']
            db.execute('''insert into knowledge_registry values (?,?,?,?,?,?,0)
                        on conflict(normalized) do update set doc_id=excluded.doc_id,index_version=excluded.index_version,retired=0''',
                       (r['normalized'],ident,x['number'],x['doc'],x['seq'],x['version']))
            columns=['id','pdf','hash','payload','normalized','title','details','summary','questions','confidence','issue','source','publication','ingest_status']
            db.execute('insert into artifacts ('+','.join(columns)+') values ('+','.join('?' for k in columns)+
                       ') on conflict(id) do update set '+','.join(k+'=excluded.'+k for k in columns[1:]),[r[k] for k in columns])
            db.executemany('insert into chunks values(:artifact_id,:page,:section,:text)',x['chunks'])
            x['spans']=materialize_spans(db,{ident:x['chunks']},commit=False)
            kg.store(db,ident,x['doc'],x['version'],x['facts'])
            db.execute('insert or replace into knowledge_state values(?,?,?,?,?)',(ident,x['version'],x['folder'],x['signature'],x['path']))
        db.commit()
    except Exception:
        db.rollback()
        raise

