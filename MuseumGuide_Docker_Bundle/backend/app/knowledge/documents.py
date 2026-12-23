"""FastAPI routes for the folder catalogue and the staff review queue."""

import secrets
from urllib.parse import urlsplit
import re

from fastapi import APIRouter, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, RedirectResponse
from pydantic import BaseModel, Field

from .. import access, config
from ..store import pgvector
from . import storage as s, reviews, engine, watcher
from .naming import extension

ALLOWED_UPLOAD_MIMES = {
    '.pdf': {'application/pdf', 'application/octet-stream'},
    '.docx': {'application/vnd.openxmlformats-officedocument.wordprocessingml.document', 'application/octet-stream'},
    '.pptx': {'application/vnd.openxmlformats-officedocument.presentationml.presentation', 'application/octet-stream'},
    '.xlsx': {'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', 'application/octet-stream'},
    '.txt': {'text/plain', 'application/octet-stream'},
    '.md': {'text/markdown', 'text/x-markdown', 'text/plain', 'application/octet-stream'},
    '.csv': {'text/csv', 'application/csv', 'text/plain', 'application/octet-stream'},
    '.jpg': {'image/jpeg', 'application/octet-stream'},
    '.jpeg': {'image/jpeg', 'application/octet-stream'},
    '.png': {'image/png', 'application/octet-stream'},
}
PREVIEW_MIMES = {
    '.pdf': 'application/pdf',
    '.jpg': 'image/jpeg',
    '.jpeg': 'image/jpeg',
    '.png': 'image/png',
    '.txt': 'text/plain; charset=utf-8',
    '.md': 'text/plain; charset=utf-8',
    '.csv': 'text/plain; charset=utf-8',
    '.docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    '.pptx': 'application/vnd.openxmlformats-officedocument.presentationml.presentation',
    '.xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
}

router = APIRouter()
BASE = '/api/folders'
FOLDER = BASE + '/{folder_id}'
DOCS = FOLDER + '/documents'
DOC = DOCS + '/{doc_id}'
TOKEN = re.compile(r'[A-Za-z0-9_-]{43}')


class Details(BaseModel):
    display_name: str = Field(min_length=1, max_length=255, pattern=r'\S')
    description: str = Field(default='', max_length=10000)


class Decision(BaseModel):
    reason: str = Field(default='', max_length=1000)


def staff(request, role='CURATOR'):
    actor = access.require(request, role)
    if not actor.get('id') or access.SECONDARY:
        raise HTTPException(403, 'Use a signed-in staff account on the primary guide.')
    return actor


def image_url(ident, doc):
    return f'/api/folders/{ident}/documents/{doc}/image' if doc else None


def public_folder(row):
    return {
        **{
            key: row[key]
            for key in (
                'folder_id',
                'folder_name',
                'display_name',
                'description',
                'document_count',
                'created_at',
                'updated_at',
                'created_by',
            )
        },
        'image_url': image_url(row['folder_id'], row['cover']),
    }


def public_doc(row):
    result = dict(row)
    for key in ('file_path', 'sha256', 'cleanup', 'revision'):
        result.pop(key)
    result['has_images'] = bool(row['has_images'])
    result['has_pdf'] = bool(result.get('has_pdf', row['file_path']))
    result['pipeline_status'] = (
        'graph_ready' if row['index_status'] == 'indexed' and result.get('graph_status') == 'ready'
        else 'searchable' if row['index_status'] == 'indexed'
        else row['index_status'] or row['status']
    )
    result['progress'] = {'current': result.get('progress_current', 0), 'total': result.get('progress_total')}
    result['search_status'] = s.search_status(row)
    result['approved_at'] = row['decided_at'] if row['status'] == 'approved' else None
    result['image_url'] = (
        image_url(row['folder_id'], row['doc_id'])
        if row['has_images'] and row['index_status'] == 'indexed'
        else None
    )
    return result


def resolve(code: str):
    token = code.strip()
    if not TOKEN.fullmatch(token):
        try:
            parts = urlsplit(token)
        except ValueError:
            raise HTTPException(422, 'Malformed folder URL.')
        match = re.fullmatch(r'/f/([A-Za-z0-9_-]{43})/?', parts.path)
        if not match or parts.scheme not in ('', 'http', 'https'):
            raise HTTPException(404, 'Folder code not found.')
        token = match[1]
    with s.database() as db:
        row = db.execute(
            'SELECT folder_id,display_name,folder_name FROM folders WHERE qr_token=?', (token,)
        ).fetchone()
        if not row:
            raise HTTPException(404, 'Folder code not found.')
        ident = row['folder_id']
        return dict(row, id=ident, artifact_id=ident, url='/artifact/' + ident)


