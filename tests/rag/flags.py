"""Audit scorer flags against original PDF offsets and the entire returned answer.
Do not substitute these results for measured unsupported counts.
"""
from common import *
import pymupdf,hashlib
manifest={x['artifact']:x for x in json.loads(Path('/app/knowledge-manifest.json').read_text())}
audit=[]
for split in ['cal','test','confirm']:
    cases={x['id']:x for x in read(split)}
    for v in ['base','v2']:
        for e in read(v+'-'+split):
            if not e['unsupported']:continue
            x=cases[e['id']];a=x['artifact']
            m=manifest[a];file=Path('/knowledge')/m['path']
            assert hashlib.sha256(file.read_bytes()).hexdigest()==m['sha256']
            expected=[]
            with pymupdf.open(file) as pdf:
                for z in x['spans']:
                    text=normal(pdf[z['page']-1].get_text('text'))
                    assert text[z['start']:z['end']]==z['text']
                    label=(z['section']+': ') if z['section'] in ('Date','Materials and technique','Culture or place') else ''
                    if label:assert text[:z['start']].endswith(z['section'].upper()+' ')
                    assert z['text'] in normal(e['context'])
                    part=label+z['text']
                    if not part.endswith(('.','?','!')):part+='.'
                    expected.append(part+' (page '+str(z['page'])+')')
            exact=normal(e['answer'])==' '.join(expected)
            audit.append(dict(split=split,arm=v,id=e['id'],artifact=a,sha256=m['sha256'],answer=e['answer'],exact_with_labels_and_pages=exact))
            print(split,v,e['id'],exact)
(OUT/'flag-audit.json').write_text(json.dumps(audit,ensure_ascii=False,indent=1)+'\n')
