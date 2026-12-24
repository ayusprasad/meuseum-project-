"""SQLite owns folder identity and publication. All managed paths are relative to STORAGE_DIR."""

from contextlib import closing, contextmanager
from datetime import datetime, timezone
import hashlib
import os
from pathlib import Path
import secrets
import sqlite3
from tempfile import NamedTemporaryFile
import uuid

from fastapi import HTTPException
import qrcode

from .. import config
from ..qr.util import decode_image
from ..db.sqlite_util import connect_db
from .naming import slugify, validate_name

ROOT = Path(os.getenv('STORAGE_DIR') or config.DATA / 'storage').resolve()
SCHEMA = """
CREATE TABLE IF NOT EXISTS folders(
    folder_id TEXT PRIMARY KEY NOT NULL, folder_name TEXT UNIQUE NOT NULL,
    display_name TEXT NOT NULL, description TEXT NOT NULL DEFAULT '',
    qr_token TEXT NOT NULL UNIQUE, qr_image_path TEXT NOT NULL UNIQUE, qr_base TEXT NOT NULL,
    created_by TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
    details TEXT NOT NULL DEFAULT '{}', questions TEXT NOT NULL DEFAULT '[]',
    source TEXT NOT NULL DEFAULT 'uploaded', legacy_doc_id TEXT);
CREATE TABLE IF NOT EXISTS documents(
    id INTEGER PRIMARY KEY AUTOINCREMENT, doc_id TEXT NOT NULL UNIQUE COLLATE NOCASE,
    folder_id TEXT NOT NULL REFERENCES folders(folder_id) ON DELETE CASCADE,
    stored_filename TEXT NOT NULL UNIQUE, original_filename TEXT NOT NULL, file_path TEXT UNIQUE,
    size INTEGER NOT NULL, sha256 TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('pending','approved','rejected','deleted')),
    index_status TEXT CHECK(index_status IN ('queued','processing','indexed','failed')),
    uploaded_by TEXT NOT NULL, submitter_id INTEGER, approved_by TEXT, manager_id INTEGER,
    created_at TEXT NOT NULL, updated_at TEXT NOT NULL, decided_at TEXT, ingested_at TEXT,
    rejection_reason TEXT, error TEXT, page_count INTEGER, has_images INTEGER NOT NULL DEFAULT 0,
    revision INTEGER NOT NULL DEFAULT 0, chunk_count INTEGER NOT NULL DEFAULT 0,
    index_epoch INTEGER NOT NULL DEFAULT 0, graph_error TEXT, replaces_doc_id TEXT,
    origin TEXT NOT NULL DEFAULT 'curator', source_key TEXT,
    progress_current INTEGER NOT NULL DEFAULT 0, progress_total INTEGER,
    cancel_requested INTEGER NOT NULL DEFAULT 0,
    priority INTEGER NOT NULL DEFAULT 10,
    attempts INTEGER NOT NULL DEFAULT 0, retry_at REAL,
    graph_status TEXT CHECK(graph_status IN ('queued','processing','ready','failed')),
    graph_attempts INTEGER NOT NULL DEFAULT 0,
    cleanup INTEGER NOT NULL DEFAULT 0, CHECK(status='approved' OR index_status IS NULL));
CREATE INDEX IF NOT EXISTS documents_folder ON documents(folder_id,status,index_status);
CREATE INDEX IF NOT EXISTS documents_queue ON documents(index_status,id);
CREATE INDEX IF NOT EXISTS documents_owner ON documents(submitter_id,id);
CREATE TABLE IF NOT EXISTS folder_audit(
    id INTEGER PRIMARY KEY, folder_id TEXT, doc_id TEXT, actor TEXT NOT NULL,
    action TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS folder_notifications(
    id INTEGER PRIMARY KEY, recipient_id INTEGER, artifact_id TEXT, request_id INTEGER,
    filename TEXT, event TEXT, message TEXT, created_at TEXT, read_at TEXT);
CREATE INDEX IF NOT EXISTS folder_recipient ON folder_notifications(recipient_id,id);
CREATE TABLE IF NOT EXISTS folder_migrations(name TEXT PRIMARY KEY, completed_at TEXT);
CREATE TABLE IF NOT EXISTS watched_sources(
    source_key TEXT PRIMARY KEY NOT NULL,
    folder_id TEXT NOT NULL REFERENCES folders(folder_id) ON DELETE CASCADE,
    doc_id TEXT NOT NULL REFERENCES documents(doc_id) ON DELETE CASCADE,
    paths_json TEXT NOT NULL,
    fingerprint TEXT NOT NULL,
    size INTEGER NOT NULL DEFAULT 0,
    seen_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS watched_sources_doc ON watched_sources(doc_id);
CREATE INDEX IF NOT EXISTS watched_content ON watched_sources(folder_id,fingerprint);
CREATE TABLE IF NOT EXISTS watched_collections(
    directory TEXT PRIMARY KEY NOT NULL,
    folder_id TEXT NOT NULL UNIQUE REFERENCES folders(folder_id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS ocr_pages(
    doc_id TEXT NOT NULL REFERENCES documents(doc_id) ON DELETE CASCADE,
    sha256 TEXT NOT NULL, page INTEGER NOT NULL,
    engine TEXT NOT NULL, confidence REAL, blur INTEGER NOT NULL,
    retake INTEGER NOT NULL, split INTEGER NOT NULL,
    PRIMARY KEY(doc_id,page)
);
-- A retired ID must never be reissued, even after deletion of its empty folder.
CREATE TABLE IF NOT EXISTS document_ids(doc_id TEXT PRIMARY KEY COLLATE NOCASE);
INSERT OR IGNORE INTO document_ids SELECT doc_id FROM documents;
CREATE TRIGGER IF NOT EXISTS reserve_document_id BEFORE INSERT ON documents
BEGIN
    INSERT INTO document_ids VALUES (NEW.doc_id);
END;

-- Absence from this table is a durable work item. A NULL caption means
-- inspected but insufficient evidence. Never use the editable staff note.
CREATE TABLE IF NOT EXISTS artifact_descriptions(
    folder_id TEXT PRIMARY KEY REFERENCES folders(folder_id) ON DELETE CASCADE,
    caption TEXT, doc_id TEXT, page INTEGER, evidence TEXT, generated_at TEXT NOT NULL);
CREATE TRIGGER IF NOT EXISTS caption_folder_change AFTER UPDATE OF display_name,details,description ON folders
BEGIN
    DELETE FROM artifact_descriptions WHERE folder_id=NEW.folder_id;
END;
CREATE TRIGGER IF NOT EXISTS caption_doc_insert AFTER INSERT ON documents WHEN NEW.status='approved'
BEGIN
    DELETE FROM artifact_descriptions WHERE folder_id=NEW.folder_id;
END;
CREATE TRIGGER IF NOT EXISTS caption_doc_delete AFTER DELETE ON documents WHEN OLD.status='approved'
BEGIN
    DELETE FROM artifact_descriptions WHERE folder_id=OLD.folder_id;
END;
CREATE TRIGGER IF NOT EXISTS caption_doc_change AFTER UPDATE OF
    folder_id,status,index_status,sha256,revision,index_epoch,has_images,cancel_requested ON documents
WHEN OLD.status='approved' OR NEW.status='approved'
BEGIN
    DELETE FROM artifact_descriptions WHERE folder_id IN (OLD.folder_id,NEW.folder_id);
END;
"""
# Compatibility projection for read-only staff analytics. A folder has no primary PDF.
CATALOG_VIEW = """
CREATE VIEW IF NOT EXISTS artifacts AS SELECT folder_id id, display_name title, details,
    description summary, questions, source, '' pdf, NULL deleted_at,
    'published' publication, unixepoch(created_at) uploaded_at FROM folders
"""
DOCS = """SELECT d.*, f.folder_name, f.display_name,
          (SELECT count(*) FROM ocr_pages o WHERE o.doc_id=d.doc_id AND o.sha256=d.sha256) ocr_count,
          (SELECT count(*) FROM ocr_pages o WHERE o.doc_id=d.doc_id AND o.sha256=d.sha256 AND o.retake) retake_count,
          (d.file_path IS NOT NULL OR EXISTS (
            SELECT 1 FROM watched_sources w WHERE w.doc_id=d.doc_id AND json_array_length(w.paths_json)=1
              AND lower(json_extract(w.paths_json,'$[0]')) LIKE '%.pdf')) has_pdf
          FROM documents d
          JOIN folders f USING(folder_id)"""
