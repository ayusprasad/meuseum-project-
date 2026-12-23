"""One directed multigraph per artifact. Edges are pointers, never independent evidence."""
import re
from functools import lru_cache
import networkx as nx
from ..rag.integrity import chunk_reference, text_hash

SCHEMA={
 'created_by':('Maker','Person','Who created this artifact?'),
 'dated_to':('Date','Date','When was this made?'),
 'made_of':('Materials and technique','Material','What is it made of?'),
 'created_in':('Culture or place','Place','Where is it from?'),
 'dimension':('Dimensions','Dimension','How big is it?'),
 'kind':('Object type','Work','What type of object is it?'),
 'part_of':('Collection','Institution','Which collection is it in?'),
 'owned_by':('Owner','Person','Who owned it?'),
 'technique':('Technique','Technique','Which technique was used?'),
 'depicts':('Subject','Subject','What does it depict?'),
 'style':('Style','Style','What is its style?'),
 'exhibited':('Exhibition','Event','Where was it exhibited?'),
 'accession':('Accession number','Identifier','What is its accession number?'),
 'credit_line':('Credit line','Organization','Which fund or credit line is recorded?'),
 'provenance':('Ownership history','Provenance','What ownership history does the record give?'),
 'further_reading':('Further reading','Publication','What further reading is listed?'),
 'visual_detail':('Visual description','Description','What does the record describe about the work?'),
 'inscription':('Inscription','Inscription','What inscription is recorded?')}
BY_LABEL={v[0]:k for k,v in SCHEMA.items()}
LABELS={s.casefold():s for s in BY_LABEL}
LABELS.update(creator='Maker',artist='Maker',material='Materials and technique',materials='Materials and technique',
              medium='Materials and technique',place='Culture or place',origin='Culture or place',type='Object type',
              year='Date',size='Dimensions',fund='Credit line',credit='Credit line',
              **{'credit line':'Credit line','further reading':'Further reading'})
BY_LABEL.update({'Credit line':'credit_line','Further reading':'further_reading'})

def schema(db):
    db.executescript("""
    create table if not exists nodes(id text primary key,doc_id text,artifact_id text,type text,name text,norm_name text,props text);
    create index if not exists nodes_art on nodes(artifact_id);
    create table if not exists aliases(node_id text,alias text,primary key(node_id,alias));
    create table if not exists edges(src text,rel text,dst text,doc_id text,artifact_id text,evidence_chunk_id text,
        span_start integer,span_end integer,page integer,confidence real,source text,index_version integer,
        sha text,section text,primary key(src,rel,dst,evidence_chunk_id));
    create index if not exists edges_art on edges(artifact_id);
    """)

def norm(s):
    return ' '.join(re.findall(r'\w+',s.lower().replace('×','x').replace('–','-')))

def names(kind,value):
    name=norm(value)
    if kind=='Date':name=re.sub(r'^(circa|ca|c) ','',name)
    if kind=='Dimension':name=re.sub(r'\s*x\s*',' x ',name)
    aliases={name}
    if kind=='Person':
        person=norm(value.split('(')[0])
        if person:aliases.update([person,person.split()[-1],person.split()[0]])
    return name,sorted(aliases)

@lru_cache(maxsize=1)
def nlp():
    import spacy
    return spacy.load('en_core_web_sm',disable=['tagger','lemmatizer','parser','attribute_ruler'])

