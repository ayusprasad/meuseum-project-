"""Identify pre-Unicode Devanagari text layers and OCR their rendered glyphs."""
import os
import re
from pathlib import Path


FONT = re.compile(rb'chanakya|kruti[-_ ]?dev|devlys|bhartiya[-_ ]?hindi|walkman[-_ ]?hindi|shusha', re.I)


def needs_reextraction(path: Path) -> bool:
    # Cheap preflight for PDFs indexed before the font fix. Never open
    # untrusted PDFs in the server process with a native rendering library.
    tail = b''
    with path.open('rb') as source:
        while block := source.read(512 * 1024):
            contents = tail + block
            if FONT.search(contents):
                return True
            tail = contents[-64:]
    return False


def legacy_page(page, text):
    if not text.strip() or not any(FONT.search(f[3].encode()) for f in page.get_fonts()):
        return False
    import pymupdf
    blocks = page.get_text('dict', flags=pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES)['blocks']
    return any(FONT.search(span['font'].encode()) and re.search('[a-zA-Z]', span['text'])
               and not re.search('[\u0900-\u097f]', span['text'])
               for block in blocks for line in block.get('lines', ()) for span in line['spans'])


def recognize(pixels, size):
    from PIL import Image
    if __package__:
        from .ocr import _tesseract, read_table
    else:
        from ocr import _tesseract, read_table
    data = os.getenv('KNOWLEDGE_TESSDATA', '/usr/share/tesseract-ocr/5/tessdata')
    image = Image.frombytes('L', size, pixels)
    text, score = read_table(_tesseract(image, 'hin+eng', data, '--psm', '6', 'tsv'))
    return text, dict(engine='tesseract-hin', confidence=score, blur=False, retake=score < 65, split=False)
