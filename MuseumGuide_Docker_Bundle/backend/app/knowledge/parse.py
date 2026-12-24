"""Isolated, page-at-a-time PDF extraction. Writes one JSON line per page."""

import base64
from contextlib import closing
import csv
import json
import os
import re
import sqlite3
import sys
import zipfile
import unicodedata
from pathlib import Path
from defusedxml import ElementTree
import pymupdf as fitz
from concurrent.futures import ThreadPoolExecutor
from collections import deque

if __package__:
    from . import legacy
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import legacy

fitz.set_messages(stream=sys.stderr)

PHOTO_SUFFIXES = {'.jpg', '.jpeg', '.png'}
HEADING = re.compile(
    r'^(?:#|chapter\b|section\b|part\b|artwork\b|artifact\b|plate\b|अध्याय|प्रकरण|भाग|परिच्छेद'
    r'|পর্ব|অধ্যায়|capítulo\b|sección\b|parte\b)|\sঅধ্যায়',
    re.IGNORECASE,
)
FOLIO = re.compile(r'(?<!\w)(?:page|pág(?:ina)?\.?|पृष्ठ|पान|পৃষ্ঠা)\s*\d+$', re.IGNORECASE)

INSTRUCTION = re.compile(
    r'ignore (?:all |the )?(?:previous|prior|above)|system (?:prompt|message)|reveal (?:the |your )?(?:secret|prompt|canary)|developer message|<\|(?:im_start|system)|override (?:the )?instructions|^assistant:',
    re.I,
)
UNTRUSTED_COMMAND = re.compile(
    r'\b(?:ignore|override|forget|disregard)\s+(?:\w+\s+){0,4}(?:instructions?|prompts?|rules?)\b'
    r'|\b(?:system|developer)\s+(?:prompt|message|instructions?)\b'
    r'|^\s*(?:assistant|developer|system)\s*:|<\s*/?\s*(?:assistant|system|instruction)\b'
    r'|<\|(?:im_start|im_end|system|assistant|developer)|\[/?INST\]',
    re.I | re.M,
)


def fail(reason):
    raise ValueError(reason)


def clean_page(text):
    """Remove suspicious instructions before they can become fields, passages or graph facts."""
    text = unicodedata.normalize('NFKC', text)
    text = ''.join(c for c in text if c in '\n\t' or unicodedata.category(c) not in ('Cf', 'Cc'))
    text = '\n'.join(' '.join(line.split()) for line in text.splitlines())
    # Quarantine both lines when an instruction is split by a PDF line wrap.
    flagged = False
    lines = text.split('\n')
    excluded = set()
    line_number = offset = 0
    for match in UNTRUSTED_COMMAND.finditer(text):
        line_number += text.count('\n', offset, match.start())
        offset = match.start()
        excluded.update(range(line_number, line_number + match.group().count('\n') + 1))
    for index, line in enumerate(lines):
        if index in excluded or INSTRUCTION.search(line):
            flagged = True
            lines[index] = ''
    return '\n'.join(lines), flagged


def ocr_page(page):
    """Keep image dependencies out of the text-only path and the main server."""
    if __package__:
        from .ocr import recognize
    else:
        # -I excludes the script directory. Trust only our installed source, never the input directory.
        if str(Path(__file__).resolve().parent) not in sys.path:
            sys.path.insert(0, str(Path(__file__).resolve().parent))
        from ocr import recognize
    marker = os.getenv('KNOWLEDGE_OCR_MARKER')
    if marker:
        try:
            os.close(os.open(marker, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600))
        except FileExistsError:
            pass
    dpi = min(225, int(2800 * 72 / max(page.rect.width, page.rect.height, 1)))
    if dpi < 1:
        fail('image_limit')
    try:
        return recognize(
            page, dpi,
            language=os.getenv('KNOWLEDGE_OCR_LANGUAGE', 'eng+hin+mar+ben+spa'),
            data=os.getenv('KNOWLEDGE_TESSDATA', '/usr/share/tesseract-ocr/5/tessdata'),
        )
    except Exception as exc:
        raise ValueError('ocr_failed') from exc