@router.get('/api/qr/resolve')
def by_code(code: str = Query(min_length=1, max_length=4096)):
    return resolve(code)


@router.get('/f/{token}')
def open_folder(token: str):
    return RedirectResponse(resolve(token)['url'], 302, headers={'Cache-Control': 'no-store'})


@router.get(BASE)
def list_folders(request: Request):
    staff(request)
    with s.database() as db:
        return {
            'items': [
                public_folder(r) for r in db.execute(s.FOLDERS + ' ORDER BY display_name COLLATE NOCASE')
            ]
        }


@router.post(BASE, status_code=201)
def create_folder(body: Details, request: Request):
    actor = staff(request)
    with s.database(True) as db:
        row = s.create(db, body.display_name, body.description, reviews.name(actor))
    return public_folder(row)


@router.get(FOLDER)
def get_folder(folder_id: str, request: Request):
    staff(request)
    with s.database() as db:
        return public_folder(s.folder(db, folder_id))


@router.patch(FOLDER)
def edit_folder(folder_id: str, body: Details, request: Request):
    actor = staff(request, 'MANAGER')
    with s.database(True) as db:
        s.folder(db, folder_id)
        db.execute(
            'UPDATE folders SET display_name=?, description=?, updated_at=? WHERE folder_id=?',
            (body.display_name.strip(), body.description.strip(), s.now(), folder_id),
        )
        s.audit(db, folder_id, None, reviews.name(actor), 'update')
        return public_folder(s.folder(db, folder_id))


@router.delete(FOLDER)
def delete_folder(folder_id: str, request: Request):
    actor = staff(request, 'MANAGER')
    with s.database(True) as db:
        row = s.folder(db, folder_id)
        if db.execute(
            """SELECT 1 FROM documents WHERE folder_id=? AND
                         (status!='deleted' OR cleanup=1)""",
            (folder_id,),
        ).fetchone():
            raise HTTPException(409, 'Delete all documents before removing this folder.')
        root = s.directory(row['folder_name'])
        target = s.qr_path(row)
        if any(p.is_file() and p != target for p in root.rglob('*')):
            raise HTTPException(409, 'Unexpected files in folder. Run the consistency check.')
        db.execute('DELETE FROM folders WHERE folder_id=?', (folder_id,))
        s.audit(db, folder_id, None, reviews.name(actor), 'delete')
        target.unlink(missing_ok=True)
        for path in (root / 'qr', root / 'documents', root / 'images', root):
            if path.is_dir():
                path.rmdir()
    return {'status': 'deleted'}


@router.get(FOLDER + '/qr')
def qr(folder_id: str, download: bool = False):
    with s.database() as db:
        row = s.folder(db, folder_id)
        path = s.qr_path(row)
        if path.is_symlink() or not path.is_file():
            raise HTTPException(404, 'Missing QR. Regenerate the folder label.')
        return FileResponse(
            path, media_type='image/png', filename=row['folder_name'] + '.png' if download else None
        )


@router.post(FOLDER + '/qr/regenerate')
def regenerate(folder_id: str, request: Request):
    actor = staff(request, 'MANAGER')
    with s.database(True) as db:
        s.folder(db, folder_id)
        db.execute(
            'UPDATE folders SET qr_token=?,qr_base=?,updated_at=? WHERE folder_id=?',
            (secrets.token_urlsafe(32), config.PUBLIC_BASE_URL, s.now(), folder_id),
        )
        row = s.folder(db, folder_id)
        s.write_qr(row)
        s.audit(db, folder_id, None, reviews.name(actor), 'regenerate')
        return public_folder(row)


@router.get(DOCS)
def list_documents(folder_id: str, request: Request):
    staff(request)
    with s.database() as db:
        s.folder(db, folder_id)
        return {
            'items': [
                public_doc(r)
                for r in db.execute(
                    s.DOCS + " WHERE d.folder_id=? AND status!='deleted' ORDER BY d.id DESC", (folder_id,)
                )
            ]
        }