def extract(ident,title,fields,chunks,aliases):
    out=[];seen=set()
    def add(rel,val,c,source,confidence):
        val=' '.join(val.split())
        if not val or len(val)>600 or (rel,val) in seen:return
        i=c['text'].find(val)
        if i<0:return
        ref=chunk_reference(ident,c)
        seen.add((rel,val))
        out.append(dict(rel=rel,value=val,page=c['page'],start=i,end=i+len(val),chunk_id=ref['id'],
            sha=ref['text_sha256'],section=ref['section'],confidence=confidence,source=source))
    for label,val in fields.items():
        rel=BY_LABEL.get(LABELS.get(label.lower()))
        if rel and val:
            if rel=='dimension':
                found=False
                for kind,value in re.findall(r'(?i)(Image|Overall)\s*:\s*([^;\n]+)',str(val)):
                    needle=f'Dimensions ({kind}): {value.strip()}'
                    c=next((c for c in chunks if needle.casefold() in c['text'].casefold()),None)
                    if c:add(rel,needle,c,'structured',1.);found=True
                if found:continue
            for c in chunks:
                if c.get('section')!='shared':add(rel,str(val),c,'structured',1.)
    pattern=r'(?i)(?:^|[.;]\s+)(owner|technique|subject|inscription|style|exhibition|maker|artist|date|materials?|medium|place|dimensions|creator|origin|year|collection|object type)\s*:\s*([^.;]{1,160})(?:[.;]|$)'
    for c in chunks:
        text=c['text']
        for m in re.finditer(pattern,text):
            rel=BY_LABEL[LABELS[m[1].lower()]]
            if c.get('section','').startswith('metadata.') and any(e['rel']==rel for e in out):continue
            add(rel,m[2],c,'rule',.98 if c['section']!='shared' else .65)
        for m in re.finditer(r'\b(?:is |was )?made (?:of|from) ([a-z -]{2,44})(?=[.,;]|$)',text,re.I):
            add('made_of',m[1],c,'rule',.76)
        # A named entity alone says nothing about the relation. Require a local trigger.
        section_rel={'ownership_history':'provenance','exhibition_history':'exhibited',
                     'further_reading':'further_reading','about_work':'visual_detail',
                     'curator_note':'visual_detail','inscription':'inscription',
                     'about_maker':'created_by','sources_and_image_credit':'credit_line'}
        if c.get('section') in section_rel:
            add(section_rel[c['section']],text,c,'layout',.98)
        if not re.search(r'(?i)\b(owned by|painted by|created by|made in|made by|dated to|depicts|exhibited at)\b',text):continue
        for ent in nlp()(text[:3000]).ents:
            before=text[:ent.start_char].strip().lower()
            for cue,rel,types in [('owned by','owned_by',{'PERSON','ORG'}),('made in','created_in',{'GPE','LOC'}),
                 ('dated to','dated_to',{'DATE'}),('depicts','depicts',{'PERSON','GPE','ORG'}),
                 ('exhibited at','exhibited',{'ORG','FAC'}),('painted by','created_by',{'PERSON'}),
                 ('made by','created_by',{'PERSON'}),('created by','created_by',{'PERSON'})]:
                if before.endswith(cue) and ent.label_ in types:add(rel,ent.text,c,'ner',.72)
    return dict(title=title,aliases=aliases,edges=out)

def clear(db,a):
    db.execute('delete from aliases where node_id in (select id from nodes where artifact_id=?)',(a,))
    for t in ('edges','nodes'):db.execute(f'delete from {t} where artifact_id=?',(a,))

def store(db,a,d,v,record):
    def node(id,kind,value,extra=()):
        canonical,aliases=names(kind,value)
        db.execute('insert or ignore into nodes values(?,?,?,?,?,?,?)',(id,d,a,kind,value,canonical,'{}'))
        db.executemany('insert or ignore into aliases values(?,?)',[(id,norm(x)) for x in aliases+list(extra) if x])
    node(a,'Artifact',record['title'],record['aliases'])
    for x in record['edges']:
        rel=x['rel'];b=text_hash(a+'\0'+rel+'\0'+x['value'])
        node(b,SCHEMA[rel][1],x['value'])
        db.execute('insert into edges values(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',(a,rel,b,d,a,x['chunk_id'],x['start'],
            x['end'],x['page'],x['confidence'],x['source'],v,x['sha'],x['section']))

def load(db,ids=None):
    graphs={}
    for a,v,d in db.execute('select artifact_id,index_version,doc_id from knowledge_registry where retired=0'):
        if ids is not None and a not in ids:continue
        g=graphs[a]=nx.MultiDiGraph(version=v,doc=d,artifact=a)
        for b,name,alias in db.execute('select id,name,alias from nodes left join aliases on node_id=id where artifact_id=?',(a,)):
            if b not in g:g.add_node(b,name=name,aliases=[])
            if alias:g.nodes[b]['aliases'].append(alias)
        for src,rel,dst,doc,ident,chunk,i,j,page,conf,source,version,sha,section in db.execute('select * from edges where artifact_id=?',(a,)):
            value=g.nodes[dst]['name']
            g.add_edge(src,dst,rel=rel,value=value,artifact_id=ident,src=src,dst=dst,doc=doc,chunk_id=chunk,start=i,end=j,
                       page=page,confidence=conf,source=source,version=version,sha=sha,section=section,
                       statement=SCHEMA[rel][0]+': '+value)
    return graphs

