"""SQLite catalogue utilities for historical profiles and dashboard analytics."""
from dataclasses import dataclass
from pathlib import PurePosixPath
import json, hashlib

class ScopeError(ValueError):pass

def all_rows(db):
    return db.execute('select * from chunks order by rowid').fetchall()

def by_id(db,a):
    return db.execute('select * from chunks where artifact_id=? order by rowid',(a,)).fetchall()

def parts(db,a):
    return db.execute('select page,section,text from chunks where artifact_id=? order by rowid',(a,)).fetchall()

def dashboard(db):
    return db.execute('select artifact_id,page,text from chunks order by artifact_id,page').fetchall()

def metadata_passages(title,details):
    """Return stable, atomic, page-one passages for structured catalogue fields."""
    fields=json.loads(details or '{}') if isinstance(details,str) else dict(details or {})
    out=[]
    if title:
        out.append(dict(page=1,section='metadata.title',chunk_type='metadata',
                        parent_section_id='catalogue',text='Title: '+str(title).strip()))
    for label,value in fields.items():
        if value is None or not str(value).strip():continue
        value=' '.join(str(value).split())
        # Dimensions remain independently addressable for image and overall size.
        if str(label).casefold()=='dimensions':
            re_module=__import__('re')
            markers=list(re_module.finditer(r'(?i)(?<!\w)(Image|Overall)\s*:\s*',value))
            parts=[]
            for i,marker in enumerate(markers):
                end=markers[i+1].start() if i+1<len(markers) else len(value)
                part=value[marker.end():end].strip(' ;\n')
                if part:parts.append((marker.group(1).strip(),part))
            if parts:
                out.extend(dict(page=1,section='metadata.dimensions.'+key.casefold(),chunk_type='metadata',
                                parent_section_id='catalogue.dimensions',text=f'Dimensions ({key}): {val}') for key,val in parts)
                continue
        section='metadata.'+__import__('re').sub(r'[^a-z0-9]+','_',str(label).casefold()).strip('_')
        out.append(dict(page=1,section=section,chunk_type='metadata',parent_section_id='catalogue',text=f'{label}: {value}'))
    return out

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
    metadata_count:int

    def source(self,page):
        for n,path,original,sha in self.pages:
            if n==page and PurePosixPath(path).parts==(self.folder,PurePosixPath(path).name) and '\\' not in path and self.folder not in ('.','..') and not path.startswith('/'):
                return dict(file=PurePosixPath(path).name,path=path,page=original,doc_id=doc_id(path,sha))
        raise ScopeError('unmapped page')

    def verify(self,c):
        section=c.get('section','')
        if c.get('artifact_id')!=self.artifact_id or not section or section=='shared':
            raise ScopeError('foreign hit')
        source=self.source(c['page'])
        if (section=='note')!=(source['file']!=self.primary):
            raise ScopeError('section attribution mismatch')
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
