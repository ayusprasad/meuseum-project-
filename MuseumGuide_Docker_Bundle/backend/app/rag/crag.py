"""Facet-aware Corrective RAG grader with scope-constrained retrieval retries."""
import re
from .retrieve import retrieve

def expand_query(question):
    additions=[]
    for pattern,words in ((r'\b(?:size|how big|dimensions?)\b','dimensions height width'),
        (r'\b(?:made of|material|medium)\b','materials technique medium'),
        (r'\b(?:creator|artist|maker|who made)\b','maker artist'),
        (r'\b(?:when|date|year|period)\b','date period year'),
        (r'\b(?:where|origin|culture)\b','culture place origin')):
        if re.search(pattern,question,re.I):additions.append(words)
    return question+' '+' '.join(additions) if additions else question

def plan(question,chunks,models=None,ident=None,trace=None):
    ranked=models.ranked(ident,question,chunks,trace) if models else retrieve(question,chunks,trace=trace,ident=ident)
    facet_results=getattr(models,'info',{}).get('facet_results',[]) if models else []
    grades=[x.get('grade') for x in facet_results]
    if not ranked or not grades or all(x=='Incorrect' for x in grades):branch='INCORRECT';score=0.0
    elif all(x=='Correct' for x in grades):branch='CORRECT';score=max(s for s,_ in ranked)
    else:branch='AMBIGUOUS';score=max((s for s,_ in ranked),default=0.0)
    if trace is not None:
        trace.data['initial_crag']={'grade':getattr(models,'info',{}).get('crag_grade','Incorrect'),
            'facets':facet_results,'supported':sum(x!='Incorrect' for x in grades),'total':len(grades)}
        trace.data['refinement']['corrective_retry']={'scope':'artifact_id','used':bool(facet_results),'strategy':['alias_normalized','postgres_fts_exact','kg_hops_2','broader_scoped_vector']}
    context=' '.join(f'[page {c["page"]}] {c["text"]}' for _,c in ranked[:8])
    pages=sorted({int(c['page']) for _,c in ranked[:8]})
    return {'branch':branch,'score':float(score),'context':context,'pages':pages,'ranked':ranked,'facet_results':facet_results}

def groundedness(answer,context):
    """Lightweight legacy status signal; strict support lives in rag.claims."""
    def norm(value):return ' '.join(re.findall(r'\w+',value.casefold()))
    answer=re.sub(r'\[[^\]]+\s+p\.\s*\d+\]',' ',str(answer))
    support=' '+norm(context)+' '
    numbers=re.findall(r'\b\d+(?:[.,:/-]\d+)*\b',answer)
    missing=[n for n in numbers if ' '+norm(n)+' ' not in support]
    return {'ok':not missing,'unsupported_numbers':list(dict.fromkeys(missing)),
        'unsupported_names':[],'note':'Claim-level cited-span validation is authoritative.'}
