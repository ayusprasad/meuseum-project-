import json, re, os, time, sys, math, random, unicodedata
from pathlib import Path
from collections import defaultdict, Counter
OUT=Path(os.getenv('RAG_OUT','/out'))
def read(name):
    file=OUT/(name+'.jsonl')
    return [json.loads(s) for s in file.read_text().splitlines() if s] if file.exists() else []
def append(name,row):
    with (OUT/(name+'.jsonl')).open('a',encoding='utf8') as f:
        f.write(json.dumps(row,ensure_ascii=False,separators=(',',':'))+'\n')
def normal(s):return ' '.join(unicodedata.normalize('NFKC',s).replace('\xad','').split())
def clean(s):return ' '.join(re.findall(r'\w+',normal(s).casefold()))
def credit(gold,text):
    s=' '+clean(text)+' '
    return sum((' '+clean(v)+' ') in s for v in gold)/len(gold) if gold else None
def quant(a,p):
    a=sorted(x for x in a if x!=None)
    return round(a[math.ceil(p*len(a))-1],3) if a else None
def hits(row,chunk,pages):
    s=normal(chunk['text']);p=chunk['page']
    if chunk.get('section')=='details':
        return [i for i,x in enumerate(row['spans']) if x['page']==1 and x['text'] in s and x['section']+': '+x['text'] in s]
    page=pages[row['artifact']][p-1]
    i=page.find(s)
    if i<0:return []
    return [j for j,x in enumerate(row['spans']) if x['page']==p and x['start']<i+len(s) and x['end']>i]
def metrics(row,order,labels):
    found=set();ranks=[]
    for k,i in enumerate(order,1):
        new=set(labels[i])-found
        ranks.extend([k]*len(new));found.update(new)
    n=len(row['spans'])
    dcg=lambda r:sum(1/math.log2(i+1) for i in r if i<=5)
    return {**{'r'+str(k):sum(i<=k for i in ranks)/n for k in [1,3,5,10,20]},
      'mrr':1/min(ranks) if ranks else 0,'ndcg':dcg(ranks)/n}
