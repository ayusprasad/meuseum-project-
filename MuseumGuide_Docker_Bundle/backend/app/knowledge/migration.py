"""One-way conversion. Keep the source tree as an offline backup, never a live import channel."""

from contextlib import closing
import hashlib
import json
import logging
import os
from pathlib import Path
import shutil
import sqlite3
import uuid
from tempfile import NamedTemporaryFile

import pymupdf

from .. import config
from ..db.sqlite_util import connect_db
from . import storage as s
from .naming import document_name, slugify

log = logging.getLogger('museum.migrate')
VERSION = 'folder-1'
QUEUE_VERSION = 'folder-jobs-2'


def tables(db):
    return {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def record(message):
    log.info(message)
    with (config.DATA / 'folder-migration.log').open('a', encoding='utf8') as stream:
        print(s.now(), message, file=stream)


def copy_pdf(source: Path, target: Path) -> None:
    """Remove only recognized, app-generated trailing label sheets. Never edit the source."""
    with NamedTemporaryFile(dir=target.parent, suffix='.part', delete=False) as out:
        temp = Path(out.name)
    try:
        with pymupdf.open(source) as pdf:
            if not pdf.is_pdf or pdf.needs_pass:
                raise ValueError(f'Invalid or encrypted source: {source}')
            removed = 0
            while len(pdf) > 1 and pdf[-1].get_text().strip().startswith(
                ('MUSEUM QR GUIDE', 'MUSEUM-GUIDE-UPLOAD-QR')
            ):
                pdf.delete_page(-1)
                removed += 1
            if removed:
                pdf.save(temp, garbage=1, no_new_id=True)
                record(f'Removed {removed} legacy label page(s) in copy of {source}')
            else:
                shutil.copyfile(source, temp)
        if target.is_symlink() or (target.exists() and s.checksum(target) != s.checksum(temp)):
            raise FileExistsError('Migration would overwrite a different managed PDF.')
        if not target.exists():
            os.replace(temp, target)
    finally:
        temp.unlink(missing_ok=True)


def source_file(root, relative):
    if not relative:
        return None
    path = root / relative
    if path.is_symlink() or not path.resolve().is_relative_to(root.resolve()):
        raise ValueError(f'Unsafe legacy location: {relative}')
    return path if path.is_file() else None


def convert(db):
    old = tables(db)
    if 'artifacts' not in old and 'document_requests' not in old:
        return
    legacy = Path(os.getenv('KNOWLEDGE_DIR', './knowledge')).resolve()
    manifest = Path(os.getenv('KNOWLEDGE_MANIFEST', config.ROOT / 'knowledge-manifest.json'))
    seed = {r['artifact']: r['path'] for r in json.loads(manifest.read_text())} if manifest.is_file() else {}
    state = (
        dict(db.execute('SELECT artifact_id,folder FROM knowledge_state')) if 'knowledge_state' in old else {}
    )
    reviews = (
        [dict(r) for r in db.execute('SELECT * FROM document_requests')] if 'document_requests' in old else []
    )
    active = {r['artifact_id']: r for r in reviews if r['version_status'] == 'active'}
    mapped = {}
    known = set()
    missing_seeds = 0
    pending = Path(os.getenv('PENDING_UPLOAD_DIR') or config.DATA / 'document-reviews')

    def ensure(ident, old_folder, title, data):
        if ident in mapped:
            return mapped[ident]
        slug = slugify(old_folder or title or ident)
        if db.execute('SELECT 1 FROM folders WHERE folder_name=?', (slug,)).fetchone():
            slug = slug[:80].rstrip('_') + '_' + hashlib.sha256(ident.encode()).hexdigest()[:12]
        mapped[ident] = s.create(
            db, title or old_folder or ident, data.get('summary') or '', 'migration', ident=ident, slug=slug
        )
        db.execute(
            'UPDATE folders SET details=?,questions=?,source=? WHERE folder_id=?',
            (
                data.get('details') or '{}',
                data.get('questions') or '[]',
                data.get('source') or 'original',
                ident,
            ),
        )
        return mapped[ident]

    def add(folder, name, path, status, review, key):
        ident = folder['folder_id']
        slug = folder['folder_name']
        doc_id = hashlib.sha256(f'{ident}/{key}'.encode()).hexdigest()[:32]
        filename = document_name(doc_id, slug)
        target = s.directory(slug) / 'documents' / filename
        if path:
            copy_pdf(path, target)
            known.add(path.resolve())
            record(f'Imported {path} as {target}')
        elif status != 'rejected':
            raise FileNotFoundError(
                f'Cannot migrate {ident}: locate {name} in KNOWLEDGE_DIR or restore its original PDF.'
            )
        timestamp = review.get('created_at') or s.now()
        db.execute(
            """INSERT INTO documents(doc_id,folder_id,stored_filename,original_filename,file_path,
          size,sha256,status,index_status,uploaded_by,submitter_id,approved_by,manager_id,created_at,
          updated_at,decided_at,rejection_reason) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                doc_id,
                ident,
                filename,
                name,
                target.relative_to(s.ROOT).as_posix() if path else None,
                target.stat().st_size if path else review.get('size', 0),
                s.checksum(target) if path else review.get('sha', ''),
                status,
                'queued' if status == 'approved' else None,
                review.get('submitted_by') or 'migration',
                review.get('submitter_id'),
                review.get('decided_by') if status == 'approved' else None,
                review.get('manager_id'),
                timestamp,
                s.now(),
                review.get('decided_at'),
                review.get('rejection_reason'),
            ),
        )
        s.audit(db, ident, doc_id, 'migration', status)
        if key == 'primary':
            db.execute('UPDATE folders SET legacy_doc_id=? WHERE folder_id=?', (doc_id, ident))

    for row in db.execute('SELECT * FROM artifacts').fetchall() if 'artifacts' in old else []:
        a = dict(row)
        ident, name = a['id'], a['pdf']
        if a.get('deleted_at') or a.get('publication', 'published') not in ('published', 'pending'):
            record(f'Archived unpublished record {ident} in SQLite backup')
            continue
        old_folder = state.get(ident) or str(Path(seed.get(ident, name)).parent)
        if old_folder == '.':
            old_folder = a.get('title') or ident
        path = (
            source_file(legacy, Path(old_folder) / name)
            or source_file(legacy, seed.get(ident))
            or source_file(config.DATA / 'documents', name)
            or source_file(config.UPLOAD_DIR / 'processed', name)
            or source_file(legacy, name)
        )
        if not path and ident in seed and not state and 'knowledge_state' not in old:
            missing_seeds += 1
            # A removed bundled specimen must not be resurrected on a fresh install.
            record(f'Missing seed PDF {name}. Retained {ident} only in backup.')
            continue
        folder = ensure(ident, old_folder, a.get('title'), a)
        status = (
            'approved'
            if a.get('publication', 'published') == 'published' and a.get('ingest_status', 'ready') == 'ready'
            else 'pending'
        )
        add(folder, name, path, status, active.get(ident, {}), 'primary')
        # Only files already attributed by the old index inherit approval.
        if 'artifact_pages' in old:
            for (rel,) in db.execute(
                'SELECT DISTINCT path FROM artifact_pages WHERE artifact_id=?', (ident,)
            ):
                if not rel or not rel.lower().endswith('.pdf'):
                    continue
                companion = source_file(legacy, rel)
                if companion is None:
                    raise FileNotFoundError(
                        f'Cannot migrate {ident}: restore indexed PDF {rel} in KNOWLEDGE_DIR.'
                    )
                if companion.resolve() != path.resolve():
                    add(folder, companion.name, companion, status, {}, rel)

    if missing_seeds and not known:
        raise FileNotFoundError('No seed PDFs found. Check the KNOWLEDGE_DIR mount before retrying.')

    for r in reviews:
        if r['version_status'] == 'superseded' or (
            r['version_status'] == 'active' and r['artifact_id'] in mapped
        ):
            continue
        if r['version_status'] == 'active':
            continue  # Do not resurrect a retired artifact.
        if r['approval'] == 'rejected' and r['artifact_id'] not in mapped:
            # A rejected new artifact was never published. Preserve its audit trail only.
            s.audit(db, r['artifact_id'], None, r.get('decided_by') or 'migration', 'legacy rejection')
            record(f"Retained rejected request {r['id']} in SQLite backup")
            continue
        folder = ensure(r['artifact_id'], r['folder'], r['artifact_name'], {})
        path = None if r['approval'] == 'rejected' else source_file(pending, f"{int(r['id'])}/submitted.pdf")
        add(folder, r['filename'], path, r['approval'], r, f"review-{r['id']}")

    # Keep the historical tables under private names as well as in the SQLite snapshot.
    for table in (
        'artifact_pages',
        'knowledge_files',
        'knowledge_registry',
        'knowledge_state',
        'knowledge_control',
        'edges',
        'aliases',
        'nodes',
        'evidence_spans',
        'chunks',
        'web_documents',
        'web_search_cache',
        'uploads',
        'document_notifications',
        'document_requests',
        'document_audit',
        'artifacts',
    ):
        if table in old:
            record(f'Archiving legacy table {table}')
            db.execute(f'ALTER TABLE "{table}" RENAME TO "legacy_folder_1_{table}"')
    record(f'Imported {len(known)} source files. Original files retained as the migration backup.')


def migrate():
    config.DATA.mkdir(parents=True, exist_ok=True)
    s.ROOT.mkdir(parents=True, exist_ok=True)
    db_path = config.DATA / 'museum.db'
    with closing(connect_db(db_path)) as db, db:
        db.row_factory = sqlite3.Row
        if tables(db) & {'artifacts', 'document_requests'}:
            backup = config.DATA / 'before-folders.sqlite'
            if not backup.exists():
                tmp = backup.with_suffix('.tmp')
                with closing(sqlite3.connect(tmp)) as out:
                    db.backup(out)
                os.replace(tmp, backup)
                record(f'Backed up SQLite to {backup}')
        db.executescript(s.SCHEMA)
        db.execute('BEGIN IMMEDIATE')
        columns = {row[1] for row in db.execute('PRAGMA table_info(documents)')}
        additions = {
            'index_epoch': 'INTEGER NOT NULL DEFAULT 0',
            'graph_error': 'TEXT',
            'replaces_doc_id': 'TEXT',
            'origin': "TEXT NOT NULL DEFAULT 'curator'",
            'source_key': 'TEXT',
            'progress_current': 'INTEGER NOT NULL DEFAULT 0',
            'progress_total': 'INTEGER',
            'cancel_requested': 'INTEGER NOT NULL DEFAULT 0',
            'priority': 'INTEGER NOT NULL DEFAULT 10',
            'attempts': 'INTEGER NOT NULL DEFAULT 0',
            'retry_at': 'REAL',
            'graph_status': "TEXT CHECK(graph_status IN ('queued','processing','ready','failed'))",
            'graph_attempts': 'INTEGER NOT NULL DEFAULT 0',
        }
        for column, declaration in additions.items():
            if column not in columns:
                db.execute(f'ALTER TABLE documents ADD COLUMN {column} {declaration}')
        if not db.execute('SELECT 1 FROM folder_migrations WHERE name=?', (VERSION,)).fetchone():
            convert(db)
            db.execute('INSERT INTO folder_migrations VALUES (?,?)', (VERSION, s.now()))
        if not db.execute('SELECT 1 FROM folder_migrations WHERE name=?', (QUEUE_VERSION,)).fetchone():
            db.execute("UPDATE documents SET priority=0 WHERE uploaded_by='migration'")
            db.execute("UPDATE documents SET priority=20 WHERE origin='watch'")
            db.execute('INSERT INTO folder_migrations VALUES (?,?)', (QUEUE_VERSION, s.now()))
        # Re-evaluate cached descriptions once when verification rules change.
        if db.execute("INSERT OR IGNORE INTO folder_migrations VALUES (?,?)",
                      ("verified-captions-v1", s.now())).rowcount:
            db.execute("DELETE FROM artifact_descriptions")
        db.execute(s.CATALOG_VIEW)
        s.refresh_qrs(db)
    # Repeat cleanup after interruptions. Only the old private QR directory is eligible.
    directory = config.DATA / 'qrs'
    if directory.is_dir() and not directory.is_symlink():
        for path in directory.iterdir():
            if (
                path.is_file()
                and not path.is_symlink()
                and path.suffix.lower() in {'.png', '.jpg', '.jpeg', '.webp', '.svg', '.pdf'}
            ):
                archive = config.DATA / 'before-folders-qr'
                if archive.is_symlink():
                    raise ValueError('Unsafe archive directory')
                archive.mkdir(exist_ok=True)
                target = archive / path.name
                if target.exists() or target.is_symlink():
                    target = archive / f'{uuid.uuid4().hex}-{path.name}'
                path.rename(target)
                record(f'Archived legacy label {path} in {target}')
