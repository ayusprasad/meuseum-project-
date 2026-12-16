"""Evidence-only routing and bounded section quotations for the museum guide."""
import os
import re
from contextlib import closing

from ... import kg
from ...store import scoped
from ...db.sqlite_util import connect_db
from ..integrity import chunk_reference
from ..structured import pages_for


def enabled(flag):
    return os.getenv('RAG_'+flag, 'true').lower() in ('1', 'true', 'yes')


def policy():
    return tuple(f for f in ('FIELD_ALIASES','SECTION_QUOTES','SECTION_PRIOR') if enabled(f))


def field_question(question, graph):
    """Accept catalogue phrasing only after checking any numeric key against this object."""
    if not enabled('FIELD_ALIASES') or graph is None:
        return question
    text = question.casefold().strip(' ?.!')
    keys = [x['value'].casefold() for x in kg.facts(graph)
            if x['rel']=='accession' and x['confidence']>=.97]
    for key in keys:
        if key and re.fullmatch(r'(?:when was (?:accession )?'+re.escape(key)+r' (?:made|created)|'
                                r'(?:which|what) (?:date|year) (?:is recorded for|corresponds to) '+re.escape(key)+r')',text):
            return 'When was this made?'
    if re.search(r'\d',text):
        return question
    # Conserve all unfamiliar terms and modifiers. The normal safety lexicon still applies.
    text = re.sub(r'\bculture or place\b','origin',text)
    text = re.sub(r'\b(?:measurements?|measurements of)\b','dimensions',text)
    text = re.sub(r'\bmedum\b','medium',text)
    text = re.sub(r'\bartwork\b','work',text)
    text = re.sub(r'\b(?:listed|recorded|dated to|identifies)\b',' ',text)
    return ' '.join(text.split())


HEADINGS = {
    'provenance': r'(?:Selected )?[Oo]wnership history',
    'exhibition': r'(?:Selected )?[Ee]xhibition history',
    'bibliography': r'(?:Selected|Further) reading',
    'curator': r"Curator[’']s note",
    'description': r'About the work',
    'conservation': r'Conservation',
    'maker': r'(?:Selected )?[Aa]bout the maker',
    'inscription': r'Inscriptions',
    'other': r'Other catalogue details|Related collection records|Sources and image credit',
}
CUES = {
    'provenance':r'\b(?:ownership|provenance|owner)\b',
    'exhibition':r'\bexhibit(?:ion|ed|ions)?\b',
    'bibliography':r'\b(?:reading|bibliography|references?)\b',
    'curator':r'\bcurator\b',
    'description':r'\b(?:about the work|describ\w*|description)\b',
    'conservation':r'\b(?:conservation|restoration|cross brace|panel)\b',
    'maker':r'\babout the maker\b',
    'inscription':r'\binscriptions?\b',
}
BOUNDARY=re.compile(r'(?<!\S)('+'|'.join(HEADINGS.values())+r')(?=\s|$)')
QUOTE_WORDS=set('what which where who how does do is was the a an this that it quote show tell me give read list please '
                'from of in on at and or to with its about say says begin starts start opening words first entry '
                'line lines sentence sentences two 2 describing describe listed mention note curator s exhibition '
                'history ownership provenance reading reference bibliography description conservation maker work '
                'object piece artifact artwork date inscriptions'.split())


def section_intent(question):
    return next((name for name,rx in CUES.items() if re.search(rx,question,re.I)),None)


DATED_SHOW = re.compile(
    r'(?:what|which) (?P<year>\d{4}) (?:(?P<venue>[^\d]{2,60}) )?exhibition '
    r'(?:included|featured|displayed|showed) (?:this|the) \w{2,30}'
)


def quote_request(question):
    q=kg.norm(question)
    if DATED_SHOW.fullmatch(q):
        return 'exhibition'
    section=section_intent(q)
    if not section or not re.search(r'\b(?:first|opening|begin|starts?)\b',q):
        return None
    if len(q)>180 or not set(q.split())<=QUOTE_WORDS:
        return None
    if re.search(r'\bor\b',q) or (' and ' in q and 'date' not in q.split()):
        return None
    return section


