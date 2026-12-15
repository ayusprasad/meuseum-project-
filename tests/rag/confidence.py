"""Additional uncertainty estimates from persisted measurements, no model calls."""
from analysis import *
# Draw the same question indices for both arms, never pair unrelated branch subsets.
def estimates(b,a,ids,k,quantile=None):
    common=[i for i in ids if b[i][k]!=None and a[i][k]!=None]
    if not common:return None
    x=np.array([[b[i][k],a[i][k]] for i in common],dtype=float)
    n=len(x)
    if quantile is None:
        point=x.mean(axis=0)
    else:
        point=np.quantile(x,quantile,axis=0,method='inverted_cdf')
    if np.all(x==x[0]):
        res=np.tile(point,(1,1))
    else:
        rng=np.random.default_rng(4503)
        draws=rng.integers(0,n,size=(4000,n))
        if quantile is None:
            res=x[draws].mean(axis=1)
        else:
            res=np.quantile(x[draws],quantile,axis=1,method='inverted_cdf')
    ci=np.quantile(np.column_stack((res,res[:,1]-res[:,0])),[.025,.975],axis=0).T
    return dict(n=n,**{key:dict(point=round(float(val),6),ci=np.round(bounds,6).tolist())
             for key,val,bounds in zip(['baseline','candidate','delta'],[*point,point[1]-point[0]],ci)})

for s in ('cal','test','confirm'):
    _,b=summarize('base',s)
    _,a=summarize('v2',s)
    groups=defaultdict(list)
    for i,x in index(s).items():
        groups['all'].append(i)
        groups['category/'+x['category']].append(i)
        for h in sorted(set(z['section'] for z in x['spans'])):groups['section/'+h].append(i)
    output={}
    for name,ids in groups.items():
        results={}
        for k in next(iter(b.values())):
            if k in ('ms','ttft','total','retrieval','fast','query_ms'):
                for p in [50,95]:results[k+'_p'+str(p)]=estimates(b,a,ids,k,p/100)
            else:results[k]=estimates(b,a,ids,k)
        output[name]=results
    save('paired-'+s+'.json',output)