@router.post(DOCS, status_code=201)
def upload(folder_id: str, request: Request, file: UploadFile = File(...), doc_id: str | None = Form(None),
           replaces_doc_id: str | None = Form(None)):
    from ..main import _upload_guard

    actor = staff(request)
    _upload_guard(request, 1)
    ext = extension(file.filename or '')
    mime = (file.content_type or '').partition(';')[0].lower()
    if ext and mime not in ALLOWED_UPLOAD_MIMES[ext]:
        raise HTTPException(415, 'File content type does not match its extension.')
    return public_doc(reviews.submit(actor, folder_id, file.filename or '', file.file, doc_id,
                                     replaces_doc_id=replaces_doc_id, deduplicate=True))


@router.get(DOC + '/pdf')
def preview(folder_id: str, doc_id: str, request: Request):
    staff(request)
    with s.database() as db:
        row = s.document(db, folder_id, doc_id)
    if not row['has_pdf'] or row['status'] == 'rejected':
        raise HTTPException(404, 'PDF unavailable.')
    try:
        path = watcher.source_paths(row, verify=True, pdf=True)[0] if row['origin'] == 'watch' else s.pdf_path(row)
        if not path.is_file():
            raise FileNotFoundError
    except (OSError, ValueError):
        raise HTTPException(404, 'PDF unavailable.')
    ext = extension(path.name)
    media = PREVIEW_MIMES.get(ext, 'application/octet-stream')
    disposition = 'inline' if ext in ('.pdf', '.jpg', '.jpeg', '.png', '.txt', '.md', '.csv') else 'attachment'
    return FileResponse(
        path,
        media_type=media,
        content_disposition_type=disposition,
        filename=row['stored_filename'],
        headers={
            'Content-Security-Policy': "default-src 'none'; frame-ancestors 'self'; sandbox",
            'X-Frame-Options': 'SAMEORIGIN',
        },
    )


@router.get(DOC + '/status')
def document_status(folder_id: str, doc_id: str, request: Request):
    staff(request)
    with s.database() as db:
        row = s.document(db, folder_id, doc_id)
        quality = [
            dict(page=r['page'], engine=r['engine'], confidence=r['confidence'], blur=bool(r['blur']),
                 retake=bool(r['retake']), split=bool(r['split']))
            for r in db.execute("""SELECT page,engine,confidence,blur,retake,split FROM ocr_pages
                                 WHERE doc_id=? AND sha256=? ORDER BY page""", (row['doc_id'], row['sha256']))
        ]
        return dict(public_doc(row), ocr_pages=quality)


@router.post(DOC + '/retry', status_code=202)
def retry_document(folder_id: str, doc_id: str, request: Request):
    actor = staff(request, 'MANAGER')
    with s.database(True) as db:
        row = s.document(db, folder_id, doc_id)
        if row['status'] != 'approved':
            raise HTTPException(409, 'Approve the document before retrying ingestion.')
        if row['index_status'] == 'processing':
            raise HTTPException(409, 'This document is already processing.')
        db.execute("""UPDATE documents SET index_status='queued',error=NULL,graph_error=NULL,
            index_epoch=index_epoch+1,chunk_count=0,progress_current=0,
            cancel_requested=0,graph_status='queued',graph_attempts=0,attempts=0,priority=30,retry_at=NULL,
            revision=revision+1,updated_at=?
            WHERE id=?""", (s.now(), row['id']))
        s.audit(db, folder_id, doc_id, reviews.name(actor), 'retry')
    return {'status': 'queued', 'doc_id': doc_id}


@router.post(DOC + '/cancel', status_code=202)
def cancel_document(folder_id: str, doc_id: str, request: Request):
    actor = staff(request, 'MANAGER')
    remove_vectors = False
    with s.database(True) as db:
        row = s.document(db, folder_id, doc_id)
        if row['index_status'] == 'processing':
            db.execute('UPDATE documents SET cancel_requested=1,updated_at=? WHERE id=?', (s.now(), row['id']))
        elif row['index_status'] == 'queued' or row['retry_at']:
            db.execute("""UPDATE documents SET index_status='failed',error='Ingestion cancelled',
                          retry_at=NULL,cancel_requested=1,updated_at=? WHERE id=?""",
                       (s.now(), row['id']))
            remove_vectors = True
        s.audit(db, folder_id, doc_id, reviews.name(actor), 'cancel ingestion')
    if remove_vectors:
        # The SQLite ID is case-insensitive. A retry can already own a newer index.
        pgvector.delete_document(row['doc_id'], version=row)
    return {'status': 'cancelling' if row['index_status'] == 'processing' else 'cancelled', 'doc_id': doc_id}