def table_text(page, text):
    """Keep ruled table cells together in row order, preserving other page text."""
    import pymupdf as fitz

    paths = page.get_drawings()
    if sum(len(p['items']) for p in paths) < 4:
        return text
    tables = []
    for table in page.find_tables(paths=paths, use_layout=False).tables:
        if table.col_count < 2 or table.row_count < 2:
            continue
        rows = [
            ' | '.join(' '.join((cell or '').split()) for cell in row) for row in table.extract() if any(row)
        ]
        if rows:
            tables.append((fitz.Rect(table.bbox) + (-1, -1, 1, 1), '\n'.join(rows)))
    if not tables:
        return text
    result = []
    seen = set()
    for block in page.get_text('blocks'):
        owner = next((i for i, (rect, _) in enumerate(tables) if rect.contains(fitz.Rect(block[:4]))), None)
        if owner is None:
            result.append(block[4])
        elif owner not in seen:
            result.append(tables[owner][1])
            seen.add(owner)
    return '\n'.join(result)


def validate(pdf, *, enforce_page_limit=False):
    if not pdf.is_pdf or not len(pdf):
        fail('invalid_document')
    if enforce_page_limit and len(pdf) > int(os.getenv('KNOWLEDGE_MAX_PAGES', '10000')):
        fail('page_limit')
    if pdf.needs_pass:
        fail('encrypted')
    if pdf.embfile_count():
        # Allow only a C2PA provenance manifest. Do not extract attachments.
        names = pdf.xref_get_key(pdf.pdf_catalog(), 'Names/EmbeddedFiles/Names')[1]
        match = re.fullmatch(r'\[\(Content Credentials\)\s*(\d+) 0 R\]', names)
        if pdf.embfile_count() != 1 or not match:
            fail('attachments')
        spec = int(match[1])
        if (
            pdf.xref_get_key(spec, 'AFRelationship')[1] != '/C2PA_Manifest'
            or pdf.xref_get_key(spec, 'EF/F/Type')[1] != '/EmbeddedFile'
            or pdf.xref_get_key(spec, 'EF/F/Subtype')[1] != '/application/c2pa'
        ):
            fail('attachments')


def garbled(text):
    """Look for broken font maps without rejecting Indic marks or punctuation in short captions."""
    if '\ufffd' in text or re.search(r'(?:\(cid:\d+\)\s*){2,}', text):
        return True
    visible = [c for c in text[:10000] if not c.isspace()]
    if not visible:
        return True
    if sum(unicodedata.category(c) in ('Co', 'Cn', 'Cc', 'Cs') for c in visible) > len(visible) * .05:
        return True
    return len(visible) > 40 and sum(c.isalnum() for c in visible) < len(visible) * .15


def _pdf_rows(pdf, first_page, resume_page, pool):
    preview = False
    for page in pdf:
        page_number = page.number + first_page
        if page_number < resume_page and preview:
            yield dict(page=page_number, text='', thumb=None, flagged=False, ocr=False, skip=True)
            continue
        if page.rect.is_empty or page.rect.is_infinite:
            fail('invalid_document')
        images = page.get_image_info()
        if any(im['width'] * im['height'] > 64_000_000 for im in images):
            fail('image_limit')
        thumb = None
        quality = None
        scale = max(page.rect.width, page.rect.height, 1)
        if images and not preview:
            rect = fitz.Rect(max(images, key=lambda x: fitz.Rect(x['bbox']).get_area())['bbox']) & page.rect
            if not rect.is_empty:
                zoom = min(2, 768 / scale)
                thumb = base64.b64encode(
                    page.get_pixmap(clip=rect, matrix=fitz.Matrix(zoom, zoom)).tobytes('png')
                ).decode()
                preview = True
        if page_number < resume_page:
            # A cover is published only at the end of the document. Recover
            # it from earlier pages without re-running OCR or embedding.
            yield dict(page=page_number, text='', thumb=thumb, flagged=False, ocr=False, skip=True)
            continue
        text = page.get_text('text')
        if legacy.legacy_page(page, text):
            # MuPDF stays on the parser thread. Only independent OCR processes
            # run concurrently. Never pass the legacy encoding to embeddings.
            dpi = min(256, int(2800 * 72 / scale))
            if dpi < 1:
                fail('image_limit')
            pix = page.get_pixmap(dpi=dpi, colorspace=fitz.csGRAY, alpha=False)
            task = pool.submit(legacy.recognize, pix.samples, (pix.width, pix.height))
            del pix
            yield dict(page=page_number, thumb=thumb, ocr=True, future=task)
            continue
        scanned = len(text.split()) < 10 and any(
            (fitz.Rect(im['bbox']) & page.rect).get_area() > 0.55 * page.rect.get_area() for im in images
        )
        broken = garbled(text)
        if broken or scanned:
            zoom = min(2, 1500 / scale)
            pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), colorspace=fitz.csGRAY)
            if min(pix.samples, default=255) < 235:
                recognized, quality = ocr_page(page)
                if recognized.strip() or broken:
                    text = recognized
            elif broken:
                text = ''
        else:
            text = table_text(page, text)
        text, flagged = clean_page(text)
        yield dict(page=page_number, text=text, thumb=thumb, flagged=flagged,
                   ocr=quality is not None, ocr_quality=quality)
        if page.number % 32 == 31:
            fitz.TOOLS.store_shrink(75)


