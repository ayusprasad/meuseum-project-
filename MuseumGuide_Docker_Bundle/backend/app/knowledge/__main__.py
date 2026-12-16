import json, sys
from .. import config
from ..db.sqlite_util import connect_db
cmd=sys.argv[1]
db=connect_db(config.DATA/'museum.db')
if cmd in ('ingest','rebuild','watch'):
    with db:db.execute('update knowledge_control set request=?',('rebuild' if cmd=='rebuild' else 'rescan',))
    print('Queued on the running watcher')
elif cmd=='verify':
    from .. import kg
    from ..store import scoped
    for a,g in kg.load(db).items():
        assert kg.verify(db,a,g.graph['version'],kg.facts(g)),a
    from .seed_v2 import check_models
    check_models(config.DATA)
    n,lo,hi=db.execute("select count(*),min(version),max(version) from knowledge_state").fetchone()
    chunks=scoped.count(db)
    assert n and chunks and lo>=1
    assert not scoped.missing(db)
    assert not scoped.unmapped(db)
    for ident,version,path in db.execute('select artifact_id,version,vector_path from knowledge_state'):
        scope=scoped.resolve(db,ident,version)
        vector=config.DATA/path/'vectors.faiss' if path else config.DATA/'vectors'/(ident+'.faiss')
        corpus=config.DATA/path/'bm25.json' if path else config.DATA/'vectors'/(ident+'.bm25.json')
        assert scoped.load_index(vector).ntotal==len(scope.hashes),ident
        assert json.loads(corpus.read_text())['hashes']==[h for _,_,h in scope.hashes],ident
    print(f'Graph evidence and model files verified. {n} records, {chunks} chunks, index_version {lo} to {hi}')
else:
    print((config.DATA/'logs'/'knowledge.json').read_text())

