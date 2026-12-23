from pathlib import Path as P
import hashlib,tarfile,json,sys,io
out=tarfile.open(fileobj=sys.stdout.buffer,mode='w|')
manifest={}
def add(f,key):
 if not f.is_file() or '__pycache__' in f.parts:return
 with f.open('rb') as fh:manifest[key]=hashlib.file_digest(fh,'sha256').hexdigest()
 out.add(f,key,recursive=False)
for f in P('/state/models/hub').rglob('*'):
 if 'snapshots' in f.parts or 'refs' in f.parts:add(f,str(f.relative_to('/state/models')))
site=P('/usr/local/lib/python3.12/site-packages')
for f in (site/'en_core_web_sm').rglob('*'):add(f,'python/'+str(f.relative_to(site)))
add(site/'faster_whisper/assets/silero_vad_v6.onnx','silero_vad_v6.onnx')
add(P('/usr/share/tesseract-ocr/5/tessdata/eng.traineddata'),'ocr/eng.traineddata')
b=json.dumps(manifest,indent=2).encode()
h=tarfile.TarInfo('manifest.json');h.size=len(b);out.addfile(h,io.BytesIO(b));out.close()
