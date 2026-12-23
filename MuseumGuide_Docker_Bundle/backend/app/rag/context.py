"""Facet-preserving evidence packaging with exact parent and page citations."""
import json,re
from functools import lru_cache
from pathlib import PurePosixPath
from .. import config
from .retrieve import terms
from .integrity import chunk_reference

@lru_cache(maxsize=1)
def _tokenizer():
    path=config.DATA/'tokenizers'/'qwen'/'tokenizer.json'
    if not path.exists():return None
    try:
        from tokenizers import Tokenizer
        return Tokenizer.from_file(str(path))
    except (ImportError,ValueError,OSError):return None

def token_count(text):
    tokenizer=_tokenizer()
    return len(tokenizer.encode(text,add_special_tokens=False).ids) if tokenizer else len(text.encode('utf8'))

def artifact_prefix(record,limit=250):
    details=json.loads(record['details'])
    parts=[f"Name: {record['title']}",f"Summary: {record.get('summary','')}"]
    for key in ('Date','Culture or place','Materials and technique','Dimensions','Accession number','Maker','Object type','Credit line'):
        if details.get(key):
            candidate=f'{key}: {details[key]}'
            if token_count('\n'.join(parts+[candidate]))<=limit:parts.append(candidate)
    return '<artifact_record>\n'+'\n'.join(parts)+'\n</artifact_record>'

def is_broad(question):
    return bool(re.search(r'\b(tell me more|explain|history of|describe|what does the museum (?:record )?say|tell me about)\b',question,re.I))

def select_verified_context(ident,question,ranked,budget,trace,spans,scope=None):
    """Keep one evidence parent per requested facet and expand only its section siblings."""
    facets={};ranked_parents=[]
    for rank,(score,chunk) in enumerate(ranked):
        ref=chunk_reference(ident,chunk)
        ranked_parents.append((rank,score,chunk,ref))
        for facet in chunk.get('_facet_ids',[]) or ['record_details']:
            facets.setdefault(facet,[]).append((rank,score,chunk,ref))
    selected=[];parts=[];pages=set();seen=set()
    def add_meta(chunk,facet):
        ref=chunk_reference(ident,chunk);ident_key=ref['id']
        if ident_key in seen:return
        source=scope.source(chunk['page']) if scope is not None else None
        file=(source['path'] if source else chunk.get('file',''));display_page=source['page'] if source else chunk['page']
        name=PurePosixPath(file).name or file
        text=' '.join(chunk['text'].split())
        piece=f'[{name} p. {display_page}] {text}'
        if token_count(' '.join(parts+[piece]))>budget:return
        selected.append(dict(chunk,id=ident_key,artifact_id=ident,kind='metadata',index_version=chunk.get('index_version'),
            citation_page=display_page,text_sha256=__import__('hashlib').sha256(text.encode('utf-8')).hexdigest(),_facet_id=facet))
        seen.add(ident_key)
        parts.append(piece);pages.add(int(chunk['page']))
    def add_spans(parent,facet,query,limit=2):
        chunk=parent[2];ref=parent[3]
        refs=list(spans.get(ref['id'],[]))
        for sibling_id in chunk.get('_parent_ids',[]):refs.extend(spans.get(sibling_id,[]))
        best={}
        q=set(terms(query))
        years=set(re.findall(r'\b(?:19|20)\d{2}\b',query))
        gallery=re.search(r'\bgallery\s+(\d+)\b',query,re.I)
        numeric_constraints=years|({gallery.group(1)} if gallery else set())
        for item in refs:
            key=item.get('id')
            if key in best:continue
            item_terms=set(terms(item.get('text','')))
            if numeric_constraints and not numeric_constraints<=item_terms:continue
            overlap=len(q & item_terms)+5*len(numeric_constraints&item_terms)
            best[key]=(overlap,-item.get('sentence_index',0),item)
        picked=sorted(best.values(),key=lambda x:(x[0],x[1]),reverse=True)[:limit]
        if numeric_constraints and chunk.get('section')=='exhibition_history' and picked:
            item=picked[0][2];index=int(item.get('sentence_index',0))
            # Exhibition title and venue/date are often separate sentences in
            # museum catalogues. Keep the matching year or gallery with its
            # adjacent event line so an exact-date question stays answerable.
            companion_index=index-1 if years else index+1 if gallery else None
            companion=next((x for x in refs if x.get('parent_id')==item.get('parent_id') and
                            int(x.get('sentence_index',-1))==companion_index),None)
            if companion and companion.get('id') not in {x[2].get('id') for x in picked}:
                picked.append((picked[0][0]-1,-companion_index,companion))
        for _,_,item in picked:
            key=item.get('id')
            if key in seen:continue
            source=scope.source(item['page']) if scope is not None else None
            file=(source['path'] if source else item.get('file') or chunk.get('file',''));name=PurePosixPath(file).name or file
            display_page=source['page'] if source else item['page']
            piece=f'[{name} p. {display_page}] {" ".join(item["text"].split())}'
            if token_count(' '.join(parts+[piece]))>budget:continue
            seen.add(key);selected.append(dict(item,file=file,citation_page=display_page,_facet_id=facet));parts.append(piece);pages.add(int(item['page']))
    # Choose evidence independently for each facet before adding extra context.
    for facet,items in facets.items():
        items.sort(key=lambda x:(x[1],-x[0]),reverse=True)
        candidates=items[:4]
        query=next((x[2].get('_facet_query') for x in candidates if x[2].get('_facet_query')),question)
        for parent in candidates:
            if parent[2].get('chunk_type')=='metadata' or str(parent[2].get('section','')).startswith('metadata.'):
                add_meta(parent[2],facet)
            else:add_spans(parent,facet,query,limit=2 if parent[2].get('chunk_type')=='list_item' else 1)
            if any(x.get('_facet_id')==facet for x in selected):break
    # Fill remaining budget with distinct high-ranked supporting excerpts.
    for parent in ranked_parents:
        if len(selected)>=12:break
        if parent[2].get('chunk_type')=='metadata' or str(parent[2].get('section','')).startswith('metadata.'):
            add_meta(parent[2],(parent[2].get('_facet_ids') or ['record_details'])[0])
        else:add_spans(parent,(parent[2].get('_facet_ids') or ['record_details'])[0],question,limit=1)
    trace.data['refinement']['kept_sentence_ids']=[x.get('id') for x in selected]
    trace.data['refinement']['selected_chunk_ids']=[x.get('id') for x in selected]
    trace.data['refinement']['selected_chunks']=[{k:v for k,v in x.items() if k!='text'} for x in selected]
    trace.data['refinement']['expanded_parent_sections']=list(dict.fromkeys(x.get('parent_section_id','') for x in selected if x.get('parent_section_id')))
    return ' '.join(parts),sorted(pages),selected

def select_context(question,ranked,budget):
    pieces=[];pages=set()
    for _,chunk in ranked[:6]:
        text=' '.join(chunk['text'].split());piece=f'[page {chunk["page"]}] {text}'
        if token_count(' '.join(pieces+[piece]))<=budget:pieces.append(piece);pages.add(chunk['page'])
    return ' '.join(pieces),sorted(pages)