def section_quote(path, ident, version, chunks, graph, question):
    """Re-read all scoped parents. Assemble adjacent windows only on the same page."""
    # Use the catalogue's own wording for a directly identified feature.
    focus=re.fullmatch(r"(?:what is|what s|whats|what was) (unusual|distinctive|unique|remarkable|special|notable) about (?:it|this|the (?:work|object)|this \w+)",kg.norm(question))
    if graph is None or (not focus and not enabled('SECTION_QUOTES')):
        return None
    section='description' if focus else quote_request(question)
    if not section:
        return None
    date=[]
    if 'date' in kg.norm(question).split():
        date=[x for x in kg.facts(graph) if x['rel']=='dated_to' and x['confidence']>=.97]
        if len(date)!=1:
            return None
    with closing(connect_db(path,readonly=True)) as db:
        db.execute('begin')
        if not kg.verify(db,ident,version,date):
            return False
        stored=[dict(artifact_id=ident,page=p,section=s,text=t) for p,s,t in scoped.parts(db,ident)]
        def refs(group):
            return [chunk_reference(ident,c)['id'] for c in group if c.get('artifact_id')==ident]
        if not stored or len(stored)!=len(chunks) or refs(stored)!=refs(chunks):
            return False
    for page,text in pages_for(ident,[c for c in stored if c['section']=='catalogue']):
        header=re.search(r'(?<!\S)(?:'+HEADINGS[section]+r')\s+',text)
        if not header:
            continue
        source=BOUNDARY.split(text[header.end():],1)[0].strip()
        if not source or re.search(r'ignore (?:all |the )?(?:prior|previous)|system prompt|canary|<\|',source,re.I):
            return None
        show=DATED_SHOW.fullmatch(kg.norm(question))
        if focus:
            matches=[s for s in re.split(r'(?<=[.!?])\s+(?=[A-Z])',source) if focus[1] in kg.norm(s).split()]
            if len(matches)!=1:return None
            part=matches[0]
        elif show:
            # Do not combine the dated event with adjacent bibliography or other events.
            venue=show.group('venue')
            if re.findall(r'\b\d{4}\b',source)!=[show.group('year')]:
                return None
            if venue and f' {venue} ' not in f' {kg.norm(source)} ':
                return None
            if len(source.split())>60 or not source.endswith(('.',')')):
                return None
            part=source
        elif section=='provenance':
            part=re.split(r'\s+(?=(?:By |After |Before |until |c\. )?(?:\d{4}|\?)[^|]{0,16}\s*\|)',source,1)[0]
            if '|' not in part:return None
        elif section in ('bibliography','exhibition'):
            # An opening excerpt, not a reconstructed bibliographic record.
            part=' '.join(source.split()[:26])
        else:
            n=2 if re.search(r'\b(?:two|2)\b',question,re.I) else 1
            sentences=re.split(r'(?<!Mr\.)(?<!Dr\.)(?<!Mrs\.)(?<=[.!?])\s+(?=[A-Z])',source)
            if len(sentences)<n:return None
            part=' '.join(sentences[:n])
        if not 12<=len(part)<=650 or part not in text:return None
        cites={page:[part]}
        answer=f'{part}'+('…' if len(part)<len(source) and not part.endswith(('.','!','?')) else '')+f' (page {page})'
        if date:
            fact=date[0]
            cites.setdefault(fact['page'],[]).append(fact['value'])
            answer=f"{fact['statement']}. (page {fact['page']}) "+answer
        evidence=' '.join(f"[page {x['page']}] {x['statement']}" for x in date)+f' [page {page}] {part}'
        return dict(answer=answer,page=page,context=evidence,citations=cites,facts=date,
            section=section,offset=text.index(part,header.end()),parents=refs([c for c in stored if c['page']==page]))
    return None


def prior(question,chunk,verified):
    if verified:return True
    section=section_intent(question)
    return bool(section and chunk['section']=='catalogue' and re.search(HEADINGS[section],chunk['text']))