def published(folder_id, doc_id):
    with s.database() as db:
        row = s.document(db, folder_id, doc_id)
    if (row['status'] != 'approved' or row['index_status'] not in ('processing', 'indexed')
            or row['cancel_requested']
            or row['chunk_count'] < 1):
        raise HTTPException(404, 'Source unavailable.')
    return row


@router.get(DOC + '/image')
def image(folder_id: str, doc_id: str):
    path = s.picture(published(folder_id, doc_id))
    if path.is_symlink() or not path.is_file():
        raise HTTPException(404, 'No picture available')
    return FileResponse(path, media_type='image/png')


@router.get(DOC + '/source')
def source(folder_id: str, doc_id: str, page: int = Query(ge=1)):
    doc = published(folder_id, doc_id)
    text = pgvector.source(folder_id, doc['doc_id'], page, doc['sha256'])
    if not text:
        raise HTTPException(404, 'Page unavailable.')
    return dict(folder_id=folder_id, doc_id=doc['doc_id'], page=page, text=text, title=doc['stored_filename'])


@router.post(DOC + '/approve')
def approve(folder_id: str, doc_id: str, request: Request):
    return public_doc(reviews.decide(staff(request, 'MANAGER'), folder_id, doc_id, 'approve'))


@router.post(DOC + '/reject')
def reject(folder_id: str, doc_id: str, request: Request, body: Decision = Decision()):
    return public_doc(reviews.decide(staff(request, 'MANAGER'), folder_id, doc_id, 'reject', body.reason))


@router.delete(DOC)
def delete(folder_id: str, doc_id: str, request: Request):
    return reviews.decide(staff(request, 'MANAGER'), folder_id, doc_id, 'delete')


@router.post(FOLDER + '/reindex', status_code=202)
def rebuild(folder_id: str, request: Request):
    return {'queued': reviews.reindex(folder_id, reviews.name(staff(request, 'MANAGER')))}


@router.post('/api/manager/knowledge/rescan', status_code=202)
def rebuild_all(request: Request):
    return {'queued': reviews.reindex(actor=reviews.name(staff(request, 'MANAGER')))}


@router.get('/api/manager/knowledge')
def knowledge(request: Request):
    staff(request, 'MANAGER')
    return engine.report()


@router.get('/api/curator/documents')
def summary(request: Request):
    actor = staff(request)
    with s.database() as db:
        scope, args = ('', ()) if actor['role'] == 'MANAGER' else (' AND submitter_id=?', (actor['id'],))
        items = [
            public_doc(r)
            for r in db.execute(s.DOCS + " WHERE status!='deleted'" + scope + ' ORDER BY d.id DESC', args)
        ]
        notifications = [
            dict(r)
            for r in db.execute(
                'SELECT * FROM folder_notifications WHERE recipient_id=? ORDER BY id DESC', (actor['id'],)
            )
        ]
        stats = dict(
            active=db.execute('SELECT COUNT(*) FROM folders').fetchone()[0],
            pending=0,
            approved=0,
            rejected=0,
            processing=0,
            ready=0,
            failed=0,
            updates=0,
        )
        for row in items:
            stats[row['status']] += 1
            if row['index_status']:
                stats[{'indexed': 'ready', 'failed': 'failed'}.get(row['index_status'], 'processing')] += 1
        return dict(
            items=items,
            summary=stats,
            notifications=notifications,
            unread=sum(not n['read_at'] for n in notifications),
        )


@router.post('/api/curator/documents/notifications/{nid}/read')
def read(nid: int, request: Request):
    user = staff(request)['id']
    with s.database(True) as db:
        found = db.execute(
            """UPDATE folder_notifications SET read_at=COALESCE(read_at,?)
            WHERE recipient_id=? AND (id=? OR ?=0)""",
            (s.now(), user, nid, nid),
        )
        if nid and not found.rowcount:
            raise HTTPException(404, 'Notification not found.')
    return {'ok': True}
