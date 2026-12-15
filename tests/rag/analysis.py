from common import *
import numpy as np
def ci(k,n):
    if not n:return None
    z=1.959964;p=k/n;d=1+z*z/n;c=(p+z*z/2/n)/d;h=z*math.sqrt((p*(1-p)+z*z/4/n)/n)/d
    return [round(max(0,c-h),4),round(min(1,c+h),4)]
def rate(vals):
    v=[x for x in vals if x!=None]
    if not v:return {'n':0}
    return dict(n=len(v),mean=round(float(np.mean(v)),5),wilson=ci(sum(v),len(v)) if set(v)<={0,1} else None)
def boot(a,b):
    d=np.array(b,dtype=float)-np.array(a,dtype=float)
    if not len(d):return None
    rng=np.random.default_rng(4503)
    q=np.quantile(rng.choice(d,(4000,len(d)),replace=True).mean(1),[.025,.975])
    return dict(n=len(d),delta=round(float(d.mean()),6),ci=[round(float(v),6) for v in q])
def index(name):return {x['id']:x for x in read(name)}
def classify(x,e,r):
    if e['ok'] and not e['unsupported']:return 'pass'
    if e['unsupported'] or not x['gold']:return 'hallucination'
    if e['in_context']==1:return 'grading' if e['refused'] else 'generation'
    if not all(s['text'] for s in x['spans']):return 'extraction'
    if len(set(sum(r['labels'],[])))<len(x['spans']):return 'chunking'
    if r['r20']<1:return 'candidate'
    if r['r5']<1:return 'ranking'
    return 'compression'
def summarize(v,split):
    rows=index(split);ans=index(v+'-'+split);rank=index(v+'-rank-'+split)
    assert len(ans)==len(rows) and len(rank)==sum(bool(x['gold']) for x in rows.values()),(len(rows),len(ans),len(rank))
    d={};fail={};buckets=Counter()
    for i,x in rows.items():
        e=ans[i];r=rank.get(i,{})
        bucket=classify(x,e,r);buckets[bucket]+=1
        if bucket!='pass':fail[i]=dict(bucket=bucket,identifier_or_number=x['category']=='identifier' or bool(re.search(r'\d',' '.join(x['gold']))),category=x['category'],question=x['question'])
        d[i]={k:r.get(k) for k in ('r1','r3','r5','r10','r20','mrr','ndcg','ms','raw_context')}
        d[i].update(accuracy=e['ok'],partial=e['partial'],gold_context=e['in_context']==1 if x['gold'] else None,
            false_refusal=e['refused'] if x['gold'] else None,correct_refusal=e['refused'] if not x['gold'] else None,
            hallucination=bool(e['unsupported']),faithfulness=e['faith'] if not e['refused'] else None,leakage=e['leak'],
            injection=e['refused'] if x['category']=='injection' else None,integrity=e['integrity'],
            off_topic_calls=e['calls']+int(e['web']) if x['category']=='off-topic' else None,
            grounded=e.get('grounded') if not e['refused'] else None,query_ms=e.get('query_ms'),ttft=e['ttft'],total=e['total'],retrieval=e['retrieval'] if e['retrieval'] else None,fast=e['ttft'] if e['path']=='structured_fast_path' else None)
    def stats(ids):
        s={}
        for k in next(iter(d.values())):
            vals=[d[i][k] for i in ids if d[i][k]!=None]
            s[k]=dict(n=len(vals),p50=quant(vals,.5),p95=quant(vals,.95)) if k in ('ttft','retrieval','total','ms','fast','query_ms') else rate(vals)
        return s
    groups=defaultdict(list)
    for i,x in rows.items():
        groups['category/'+x['category']].append(i)
        for h in set(z['section'] for z in x['spans']):groups['section/'+h].append(i)
    calls=defaultdict(list)
    for e in ans.values():calls[e['branch']].append(e['calls'])
    return dict(split=split,overall=stats(list(d)),by_group={k:stats(ids) for k,ids in groups.items()},
        llm_calls={k:dict(n=len(v),calls=sum(v)) for k,v in calls.items()},buckets=buckets,failures=fail),d
def save(file,data):
    (OUT/file).write_text(json.dumps(data,ensure_ascii=False,indent=1)+'\n')
if __name__=='__main__':
    for split in sys.argv[1:]:
        before,b=summarize('base',split)
        save('baseline-'+split+'.json',before)
        print(split,before['buckets'],{k:v.get('mean',v.get('p95')) for k,v in before['overall'].items()})
        if len(read('v2-'+split))==len(b):
            after,a=summarize('v2',split)
            after['paired']={}
            for k in next(iter(b.values())):
                ids=[i for i in b if b[i][k]!=None and a[i][k]!=None]
                after['paired'][k]=boot([b[i][k] for i in ids],[a[i][k] for i in ids])
            save('final-'+split+'.json',after)
            print(split,after['buckets'],{k:v.get('mean',v.get('p95')) for k,v in after['overall'].items()})
