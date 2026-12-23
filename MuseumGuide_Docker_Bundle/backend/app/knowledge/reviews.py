"""Document lifecycle. Only a committed approval makes an indexing job eligible."""

import hashlib
import logging
import os
from pathlib import Path
import secrets
import sqlite3
import subprocess
import sys
from tempfile import NamedTemporaryFile
from typing import BinaryIO

from fastapi import HTTPException
from sqlalchemy import select

from .. import config
from ..db import mysql
from ..store import pgvector
from . import storage as s
from .naming import SUPPORTED_EXTENSIONS, document_name, extension

PARSER = Path(__file__).with_name('parse.py')
log = logging.getLogger('museum.documents')


def parser_environment(*, extracting: bool = False) -> dict[str, str]:
    """Give the document process only its runtime and format settings."""
    allowed = {
        'PATH', 'SYSTEMROOT', 'LANG', 'LC_ALL', 'LC_CTYPE', 'TMPDIR', 'TEMP', 'TMP',
        'OMP_NUM_THREADS', 'OMP_THREAD_LIMIT', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS',
        'KNOWLEDGE_ZIP_MB', 'KNOWLEDGE_ZIP_RATIO',
    }
    if extracting:
        allowed.update({
            'KNOWLEDGE_MAX_MB', 'KNOWLEDGE_MAX_PAGES', 'KNOWLEDGE_OCR_LANGUAGE',
            'KNOWLEDGE_OCR_MARKER', 'KNOWLEDGE_TESSDATA', 'STORAGE_DIR',
            'KNOWLEDGE_PADDLE_PYTHON', 'KNOWLEDGE_PADDLE_LANG',
            'KNOWLEDGE_PADDLE_VL', 'KNOWLEDGE_PADDLE_TIMEOUT',
        })
    env = {key: os.environ[key] for key in allowed if key in os.environ}
    if extracting:
        env['KNOWLEDGE_PACE'] = '1'
    return env


def name(actor):
    return actor.get('display_name') or actor['username']


def managers():
    if not config.MYSQL_ENABLED:
        return []
    users = mysql.users
    try:
        with mysql.rw_connection() as conn:
            return [
                r[0]
                for r in conn.execute(
                    select(users.c.id).where(users.c.role == 'MANAGER', users.c.is_active.is_(True))
                )
            ]
    except Exception:
        log.warning('Could not notify managers. Submission remains in queue.')
        return []


def notify(db, row, event, recipients):
    for recipient in set(recipients):
        if recipient is not None:
            db.execute(
                """INSERT INTO folder_notifications(recipient_id,artifact_id,request_id,
              filename,event,message,created_at) VALUES(?,?,?,?,?,?,?)""",
                (
                    recipient,
                    row['folder_id'],
                    row['id'],
                    row['original_filename'],
                    event,
                    f"{row['original_filename']} · {event}",
                    s.now(),
                ),
            )


def stage(stream: BinaryIO, destination: BinaryIO, ext: str = '.pdf') -> tuple[int, str]:
    digest = hashlib.sha256()
    block = stream.read(1024 * 1024)
    if not block:
        raise HTTPException(422, 'Choose a non-empty supported document.')
    if ext == '.pdf' and not block.startswith(b'%PDF-'):
        raise HTTPException(422, 'Choose a PDF document.')
    tail = b''
    while block:
        destination.write(block)
        digest.update(block)
        tail = (tail[-4096:] + block)[-4096:]
        block = stream.read(1024 * 1024)
    if ext == '.pdf' and b'%%EOF' not in tail:
        raise HTTPException(422, 'Choose a complete PDF.')
    destination.flush()
    os.fsync(destination.fileno())
    return destination.tell(), digest.hexdigest()


