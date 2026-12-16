"""Integrate the frozen base image without editing the archived source on the host."""
from pathlib import Path
import re
base=Path('/app')
def update(name,edits):
    path=base/name
    t=path.read_text()
    for old,new in edits:
        if old not in t:raise RuntimeError('Unexpected base source '+name+' '+old)
        t=t.replace(old,new)
    path.write_text(t)
update('backend/app/db/catalog.py',[
 ('from .sqlite_util import atomic_write_json','from .sqlite_util import atomic_write_json\nfrom ..store import scoped'),
 ("db.execute('SELECT page,section,text FROM chunks WHERE artifact_id=? ORDER BY rowid', (ident,))","scoped.parts(db,ident)")])
path=base/'backend/app/rag/local_models.py'
t=path.read_text().split('    def ranked(')[0]
path.write_text(t.replace('import faiss','from ..store import scoped').replace('faiss.read_index','scoped.load_index'))
(base/'backend/app/rag/roam.py').write_text('"""Cross-object search is disabled."""\n')
update('ingest/runtime.py',[
 ('from .document import page_chunks','from backend.app.store import scoped,legacy\nfrom .document import page_chunks'),
 ('import faiss','from backend.app.store import scoped'),
 ('faiss.read_index','scoped.load_index'),
 ('faiss.write_index','scoped.write'),
 ('index = faiss.IndexFlatIP(vectors.shape[1])\n                    index.add(vectors)','index = scoped.append_vectors(None,vectors)'),
 ("db.execute('SELECT a.id,c.text FROM chunks c JOIN artifacts a ON a.id=c.artifact_id WHERE c.rowid=(SELECT MIN(rowid) FROM chunks WHERE artifact_id=a.id)')","legacy.first_rows(db)"),
 ('''db.execute("SELECT artifact_id,text FROM chunks WHERE section!='details' ORDER BY artifact_id,rowid")''','legacy.passages(db)'),
 ("db.executemany('INSERT INTO chunks VALUES (?,?,?,?)',","legacy.add_many(db,")])
update('ingest/vectorize.py',[
 ('import faiss','from backend.app.store import scoped'),
 ("db.execute('SELECT * FROM chunks WHERE artifact_id=? ORDER BY rowid',(r['id'],))","scoped.by_id(db,r['id'])"),
 ('index=faiss.IndexFlatIP(vectors.shape[1]);index.add(vectors)','index=scoped.append_vectors(None,vectors)'),
 ('faiss.write_index','scoped.write')])
update('ingest/__main__.py',[
 ("db.execute('DELETE FROM chunks WHERE artifact_id=?',","from backend.app.store import legacy\n        legacy.remove(db,"),
 ("db.execute('INSERT INTO chunks VALUES (?,?,?,?)',","legacy.add(db,")])
update('ingest/enrich.py',[
 ("passages=db.execute('SELECT text FROM chunks WHERE artifact_id=? ORDER BY page',(row['id'],)).fetchall()","from backend.app.store import legacy\n            passages=legacy.enrichment(db,row['id'])")])