def facts(graph):
    if graph is None:return []
    return [x for _,_,x in graph.out_edges(graph.graph['artifact'],data=True)]

def postgres_records(ident,title,aliases,facts):
    """Serialize verified SQLite graph facts to the artifact-scoped Postgres schema."""
    nodes=[dict(id=ident,label=title,type='Artifact',aliases=list(dict.fromkeys([ident,*aliases])),properties={})]
    edges=[];seen={ident}
    for fact in facts:
        rel=fact['rel'];value=fact['value'];node_id=fact.get('dst') or text_hash(ident+'\0'+rel+'\0'+value)
        if node_id not in seen:
            canonical,other=names(SCHEMA[rel][1],value)
            nodes.append(dict(id=node_id,label=value,type=SCHEMA[rel][1],aliases=other,properties={'normalized':canonical}))
            seen.add(node_id)
        edge_id=text_hash('\0'.join((ident,str(fact.get('version',0)),rel,node_id,fact['chunk_id'])))
        edges.append(dict(id=edge_id,subject_id=ident,predicate=rel,object_id=node_id,
            source_chunk_id=fact['chunk_id'],page=int(fact['page']),section=fact['section'],
            source_start=int(fact.get('start',0)),source_end=int(fact.get('end',0)),
            source_sha256=fact.get('sha',''),statement=fact.get('statement') or SCHEMA[rel][0]+': '+value,
            confidence=float(fact.get('confidence',1)),source=fact.get('source','pdf')))
    return nodes,edges

def verify(db,a,v,items):
    from ..store import scoped
    current=db.execute('select r.doc_id from knowledge_registry r join knowledge_state s using(artifact_id) where r.artifact_id=? and retired=0 and index_version=? and s.version=?',(a,v,v)).fetchone()
    if not current:return False
    chunks={chunk_reference(a,c)['id']:c for c in (dict(artifact_id=a,page=p,section=s,text=t) for p,s,t in
            scoped.parts(db,a))}
    for x in items:
        if x['artifact_id']!=a or x['src']!=a or x['version']!=v or x['doc']!=current[0]:return False
        edge=db.execute('''select e.*,n.name from edges e join nodes n on n.id=e.dst and n.doc_id=e.doc_id and
            n.artifact_id=e.artifact_id where src=? and rel=? and dst=? and evidence_chunk_id=?''',(a,x['rel'],x['dst'],x['chunk_id'])).fetchone()
        if edge is None or tuple(edge)!=(a,x['rel'],x['dst'],x['doc'],a,x['chunk_id'],x['start'],x['end'],x['page'],x['confidence'],x['source'],v,x['sha'],x['section'],x['value']):return False
        c=chunks.get(x['chunk_id'])
        if not c or c['page']!=x['page'] or c['section']!=x['section'] or text_hash(c['text'])!=x['sha']:return False
        if not 0<=x['start']<x['end']<=len(c['text']) or c['text'][x['start']:x['end']]!=x['value']:return False
        if x['statement']!=SCHEMA[x['rel']][0]+': '+x['value']:return False
    return True

def story(title,record):
    items=record['edges'] if isinstance(record,dict) else record
    values={x['rel']:x['value'] for x in reversed(items) if x['confidence']>=.97}
    first=', '.join(values[k] for k in ('kind','dated_to','created_in') if k in values)
    maker=values.get('created_by')
    material=values.get('made_of')
    lines=[]
    if first:lines.append(f'The catalogue lists {title} as {first}.')
    if maker and material:lines.append(f'The record credits {maker} and identifies the medium as {material}.')
    elif maker:lines.append(f'The record credits {maker}.')
    elif material:lines.append(f'The recorded medium is {material}.')
    summary='\n'.join(lines)
    return summary or title,[SCHEMA[k][2] for k in values][:3]