def submit(actor: dict, ident: str, filename: str, stream: BinaryIO, doc_id: str | None = None,
           *, replaces_doc_id=None, deduplicate=False) -> dict:
    original = filename.replace('\\', '/').rsplit('/', 1)[-1]
    ext = extension(original)
    if not ext or any(ord(c) < 32 for c in original):
        allowed = ', '.join(SUPPORTED_EXTENSIONS)
        raise HTTPException(422, f'Choose a supported document ({allowed}).')
    doc_id = secrets.token_hex(16) if doc_id is None else doc_id
    with s.database() as db:
        folder = s.folder(db, ident)
    try:
        stored = document_name(doc_id, folder['folder_name'], ext)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    location = s.directory(folder['folder_name']) / 'documents' / stored
    incoming = s.ROOT / '.incoming'
    if incoming.is_symlink():
        raise HTTPException(503, 'Upload staging unavailable.')
    incoming.mkdir(mode=0o700, exist_ok=True)
    installed = False
    try:
        with NamedTemporaryFile(dir=incoming, prefix='museum-upload-', suffix=ext, delete=False) as temp:
            size, sha = stage(stream, temp, ext)
        # Structural preflight only. Never run extraction on a pending document.
        try:
            result = subprocess.run(
                [sys.executable, '-I', '-B', str(PARSER), temp.name, '--validate'],
                env=parser_environment(),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=90,
            )
        except subprocess.TimeoutExpired as exc:
            raise HTTPException(422, 'Document validation timed out.') from exc
        if result.returncode:
            raise HTTPException(422, 'Choose a readable document without encryption or unsafe attachments.')
        recipients = managers()
        with s.database(True) as db:
            s.folder(db, ident)
            if replaces_doc_id:
                prior = s.document(db, ident, replaces_doc_id)
                if prior['status'] != 'approved' or prior['origin'] == 'watch':
                    raise HTTPException(409, 'Select an approved uploaded document to replace.')
                replaces_doc_id = prior['doc_id']
            if deduplicate and db.execute("""SELECT 1 FROM documents WHERE folder_id=?
                    AND sha256=? AND status IN ('approved','pending') LIMIT 1""", (ident, sha)).fetchone():
                raise HTTPException(409, 'This document is already pending or approved in this folder.')
            timestamp = s.now()
            if location.exists() or location.is_symlink():
                raise HTTPException(409, 'This document ID is already in use.')
            try:
                db.execute(
                    """INSERT INTO documents(doc_id,folder_id,stored_filename,original_filename,
                    file_path,size,sha256,status,uploaded_by,submitter_id,created_at,updated_at,replaces_doc_id)
                    VALUES(?,?,?,?,?,?,?,'pending',?,?,?,?,?)""",
                    (
                        doc_id,
                        ident,
                        stored,
                        original,
                        location.relative_to(s.ROOT).as_posix(),
                        size,
                        sha,
                        name(actor),
                        actor['id'],
                        timestamp,
                        timestamp,
                        replaces_doc_id,
                    ),
                )
            except sqlite3.IntegrityError:
                raise HTTPException(409, 'This document ID is already in use.')
            row = s.document(db, ident, doc_id)
            notify(db, row, 'pending', recipients)
            s.audit(db, ident, doc_id, name(actor), 'submitted')
            os.replace(temp.name, location)
            installed = True
        return row
    except BaseException:
        if installed:
            location.unlink(missing_ok=True)
        raise
    finally:
        if 'temp' in locals():
            Path(temp.name).unlink(missing_ok=True)


def cleanup(row: dict):
    """Retryable outbox. Access is revoked in SQLite before touching other stores."""
    with s.database() as db:
        replaced = db.execute("SELECT 1 FROM folder_audit WHERE action='superseded' AND doc_id=?",
                              (row['doc_id'],)).fetchone()
    if row['file_path']:
        if replaced:
            archive = s.ROOT / '.versions'
            archive.mkdir(mode=0o700, exist_ok=True)
            target = archive / row['stored_filename']
            if not target.exists():
                os.replace(s.pdf_path(row), target)
            if s.checksum(target) != row['sha256']:
                raise ValueError('Archived PDF checksum mismatch')
        else:
            s.pdf_path(row).unlink(missing_ok=True)
    s.picture(row).unlink(missing_ok=True)
    pgvector.delete_document(row['doc_id'])
    with s.database(True) as db:
        db.execute('DELETE FROM ocr_pages WHERE doc_id=?', (row['doc_id'],))
        db.execute(
            """UPDATE documents SET file_path=NULL,cleanup=0,chunk_count=0,has_images=0
                      WHERE id=? AND cleanup=1""",
            (row['id'],),
        )


