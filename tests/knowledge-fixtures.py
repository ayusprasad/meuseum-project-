"""Write only under the disposable /fixtures mount."""
import io,zipfile,qrcode,pymupdf
from docx import Document
from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.utils import ImageReader
from pathlib import Path
root=Path('/fixtures')
out=io.BytesIO()
qrcode.make('museum:fixture:glass-019').save(out,format='PNG')
c=Canvas(str(root/'profile.pdf'))
for j,line in enumerate(['Title: Sunset Prism','Date: 1892','Maker: Mara Linden','Material: violet glass',
                         'Object type: Prism','Dimensions: 23 x 17 cm','The prism stood beside the western gallery window.']):
    c.drawString(40,740-j*26,line)
c.showPage()
c.drawImage(ImageReader(out),80,470,240,240)
c.save()
with pymupdf.open(root/'profile.pdf') as doc:
    doc.save(root/'locked.pdf',encryption=pymupdf.PDF_ENCRYPT_AES_256,user_pw='test-fixture',owner_pw='fixture-owner')
for label in ['Sundial','Moonlight']:
    doc=Document()
    doc.add_paragraph('Inscription: '+label)
    doc.save(root/(label+'.docx'))
with zipfile.ZipFile(root/'ratio.docx','w',zipfile.ZIP_DEFLATED) as z:
    z.writestr('word/document.xml','a'*160000)