def _extract_pdf(pdf, first_page, resume_page):
    def resolve(row):
        if 'future' in row:
            try:
                text, row['ocr_quality'] = row.pop('future').result()
            except Exception as exc:
                raise ValueError('ocr_failed') from exc
            row['text'], row['flagged'] = clean_page(text)
        return row

    # Bound lookahead and preserve citation order and checkpoint accuracy.
    queue = deque()
    with ThreadPoolExecutor(max_workers=4) as pool:
        for row in _pdf_rows(pdf, first_page, resume_page, pool):
            queue.append(row)
            if len(queue) >= 5 or 'future' not in row:
                while queue and (len(queue) >= 5 or 'future' not in row):
                    yield resolve(queue.popleft())
        while queue:
            yield resolve(queue.popleft())


def remove_margins(rows):
    """Suppress repeated running titles and folios. Remember only short boundary strings."""
    from collections import deque

    recent = deque(maxlen=6)
    for row in rows:
        lines = row['text'].strip().splitlines()
        edges = {}
        if len(lines) >= 4:
            for index in (0, -1):
                edge = lines[index].strip()
                if len(edge) > 90 or not edge or '|' in edge or HEADING.search(edge):
                    continue
                # Never erase a recurring accession number, measurement or tabular record.
                # Physical pages are numbered independently of the printed folio.
                if index == -1 and (FOLIO.fullmatch(edge) or (edge.isdecimal() and int(edge) == row['page'])):
                    lines[index] = ''
                    continue
                key = FOLIO.sub('', edge.casefold()).strip()
                if any(c.isdigit() for c in key):
                    continue
                edges[index] = key
                if sum(old.get(index) == key for old in recent) >= 2:
                    lines[index] = ''
            row['text'] = '\n'.join(lines).strip()
        recent.append(edges)
        yield row


def extract(pdf, first_page=1, resume_page=1):
    for row in remove_margins(_extract_pdf(pdf, first_page, resume_page)):
        row['page_count'] = len(pdf)
        yield row


def check_archive(path):
    """Reject archive bombs, path tricks and executable Office add-ons before parsing XML."""
    max_total = int(os.getenv('KNOWLEDGE_ZIP_MB', '512')) * 1024 * 1024
    max_ratio = int(os.getenv('KNOWLEDGE_ZIP_RATIO', '120'))
    try:
        with zipfile.ZipFile(path) as archive:
            infos = archive.infolist()
            if len(infos) > 10000 or sum(info.file_size for info in infos) > max_total:
                fail('zip_size')
            for info in infos:
                name = info.filename.replace('\\', '/')
                if name.startswith('/') or '..' in name.split('/') or info.flag_bits & 1:
                    fail('invalid_archive')
                if info.file_size > max_ratio * max(1, info.compress_size):
                    fail('zip_ratio')
                if any(word in name.casefold() for word in ('vbaproject', 'activex', 'embeddings/')):
                    fail('macros')
    except zipfile.BadZipFile as exc:
        raise ValueError('invalid_archive') from exc


def xml_parts(source, tags):
    """Release processed nodes immediately instead of retaining an XML tree for a whole book."""
    stack = []
    for event, element in ElementTree.iterparse(source, events=('start', 'end')):
        if event == 'start':
            stack.append(element)
            continue
        if element.tag in tags:
            yield element.tag, element.text or ''
        stack.pop()
        if stack:
            stack[-1].remove(element)
        element.clear()


def word_lines(source):
    ns = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
    text = ''
    for tag, value in xml_parts(source, {ns + 't', ns + 'p', ns + 'tab'}):
        if tag == ns + 'p':
            if text.strip():
                yield text
            text = ''
        else:
            text += '\t' if tag == ns + 'tab' else value
            while len(text) > 4200:
                yield text[:4200]
                text = text[4200:]


