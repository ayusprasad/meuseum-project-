"""Polling import for collection folders mounted from the host."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import re
from pathlib import Path
import stat
import time
import uuid

from . import storage as s
from .naming import slugify, document_name

log = logging.getLogger('museum.watcher')
SUPPORTED = {'.pdf', '.docx', '.pptx', '.xlsx', '.csv', '.txt', '.md', '.jpg', '.jpeg', '.png'}
PAGE_IMAGE = re.compile(r'^(?P<title>.+?)(?:[_ -]page[_ -]?|[_ -])(?P<page>\d{1,6})$', re.I)
NUMBERED_IMAGE = re.compile(r'^\d{1,6}$')


def root_path() -> Path:
    return Path(os.getenv('DOCS_DIR') or s.ROOT.parent / 'documents').expanduser().absolute()


def _available(root: Path) -> bool:
    if root.is_symlink() or not root.is_dir():
        return False
    if os.getenv('DOCS_REQUIRE_MOUNT', 'false').casefold() not in {'1', 'true', 'yes'} or root.is_mount():
        return True
    # os.path.ismount misses bind mounts on the same Linux filesystem.
    try:
        with open('/proc/self/mountinfo', encoding='utf8') as mounts:
            for line in mounts:
                mount = re.sub(r'\\([0-7]{3})', lambda m: chr(int(m[1], 8)), line.split()[4])
                if Path(mount) == root:
                    return True
    except (OSError, IndexError):
        pass
    return False


def _inside(path: Path, root: Path) -> bool:
    try:
        return path.resolve(strict=True).is_relative_to(root.resolve(strict=True))
    except (OSError, RuntimeError):
        return False


def _rel(path: Path, root: Path) -> str:
    if (path.parent.parent != root or path.parent.is_symlink() or path.is_symlink()
            or not _inside(path, root) or not path.is_file()):
        raise ValueError('Source must be a regular file below DOCS_DIR')
    return path.relative_to(root).as_posix()


def _groups(collection: Path, root: Path) -> list[dict] | None:
    try:
        files = sorted((p for p in collection.iterdir()
                        if p.suffix.lower() in SUPPORTED and not p.name.startswith('~$')
                        and stat.S_ISREG(p.lstat().st_mode)), key=lambda p: (p.name.casefold(), p.name))
    except OSError:
        return None
    groups: dict[str, list[Path]] = {}
    standalone: list[Path] = []
    numeric_images = []
    for path in files:
        if path.suffix.lower() not in {'.jpg', '.jpeg', '.png'}:
            standalone.append(path)
            continue
        match = PAGE_IMAGE.fullmatch(path.stem)
        if match:
            groups.setdefault(match['title'].strip(' _-') or collection.name, []).append(path)
        elif NUMBERED_IMAGE.fullmatch(path.stem):
            numeric_images.append(path)
        else:
            standalone.append(path)
    if len(numeric_images) > 1:
        groups[f'{collection.name} pages'] = numeric_images
    else:
        standalone.extend(numeric_images)
    result = []
    for title, paths in groups.items():
        ordered = sorted(paths, key=lambda p: (
            int((PAGE_IMAGE.fullmatch(p.stem) or re.fullmatch(r'(?P<page>\d+)', p.stem))['page']),
            p.name.casefold()))
        key = collection.name + '/' + title.casefold().strip()
        result.append(dict(key=key, title=title, paths=ordered))
    for path in standalone:
        result.append(dict(key=collection.name + '/' + path.name.casefold(), title=path.stem, paths=[path]))
    return result


def scan(root: Path) -> tuple[list[dict], bool] | None:
    """None means the mount is unavailable, so callers must preserve prior rows."""
    if not _available(root):
        return None
    records = []
    complete = True
    try:
        collections = sorted((p for p in root.iterdir() if stat.S_ISDIR(p.lstat().st_mode)),
                             key=lambda p: (p.name.casefold(), p.name))
        for collection in collections:
            if not _inside(collection, root):
                complete = False
                continue
            groups = _groups(collection, root)
            if groups is None:
                complete = False
                continue
            keys = set()
            for group in groups:
                try:
                    group['relative_paths'] = [_rel(path, root) for path in group['paths']]
                    # Distinct case-sensitive Linux names may share a Windows key.
                    if group['key'] in keys:
                        group['key'] += '#' + hashlib.sha256(group['relative_paths'][0].encode()).hexdigest()
                    keys.add(group['key'])
                    group['size_stamp'] = _stamp(group['paths'])
                    records.append(group)
                except (OSError, ValueError):
                    complete = False
    except OSError:
        return None
    return records, complete


def _stamp(paths: list[Path]) -> tuple:
    result = []
    for path in paths:
        info = path.stat()
        if getattr(info, 'st_file_attributes', 0) & (stat.FILE_ATTRIBUTE_OFFLINE | 0x400000):
            raise OSError('Cloud-only source')
        result.append((path.name, info.st_size, info.st_mtime_ns, info.st_ctime_ns, info.st_ino))
    return tuple(result)


def _hashes(paths: list[Path], root: Path, *, legacy=False) -> tuple[str, int, str | None]:
    """Name-independent content identity. Frame photo lengths so page boundaries matter."""
    digest = hashlib.sha256()
    old = hashlib.sha256() if legacy else None
    total = 0
    before = _stamp(paths)
    if len(paths) > 1:
        digest.update(b'museum-photo-pages-v1\0')
    for path in paths:
        rel = _rel(path, root)
        if old:
            old.update(rel.encode('utf-8') + b'\0')
        with path.open('rb') as stream:
            if len(paths) > 1:
                digest.update(os.fstat(stream.fileno()).st_size.to_bytes(8, 'big'))
            while block := stream.read(1024 * 1024):
                digest.update(block)
                if old:
                    old.update(block)
                total += len(block)
    if before != _stamp(paths):
        raise OSError('Source changed while hashing')
    return digest.hexdigest(), total, old.hexdigest() if old else None


def fingerprint(paths: list[Path], root: Path) -> tuple[str, int]:
    digest, size, _ = _hashes(paths, root)
    return digest, size


def _paths(root: Path, manifest: str) -> list[Path]:
    relatives = json.loads(manifest)
    if not isinstance(relatives, list) or not relatives:
        raise ValueError('Watched source manifest is invalid')
    paths = []
    for relative in relatives:
        path = root / relative
        _rel(path, root)
        paths.append(path)
    return paths


def source_paths(doc: dict, *, verify=False, pdf=False) -> list[Path]:
    root = root_path()
    if not _available(root):
        raise FileNotFoundError('Watched mount unavailable')
    with s.database() as db:
        rows = db.execute("""SELECT w.paths_json,w.fingerprint FROM watched_sources w
            JOIN documents d USING(doc_id,folder_id) WHERE d.doc_id=? AND d.sha256=?
            ORDER BY w.source_key""", (doc['doc_id'], doc['sha256'])).fetchall()
    mismatch = False
    for manifest, expected in rows:
        try:
            paths = _paths(root, manifest)
            if pdf and (len(paths) != 1 or paths[0].suffix.lower() != '.pdf'):
                continue
            if verify:
                digest, _, old = _hashes(paths, root, legacy=True)
                if expected not in (digest, old):
                    mismatch = True
                    continue
            return paths
        except (OSError, ValueError):
            continue
    if mismatch:
        raise ValueError('Source checksum mismatch')
    raise FileNotFoundError('No readable registered source')


def _ensure_folder(title: str) -> dict:
    slug = slugify(title)
    with s.database(True) as db:
        owner = db.execute('SELECT folder_id FROM watched_collections WHERE directory=?', (title,)).fetchone()
        if owner:
            return s.folder(db, owner[0])
        row = db.execute(s.FOLDERS + ' WHERE folder_name=?', (slug,)).fetchone()
        if row and db.execute('SELECT 1 FROM watched_collections WHERE folder_id=?', (row['folder_id'],)).fetchone():
            # For example two distinct subdirectories "A-B" and "A B" both slugify to "a_b".
            slug = slug[:80].rstrip('_') + '_' + hashlib.sha256(title.encode()).hexdigest()[:16]
            row = None
        folder = dict(row) if row else s.create(
            db, title, 'Automatically watched collection folder.', 'folder watcher', slug=slug
        )
        db.execute('INSERT INTO watched_collections VALUES(?,?)', (title, folder['folder_id']))
        return folder


def _detach(db, key: str, doc_id: str, *, replacing=False) -> None:
    db.execute('DELETE FROM watched_sources WHERE source_key=?', (key,))
    other = db.execute('SELECT source_key,paths_json FROM watched_sources WHERE doc_id=? ORDER BY source_key LIMIT 1',
                       (doc_id,)).fetchone()
    if other:
        title = Path(json.loads(other['paths_json'])[0]).stem
        db.execute("""UPDATE documents SET source_key=?,original_filename=?
            WHERE doc_id=? AND source_key=? AND origin='watch'""", (other['source_key'], title, doc_id, key))
    elif not replacing:
        db.execute("""UPDATE documents SET status='deleted',index_status=NULL,cleanup=1,revision=revision+1,
                      updated_at=? WHERE doc_id=? AND origin='watch'""", (s.now(), doc_id))
        s.audit(db, None, doc_id, 'folder watcher', 'source removed')


def _ingest(group: dict, root: Path) -> None:
    paths = group['paths']
    collection_title = paths[0].parent.name
    source_key = group['key']
    if group.get('size_stamp') and _stamp(paths) != tuple(group['size_stamp']):
        raise OSError('Source changed since scan')
    digest, size, previous = _hashes(paths, root, legacy=True)
    folder = _ensure_folder(collection_title)
    paths_json = json.dumps(group['relative_paths'], ensure_ascii=False)
    now = s.now()
    with s.database(True) as db:
        existing = db.execute('SELECT * FROM watched_sources WHERE source_key=?', (source_key,)).fetchone()
        if existing and existing['folder_id'] == folder['folder_id'] and existing['fingerprint'] in (digest, previous):
            # Upgrade path-dependent v1 hashes in-place. Existing index identities and checkpoints stay valid.
            db.execute('UPDATE watched_sources SET seen_at=?,paths_json=?,fingerprint=? WHERE source_key=?',
                       (now, paths_json, digest, source_key))
            return
        duplicate = db.execute(
            """SELECT w.doc_id FROM watched_sources w JOIN documents d USING(doc_id,folder_id)
               WHERE w.folder_id=? AND w.fingerprint=? AND d.origin='watch' AND d.status='approved' LIMIT 1""",
            (folder['folder_id'], digest),
        ).fetchone()
        # Keep the ID of a revised sole source. Editing an alias must not mutate its siblings' document.
        reuse = existing and not duplicate and existing['folder_id'] == folder['folder_id'] and not db.execute(
            'SELECT 1 FROM watched_sources WHERE doc_id=? AND source_key!=?', (existing['doc_id'], source_key)
        ).fetchone()
        if duplicate:
            doc_id = duplicate['doc_id']
        elif reuse:
            doc_id = existing['doc_id']
        else:
            doc_id = uuid.uuid4().hex
        stored = document_name(doc_id, folder['folder_name'])
        if existing:
            _detach(db, source_key, existing['doc_id'], replacing=bool(reuse))
        if not duplicate:
            if reuse:
                db.execute('DELETE FROM ocr_pages WHERE doc_id=?', (doc_id,))
                db.execute("""UPDATE documents SET original_filename=?,file_path=NULL,size=?,sha256=?,status='approved',
                    index_status='queued',uploaded_by='folder watcher',submitter_id=NULL,approved_by='folder watcher',
                    updated_at=?,revision=revision+1,index_epoch=index_epoch+1,chunk_count=0,error=NULL,graph_error=NULL,origin='watch',source_key=?,
                    progress_current=0,progress_total=NULL,cancel_requested=0,graph_status=NULL,graph_attempts=0,
                    page_count=NULL,has_images=0,priority=20,attempts=0,retry_at=NULL,cleanup=0
                    WHERE doc_id=? AND origin='watch'""", (group['title'], size, digest, now, source_key, doc_id))
            else:
                db.execute("""INSERT INTO documents(doc_id,folder_id,stored_filename,original_filename,file_path,size,sha256,
                    status,index_status,uploaded_by,submitter_id,approved_by,manager_id,created_at,updated_at,revision,
                    origin,source_key,graph_status,priority) VALUES(?,?,?,?,NULL,?,?,'approved','queued','folder watcher',NULL,
                    'folder watcher',NULL,?,?,0,'watch',?,'queued',20)""",
                    (doc_id, folder['folder_id'], stored, group['title'], size, digest, now, now, source_key))
        db.execute('INSERT OR REPLACE INTO watched_sources(source_key,folder_id,doc_id,paths_json,fingerprint,size,seen_at) VALUES(?,?,?,?,?,?,?)',
                   (source_key, folder['folder_id'], doc_id, paths_json, digest, size, now))
        s.audit(db, folder['folder_id'], doc_id, 'folder watcher', 'watch import')
    log.info('Watched source queued: collection=%s doc=%s pages=%d', folder['folder_name'], doc_id, len(paths))


def _remove_missing(root: Path, seen: set[str]) -> None:
    if not _available(root):
        return
    with s.database(True) as db:
        rows = db.execute('SELECT source_key,doc_id FROM watched_sources').fetchall()
        for row in rows:
            if row['source_key'] in seen:
                continue
            collection = root / row['source_key'].split('/', 1)[0]
            if not collection.is_symlink() and collection.is_dir() and _inside(collection, root):
                _detach(db, row['source_key'], row['doc_id'])


class Poller:
    """Require two stable observations before indexing or retiring a source."""

    def __init__(self, root: Path):
        self.root = root
        self.observations = {}
        self.previous = None
        self.recheck = max(1, int(os.getenv('DOCS_REHASH_SECONDS', '300')))

    def poll(self):
        prior, self.previous = self.previous, None
        result = scan(self.root)
        if result is None:
            self.observations.clear()
            log.warning('Collection directory unavailable. Preserving prior indexed files.')
            return
        groups, complete = result
        seen = set()
        for group in groups:
            key = group['key']
            seen.add(key)
            stamp = group['size_stamp']
            previous_stamp, checked = self.observations.get(key, (None, None))
            if previous_stamp != stamp:
                self.observations[key] = (stamp, None)
                continue
            if checked is not None and time.monotonic() - checked < self.recheck:
                continue
            try:
                _ingest(group, self.root)
                self.observations[key] = (stamp, time.monotonic())
            except (OSError, ValueError):
                complete = False
                self.observations.pop(key, None)
        for key in self.observations.keys() - seen:
            self.observations.pop(key)
        if not complete:
            log.warning('Incomplete collection scan. Check permissions and keep OneDrive files available locally.')
            return
        if prior is not None:
            _remove_missing(self.root, seen | prior)
        self.previous = seen


async def run(state: dict) -> None:
    poller = Poller(root_path())
    interval = max(1.0, float(os.getenv('DOCS_POLL_SECONDS', '5')))
    log.info('Watching collection directory')
    while not state.get('stopping'):
        try:
            await asyncio.to_thread(poller.poll)
        except Exception as exc:
            log.error('Collection scan failed (%s). Previous sources remain intact.', type(exc).__name__)
        await asyncio.sleep(interval)
