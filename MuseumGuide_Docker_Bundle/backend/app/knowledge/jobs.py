"""One durable queue per SQLite catalogue, processed by the existing application worker."""

import asyncio
import base64
import json
import logging
import os
import re
import subprocess
import sys
import time
import uuid
from pathlib import Path

from ..store import pgvector
from . import descriptions, legacy, reviews, storage as s
from .naming import SUPPORTED_EXTENSIONS

log = logging.getLogger('museum.jobs')


def _give_chat_priority(state: dict) -> None:
    """Called on the worker thread only. Avoid occupying the database while yielding."""
    # Visitors get first use of the embedder. Sustained questions must
    # still allow uploads to advance on a busy museum day.
    until = time.monotonic() + 1.5
    while state.get('chat_active', 0) > 0 and not state.get('stopping') and time.monotonic() < until:
        time.sleep(0.15)
    if state.get('stopping'):
        raise InterruptedError('Worker stopped')


def _record_page(meta, row):
    """Persist OCR quality before committing a vector checkpoint so a retry can retain it."""
    if row.get('page_count'):
        meta['total'] = row['page_count']
    quality = row.get('ocr_quality')
    with s.database(bool(quality)) as db:
        current = db.execute('SELECT status,cancel_requested,revision,sha256 FROM documents WHERE doc_id=?',
                             (meta['doc_id'],)).fetchone()
        if (not current or current['status'] != 'approved' or current['cancel_requested']
                or current['revision'] != meta['revision']):
            raise RuntimeError('ingestion cancelled or superseded')
        if quality:
            db.execute("""INSERT OR REPLACE INTO ocr_pages
                (doc_id,sha256,page,engine,confidence,blur,retake,split) VALUES(?,?,?,?,?,?,?,?)""",
                       (meta['doc_id'], current['sha256'], row['page'], quality['engine'],
                        quality.get('confidence'), bool(quality.get('blur')),
                        bool(quality.get('retake')), bool(quality.get('split'))))


