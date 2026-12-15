from common import *
import pymupdf
manifest=json.loads(Path('/app/knowledge-manifest.json').read_text())
pages={s['artifact']:s['pages'] for s in read('pages')}
ordered=sorted(manifest,key=lambda x:(len(pages[x['artifact']]),sum(map(len,pages[x['artifact']]))))
rows=[]
for j in range(30):
    d=ordered[round(j*199/29)]
    with pymupdf.open(Path('/knowledge')/d['path']) as doc:
        for p in doc:
            t=p.get_text()
            rt=normal(t)
            sorted_t=normal(p.get_text(sort=True))
            rows.append(dict(file=d['path'],page=p.number+1,qr=p.number==len(doc)-1,chars=len(t),empty=not bool(rt),
                header='MUSEUM COLLECTION PROFILE' in rt,changed_order=sorted_t!=rt,
                hyphens=len(re.findall(r'\w-\s*\n\w',t)),ligatures=len(re.findall(r'[\ufb00-\ufb06]',t)),
                replacements=t.count('\ufffd'),nfkc_changed=unicodedata.normalize('NFKC',t)!=t,
                images=len(p.get_image_info()),tables=bool(re.search(r'\|',t)),lead=rt[:120],tail=rt[-72:]))
(OUT/'pdf-sample.json').write_text(json.dumps(rows,ensure_ascii=False,indent=1))
for qr in (False,True):
    subset=[x for x in rows if x['qr']==qr]
    print(qr,len(subset),{k:sum(x[k] for x in subset) for k in ('chars','empty','header','changed_order','hyphens','ligatures','replacements','nfkc_changed','images','tables')})
