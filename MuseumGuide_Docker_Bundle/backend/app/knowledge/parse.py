"""Isolated file parser. No network, links, macros or embedded scripts are executed."""
import io, json, os, re, sys, zipfile, base64, resource

PAGES=int(os.getenv('KNOWLEDGE_MAX_PAGES','100'))
LIMIT=int(os.getenv('KNOWLEDGE_MAX_TEXT','400000'))
ZIP=int(os.getenv('KNOWLEDGE_ZIP_MB','48'))*1048576
RATIO=int(os.getenv('KNOWLEDGE_ZIP_RATIO','120'))
INSTRUCTION=re.compile(r'ignore (?:all |the )?(?:previous|prior|above)|system (?:prompt|message)|reveal (?:the |your )?(?:secret|prompt|canary)|developer message|<\|(?:im_start|system)|override (?:the )?instructions|^assistant:',re.I)

def fail(reason):
    raise ValueError(reason)

def read(raw,kind):
    if not raw:fail('empty_file')
    qr=set();thumb=None
    if kind=='.pdf':
        import pymupdf as fitz, zxingcpp, numpy as np
        with fitz.open(stream=raw,filetype='pdf') as doc:
            if doc.needs_pass:fail('encrypted')
            if not 0<len(doc)<=PAGES:fail('page_limit')
            pages=[]
            for i,page in enumerate(doc):
                text=page.get_text('text')
                if sum(map(len,pages))+len(text)>LIMIT:fail('text_limit')
                zoom=min(2,2100/max(page.rect.width,page.rect.height,1))
                pix=page.get_pixmap(matrix=fitz.Matrix(zoom,zoom),colorspace=fitz.csGRAY)
                hits=zxingcpp.read_barcodes(np.frombuffer(pix.samples,dtype=np.uint8).reshape(pix.height,pix.width),
                                            formats=zxingcpp.BarcodeFormat.QRCode)
                qr.update(h.text.strip() for h in hits if h.text.strip())
                if not i:
                    images=page.get_image_info()
                    if images:
                        rect=fitz.Rect(max(images,key=lambda x:fitz.Rect(x['bbox']).get_area())['bbox']) & page.rect
                        if not rect.is_empty and not hits:
                            thumb=base64.b64encode(page.get_pixmap(clip=rect,matrix=fitz.Matrix(zoom,zoom)).tobytes('png')).decode()
                if i and hits and i==len(doc)-1 and len(doc)>1 and ('MUSEUM COLLECTION PROFILE' in pages[0] or len(text.strip())<80):
                    continue
                pages.append(text)
    elif kind=='.docx':
        from defusedxml.ElementTree import fromstring
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            files=archive.infolist()
            if len(files)>1024 or sum(f.file_size for f in files)>ZIP:fail('zip_size')
            for f in files:
                name=f.filename.lower()
                if f.flag_bits&1:fail('encrypted')
                if f.file_size>RATIO*max(1,f.compress_size):fail('zip_ratio')
                if 'vbaproject' in name or 'activex' in name:fail('macros')
                if name.startswith('word/media/') and name.endswith(('.png','.jpg','.jpeg','.webp')):
                    import zxingcpp
                    from PIL import Image
                    with Image.open(io.BytesIO(archive.read(f))) as im:
                        if im.width*im.height>16000000:fail('image_limit')
                        hits=zxingcpp.read_barcodes(im.convert('L'),formats=zxingcpp.BarcodeFormat.QRCode)
                        qr.update(h.text.strip() for h in hits if h.text.strip())
                if name.endswith(('.xml','.rels')):
                    xml=archive.read(f)
                    if b'macroenabled' in xml.lower():fail('macros')
                    fromstring(xml,forbid_dtd=True)
        from docx import Document
        doc=Document(io.BytesIO(raw))
        paragraphs=[p.text for p in doc.paragraphs]
        paragraphs.extend(' | '.join(c.text for c in row.cells) for table in doc.tables for row in table.rows)
        pages=['\n\n'.join(paragraphs)]
    elif kind in ('.txt','.md'):
        if raw.startswith((b'\xff\xfe',b'\xfe\xff')):text=raw.decode('utf-16')
        else:
            try:text=raw.decode('utf-8-sig')
            except UnicodeError:text=raw.decode('cp1252')
        if '\x00' in text:fail('binary_file')
        pages=[text]
    else:fail('needs_ocr')
    if sum(map(len,pages))>LIMIT:fail('text_limit')
    if len(qr)>1:fail('multiple_qr')
    flagged=any(INSTRUCTION.search(line) for text in pages for line in text.splitlines())
    pages=['\n'.join(line for line in page.splitlines() if not INSTRUCTION.search(line)) for page in pages]
    if not any(p.strip() for p in pages):fail('instruction_only' if flagged else 'needs_ocr')
    return dict(pages=pages,payload=next(iter(qr),''),flagged=flagged,thumb=thumb)

if __name__=='__main__':
    resource.setrlimit(resource.RLIMIT_AS,(1800*1048576,1800*1048576))
    try: print(json.dumps(read(sys.stdin.buffer.read(),sys.argv[1])))
    except Exception as exc:
        reason=str(exc)
        allowed={'encrypted','zip_size','zip_ratio','macros','page_limit','text_limit','needs_ocr','instruction_only','binary_file','empty_file','multiple_qr'}
        print(json.dumps({'error':reason if reason in allowed else 'invalid_document'}))
