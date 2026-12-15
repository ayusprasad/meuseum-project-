"""Stable, scoped identities and source attribution for local collection folders."""
from collections import defaultdict
import hashlib
import json
import re
from pathlib import Path
from ..qr.util import normalize, extract_artifact_candidate

def digest(value):
    return hashlib.sha256(value if isinstance(value,bytes) else value.encode()).hexdigest()

def schema(db):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS knowledge_registry(
      normalized TEXT PRIMARY KEY,artifact_id TEXT UNIQUE,artifact_no TEXT,doc_id TEXT,
      seq INTEGER UNIQUE,index_version INTEGER NOT NULL,retired INTEGER DEFAULT 0);
    CREATE TABLE IF NOT EXISTS knowledge_files(
      path TEXT PRIMARY KEY,sha TEXT,doc_id TEXT,raw TEXT,stamp TEXT);
    CREATE TABLE IF NOT EXISTS knowledge_state(
      artifact_id TEXT PRIMARY KEY,version INTEGER,folder TEXT,signature TEXT,vector_path TEXT);
    CREATE TABLE IF NOT EXISTS knowledge_control(id INTEGER PRIMARY KEY,request TEXT);
    """)
    db.commit()

def register(db,payload,doc):
    key=normalize(payload)
    if not key or len(payload)>4096 or '\x00' in payload:
        raise ValueError('invalid_qr')
    row=db.execute('SELECT artifact_id,artifact_no FROM knowledge_registry WHERE normalized=?',(key,)).fetchone()
    if row:
        return tuple(row)
    candidate=extract_artifact_candidate(payload)
    if candidate and db.execute('select 1 from artifacts where id=?',(candidate,)).fetchone():
        raise ValueError('duplicate_qr')
    seq=db.execute('select coalesce(max(seq),0)+1 from knowledge_registry').fetchone()[0]
    ident=f'KN-{seq:06d}'
    db.execute('insert into knowledge_registry values(?,?,?,?,?,0,0)',(key,ident,str(seq),doc,seq))
    return ident,str(seq)

def associate(records,files,meta):
    """Return owned and shared sections, with explicit directives taking precedence."""
    from rapidfuzz.fuzz import partial_ratio
    result=defaultdict(list)
    for name,raw in files.items():
        if raw.get('payload'): continue
        directive=meta.get('files',{}).get(name,{})
        ident=directive.get('artifact') or directive.get('artifact_id')
        hit=re.match(r'^artifact-([a-z]+-\d+)(?:-|\.)',name,re.I)
        if not ident and hit: ident=hit[1].upper()
        if ident and ident not in records: raise ValueError('unknown_attribution')
        if not ident and len(records)==1: ident=next(iter(records))
        for page,text in enumerate(raw.get('pages',[]),1):
            for section in re.split(r'\n\s*\n|(?=^#{1,5} )',text,flags=re.M):
                if not section.strip():continue
                owner=ident
                if not owner:
                    # Never share a section that explicitly names two different objects.
                    candidates=set()
                    for key,row in records.items():
                        names=[row['title'],key]+row.get('aliases',[])
                        if any(len(n)>=5 and partial_ratio(n.casefold(),section.casefold())>=94
                               and len(section)>=len(n) for n in names):
                            candidates.add(key)
                    if len(candidates)>1:
                        result['ambiguous'].append((name,page,section))
                        continue
                    if candidates:owner=candidates.pop()
                result[owner or 'shared'].append((name,page,section))
    return result

def identities(db):
    return {r[0]:dict(artifact_id=r[1],artifact_no=r[2],doc_id=r[3],version=r[4],retired=bool(r[5]))
            for r in db.execute('select normalized,artifact_id,artifact_no,doc_id,index_version,retired from knowledge_registry')}
