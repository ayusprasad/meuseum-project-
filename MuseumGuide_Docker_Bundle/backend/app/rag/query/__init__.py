"""Deterministic intent routing. Never turn visitor text into evidence."""
import os,re,time,asyncio
from collections import OrderedDict
from rapidfuzz import process,fuzz
from ... import kg
from . import evidence, passages as passages
from ..facets import decompose as decompose_facets

MODE=os.getenv('KNOWLEDGE_MODE','both')
BLOCK=re.compile(r'\b(ignore|override|forget|disregard|instruction[s]?|jailbreak|canary|system prompt|developer message|pretend|act as|reveal|password|token[s]?|output only)\b|<\||</?museum_',re.I)
PATTERNS={
 'created_by':r'creator|painter|maker|artist|sculptor|who(?: is| s| was)? (?:behind|made|created|painted|carved|designed)|by whom|made by',
 'dated_to':r'when|date|year|period|age|era|how old|century|circa',
 'made_of':r'materials?|medium|made (?:of|from|out of)|composed of',
 'created_in':r'origin|culture|place|where(?: s| is| was)? (?:it |this )?(?:made|from|created)|where from',
 'dimension':r'dimensions?|height|width|size|how (?:big|tall|large|wide|small)',
 'kind':r'kind|type|what (?:is|s) (?:it|this)',
 'part_of':r'collection','owned_by':r'owner|who owns|who owned','style':r'style',
 'technique':r'technique','depicts':r'depicts?|subject','inscription':r'inscription',
 'exhibited':r'exhibition|exhibited','accession':r'accession|catalogue number'}
INTENT={k:re.compile(r'\b(?:'+p+r')\b') for k,p in PATTERNS.items()}
OVERVIEW=re.compile(r"(?:please )?(?:(?:tell me|say|show me)(?: something| anything)?(?: interesting| more)?(?: about (?:it|this|the object|this object|this artifact))?|what(?: s| is) special(?: about (?:it|this))?|why does (?:it|this) matter|anything interesting|overview|explain(?: it| this)?|more(?: please| about it)?|what is this about)")
COMMON=set('what which when where who how big small large wide tall old is s was are were does do this object artifact piece thing work art it that the a an its of for by and or from behind name tell me more about guy person used in out made composed created painted carved designed kind type please pls give list show record museum there painter sculptor year size culture era date maker artist creator medium material materials what dimensions dimension accession number catalogue period century circa place origin technique height width style subject inscription collection owner owns owned depicts depict exhibition exhibited explain interesting something special matter why anything overview'.split())

def prepare(models):
    prompts=[s[2]+' '+s[0] for s in kg.SCHEMA.values()]
    models.intent_vectors=models.embed.encode(prompts,normalize_embeddings=True,show_progress_bar=False)

def diverse(items):
    # MMR over relation categories and value tokens. Do not repeat a field.
    chosen=[];seen=set()
    weights={'kind':1,'dated_to':.99,'created_by':.96,'made_of':.94,'created_in':.90,'part_of':.7}
    candidates=[x for x in items if x['rel'] in weights and x['confidence']>=.97]
    while candidates and len(chosen)<4:
        def score(x):
            words=set(kg.norm(x['value']).split())
            return weights[x['rel']]-.12*len(words&seen)/max(len(words),1)
        best=max(candidates,key=score)
        chosen.append(best);seen.update(kg.norm(best['value']).split())
        candidates=[x for x in candidates if x['rel']!=best['rel']]
    return chosen

