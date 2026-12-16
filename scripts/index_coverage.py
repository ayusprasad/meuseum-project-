"""Run on a disposable application with the real read-only knowledge mount."""
import json, hashlib, time, sqlite3, sys
from pathlib import Path
from collections import defaultdict
import zxingcpp, pymupdf, numpy as np
from fastapi.testclient import TestClient
from backend.app import main,config,kg
from backend.app.rag.integrity import chunk_reference,text_hash

def coverage():
    out=Path('/out')/('coverage-'+sys.argv[1]+'.json')
    root=Path('/knowledge')
    with TestClient(main.app) as client,sqlite3.connect(config.DATA/'museum.db') as db:
        state=main.state
        model=state['models']
        rows=[];duplicates=defaultdict(set)
        for a,r in sorted(state['records'].items()):
            folder,version=db.execute('select folder,version from knowledge_state where artifact_id=?',(a,)).fetchone()
            file=root/folder/r['pdf']
            cs=state['chunks'][a]
            prefix=r['title']+'. '+' '.join(f'{k}: {v}.' for k,v in json.loads(r['details']).items())
            hashes=[text_hash(c) for c in [prefix]+[c['text'] for c in cs]]
            for h in hashes:duplicates[h].add(a)
            flags=[];payload='';chars=0
            try:
                if file.stat().st_size==0:raise ValueError('empty')
                if hashlib.sha256(file.read_bytes()).hexdigest()!=r['hash']:flags.append('stale')
                with pymupdf.open(file) as pdf:
                    chars=sum(len(p.get_text().strip()) for p in list(pdf)[:-1])
                    if chars<80:flags.append('needs_ocr')
                    pix=pdf[-1].get_pixmap(matrix=pymupdf.Matrix(1.5,1.5),colorspace=pymupdf.csGRAY)
                    hits=zxingcpp.read_barcodes(np.frombuffer(pix.samples,dtype=np.uint8).reshape(pix.height,pix.width),formats=zxingcpp.BarcodeFormat.QRCode)
                    if len(hits)!=1:flags.append('qr_count')
                    else:payload=hits[0].text.strip()
            except Exception as exc:flags.append(type(exc).__name__)
            if payload:
                while True:
                    resp=client.post('/api/scan',json={'payload':payload,'source':'camera'})
                    if resp.status_code!=429:break
                    time.sleep(3)
                if not resp.is_success or resp.json()['artifact_id']!=a:flags.append('scan_mismatch')
            bm=model.corpora[a];nv=model.indexes[a].ntotal
            if len(hashes)!=nv or nv!=len(bm['tokens']) or hashes!=bm['hashes']:flags.append('index_mismatch')
            graph=state['graphs'][a]
            if not kg.verify(db,a,version,kg.facts(graph)):flags.append('graph_error')
            if not r['summary']:flags.append('summary_missing')
            row=dict(artifact=a,file=str(file.relative_to(root)),sha=r['hash'],qr=payload,characters=chars,
                pages_indexed=sorted(set(c['page'] for c in cs)),chunks=len(hashes),vectors=nv,bm25=len(bm['tokens']),
                edges=graph.number_of_edges(),nodes=len(graph),summary=bool(r['summary']),index_version=version,flags=flags)
            if a=='CMA-165154':
                row['ownership']=[chunk_reference(a,c)['id'] for c in cs if 'Cleveland Museum of Art, Cleveland, OH' in c['text']]
            rows.append(row)
        files={str(p.relative_to(root)) for p in root.rglob('*') if p.is_file()}
        mapped={r['file'] for r in rows}
        result=dict(rows=rows,unmapped=sorted(files-mapped),orphans=sorted(mapped-files),duplicate_chunks=[sorted(s) for s in duplicates.values() if len(s)>1])
        out.write_text(json.dumps(result,indent=1,ensure_ascii=False))
        print(len(rows),{k:sum(r[k] for r in rows) for k in ('chunks','vectors','bm25','edges','nodes')},len(result['duplicate_chunks']),[r['flags'] for r in rows if r['flags']][:4])
if __name__=='__main__':coverage()