def pages(paths: list[Path] | Path, meta: dict, start_page: int):
    # A pipe provides backpressure during embedding. Never accumulate an entire PDF.
    paths = [paths] if isinstance(paths, Path) else paths
    with subprocess.Popen(
        [sys.executable, '-I', '-B', str(reviews.PARSER), '--start-page', str(start_page),
         *(str(path) for path in paths)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        env=reviews.parser_environment(extracting=True),
        text=True,
        encoding='utf8',
    ) as child:
        try:
            for line in child.stdout:
                row = json.loads(line)
                if 'error' in row:
                    raise ValueError(row['error'])
                meta['page_count'] = row['page']
                if row['thumb']:
                    meta['thumb'] = base64.b64decode(row['thumb'])
                if row.get('skip'):
                    continue
                _give_chat_priority(meta['state'])
                _record_page(meta, row)
                yield row['page'], row['text']
                _give_chat_priority(meta['state'])
                # Release the next page only after the current page's vectors have committed.
                child.stdin.write('\n')
                child.stdin.flush()
            if child.wait():
                raise RuntimeError('Extraction failed.')
        finally:
            if child.poll() is None:
                child.kill()


def claim():
    with s.database(True) as db:
        row = db.execute(
            s.DOCS
            + """ WHERE status='approved' AND cancel_requested=0
                     AND (index_status='queued' OR (index_status='failed' AND retry_at<=?))
                  ORDER BY d.priority DESC,d.updated_at,d.id LIMIT 1""",
            (time.time(),),
        ).fetchone()
        if row:
            db.execute(
                """UPDATE documents SET index_status='processing',attempts=attempts+1,
                   retry_at=NULL,error=NULL,updated_at=? WHERE id=?""", (s.now(), row['id'])
            )
            return dict(row, attempts=row['attempts'] + 1)


def process(doc: dict, models, state=None) -> None:
    meta = {'page_count': 0, 'thumb': None, 'doc_id': doc['doc_id'], 'revision': doc['revision'],
            'state': state or {}, 'total': doc.get('progress_total')}
    ident = doc['doc_id']
    error = None
    count = 0
    started = time.perf_counter()
    retry_at = None
    try:
        _give_chat_priority(meta['state'])
        if doc.get('origin') == 'watch':
            from . import watcher
            paths = watcher.source_paths(doc, verify=True)
            stamp = watcher._stamp(paths)
            if paths[0].suffix.lower() in ('.jpg', '.jpeg', '.png'):
                meta['total'] = len(paths)
        else:
            path = s.pdf_path(doc)
            paths = [path]
            if s.checksum(path) != doc['sha256']:
                raise ValueError('Source checksum mismatch')
        start_page = pgvector.prepare_resume(doc, models)
        stream = pages(paths, meta, start_page)

        def commit_progress(page: int, chunk_count: int) -> None:
            if doc.get('origin') == 'watch' and len(paths) == 1 and watcher._stamp(paths) != stamp:
                raise ValueError('Source checksum mismatch')
            with s.database(True) as db:
                current = db.execute(
                    'SELECT status,cancel_requested,revision FROM documents WHERE doc_id=?', (ident,)
                ).fetchone()
                if (not current or current['status'] != 'approved' or current['cancel_requested']
                        or current['revision'] != doc['revision']):
                    raise RuntimeError('ingestion cancelled or superseded')
                db.execute(
                    """UPDATE documents SET progress_current=?,progress_total=?,chunk_count=?,updated_at=?
                       WHERE doc_id=?""", (page, meta['total'], chunk_count, s.now(), ident),
                )

        try:
            count = pgvector.index_document_resumable(
                doc, stream, models, start_page=start_page, on_page=commit_progress
            )
        finally:
            stream.close()
        if not count:
            raise ValueError('No readable text')
        if doc.get('origin') == 'watch' and watcher._stamp(paths) != stamp:
            raise ValueError('Source checksum mismatch')
        with s.database(True) as db:
            # A delete or second reindex may have committed while the model was running.
            updated = db.execute(
                """UPDATE documents SET index_status='indexed',page_count=?,progress_current=?,progress_total=?,
                chunk_count=?,has_images=?,error=NULL,cancel_requested=0,graph_status='queued',graph_attempts=0,graph_error=NULL,
                updated_at=?,ingested_at=?
                WHERE id=? AND status='approved' AND revision=? AND cancel_requested=0
                    AND index_status='processing'""",
                (
                    meta['page_count'],
                    meta['page_count'],
                    meta['page_count'],
                    count,
                    int(bool(meta['thumb'])),
                    s.now(),
                    s.now(),
                    doc['id'],
                    doc['revision'],
                ),
            )
            if updated.rowcount:
                image = s.picture(doc)
                if meta['thumb']:
                    image.parent.mkdir(exist_ok=True)
                    temp = image.with_suffix('.part')
                    try:
                        temp.write_bytes(meta['thumb'])
                        os.replace(temp, image)
                    finally:
                        temp.unlink(missing_ok=True)
                else:
                    image.unlink(missing_ok=True)
                reviews.notify(db, doc, 'indexed', [doc['submitter_id']])
                log.info('Index complete doc=%s pages=%d chunks=%d elapsed_ms=%.1f',
                         ident, meta['page_count'], count, (time.perf_counter()-started)*1000)
                return
            cancelled = db.execute("""SELECT 1 FROM documents WHERE id=? AND revision=?
                                   AND cancel_requested=1""", (doc['id'], doc['revision'])).fetchone()
            if cancelled:
                raise RuntimeError('ingestion cancelled')
        # A delete or replacement may have committed during page indexing.
        pgvector.delete_document(ident, version=doc)
        return
    except Exception as exc:
        if isinstance(exc, InterruptedError) and meta['state'].get('stopping'):
            # Startup recovery requeues the checkpoint. A normal launcher stop
            # should not publish a failed document or consume a retry.
            return
        log.error('Index interrupted doc=%s cause=%s attempt=%d', ident, type(exc).__name__, doc['attempts'])
        try:
            with s.database() as db:
                current = db.execute('SELECT status,revision,cancel_requested FROM documents WHERE doc_id=?',
                                     (ident,)).fetchone()
            if (not current or current['status'] != 'approved' or current['revision'] != doc['revision']
                    or str(exc) == 'Source checksum mismatch'):
                pgvector.delete_document(ident, version=doc)
        except Exception:
            log.error('Could not clean a superseded index doc=%s', ident)
        error = (
            'Source is missing or has changed. Keep OneDrive files available locally.'
            if isinstance(exc, (FileNotFoundError, PermissionError)) or str(exc) == 'Source checksum mismatch'
            else 'No readable text. Check the source file or OCR.'
            if str(exc) in ('No readable text', 'Document has no usable text', 'ocr_failed')
            else 'Could not index document. Check the file and services, then retry.'
        )
        if (not isinstance(exc, ValueError) or str(exc) == 'ocr_failed') and doc['attempts'] < 4:
            retry_at = time.time() + 5 * 2 ** (doc['attempts'] - 1)
    # Keep committed page checkpoints for retry. Failed rows are excluded from retrieval.
    if error:
        with s.database(True) as db:
            updated = db.execute(
                """UPDATE documents SET index_status='failed',
                error=CASE WHEN cancel_requested THEN 'Ingestion cancelled' ELSE ? END,
                retry_at=CASE WHEN cancel_requested THEN NULL ELSE ? END,updated_at=?
                WHERE id=? AND revision=? AND status='approved' AND index_status='processing'""",
                (error, retry_at, s.now(), doc['id'], doc['revision']),
            )
            if updated.rowcount and not retry_at:
                reviews.notify(db, doc, 'failed', [doc['submitter_id']])


def retry_cleanup():
    with s.database() as db:
        items = list(db.execute(s.DOCS + ' WHERE cleanup=1'))
    for row in items:
        try:
            reviews.cleanup(dict(row))
        except Exception as exc:
            # SQLite already revoked access. Leave this row pending for the next sweep.
            log.warning('Document cleanup pending doc=%s cause=%s', row['doc_id'], type(exc).__name__)


def _quarantine(path: Path, folder: str) -> None:
    """Preserve an interrupted upload for inspection during single-writer startup."""
    try:
        if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(s.ROOT):
            return
        root = s.ROOT / 'recovered'
        directory = root / folder
        if root.is_symlink() or directory.is_symlink():
            raise ValueError('Unsafe recovery directory')
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        target = directory / path.name
        if target.is_symlink() or target.exists():
            target = directory / (uuid.uuid4().hex + path.suffix)
        path.rename(target)
        log.warning('Quarantined interrupted upload in recovered storage')
    except (OSError, ValueError) as exc:
        log.warning('Upload quarantine pending cause=%s', type(exc).__name__)


def recover():
    """Run once on startup with a single writer. Repair crashes at cross-store boundaries."""
    repair_legacy_fonts()
    with s.database(True) as db:
        db.execute("""UPDATE documents SET index_status='failed',error='Ingestion cancelled',retry_at=NULL
                      WHERE cancel_requested=1 AND index_status IN ('processing','queued')""")
        db.execute("""UPDATE documents SET index_status='queued', attempts=max(0,attempts-1)
                      WHERE index_status='processing'""")
        db.execute("""UPDATE documents SET graph_status='queued', graph_attempts=max(0,graph_attempts-1)
                      WHERE graph_status='processing' AND index_status='indexed'""")
        expected = {r['doc_id']: dict(r) for r in db.execute(s.DOCS + " WHERE status='approved'")}
        pending_cleanup = {r[0] for r in db.execute('SELECT doc_id FROM documents WHERE cleanup=1')}
        actual = pgvector.inventory()
        for key, row in expected.items():
            if row['index_status'] != 'indexed':
                continue
            try:
                if row.get('origin') == 'watch':
                    from . import watcher
                    watcher.source_paths(row, verify=True)
                    valid = True
                else:
                    valid = s.checksum(s.pdf_path(row)) == row['sha256'] and (
                        not row['has_images'] or s.picture(row).is_file()
                    )
            except (ValueError, OSError) as exc:
                if row.get('origin') == 'watch':
                    # A missing mount or cloud-only source is not proof of deletion.
                    if str(exc) != 'Source checksum mismatch':
                        continue
                valid = False
            if not valid or not matches(row, actual.get(key)):
                requeue(db, row, 'startup-index-repair')
    # Retired documents with a durable cleanup record get exactly one retry below.
    for key in actual.keys() - expected.keys() - pending_cleanup:
        pgvector.delete_document(key)
    retry_cleanup()
    incoming = s.ROOT / '.incoming'
    if not incoming.is_symlink():
        for path in incoming.glob('*'):
            # Preflight requires the real extension. Recognize both old tempfile
            # names and the explicit upload prefix, leaving unrelated files alone.
            if path.suffix == '.part' or (path.suffix in SUPPORTED_EXTENSIONS
                    and re.fullmatch(r'(?:tmp|museum-upload-)[a-z0-9_]{8}', path.stem)):
                _quarantine(path, '.incoming')
    # A process may die after a filesystem rename but before the SQLite commit.
    # Quarantine rather than erase anything not owned by the committed catalogue.
    with s.database() as db:
        slugs = {r[0] for r in db.execute('SELECT folder_name FROM folders')}
        pictures = {
            s.picture(dict(item)) for item in db.execute(s.DOCS + " WHERE status='approved' AND has_images=1")
        }
        owned = {r[0] for r in db.execute('SELECT file_path FROM documents WHERE file_path IS NOT NULL')}
    for pattern in ('*/qr/*.part', '*/images/*.part', '*/images/*.png', '*/documents/doc-*.part'):
        for file in (s.ROOT / 'folders').glob(pattern):
            if file not in pictures and file.resolve().is_relative_to(s.ROOT):
                log.warning('Removing interrupted write %s', file)
                file.unlink(missing_ok=True)
    for label in (s.ROOT / 'folders').glob('*/qr/folder_qr.png'):
        if label.parent.parent.name not in slugs and label.resolve().is_relative_to(s.ROOT):
            log.warning('Removing uncommitted folder label %s', label)
            label.unlink(missing_ok=True)
    for path in (s.ROOT / 'folders').glob('*/documents/doc-*.*'):
        if path.suffix.casefold() in SUPPORTED_EXTENSIONS and path.relative_to(s.ROOT).as_posix() not in owned:
            _quarantine(path, path.parent.parent.name)


def repair_legacy_fonts():
    marker = 'unicode-fonts-v1'
    with s.database() as db:
        if db.execute('SELECT 1 FROM folder_migrations WHERE name=?', (marker,)).fetchone():
            return
        docs = [dict(d) for d in db.execute(s.DOCS + """ WHERE status='approved' AND cancel_requested=0
                AND d.index_epoch=0 AND (d.chunk_count>0 OR d.index_status='indexed')""")]
    complete = True
    for row in docs:
        try:
            if row['origin'] == 'watch':
                from . import watcher
                paths = watcher.source_paths(row, verify=True)
            else:
                paths = [s.pdf_path(row)]
            if not any(p.suffix.lower() == '.pdf' and legacy.needs_reextraction(p) for p in paths):
                continue
        except (OSError, ValueError):
            complete = False
            continue
        with s.database(True) as db:
            requeue(db, row, 'legacy-font-ocr')
    if complete:
        with s.database(True) as db:
            db.execute('INSERT OR IGNORE INTO folder_migrations VALUES (?,?)', (marker, s.now()))


def requeue(db, row, reason):
    changed = db.execute("""UPDATE documents SET index_epoch=index_epoch+1, revision=revision+1,
        index_status='queued', attempts=0, retry_at=NULL, error=NULL, graph_error=NULL,
        graph_status=NULL, graph_attempts=0, progress_current=0, chunk_count=0, updated_at=?
        WHERE id=? AND status='approved' AND revision=? AND cancel_requested=0""",
        (s.now(), row['id'], row['revision']))
    if changed.rowcount:
        s.audit(db, row['folder_id'], row['doc_id'], 'indexer', reason)
        log.info('Queued %s for %s', row['doc_id'], reason)


def matches(row, entry):
    # Diagnostics reads sqlite3.Row directly, while workers use dicts.
    row = dict(row)
    return bool(
        entry
        and entry['chunk_count']
        and entry['chunk_count'] == row['chunk_count']
        and entry.get('chunk_version') == pgvector.CHUNK_VERSION
        and entry.get('index_epoch', 0) == row.get('index_epoch', 0)
        and entry.get('last_chunk', row['chunk_count'] - 1) == row['chunk_count'] - 1
        and entry.get('last_page', row['page_count']) == row['page_count']
        and entry['doc_name'] == row['stored_filename']
        and all(entry[k] == row[k] for k in ('sha256', 'folder_id', 'folder_name'))
        and entry.get('embed_model') == os.getenv('EMBEDDING_MODEL', 'bge-m3')
    )


def reconcile():
    """Repair missing derived data without resetting good or in-flight jobs."""
    with s.database() as db:
        docs = [dict(r) for r in db.execute(s.DOCS + """ WHERE status='approved' AND cancel_requested=0
                  AND (index_status IS NULL OR index_status='indexed')""")]
    inventory = pgvector.inventory()
    for doc in docs:
        record = inventory.get(doc['doc_id'])
        if doc['index_status'] is None or not matches(doc, record):
            with s.database(True) as db:
                requeue(db, doc, 'periodic-index-repair')
        elif doc['graph_status'] is None or (doc['graph_status'] == 'ready' and
                record.get('graph_cursor') != doc['chunk_count']):
            with s.database(True) as db:
                db.execute("""UPDATE documents SET graph_status='queued',graph_error=NULL,graph_attempts=0
                            WHERE id=? AND revision=? AND status='approved' AND index_status='indexed'
                            AND (graph_status IS NULL OR graph_status='ready')""", (doc['id'], doc['revision']))
    # Exhausted graph retries cool down before a new set of attempts.
    # This also recovers from a prolonged outage without re-embedding.
    with s.database(True) as db:
        db.execute("""UPDATE documents SET graph_status='queued',graph_attempts=0
                      WHERE status='approved' AND index_status='indexed' AND cancel_requested=0
                      AND graph_status='failed' AND graph_attempts>=3
                      AND unixepoch(updated_at) < unixepoch('now','-30 minutes')""")


async def _maintenance(state):
    while not state.get('stopping'):
        try:
            await asyncio.to_thread(retry_cleanup)
            await asyncio.to_thread(reconcile)
        except Exception:
            log.exception('Catalogue reconciliation failed. Retrying in 60 seconds.')
        await asyncio.sleep(60)


async def _worker(state):
    while not state.get('stopping'):
        doc = None
        try:
            doc = await asyncio.to_thread(claim)
            if doc:
                await asyncio.to_thread(process, doc, state['models'], state)
                continue
        except Exception:
            log.exception('Folder worker interrupted. Retrying after recovery.')
            await asyncio.sleep(5)
            if doc:
                with s.database(True) as db:
                    db.execute("""UPDATE documents SET index_status='queued' WHERE index_status='processing'
                               AND id=? AND revision=?""", (doc['id'], doc['revision']))
        await asyncio.sleep(1)


async def run(state):
    # Separate SQLite transactions claim distinct jobs. A large scanned book
    # cannot block the next upload or the periodic repair sweep.
    async with asyncio.TaskGroup() as tasks:
        tasks.create_task(_maintenance(state))
        tasks.create_task(descriptions.run(state))
        for _ in range(2):
            tasks.create_task(_worker(state))
