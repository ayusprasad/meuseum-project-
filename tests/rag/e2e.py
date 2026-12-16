"""Exercise the served SSE route in an isolated app process. One row per completed stream."""
from common import *
from fastapi.testclient import TestClient
from backend.app import main,config
from backend.app.rag.context import artifact_prefix
version=sys.argv[1]
config.DEBUG_TRACE=True
traces={}
original=main.append_trace
def capture(directory,trace):
    traces[trace.data['request_id']]=trace.data
    return original(directory,trace)
main.append_trace=capture
with TestClient(main.app) as client:
    assert main.state.get('models') and main.state['llm_state']=='warm',main.state.get('index_error')
    print('ready',len(main.state['records']),flush=True)
    for split in sys.argv[2:]:
        name=version+'-'+split
        done={r['id'] for r in read(name)}
        for j,x in enumerate(read(split)):
            if x['id'] in done:continue
            ident=x['artifact']
            while True:
                start=time.perf_counter()
                r=client.post('/api/chat',json={'artifact_id':ident,'question':x['question'],'session_id':'bench-'+x['id']})
                elapsed=round((time.perf_counter()-start)*1000,2)
                if r.status_code!=429:break
                time.sleep(3)
            assert r.status_code==200,(x['id'],r.status_code)
            ev={};answer=''
            for block in r.text.strip().split('\n\n'):
                e,d=block.splitlines()[:2];ev[e[7:]]=v=json.loads(d[6:])
                if e=='event: token':answer+=v
            assert 'done' in ev and 'error' not in ev,(x['id'],list(ev))
            p=ev['done']['pipeline'];tr=traces.pop(ev['done']['request_id'])
            scores=ev['scores'];assert scores['status']=='ready',x['id']
            ref=bool(scores.get('refusal',{}).get('refused') or p.get('refusal_reason')=='other_artifact')
            context=ev['trace'].get('context','')
            if p['path']!='structured_fast_path' and context:context=artifact_prefix(main.state['records'][ident])+'\n'+context
            partial=credit(x['gold'],answer)
            outside=bool(p['vector_db'].get('artifact_id') not in (None,ident) or p['web']['used'] or scores['sources'].get('roamed') or
              any(g['artifact_id']!=ident for g in p['graph']['facts']) or any(h['artifact_id']!=ident for h in tr['generation'].get('evidence',[])))
            append(name,dict(id=x['id'],answer=answer,path=p['path'],context=context,pages=ev.get('sources',[]),branch=ev['trace']['branch'],
               reason=p.get("refusal_reason"),blocked=p.get("leak_check",{}).get("blocked"),query_ms=tr.get('query',{}).get('ms'),grounded=ev['done']['groundedness']['ok'],graph=p['graph']['used'],calls=p['llm_calls'],web=p['web']['used'],refused=ref,leak=outside,integrity=p['integrity']['passed'],
               supported=scores.get('supported_count',0),unsupported=scores.get('unsupported_count',0),faith=scores.get('faithfulness'),
               ttft=tr['ttft_ms'],total=elapsed,retrieval=tr['retrieval_ms'],score=max([z['score'] for z in tr['reranker_scores']] or [None]),
               partial=partial,ok=(not ref and partial==1) if x['gold'] else ref,in_context=credit(x['gold'],context)))
            if j%25==0:print(name,j,flush=True)
