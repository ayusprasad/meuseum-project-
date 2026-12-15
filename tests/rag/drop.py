"""Time one new QR-tagged PDF in a disposable copy of the collection."""
from common import *
from analysis import save
import io,shutil,sqlite3,pymupdf,qrcode
from fastapi.testclient import TestClient
from backend.app import main,config,kg
root=Path('/tmp/v2-fixture')
assert os.environ['KNOWLEDGE_DIR']==str(root)
shutil.copytree('/knowledge',root)
payload='museum:fixture:glass-v2'
buffer=io.BytesIO()
qrcode.make(payload).save(buffer,format='PNG')
doc=pymupdf.open()
page=doc.new_page()
page.insert_text((45,75),'Title: Sunset Prism\nDate: 1892\nMaker: Mara Linden\nMaterial: violet glass\nObject type: Prism\nThe prism stood beside the gallery window.')
doc.new_page().insert_image(pymupdf.Rect(60,55,370,365),stream=buffer.getvalue())
data=doc.tobytes()
with TestClient(main.app) as client:
    assert len(main.state['records'])==200 and main.state['models']
    folder=root/'new-prism'
    folder.mkdir()
    t=time.monotonic()
    (folder/'profile.pdf').write_bytes(data)
    for _ in range(360):
        if len(main.state['records'])==201:break
        time.sleep(.2)
    elapsed=round(time.monotonic()-t,2)
    assert len(main.state['records'])==201,len(main.state['records'])
    with sqlite3.connect(config.DATA/'museum.db') as db:
        a,v,p=db.execute("select artifact_id,version,vector_path from knowledge_state where folder='new-prism'").fetchone()
        assert (config.DATA/p/'vectors.faiss').is_file()
        assert kg.verify(db,a,v,kg.facts(main.state['graphs'][a]))
    info=dict(seconds=elapsed,files=1,pages=2,size=len(data),count=201)
    print(info)
    save('drop.json',info)