FOLDERS = """SELECT f.*, (SELECT caption FROM artifact_descriptions c WHERE c.folder_id=f.folder_id) caption,
             (SELECT count(*) FROM documents d WHERE d.folder_id=f.folder_id
             AND d.status IN ('pending','approved')) document_count,
             (SELECT d.doc_id FROM documents d WHERE d.folder_id=f.folder_id AND d.has_images
                AND d.status='approved' AND d.cancel_requested=0 AND d.index_status='indexed' ORDER BY d.id LIMIT 1) cover
             FROM folders f"""


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def database(write=False):
    with closing(connect_db(config.DATA / 'museum.db', readonly=not write)) as db, db:
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA foreign_keys=ON')
        db.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
        yield db


def audit(db, folder_id, doc_id, actor, action):
    db.execute('INSERT INTO folder_audit VALUES(NULL,?,?,?,?,?)', (folder_id, doc_id, actor, action, now()))


def folder(db, ident: str) -> dict:
    row = db.execute(FOLDERS + ' WHERE folder_id=?', (ident,)).fetchone()
    if not row:
        raise HTTPException(404, 'Folder not found.')
    return dict(row)


def document(db, ident: str, doc_id: str) -> dict:
    row = db.execute(
        DOCS + " WHERE d.folder_id=? AND doc_id=? AND status!='deleted'", (ident, doc_id)
    ).fetchone()
    if not row:
        raise HTTPException(404, 'Document not found in this folder.')
    return dict(row)