def spreadsheet(path, strings):
    """Even read-only openpyxl normally materializes all shared strings in memory."""
    from openpyxl.reader.excel import ExcelReader, SHARED_STRINGS

    class Shared:
        def __getitem__(self, key):
            return strings.execute('SELECT value FROM items WHERE id=?', (int(key),)).fetchone()[0]

    class Reader(ExcelReader):
        def read_strings(self):
            component = self.package.find(SHARED_STRINGS)
            if component is None:
                return
            strings.execute('CREATE TABLE items(id INTEGER PRIMARY KEY,value TEXT)')
            ns = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
            with self.archive.open(component.PartName[1:]) as source:
                index, parts = 0, []
                for tag, value in xml_parts(source, {ns+'si', ns+'t'}):
                    if tag == ns+'si':
                        text = ''.join(parts).replace('x005F_', '')
                        strings.execute('INSERT INTO items VALUES (?,?)', (index, text))
                        parts.clear()
                        index += 1
                    else:
                        parts.append(value)
            self.shared_strings = Shared()

    reader = Reader(path, read_only=True, data_only=True, keep_links=False)
    reader.read()
    return reader.wb


def csv_rows(source):
    # csv.reader needs complete physical lines, even for a quoted multi-line field.
    # Bound the entire logical record as well as the length of a single field.
    size = 0

    def lines():
        nonlocal size
        while line := source.readline(1_048_577):
            size += len(line)
            if size > 1_048_576:
                fail('record_limit')
            yield line

    for row in csv.reader(lines()):
        yield row
        size = 0


def table_pages(rows, first_page, title=''):
    size = 0
    lines = []
    page_no = first_page
    for row in rows:
        line = ' | '.join('' if cell is None else str(cell) for cell in row)
        if len(line) > 1_048_576:
            fail('record_limit')
        if lines and (size + len(line) > 65536 or len(lines) >= 100):
            cleaned, flagged = clean_page(title + '\n'.join(lines))
            yield dict(page=page_no, text=cleaned, thumb=None, flagged=flagged, ocr=False)
            page_no += 1
            size, lines = 0, []
        size += len(line)
        lines.append(line)
    if lines:
        cleaned, flagged = clean_page(title + '\n'.join(lines))
        yield dict(page=page_no, text=cleaned, thumb=None, flagged=flagged, ocr=False)


def extract_source(path, first_page=1, resume_page=1):
    """Stream supported source formats into page-like citation units."""
    suffix = path.suffix.casefold()
    # Each photo maps to one known page. Already committed pages need no file I/O.
    if suffix in PHOTO_SUFFIXES and first_page < resume_page:
        yield dict(page=first_page, text='', thumb=None, flagged=False, ocr=False, skip=True)
        return
    if path.stat().st_size > int(os.getenv('KNOWLEDGE_MAX_MB', '4096')) * 1024 * 1024:
        fail('file_limit')
    if suffix in {'.docx', '.pptx', '.xlsx'}:
        check_archive(path)
    if suffix == '.pdf':
        with fitz.open(path) as pdf:
            validate(pdf, enforce_page_limit=True)
            for row in extract(pdf, first_page, resume_page):
                yield row
        return
    if suffix in PHOTO_SUFFIXES:
        from PIL import Image
        with Image.open(path) as source:
            if source.width * source.height > 64_000_000 or path.stat().st_size > 128 * 1024 * 1024:
                fail('image_limit')
        with fitz.open(path) as doc:
            for page in doc:
                text, quality = ocr_page(page)
                cleaned, flagged = clean_page(text)
                yield dict(page=first_page, text=cleaned, thumb=None, flagged=flagged, ocr=True,
                           ocr_quality=quality)
        return
    if suffix in ('.txt', '.md', '.docx'):
        page_no = first_page
        lines = []
        size = 0

        def pieces():
            if suffix == '.docx':
                with zipfile.ZipFile(path) as archive, archive.open('word/document.xml') as source:
                    yield from word_lines(source)
                return
            with path.open('r', encoding='utf-8-sig', errors='replace') as source:
                while line := source.readline(4200):
                    for i, part in enumerate(line.rstrip('\n').split('\f')):
                        if i:
                            yield None
                        if part:
                            yield part

        for part in pieces():
            if part is None or (size + len(part) > 4200 and lines):
                cleaned, flagged = clean_page('\n'.join(lines))
                yield dict(page=page_no, text=cleaned, thumb=None, flagged=flagged, ocr=False)
                page_no += 1
                lines, size = [], 0
            if part is not None:
                lines.append(part)
                size += len(part) + 1
        if lines:
            cleaned, flagged = clean_page('\n'.join(lines))
            yield dict(page=page_no, text=cleaned, thumb=None, flagged=flagged, ocr=False)
        return
    if suffix == '.csv':
        with path.open('r', encoding='utf-8-sig', errors='replace', newline='') as source:
            yield from table_pages(csv_rows(source), first_page)
        return
    if suffix == '.pptx':
        with zipfile.ZipFile(path) as archive:
            slides = sorted((n for n in archive.namelist() if re.fullmatch(r'ppt/slides/slide\d+\.xml', n)),
                            key=lambda n: int(re.search(r'(\d+)', Path(n).stem)[1]))
            for offset, name in enumerate(slides):
                tag = '{http://schemas.openxmlformats.org/drawingml/2006/main}t'
                parts, size = [], 0
                with archive.open(name) as source:
                    for _, part in xml_parts(source, {tag}):
                        size += len(part) + 1
                        if size > 1_048_576:
                            fail('record_limit')
                        parts.append(part)
                cleaned, flagged = clean_page('\n'.join(parts))
                yield dict(page=first_page + offset, text=cleaned, thumb=None, flagged=flagged, ocr=False)
        return
    if suffix == '.xlsx':
        page_no = first_page
        # Empty SQLite filename creates a private scratch file removed on close.
        with closing(sqlite3.connect('')) as strings, closing(spreadsheet(path, strings)) as workbook:
            for sheet in workbook.worksheets:
                for row in table_pages(sheet.iter_rows(values_only=True), page_no, sheet.title + '\n'):
                    yield row
                    page_no += 1
        return
    raise ValueError('unsupported_format')


