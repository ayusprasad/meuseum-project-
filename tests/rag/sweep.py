"""Calibration-only replay. Fit no parameters to held-out questions."""
from analysis import *
from backend.app.rag.retrieve import terms
from itertools import product
data=index('cal');base=index('base-cal')
ranks=index('base-rank-cal');parents=json.loads((OUT/'parents.json').read_text())
def enhanced(s):
    s=''.join(c for c in unicodedata.normalize('NFKD',s.casefold()) if not unicodedata.combining(c))
    ids=re.findall(r'\bc\.\s*\d{3,4}\b|\b\d+(?:\.\d+)+\s*(?:cm|mm|in)\b|\b\d+(?:\.\d+)+\b|\b\w+(?:-\w+)+\b',s)
    return terms(s)+[re.sub(r'\s+','',t) for t in ids]
assert terms('1937.577')==['1937','577']
assert '1937.577' in enhanced('1937.577') and '1937.577' not in enhanced('577')
assert '577' in enhanced('1937.577')  # explicit parts channel
assert {'12.5cm','c.1527','nelson-atkins'}<=set(enhanced('12.5 cm c. 1527 Nelson-Atkins'))
def corpus(fn):
    corp={a:[Counter(fn(c['text'])) for c in cs] for a,cs in parents.items()}
    all_docs=sum(corp.values(),[])
    def stats(docs):
        return len(docs),sum(sum(d.values()) for d in docs)/len(docs),Counter(w for d in docs for w in d)
    return corp,stats(all_docs),{a:stats(d) for a,d in corp.items()}
db=[corpus(terms),corpus(enhanced)]
def lex(q,a,tok,k1,b,g):
    corp,global_s,local=db[tok]
    n,av,df=global_s if g else local[a]
    words=set([terms,enhanced][tok](q))
    def score(doc):
        k=k1*(1-b+b*sum(doc.values())/av)
        return sum(math.log(1+(n-df[w]+.5)/(df[w]+.5))*doc[w]*(k1+1)/(doc[w]+k) for w in words if w in doc)
    scores=list(map(score,corp[a]))
    return sorted([i for i,s in enumerate(scores) if s],key=scores.__getitem__,reverse=True)
def feature(q,c):
    s=c['text'].lower()
    for pat,h in [(r'curator','curator’s note'),(r'exhibit','exhibition history'),(r'ownership|provenance','ownership history'),(r'reading|bibliograph','reading'),(r'about the work|describ','about the work'),(r'conserv|cross brace|panel','conservation')]:
        if re.search(pat,q.lower()):return h in s
    return False
def replay(x,r,k=60,w=(1,1),depth=6,cap=6,boost=0,bm=(0,1.2,.75,False),graph=True,expand=True,rerank=True):
    fused=defaultdict(float)
    for j,q in enumerate(r['queries'] if expand else r['queries'][:1]):
        for ranking,wt in zip([r['dense'][j],lex(q,x['artifact'],*bm)],w):
            if wt:
                for pos,i in enumerate(ranking[:depth]):fused[i]+=wt*(1 if j==0 else .45)/(k+1+pos)
    if graph:
        for i in r['boosts']:fused[i]+=.04
    top=sorted(fused,key=fused.get,reverse=True)[:cap]
    if rerank:
        top.sort(key=lambda i:r['logits'][i]+boost*(bool(graph and i in r['boosts']) or feature(x['question'],parents[x['artifact']][i])),reverse=True)
    return metrics(x,top,r['labels'])
def experiment(name,**args):
    values=[replay(data[i],r,**args) for i,r in ranks.items()]
    return dict(name=name,n=len(values),**{k:round(sum(x[k] for x in values)/len(values),5) for k in values[0]},
                paired_mrr=boot([r['mrr'] for r in ranks.values()],[x['mrr'] for x in values]))
results=[experiment('replay'),experiment('no graph or variants',graph=False,expand=False),experiment('no graph',graph=False),
    experiment('no variants',expand=False),experiment('no rerank',rerank=False)]
for k,w,d in product([20,60],[(1,0),(0,1),(1,1),(1,2),(2,1)],[10,20]):
    results.append(experiment(f'fusion k{k} {w} depth{d}',k=k,w=w,depth=d))
for k,b,g in product([.9,1.2,1.5,2.],[.3,.5,.75],[False,True]):
    results.append(experiment(f'ID tokens k{k} b{b} global{g}',bm=(1,k,b,g)))
for n in (3,5,8,10,100):results.append(experiment(f'cap {n}',cap=n,depth=20))
for boost in [.025,.1,.2]:results.append(experiment(f'soft {boost}',boost=boost))
save('sweeps.json',results)
for row in results[:5]+results[-8:]:print(row['name'],row['r1'],row['mrr'],row['paired_mrr']['ci'])
for pat in ['ID tokens','fusion']:
    a=max([x for x in results if x['name'].startswith(pat)],key=lambda x:x['mrr'])
    print('best',a)