def decide(actor: dict, ident: str, doc_id: str, action: str, reason: str = '') -> dict:
    previous = None
    with s.database(True) as db:
        item = s.document(db, ident, doc_id)
        if action not in ('approve', 'reject', 'delete'):
            raise HTTPException(422, 'Unknown decision.')
        if action != 'delete' and item['status'] != 'pending':
            raise HTTPException(409, 'This document has already been reviewed.')
        status = {'approve': 'approved', 'reject': 'rejected', 'delete': 'deleted'}[action]
        timestamp = s.now()
        if action == 'approve' and not s.pdf_path(item).is_file():
            raise HTTPException(409, 'Missing staged PDF.')
        if action == 'approve' and item['replaces_doc_id']:
            previous = s.document(db, ident, item['replaces_doc_id'])
            if previous['status'] != 'approved' or previous['origin'] == 'watch':
                raise HTTPException(409, 'Previous document has changed. Review this upload again.')
            # Revoke the former revision in the same commit as publication.
            db.execute("""UPDATE documents SET status='deleted', index_status=NULL, graph_status=NULL,
                        cleanup=1,revision=revision+1,updated_at=? WHERE id=?""", (timestamp, previous['id']))
            s.audit(db, ident, previous['doc_id'], name(actor), 'superseded')
        db.execute(
            """UPDATE documents SET status=?, index_status=?, approved_by=COALESCE(?,approved_by),
            manager_id=?,decided_at=?,updated_at=?,rejection_reason=?,cleanup=?,revision=revision+1
            WHERE id=?""",
            (
                status,
                'queued' if action == 'approve' else None,
                name(actor) if action == 'approve' else None,
                actor['id'],
                timestamp,
                timestamp,
                reason.strip() if action == 'reject' else None,
                int(action != 'approve'),
                item['id'],
            ),
        )
        if action == 'delete' or previous:
            db.execute(
                """UPDATE folders SET details='{}',questions='[]',description='',legacy_doc_id=NULL
                WHERE folder_id=? AND legacy_doc_id=?""",
                (ident, (previous or item)['doc_id']),
            )
        notify(db, item, status, [item['submitter_id']])
        s.audit(db, ident, item['doc_id'], name(actor), action)
    if previous:
        try:
            cleanup(previous)
        except Exception as exc:
            log.error('Previous revision cleanup pending doc=%s cause=%s', previous['doc_id'], type(exc).__name__)
    if action != 'approve':
        try:
            cleanup(item)
        except Exception as exc:
            log.error('Cleanup queued doc=%s cause=%s', item['doc_id'], type(exc).__name__)
            raise HTTPException(503, 'Access revoked. Storage cleanup will retry automatically.') from exc
    with s.database() as db:
        return {'status': 'deleted'} if action == 'delete' else s.document(db, ident, doc_id)


def reindex(ident=None, actor='command') -> int:
    with s.database(True) as db:
        if ident is not None:
            s.folder(db, ident)
        count = db.execute(
            """UPDATE documents SET index_status='queued',error=NULL,updated_at=?,
                    cancel_requested=0,attempts=0,retry_at=NULL,graph_status='queued',graph_attempts=0,
                    revision=revision+1,index_epoch=index_epoch+1,chunk_count=0,progress_current=0
                    WHERE status='approved' AND (? IS NULL OR folder_id=?)""",
            (s.now(), ident, ident),
        ).rowcount
        s.audit(db, ident, None, actor, 'reindex')
        return count