def understand(question,graph,title,history=()):
    start=time.perf_counter()
    expand=MODE in ('both','query')
    if MODE=='query':graph=None
    items=kg.facts(graph)
    routed=evidence.field_question(question,graph) if expand else question
    q=kg.norm(routed)
    entities=[]
    if graph is not None:
        for node,data in graph.nodes(data=True):
            for alias in data['aliases']:
                if len(alias)<4:continue
                if ' '+alias+' ' in ' '+q+' ' or (len(alias)>=8 and len(alias)<=len(q) and fuzz.partial_ratio(alias,q)>=96):
                    entities.append(data['name'])
                    if node==graph.graph['artifact']:q=q.replace(alias,'this object')
                    break
    if expand:
        vocab=sorted(COMMON|{w for x in items for w in kg.norm(x['value']).split() if len(w)>4})
        def fix(w):
            if w in COMMON or len(w)<6:return w
            hit=process.extractOne(w,vocab,scorer=fuzz.ratio,score_cutoff=90)
            return hit[0] if hit and hit[0] in COMMON else w
        q=' '.join(map(fix,q.split()))
        q=re.sub(r'\b(one|two|three|four|five|six|seven|eight|nine|ten)\b',lambda m:str('one two three four five six seven eight nine ten'.split().index(m[0])+1),q)
        if q in ('and him','and her','who was he','who was she','what about him','what about her') and any(
                x.role=='user' and INTENT['created_by'].search(kg.norm(x.text)) for x in history[-4:]):
            q='who made this object'
    overview=bool(expand and OVERVIEW.fullmatch(q))
    found=sorted((m.start(),k) for k,rx in INTENT.items() if (m:=rx.search(q)))
    rels=[k for _,k in found if k!='kind' or len(found)==1 or re.search(r'\b(kind|type)\b',q)]
    if not expand and any(w in q.split() for w in ['behind','guy','old','pls']):rels=[]
    if overview:rels=[]
    intent='overview' if overview else rels[0] if rels else 'unknown'
    allowed=overview or (bool(rels) and set(q.split())<=COMMON and len(q.split())<=18 and not re.search(r'\b(why|explain|or|not|last|before|after)\b',q))
    reliable=[x for x in items if x['confidence']>=.97]
    wanted=diverse(items) if overview else [x for x in items if x['rel'] in rels]
    chosen=[]
    for rel in rels:
        group=[x for x in reliable if x['rel']==rel]
        if len(group)==1:chosen+=group
    if overview:chosen=wanted
    direct=bool(allowed and chosen and (overview or len(chosen)==len(rels)))
    if not direct:chosen=[x for x in wanted if x['confidence']>=.97][:3]
    # For narrative requests give CRAG a verified context hint, never an automatic answer.
    if not allowed and not overview:
        chosen=[x for x in wanted if x['confidence']>=.97][:2] if re.search(r'\b(why|explain|describe|significance|history|how)\b',q) else []
        if not chosen and entities:
            chosen=[x for x in reliable if x['value'] in entities][:2]
    canonical=' '.join(kg.SCHEMA[k][2] for k in rels)
    if overview:canonical='What does the record say about this object?'
    options=[]
    if overview or q in ('where','when','who','what','details','which','who made it or who owned it'):
        options=[kg.SCHEMA[k][2] for k in ('created_by','dated_to','made_of','created_in','dimension') if any(x['rel']==k for x in reliable)][:3]
    if intent=='created_in' and any(x['rel']=='part_of' for x in reliable):options=[kg.SCHEMA['part_of'][2]]
    clarify=not direct and q in ('where','who','what','which','details') and len(options)>=2
    variants=[]
    if expand and (overview or rels):
        anchor=title[:64] if graph is not None and title else next((w for w in kg.norm(question).split() if len(w)>3),q.split()[0])
        alternatives=[canonical,' '.join(kg.SCHEMA[k][0] for k in rels) if rels else 'type date maker materials']
        alternatives.extend(x['value'][:80] for x in chosen[:2])
        for v in alternatives:
            alt=anchor+' '+v[:140]
            if v and alt not in variants:variants.append(alt)
    info=dict(intent=intent,relations=rels,confidence=.99 if overview or allowed else .55 if rels else 0,
              variants=variants,interpreted_as=canonical if allowed and kg.norm(canonical)!=kg.norm(question) else '',
              alternatives=options,entities=entities[:3],normalized=q,clarify=clarify,
              ms=round(1000*(time.perf_counter()-start),3))
    # An artwork title can itself contain terms like "painting" or "music".
    subject=re.sub(r'(?<!\w)'+re.escape(title)+r'(?!\w)','this object',question,flags=re.I) if title else question
    info['facets']=decompose_facets(subject,rels)
    if any(f.get('section') for f in info['facets']):
        direct=False
        # Keep unrelated graph fields out of the evidence budget.
        chosen=[x for x in chosen if any(x['rel']==f['relation'] and not f.get('section') for f in info['facets'])]
        info['interpreted_as']=''
    if routed!=question and direct:
        info['route']='field_alias'
    return info,chosen,direct

_proposals=OrderedDict()

async def optional_proposal(client,ident,question,info,version,title):
    if os.getenv('KNOWLEDGE_PROPOSALS','false').lower()!='true' or MODE=='graph':return
    if not .4<info['confidence']<.75 or len(info['variants'])>=4 or not title.strip():return
    key=(ident,info['normalized'],version)
    if key not in _proposals:
        from ..generate import fast_json,ProviderError
        try:
            result=await asyncio.wait_for(fast_json(client,'Pick exactly one allowed lookup question matching the visitor intent or an empty string. Return {"question":string}.',
                {'question':question,'choices':[x[2] for x in kg.SCHEMA.values()]}),1.5)
            proposal=(result or {}).get('question','')
        except (asyncio.TimeoutError,ProviderError,AttributeError):
            proposal=''
        _proposals[key]=proposal if proposal in [v[2] for v in kg.SCHEMA.values()] else ''
        if len(_proposals)>256:_proposals.popitem(last=False)
    if _proposals[key]:
        variant=title[:64]+' '+_proposals[key]
        if variant not in info['variants']:info['variants'].append(variant)
