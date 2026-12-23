"""The only constructor and parser for managed document names."""

import hashlib
import re
import unicodedata

ID = r'[A-Za-z0-9]{1,64}'
SLUG = r'[a-z0-9]+(?:_[a-z0-9]+)*'
SUPPORTED_EXTENSIONS = ('.pdf', '.docx', '.pptx', '.xlsx', '.csv', '.txt', '.md', '.jpg', '.jpeg', '.png')
_EXT_PATTERN = '|'.join(re.escape(ext.lstrip('.')) for ext in SUPPORTED_EXTENSIONS)
NOTATION = re.compile(rf'doc-({ID})-({SLUG})\.({_EXT_PATTERN})', re.ASCII)
RESERVED = re.compile(r'(?:con|prn|aux|nul|com[0-9]|lpt[0-9])')


def extension(filename: str) -> str:
    lower = filename.strip().casefold()
    for ext in SUPPORTED_EXTENSIONS:
        if lower.endswith(ext):
            return ext
    return ''


def slugify(name: str) -> str:
    raw = unicodedata.normalize('NFKD', name.strip().casefold())
    ascii_name = raw.encode('ascii', 'ignore').decode()
    slug = re.sub('[^a-z0-9]+', '_', ascii_name).strip('_')
    if not name.strip():
        raise ValueError('Enter a folder name.')
    # Retain the full display name for scripts without an ASCII transliteration.
    if not slug or len(slug) > 100 or RESERVED.fullmatch(slug):
        suffix = hashlib.sha256(raw.encode()).hexdigest()[:16]
        slug = (slug[:80].rstrip('_') or 'folder') + '_' + suffix
    return slug


def document_name(doc_id: str, folder_name: str, ext: str = '.pdf') -> str:
    if not re.fullmatch(ID, doc_id):
        raise ValueError('Document ID must contain 1–64 ASCII letters or digits.')
    ext = ext.casefold()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError('Unsupported document file type.')
    name = f'doc-{doc_id}-{folder_name}{ext}'
    if not NOTATION.fullmatch(name) or slugify(folder_name) != folder_name:
        raise ValueError('Invalid folder slug.')
    return name


def validate_name(filename: str, doc_id: str, folder_name: str) -> None:
    ext = extension(filename)
    if not ext or filename != document_name(doc_id, folder_name, ext):
        raise ValueError('Document name does not match the folder and ID.')
