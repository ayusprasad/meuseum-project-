"""Replay all development requests that still depended on CRAG, using the exact app."""
from common import *
from fastapi.testclient import TestClient
from backend.app import main,config
base={x['id']:x for x in read('v2-cal')}
cases=[x for x in read('cal') if base[x['id']]['score'] is not None]
assert len(base)==229
assert len(cases)*2+53<=80
with TestClient(main.app) as c:
    for h,l,v in [(.004,.001,.000014),(.00001,.000005,.000001)]:
        config.T_HIGH=h;config.T_LOW=l;config.T_VERY_LOW=v
        main.state['cache'].clear()
        for x in cases:
            r=c.post('/api/chat',json=dict(artifact_id=x['artifact'],question=x['question']))
            ev={};answer=''
            for block in r.text.strip().split('\n\n'):
                e,d=block.splitlines()[:2];ev[e[7:]]=z=json.loads(d[6:])
                if e=='event: token':answer+=z
            s=ev['scores'];p=ev['done']['pipeline']
            ref=s['refusal']['refused']
            append('thresholds',dict(id=x['id'],high=h,low=l,very_low=v,refused=ref,ok=ref if not x['gold'] else not ref and credit(x['gold'],answer)==1,
                 unsupported=s.get('unsupported_count',0),answer=answer,integrity=p['integrity']['passed'],calls=p['llm_calls']))