def directory(slug: str) -> Path:
    if slugify(slug) != slug:
        raise ValueError('Unsafe storage directory.')
    root = ROOT / 'folders' / slug
    for path in (root.parent, root, root / 'documents', root / 'qr', root / 'images'):
        if path.is_symlink():
            raise ValueError('Symlinks are not allowed in managed storage.')
    return root


def pdf_path(doc: dict) -> Path:
    validate_name(doc['stored_filename'], doc['doc_id'], doc['folder_name'])
    path = directory(doc['folder_name']) / 'documents' / doc['stored_filename']
    if path.is_symlink() or doc['file_path'] != path.relative_to(ROOT).as_posix():
        raise ValueError('Document location mismatch.')
    return path


def picture(doc: dict) -> Path:
    validate_name(doc['stored_filename'], doc['doc_id'], doc['folder_name'])
    return directory(doc['folder_name']) / 'images' / (doc['doc_id'] + '.png')


def checksum(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def qr_path(row: dict) -> Path:
    return directory(row['folder_name']) / 'qr' / 'folder_qr.png'


def write_qr(row: dict) -> None:
    target = qr_path(row)
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        with NamedTemporaryFile(dir=target.parent, suffix='.part', delete=False) as tmp:
            qrcode.make(row['qr_base'] + '/f/' + row['qr_token']).save(tmp, format='PNG')
        os.replace(tmp.name, target)
    finally:
        if 'tmp' in locals():
            Path(tmp.name).unlink(missing_ok=True)


def create(db, title: str, description: str, actor: str, *, ident=None, slug=None) -> dict:
    title = title.strip()
    slug = slug or slugify(title)
    ident = ident or 'F-' + uuid.uuid4().hex
    root = directory(slug)
    created = now()
    path = (root / 'qr' / 'folder_qr.png').relative_to(ROOT).as_posix()
    try:
        db.execute(
            """INSERT INTO folders(folder_id,folder_name,display_name,description,qr_token,
            qr_image_path,qr_base,created_by,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?)""",
            (
                ident,
                slug,
                title,
                description.strip(),
                secrets.token_urlsafe(32),
                path,
                config.PUBLIC_BASE_URL,
                actor,
                created,
                created,
            ),
        )
    except sqlite3.IntegrityError:
        raise HTTPException(409, 'Folder name or identifier already in use.')
    (root / 'documents').mkdir(parents=True, exist_ok=True)
    row = folder(db, ident)
    write_qr(row)
    audit(db, ident, None, actor, 'create')
    return row


def refresh_qrs(db) -> None:
    for row in db.execute('SELECT * FROM folders').fetchall():
        target = qr_path(row)
        # SQLite and file replacement cannot commit atomically. Repair a rotation
        # interrupted between the PNG rename and the database commit.
        try:
            valid = (
                not target.is_symlink()
                and target.is_file()
                and decode_image(target.read_bytes()) == config.PUBLIC_BASE_URL + '/f/' + row['qr_token']
            )
        except (OSError, ValueError):
            valid = False
        if not valid or row['qr_base'] != config.PUBLIC_BASE_URL:
            write_qr({**row, 'qr_base': config.PUBLIC_BASE_URL})
            db.execute(
                'UPDATE folders SET qr_base=? WHERE folder_id=?', (config.PUBLIC_BASE_URL, row['folder_id'])
            )


def search_status(doc):
    if doc['status'] != 'approved':
        return doc['status']
    if doc['cancel_requested'] or doc['index_status'] == 'failed':
        return 'failed'
    if doc['index_status'] == 'indexed' and doc['graph_status'] == 'ready':
        return 'graph_ready'
    if doc['index_status'] in ('processing', 'indexed') and doc['chunk_count'] > 0:
        return 'searchable'
    return 'processing' if doc['index_status'] == 'processing' else 'pending'


def snapshot(ident: str) -> tuple[dict, dict[str, str]]:
    with database() as db:
        item = folder(db, ident)
        rows = db.execute(
            """SELECT doc_id,sha256,revision,chunk_count,original_filename FROM documents
            WHERE folder_id=? AND status='approved' AND index_status IN ('processing','indexed')
              AND chunk_count>0 AND cancel_requested=0 ORDER BY doc_id""",
            (ident,),
        ).fetchall()
        approved = {row['doc_id']: row['sha256'] for row in rows}
        item['_names'] = {row['doc_id']: row['original_filename'] for row in rows}
        item['_processing'] = bool(db.execute("""SELECT 1 FROM documents WHERE folder_id=?
              AND status='approved' AND cancel_requested=0 AND index_status IN ('queued','processing') LIMIT 1""",
              (ident,)).fetchone())
        item['_search_revision'] = tuple(
            (row['doc_id'], row['revision'], row['chunk_count']) for row in rows
        )
    return item, approved
