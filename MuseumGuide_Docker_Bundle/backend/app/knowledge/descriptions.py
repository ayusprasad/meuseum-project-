"""Backfill and refresh visitor captions outside the request and indexing paths."""

import asyncio
import logging

from ..store import pgvector
from . import captions, storage

log = logging.getLogger('museum.descriptions')


def pending():
    with storage.database() as db:
        return [row[0] for row in db.execute("""
            SELECT folder_id FROM folders
            EXCEPT SELECT folder_id FROM artifact_descriptions
        """)]


def _snapshot(db, ident):
    row = db.execute(storage.FOLDERS + ' WHERE f.folder_id=?', (ident,)).fetchone()
    if not row:
        return None
    documents = [dict(d) for d in db.execute("""
        SELECT doc_id,sha256,revision,index_epoch,page_count FROM documents
        WHERE folder_id=? AND status='approved' AND index_status='indexed'
          AND chunk_count>0 AND cancel_requested=0 ORDER BY id
    """, (ident,))]
    return dict(row), documents


def refresh(ident):
    with storage.database() as db:
        snapshot = _snapshot(db, ident)
    if not snapshot:
        return
    folder, docs = snapshot
    # A folder can contain several objects. Anchor a caption to the document
    # supplying the image. Never describe another document's cover.
    keys = [(d['doc_id'], n, d['sha256']) for d in docs
            if not folder['cover'] or d['doc_id'] == folder['cover']
            for n in range(1, min(d['page_count'] or 1, 12) + 1)]
    texts = pgvector.sources_batch(ident, keys) if keys else {}
    pages = [dict(doc_id=doc, page=n, text=texts[doc, n])
             for doc, n, _ in keys if texts.get((doc, n))]
    result = captions.describe(folder, pages) if pages else None
    # A curator may withdraw, rename or replace an item during generation.
    with storage.database(True) as db:
        if _snapshot(db, ident) != snapshot:
            return
        data = result or {}
        db.execute("""INSERT OR REPLACE INTO artifact_descriptions
            (folder_id,caption,doc_id,page,evidence,generated_at) VALUES (?,?,?,?,?,?)""",
            (ident, data.get('text'), data.get('doc_id'), data.get('page'),
             data.get('evidence'), storage.now()))
    if not result:
        log.warning('No verified description folder=%s approved_sources=%d', ident, len(docs))


async def run(state):
    while not state.get('stopping'):
        try:
            for ident in await asyncio.to_thread(pending):
                if state.get('stopping'):
                    return
                try:
                    await asyncio.to_thread(refresh, ident)
                except Exception:
                    log.exception('Description generation failed folder=%s, will retry', ident)
        except Exception:
            log.exception('Cannot read description queue')
        await asyncio.sleep(5)