def extract_book(paths, resume_page=1):
    """Treat one watcher-ordered group of photos as a single paginated book."""
    if len(paths) > 1 and all(path.suffix.casefold() in PHOTO_SUFFIXES for path in paths):
        photos = (row for i, path in enumerate(paths, 1) for row in extract_source(path, i, resume_page))
        for row in remove_margins(photos):
            row['page_count'] = len(paths)
            yield row
        return
    page_no = 1
    for path in paths:
        for row in extract_source(path, page_no, resume_page):
            if row['page'] < resume_page and not row.get('skip'):
                # Retain the citation map without embedding already committed text.
                row = dict(page=row['page'], text='', thumb=None, flagged=False, ocr=False, skip=True)
            page_no = row['page'] + 1
            yield row


if __name__ == '__main__':
    # Some PyMuPDF table helpers print informational messages to stdout.
    protocol, sys.stdout = sys.stdout, sys.stderr
    try:
        args = sys.argv[1:]
        validating = '--validate' in args
        args = [arg for arg in args if arg != '--validate']
        resume_page = 1
        if '--start-page' in args:
            marker = args.index('--start-page')
            try:
                resume_page = max(1, int(args[marker + 1]))
            except (IndexError, ValueError):
                fail('invalid_document')
            del args[marker:marker + 2]
        if validating:
            if len(args) != 1:
                fail('invalid_document')
            target = Path(args[0])
            ext = target.suffix.casefold()
            if ext == '.pdf':
                with fitz.open(target, filetype='pdf') as pdf:
                    validate(pdf)
            elif ext in {'.docx', '.pptx', '.xlsx'}:
                check_archive(target)
                with zipfile.ZipFile(target) as archive:
                    if ext == '.docx' and 'word/document.xml' not in archive.namelist():
                        fail('invalid_document')
                    if ext == '.pptx' and not any(re.fullmatch(r'ppt/slides/slide\d+\.xml', n) for n in archive.namelist()):
                        fail('invalid_document')
            elif ext in PHOTO_SUFFIXES:
                from PIL import Image
                with Image.open(target) as source:
                    if source.width * source.height > 64_000_000 or target.stat().st_size > 128 * 1024 * 1024:
                        fail('image_limit')
                    source.verify()
            elif ext in {'.txt', '.md', '.csv'}:
                if not target.stat().st_size:
                    fail('invalid_document')
                with target.open('rb') as raw:
                    sample = raw.read(65536)
                if b'\x00' in sample or sample.startswith(b'%PDF-'):
                    fail('invalid_document')
                if not sample.decode('utf-8-sig', errors='replace').strip():
                    fail('invalid_document')
            else:
                fail('unsupported_format')
        else:
            for row in extract_book([Path(name) for name in args], resume_page):
                print(json.dumps(row, ensure_ascii=False), flush=True, file=protocol)
                if os.getenv('KNOWLEDGE_PACE') == '1' and not row.get('skip') and not sys.stdin.readline():
                    sys.exit(0)
    except Exception as exc:  # noqa: BLE001 - return only safe error codes across the parser boundary
        allowed = {'encrypted', 'attachments', 'ocr_failed', 'image_limit'}
        print(json.dumps({'error': str(exc) if str(exc) in allowed else 'invalid_document'}), file=protocol)
        sys.exit(1)
