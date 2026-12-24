"""Museum Guide API. Artifact routes project folders for the existing visitor UI."""
import asyncio
from collections import defaultdict, deque
from contextlib import asynccontextmanager
import gzip
import hashlib
import json
import logging
import os
import tempfile
import threading
import time
from typing import Literal
import uuid

import httpx
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse, FileResponse, JSONResponse, Response, StreamingResponse
from pydantic import BaseModel, Field

from . import access, config, dashboard, management, reports
from .db import mysql as mysql_db
from .db.sqlite_util import connect_db
from .knowledge import documents, engine, graph, jobs, migration, storage, watcher
from .qr.util import decode_image
from .rag import folders, generate as generation
from .rag.generate import ProviderError, stream_answer
from .rag.trace import PipelineTrace, append_trace, find_trace
from .store import pgvector
from .qa_logging import QALogger, build_qa_record, inspect_mysql
from .voice import stt

log = logging.getLogger('museum')
state = {}
limits = defaultdict(deque)
stt_limits = defaultdict(deque)
upload_limits = defaultdict(deque)
_upload_lock = threading.Lock()
_next_upload_sweep = 0.0


def _expire_buckets(buckets, cutoff):
    for key, events in list(buckets.items()):
        if not events or events[-1] < cutoff:
            del buckets[key]


def _req_id(request: Request) -> str:
    return getattr(getattr(request, 'state', None), 'request_id', None) or uuid.uuid4().hex


def _client_ip(request: Request) -> str:
    direct = request.client.host if request.client else 'unknown'
    if direct in ('127.0.0.1', '::1', 'localhost'):
        forwarded = (request.headers.get('x-real-ip') or request.headers.get('x-forwarded-for') or '').split(',')[0].strip()
        if forwarded:
            return forwarded[7:] if forwarded.startswith('::ffff:') else forwarded
    return direct[7:] if direct.startswith('::ffff:') else direct


def _require_local_admin(request: Request) -> None:
    if not config.ADMIN_LOCALHOST_ONLY:
        return
    ip = _client_ip(request)
    if ip in ('127.0.0.1', '::1', 'localhost', 'testclient'):
        return
    raise HTTPException(403, 'Administrator endpoint is restricted to localhost')


def _error_json(status_code: int, code: str, message: str, request_id: str, detail=None, headers=None):
    hdrs = {'X-Request-ID': request_id}
    if headers:
        hdrs.update(headers)
    payload = {'code': code, 'message': message, 'detail': detail if detail is not None else message, 'request_id': request_id}
    return JSONResponse(payload, status_code=status_code, headers=hdrs)



def catalogue():
    with storage.database() as db:
        return {r['id']: dict(r) for r in db.execute('SELECT * FROM artifacts')}


async def _sync_catalog():
    rows = await asyncio.to_thread(catalogue)
    if rows == state.get('records'):
        return
    if config.MYSQL_ENABLED:
        try:
            await asyncio.to_thread(dashboard.sync_catalog, rows)
            for ident in state.get('records', {}).keys() - rows.keys():
                await asyncio.to_thread(dashboard.remove_catalog, ident)
        except Exception:
            log.warning('Dashboard catalogue will refresh on next sync')
            return
    state['records'] = rows


def _load_local_resources():
    from .rag.local_models import LocalModels
    return LocalModels(config.DATA)



PERMISSIONS = 'camera=(self), microphone=(self)'
DOCUMENT_POLICY = (
    "default-src 'self'; img-src 'self' data: blob:; media-src 'self' blob:; "
    "style-src 'self' 'unsafe-inline'; font-src 'self'; "
    "connect-src 'self'; script-src 'self'; object-src 'none'; base-uri 'self'"
)


@asynccontextmanager
async def lifespan(app):
    media = next((rule.strip() for rule in DOCUMENT_POLICY.split(';') if rule.strip().startswith('media-src')), '')
    ok = 'camera=(self)' in PERMISSIONS and "'self'" in media and 'blob:' in media
    logging.getLogger('uvicorn.error').info('Camera policy %s | %s | %s', 'PASS' if ok else 'FAIL', PERMISSIONS, media)
    config.validate_config()

    await asyncio.to_thread(migration.migrate)
    await asyncio.to_thread(pgvector.initialize)
    await asyncio.to_thread(jobs.recover)
    records = await asyncio.to_thread(catalogue)
    state.clear()
    state.update(
        records=records, models=None, index_error=None, stopping=False, chat_active=0,
        metrics={'chat_requests':0}, chat_slots=asyncio.Semaphore(config.MAX_CONCURRENT_LLM),
        upload_slots=asyncio.BoundedSemaphore(max(1, int(os.getenv('MAX_CONCURRENT_UPLOADS', '4')))),
        readiness={'database':'ready','records':'ready','models':'warming','indexes':'warming',
                   'ollama':'warming','mysql':'disabled','stage_ms':{}},
        llm_state='warming', qa_logger=None, qa_session_salt=config.MYSQL_SESSION_SALT or uuid.uuid4().hex,
        client=httpx.AsyncClient(
            trust_env=False,
            timeout=httpx.Timeout(30.0, connect=5.0),
            limits=httpx.Limits(max_connections=64, max_keepalive_connections=16),
        ), mail_task=None,
    )
    state['watch_task'] = asyncio.create_task(watcher.run(state))
    state['graph_task'] = asyncio.create_task(graph.run(state))
    if config.MYSQL_ENABLED:
        try:
            from .qa_logging import apply_migrations, configured_connection
            conn = await asyncio.to_thread(configured_connection)
            try:
                await asyncio.to_thread(apply_migrations, conn)
                state['readiness']['mysql'] = 'ready'
            finally:
                conn.close()
        except Exception:
            state['readiness']['mysql'] = 'unavailable'
            log.warning('Optional MySQL access schema is unavailable; guest chat remains available')
        try:
            state['qa_logger'] = QALogger(data_dir=config.ROOT)
            state['qa_logger'].start()
        except Exception:
            state['qa_logger'] = None
            log.warning('Anonymous Q&A logging could not start; chat remains available')
        try:
            await asyncio.to_thread(dashboard.sync_catalog, records, True)
        except Exception:
            log.warning('Dashboard artifact catalog will refresh on next start')
        if reports._mail_configured():
            state['mail_task'] = asyncio.create_task(reports.outbox_worker())
    async def load_models():
        delay = 5
        if not config.ENABLE_LOCAL_MODELS:
            state['readiness'].update(models='disabled', indexes='disabled')
            return
        while not state['stopping']:
            try:
                state['models'] = await asyncio.to_thread(_load_local_resources)
                state['readiness'].update(models='ready', indexes='ready')
                state['index_error'] = None
                state['knowledge_task'] = asyncio.create_task(jobs.run(state))
                return
            except Exception as exc:
                log.error('Could not start folder indexer. Retrying (%s).', type(exc).__name__)
                state['index_error'] = 'Search model unavailable'
                state['readiness'].update(models='unavailable', indexes='unavailable')
                await asyncio.sleep(delay)
                delay = min(delay*2, 60)

    async def warm_language_model():
        if not config.LLM_BASE_URL or not config.LLM_MODEL:
            state['llm_state'] = 'not configured'
            return
        delay = 5
        while not state['stopping']:
            started = time.perf_counter()
            try:
                async for _ in stream_answer(state['client'], 'What material?', '[page 1] Material: bronze.'):
                    pass
                state['llm_state'] = 'warm'
                state['readiness']['ollama'] = 'ready'
                return
            except (ProviderError, httpx.HTTPError, TimeoutError):
                log.warning('Language model warm-up failed. Retrying in %d seconds.', delay)
                state['llm_state'] = 'unavailable'
                state['readiness']['ollama'] = 'unavailable'
            finally:
                state['readiness']['stage_ms']['ollama'] = round((time.perf_counter() - started) * 1000, 2)
            await asyncio.sleep(delay)
            delay = min(60, 2 * delay)


    state['model_task'] = asyncio.create_task(load_models())
    state['llm_warm_task'] = asyncio.create_task(warm_language_model())
    yield
    state['stopping'] = True
    tasks = [state[k] for k in ('model_task','llm_warm_task','knowledge_task','watch_task','graph_task','mail_task','health_task') if state.get(k)]
    for task in tasks:
        task.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)
    if state.get('qa_logger'):
        state['qa_logger'].stop()
    mysql_db.dispose_engines()
    pgvector.close_pool()
    folders.close_clients()
    await state['client'].aclose()


app = FastAPI(title='Museum Artifact Guide', lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=config.CORS_ORIGINS, allow_methods=['GET', 'POST', 'PATCH', 'DELETE'], allow_headers=['Content-Type', 'X-CSRF-Token'])
app.include_router(access.router)
app.include_router(management.router)
app.include_router(documents.router)
app.include_router(dashboard.router)
app.include_router(reports.router)


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    return _error_json(exc.status_code, f'http_{exc.status_code}', str(exc.detail), _req_id(request), detail=exc.detail, headers=exc.headers)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    errs = [{key:err[key] for key in ('loc','msg','type')} for err in exc.errors()]
    msg = 'Invalid request input.'
    if errs and 'max_length' in str(errs[0].get('type', '')) and 'question' in str(errs[0].get('loc', '')):
        msg = 'Question must be 2000 characters or fewer.'
        return _error_json(422, 'question_too_long', msg, _req_id(request), detail=errs)
    return _error_json(422, 'validation_error', msg, _req_id(request), detail=errs)


def _log_failure(request, rid, exc, status):
    # Raw paths may be QR secrets. Driver exceptions can include query parameters.
    route = getattr(request.scope.get('route'), 'path', 'unmatched')
    log.log(logging.WARNING if status == 504 else logging.ERROR, json.dumps({
        'event': 'request_error', 'status': status, 'request_id': rid,
        'route': route, 'cause': type(exc).__name__,
    }, separators=(',', ':')))


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    rid = _req_id(request)
    _log_failure(request, rid, exc, 500)
    return _error_json(500, 'internal_error', 'An unexpected server error occurred. Please retry.', rid)


@app.middleware('http')
async def guard_and_headers(request: Request, call_next):
    rid = uuid.uuid4().hex
    request.state.request_id = rid
    request.state.visitor_session = request.cookies.get('museum_visitor') or uuid.uuid4().hex

    try:
        await access.authorize(request)
    except HTTPException as exc:
        return _error_json(exc.status_code, f'http_{exc.status_code}', str(exc.detail), rid)

    # Gallery media and health probes should not exhaust the interactive API bucket.
    static = request.method == 'GET' and (request.url.path == '/api/health' or
        (request.url.path.startswith('/api/folders/') and request.url.path.endswith(('/image', '/qr'))))
    if request.url.path.startswith('/api/') and not static:
        host = _client_ip(request)
        now = time.monotonic()
        if now >= state.get('next_rate_sweep', 0):
            state['next_rate_sweep'] = now + 60
            _expire_buckets(limits, now - 60)
            _expire_buckets(stt_limits, now - 60)
        queue = limits[(host, 'auth' if request.url.path.startswith('/api/auth/') else 'general')]
        while queue and queue[0] < now - 60:
            queue.popleft()
        if len(queue) >= 120:
            return _error_json(429, 'rate_limited', 'Too many requests', rid)
        queue.append(now)

    try:
        if request.method == 'POST' and request.url.path.endswith('/documents'):
            # Backpressure before Starlette spools multipart data and starts
            # parser subprocesses. The per-host policy still runs in upload().
            slots = state.setdefault('upload_slots', asyncio.BoundedSemaphore(4))
            if slots.locked():
                return _error_json(429, 'rate_limited', 'Uploads are busy. Please retry shortly.', rid,
                                   headers={'Retry-After': '2'})
            async with slots:
                response = await call_next(request)
        elif request.url.path in ('/api/chat', '/api/reports', '/api/stt'):
            response = await call_next(request)
        else:
            response = await asyncio.wait_for(call_next(request), timeout=config.REQUEST_TIMEOUT_S)
    except asyncio.TimeoutError as exc:
        _log_failure(request, rid, exc, 504)
        return _error_json(504, 'request_timeout', 'The request timed out. Please retry.', rid)
    except Exception as exc:
        _log_failure(request, rid, exc, 500)
        return _error_json(500, 'internal_error', 'An unexpected server error occurred. Please retry.', rid)

    if 'X-Request-ID' not in response.headers:
        response.headers['X-Request-ID'] = rid
    response.headers.setdefault('X-Content-Type-Options', 'nosniff')
    response.headers.setdefault('Referrer-Policy', 'strict-origin-when-cross-origin')
    response.headers.setdefault('Permissions-Policy', PERMISSIONS)
    response.headers.setdefault('X-Frame-Options', 'DENY')
    if request.url.scheme == 'https' or request.headers.get('x-forwarded-proto') == 'https':
        response.headers.setdefault('Strict-Transport-Security', 'max-age=31536000')
    if 'museum_visitor' not in request.cookies:
        response.set_cookie('museum_visitor', request.state.visitor_session, httponly=True,
                            secure=request.url.scheme == 'https' or request.headers.get('x-forwarded-proto') == 'https',
                            samesite='lax', path='/')

    if request.url.path.startswith(('/api/auth/','/api/folders','/api/curator/','/api/manager/','/api/qr/','/api/scan','/api/match','/api/artifacts/')):
        response.headers['Cache-Control'] = 'no-store'
    ctype = response.headers.get('content-type', '')
    if 'text/html' in ctype:
        response.headers.setdefault('Content-Security-Policy', DOCUMENT_POLICY)

    # Preserve streaming, byte offsets and download headers on file responses.
    length = response.headers.get('content-length', '')
    if (
        response.status_code not in (206, 304)
        and request.method != 'HEAD'
        and length.isdecimal() and 500 <= int(length) <= 2 * 1024 * 1024
        and 'content-disposition' not in response.headers
        and 'content-range' not in response.headers
        and request.url.path != '/api/chat'
        and not request.url.path.startswith('/api/auth/')
        and 'gzip' in request.headers.get('accept-encoding', '').lower()
        and not response.headers.get('content-encoding')
        and 'text/event-stream' not in ctype
        and not ctype.startswith('image/')
        and not ctype.startswith('application/pdf')
    ):
        body = b''.join([chunk async for chunk in response.body_iterator])
        compressed = await asyncio.to_thread(gzip.compress, body, compresslevel=5)
        response.headers['content-encoding'] = 'gzip'
        response.headers['content-length'] = str(len(compressed))
        response.headers.add_vary_header('Accept-Encoding')
        result = Response(content=compressed, status_code=response.status_code)
        result.raw_headers = response.raw_headers
        return result

    return response


class Match(BaseModel):
    payload: str = Field(min_length=1, max_length=4096)
    source: Literal['camera', 'link'] = 'camera'


class ChatTurn(BaseModel):
    role: Literal['user', 'assistant']
    text: str = Field(max_length=4000)


class Chat(BaseModel):
    folder_id: str = Field(min_length=1, max_length=100)

    artifact_id: str | None = Field(default=None, min_length=1, max_length=100)

    question: str = Field(min_length=1, max_length=2000)
    history: list[ChatTurn] = Field(default_factory=list, max_length=12)
    session_id: str = Field(default='', max_length=100)
    allow_web: bool = False
    language: Literal['en-IN', 'en-US'] = 'en-IN'
    answer_language: Literal['en', 'hi', 'mr', 'bn', 'es'] | None = None
    input_mode: Literal['text', 'voice'] = 'text'


class ChatFeedback(BaseModel):
    qa_id: str = Field(min_length=32, max_length=32, pattern=r'^[0-9a-f]{32}$')
    rating: Literal[-1, 1]
    comment: str | None = Field(default=None, max_length=1000)



@app.get('/api/health')
async def health():
    # Coalesce overlapping probes only. A completed check is never reused.
    task = state.get('health_task')
    if task is None or task.done():
        task = state['health_task'] = asyncio.create_task(_health_snapshot())
    return await asyncio.shield(task)


async def _health_snapshot():
    await _sync_catalog()
    report = await asyncio.to_thread(engine.counts)
    worker = state.get('knowledge_task')
    watch = state.get('watch_task')
    graph_worker = state.get('graph_task')
    readiness = dict(state['readiness'], knowledge='ready' if worker and not worker.done() else 'warming',
                     graph_worker=bool(graph_worker and not graph_worker.done()),
                     collection_watcher=bool(watch and not watch.done()),
                     knowledge_errors=report['errors'], queued=report['queued'], indexed=report['indexed'])
    return dict(status='degraded' if state['index_error'] else 'ok', readiness=readiness,
                llm_state=state['llm_state'], llm_configured=bool(config.LLM_MODEL),
                artifacts=len(state['records']), qa_logging_enabled=bool(state.get('qa_logger')),
                upload_watcher_running=False, roaming_rag=False,
                web={'enabled':False,'provider':'disabled','used':False,'strict_record_only':True})


@app.get('/api/health/deep')
async def deep_health(request: Request):
    principal = getattr(request.state, 'principal', {}) or {}
    if not config.AUTH_ENABLED or principal.get('role') != 'MANAGER':
        _require_local_admin(request)

    timings = {}
    sqlite_started = time.perf_counter()
    try:
        def probe_sqlite():
            db = connect_db(config.DATA / 'museum.db', readonly=True)
            try:
                return int(db.execute('SELECT 1').fetchone()[0]) == 1
            finally:
                db.close()
        sqlite_ok = await asyncio.to_thread(probe_sqlite)
    except Exception:
        sqlite_ok = False
    timings['sqlite_ms'] = round((time.perf_counter() - sqlite_started) * 1000, 2)

    mysql_started = time.perf_counter()
    try:
        mysql_result = await asyncio.to_thread(inspect_mysql)
    except Exception:
        mysql_result = {'enabled': config.MYSQL_ENABLED, 'connected': False, 'schema_version': None, 'last_write_at': None}
    timings['mysql_ms'] = round((time.perf_counter() - mysql_started) * 1000, 2)

    ollama_result = {'configured': bool(config.LLM_BASE_URL and config.LLM_MODEL), 'reachable': False}
    ollama_started = time.perf_counter()
    if config.LLM_BASE_URL and config.LLM_MODEL:
        from urllib.parse import urlsplit
        parsed = urlsplit(config.LLM_BASE_URL)
        if parsed.hostname in {'localhost', '127.0.0.1', '::1', 'ollama'}:
            api_root = config.LLM_BASE_URL.rstrip('/')
            if api_root.endswith('/v1'):
                api_root = api_root[:-3]
            try:
                response = await asyncio.wait_for(state['client'].get(api_root + '/api/tags', timeout=2.0), timeout=2.5)
                ollama_result.update(reachable=response.is_success, status_code=response.status_code)
            except Exception:
                ollama_result['reachable'] = False
        else:
            ollama_result['skipped'] = 'non-local provider; no outbound probe made'
    timings['ollama_ms'] = round((time.perf_counter() - ollama_started) * 1000, 2)

    readiness = state.get('readiness', {})
    return {
        'sqlite': {'ok': sqlite_ok},
        'mysql': mysql_result,
        'ollama': ollama_result,
        'indexes': {'status': readiness.get('indexes'), 'count': (await asyncio.to_thread(engine.counts))['indexed']},
        'readiness': readiness,
        'timings_ms': timings,
    }


@app.post('/api/feedback', status_code=202)
async def submit_feedback(body: ChatFeedback):
    logger = state.get('qa_logger')
    if logger is not None:
        try:
            logger.enqueue_feedback(body.qa_id, body.rating, body.comment)
        except Exception:
            log.warning('Anonymous feedback could not be queued; chat remains available')
    return {'accepted': True}


@app.get('/api/voice/config')
async def voice_config():
    mode = config.STT_BACKEND if config.STT_BACKEND in ('auto', 'browser', 'server') else 'browser'
    return {'stt_backend': mode, 'server_available': mode != 'browser' and stt.available(), 'languages': ['en-IN', 'en-US']}


MAX_STT_BYTES = int(os.getenv('MAX_STT_BYTES', str(10 * 1024 * 1024)))


@app.post('/api/stt')
async def speech_to_text(request: Request):
    if config.STT_BACKEND not in ('auto', 'server'):
        raise HTTPException(404, 'Server speech recognition is disabled')
    if not stt.available():
        raise HTTPException(503, 'Local speech recognition is unavailable')
    host = _client_ip(request)
    now = time.monotonic()
    queue = stt_limits[host]
    while queue and queue[0] < now - 60:
        queue.popleft()
    if len(queue) >= 10:
        raise HTTPException(429, 'Too many speech requests; try again shortly')
    queue.append(now)
    if state.get('chat_active'):
        raise HTTPException(409, 'Wait for the current answer before transcribing')
    mime = request.headers.get('content-type', '').split(';')[0].strip().lower()
    if mime not in {'audio/webm', 'audio/ogg', 'audio/wav', 'audio/x-wav', 'audio/wave', 'audio/mp4', 'audio/mpeg'}:
        raise HTTPException(415, 'Unsupported audio format')

    declared = request.headers.get('content-length', '')
    if declared and declared.isdigit() and int(declared) > MAX_STT_BYTES:
        raise HTTPException(413, 'Audio upload exceeds maximum allowed size')

    with tempfile.TemporaryFile() as data:
        received = 0
        async for chunk in request.stream():
            received += len(chunk)
            if received > MAX_STT_BYTES:
                raise HTTPException(413, 'Audio upload exceeds maximum allowed size')
            await asyncio.to_thread(data.write, chunk)
        if not data.tell():
            raise HTTPException(400, 'Empty audio')
        data.seek(0)
        try:
            return await asyncio.to_thread(stt.transcribe, data)
        except stt.AudioTooLong:
            raise HTTPException(413, 'Audio must be 15 seconds or shorter')
        except stt.VoiceBusy:
            raise HTTPException(429, 'Speech recognition is busy')
        except stt.VoiceUnavailable:
            raise HTTPException(503, 'Local speech recognition is unavailable')
        except stt.VoiceError as exc:
            raise HTTPException(422, str(exc))


@app.get('/api/metrics')
async def metrics(request: Request):
    if not access.enabled():
        _require_local_admin(request)
    await _sync_catalog()
    data = state.get('metrics', {}).copy()
    data.update(
        artifacts=len(state.get('records', {})),
        uploaded_artifacts=state.get('uploaded_artifacts', 0),
        chat_active=state.get('chat_active', 0),
        chat_rejected=data.get('chat_rejected', 0),
    )
    eligible = data.get('cache_eligible', 0)
    data['cache_hit_rate'] = data.get('cache_hits', 0) / eligible if eligible else None
    return data


@app.get('/api/trace/{request_id}')
async def get_trace(request_id: str, request: Request):
    if not access.enabled():
        _require_local_admin(request)
    if not config.DEBUG:
        raise HTTPException(404, 'Not found')
    result = await asyncio.to_thread(find_trace, config.DATA, request_id)
    if result is None:
        raise HTTPException(404, 'Not found')
    return result


@app.post('/api/match')
async def match_qr(body: Match, request: Request):
    if '\x00' in body.payload:
        raise HTTPException(422, 'Invalid QR payload')
    ident = documents.resolve(body.payload)['folder_id']
    _record_scan(ident, request, body.source)
    return {'folder_id': ident, 'artifact_id': ident}


class ArtifactPayload(BaseModel):
    id: str
    artifact_id: str
    artifact_no: str
    name: str
    folder_id: str
    image_url: str | None
    details: dict
    summary: str
    two_line_summary: str
    description_verified: bool
    suggested_questions: list[str]
    warmed: bool
    source: str
    uploaded_at: float | None
    confidence: str | float | None
    documents: list[dict] = Field(default_factory=list)



def catalogue_payload(row):
    ident = row['folder_id']
    details = json.loads(row['details'] or '{}')
    return ArtifactPayload(id=ident, folder_id=ident, artifact_id=ident,
        artifact_no=str(details.get('Accession number') or ident), name=row['display_name'],
        image_url=documents.image_url(ident, row['cover']), details=details,
        summary=row.get('caption') or '', two_line_summary=row.get('caption') or '',
        description_verified=bool(row.get('caption')),
        suggested_questions=json.loads(row['questions'] or '[]'), source=row['source'],
        confidence=None, uploaded_at=row['uploaded_at'], warmed=bool(state.get('models')),
        documents=row.get('documents', []))


@app.post('/api/scan', response_model=ArtifactPayload)
async def scan(body: Match, request: Request):
    matched = await match_qr(body, request)
    return await artifact(matched['artifact_id'], request, via='scan')



def check_chain():
    results = {}
    def stage(label, fn):
        start = time.monotonic()
        try:
            value = fn()
        except Exception:
            value = None
        results[label] = {'status': 'PASS' if value else 'FAIL', 'ms': round((time.monotonic()-start)*1000, 2)}
        return value

    with storage.database() as db:
        doc = db.execute(storage.DOCS + " WHERE status='approved' AND index_status='indexed' LIMIT 1").fetchone()
        row = storage.folder(db, doc['folder_id']) if doc else None
    code = stage('decode', lambda: decode_image(storage.qr_path(row).read_bytes()))
    stage('match', lambda: documents.resolve(code)['folder_id']==row['folder_id'])
    stage('artifact', lambda: row['display_name'])
    stage('retrieval', lambda: jobs.matches(doc, pgvector.inventory().get(doc['doc_id'])))
    return {'status':'PASS' if all(x['status']=='PASS' for x in results.values()) else 'FAIL','stages':results}


@app.get('/api/diagnostics')
async def diagnostics():
    # Only timing and pass/fail are public. Do not expose paths, prompts or credentials.
    async with state.setdefault('chain_lock',asyncio.Lock()):
        if time.monotonic() >= state.get('chain_expires',0):
            state['chain_result'] = await asyncio.to_thread(check_chain)
            state['chain_expires'] = time.monotonic()+10
        return {'scan_to_chat':state['chain_result']}


def _record_scan(ident, request, source):
    logger = state.get('qa_logger')
    if logger is None:
        return
    try:
        who = getattr(request.state, 'principal', {}) or {}
        logger.enqueue_scan(ident, request.state.visitor_session, source,
                            user_id=who.get('id'), role=who.get('role', 'AUDIENCE'),
                            session_salt=state.get('qa_session_salt') or config.MYSQL_SESSION_SALT)
    except Exception:
        log.warning('Scan analytics could not be queued')


@app.get('/api/artifacts')
async def browse_artifacts(request: Request, response: Response, search: str = '', offset: int = 0, limit: int = 24, ids: str = ''):
    selected = list(dict.fromkeys(ids.split(','))) if ids else []
    if len(search) > 200 or offset < 0 or not 1 <= limit <= 100 or len(ids) > 5000 or len(selected) > 100:
        raise HTTPException(422, 'Invalid collection search')

    with storage.database() as db:
        catalog = {r['id']:dict(r) for r in db.execute("""SELECT a.*, c.caption, (SELECT d.doc_id FROM documents d
            WHERE d.folder_id=a.id AND d.status='approved' AND d.has_images AND d.index_status='indexed'
            AND d.cancel_requested=0 ORDER BY d.id LIMIT 1) cover FROM artifacts a
            LEFT JOIN artifact_descriptions c ON c.folder_id=a.id""")}
    if selected:
        rows = [catalog[key] for key in selected if key in catalog]
    else:
        rows = sorted(catalog.values(), key=lambda r: (r.get('uploaded_at') or 0, r['id']), reverse=True)

    # Browser caches may reuse an unchanged page only after a live DB check.
    etag = '"'+hashlib.sha256(repr((search,offset,limit,rows)).encode()).hexdigest()+'"'
    headers = {'ETag':etag, 'Cache-Control':'private, no-cache'}
    if request.headers.get('if-none-match') == etag:
        return Response(status_code=304, headers=headers)
    response.headers.update(headers)

    def card(r):
        info = json.loads(r.get('details') or '{}')
        return {'id': r['id'], 'folder_id': r['id'], 'name': r['title'], 'source': r['source'],
                'uploaded_at': r.get('uploaded_at'), 'image_url': documents.image_url(r['id'],r['cover']),
                'summary': r['caption'] or '', 'maker': info.get('Maker'), 'date': info.get('Date'),
                'place': info.get('Culture or place'), 'kind': info.get('Object type')}

    query = search.strip().casefold()
    if query:
        matches = (card(row) for row in rows)
        items = [item for item in matches if query in ' '.join(
            str(item[key] or '') for key in ('id', 'name', 'maker', 'place', 'kind')).casefold()]
        return {'total': len(items), 'items': items[offset:offset+limit]}
    return {'total': len(rows), 'items': [card(r) for r in rows[offset:offset+limit]]}


def admit_upload(request):
    """Check and reserve one upload atomically across FastAPI worker threads."""
    global _next_upload_sweep
    with _upload_lock:
        now = time.monotonic()
        if now >= _next_upload_sweep:
            _expire_buckets(upload_limits, now - 3600)
            _next_upload_sweep = now + 60
        _upload_guard(request, 1)


def _upload_guard(request, count):
    import os

    if not config.UPLOAD_ENABLED:
        raise HTTPException(404, 'Document uploads are disabled')
    # Only legacy installations define a request-size policy. Folder uploads
    # remain streamed without a new size cutoff.
    maximum = getattr(config, 'UPLOAD_MAX_MB', None)
    if maximum:
        raw_len = request.headers.get('content-length', '0')
        try:
            declared = int(raw_len)
        except ValueError:
            raise HTTPException(400, 'Invalid Content-Length header')
        if declared > maximum * 1024 * 1024:
            raise HTTPException(413, 'Document exceeds the configured upload limit')
    host = _client_ip(request)
    queue = upload_limits[host]
    now = time.monotonic()
    while queue and queue[0] < now - 3600:
        queue.popleft()
    if len(queue) + count > config.UPLOAD_RATE_LIMIT_PER_HOUR or sum(t > now - 60 for t in queue) + count > int(os.getenv('UPLOAD_RATE_LIMIT_PER_MINUTE','10')):
        raise HTTPException(429, 'Too many document uploads; please try again later')
    queue.extend([now] * count)


@app.get('/api/artifacts/{ident}', response_model=ArtifactPayload)
async def artifact(ident: str, request: Request, via: str | None = Query(None)):

    with storage.database() as db:
        row = storage.folder(db, ident)
        row['uploaded_at'] = db.execute('SELECT unixepoch(?)',(row['created_at'],)).fetchone()[0]
        row['documents'] = [dict(d, search_status=storage.search_status(d)) for d in db.execute(
            """SELECT doc_id,original_filename,status,index_status,graph_status,progress_current,
                      progress_total,chunk_count,cancel_requested
               FROM documents WHERE folder_id=? AND status='approved' AND cancel_requested=0
               ORDER BY id""", (ident,))]
    if via not in ('scan', 'refresh'):
        _record_scan(ident, request, 'link')
    return catalogue_payload(row)


@app.post('/api/artifacts/{ident}/warm', status_code=202)
def warm_artifact(ident: str):
    with storage.database() as db:
        storage.folder(db, ident)
    return {'status':'already warm' if state.get('models') else 'warming'}


def event(kind, data):
    return f'event: {kind}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n'


async def folder_answer(ident: str, question: str, history=None, answer_language=None) -> dict:
    row, approved = await asyncio.to_thread(storage.snapshot, ident)
    language = folders.reply_language(question, answer_language)
    if not approved and row['_processing']:
        return folders.processing_answer(language)
    async with state['chat_slots']:
        result = await folders.answer(row, question, state['models'], state['client'], approved,
                                      history=history, answer_language=answer_language)
    # Do not stream speculative text. A manager may have removed a source while the LLM ran.
    def verified():
        latest, current = storage.snapshot(ident)
        versions = {key: version for key, version, _ in latest['_search_revision']}
        prior = {key: version for key, version, _ in row['_search_revision']}
        if result['citations'] and (current != approved or latest['_search_revision'] != row['_search_revision']
                                    or latest['_names'] != row['_names']):
            return False
        if result['citations']:
            refs = {c['ref'] for c in result['citations']}
            bound = {number for block in result.get('blocks', []) for number in block['refs']}
            if not refs or bound != refs:
                return False
        needed = []
        for citation in result['citations']:
            key, page = citation['doc_id'], citation['page']
            if (citation['folder_id'] != ident or key not in current or current[key] != approved.get(key)
                    or citation['doc_name'] != latest['_names'].get(key)
                    or versions.get(key) != prior.get(key)):
                return False
            needed.append((key, page, current[key]))
        pages = pgvector.sources_batch(ident, needed) if needed else {}
        for citation in result['citations']:
            if not citation['text'] or citation['text'] not in pages.get((citation['doc_id'], citation['page']), ''):
                return False
        return True

    if not await asyncio.to_thread(verified):
        raise ProviderError('Source changed during verification')
    if not result['citations'] and row['_processing'] and result.get('search_status') != 'incomplete':
        return folders.processing_answer(language)
    return result


@app.post('/api/chat')
async def chat(body: Chat, request: Request):
    if not body.question.strip() or '\x00' in body.question:
        raise HTTPException(422, 'Enter a question.')
    if not state.get('models'):
        raise HTTPException(503, 'The guide is warming up. Try again shortly.')
    ident = body.folder_id
    # Middleware checks the configured audience login and session policy.
    access.require(request, 'AUDIENCE')
    if body.artifact_id is not None and body.artifact_id != ident:
        raise HTTPException(404, 'Artifact unavailable in this folder.')
    body.artifact_id = ident
    def lookup():
        with storage.database() as db:
            return storage.folder(db, ident)
    row = await asyncio.to_thread(lookup)
    body.session_id = body.session_id or request.state.visitor_session
    rid = _req_id(request)

    async def generate():
        started = time.perf_counter()
        if state['chat_active'] >= config.MAX_CONCURRENT_LLM + config.MAX_LLM_QUEUE:
            state['metrics']['chat_rejected'] = state['metrics'].get('chat_rejected', 0) + 1
            yield event('error', 'The guide is busy. Please try again shortly.')
            return
        state['chat_active'] += 1
        graph.yield_to_chat(state)
        state['metrics']['chat_requests'] += 1
        timings = {}
        outcome = 'interrupted'
        try:
            yield event('status', dict(branch='retrieving', pages=[], request_id=rid))
            token = folders.request_timings.set(timings)
            usage = {}
            stats_token = generation.request_stats.set(usage)
            try:
                deadline = asyncio.timeout(float(os.getenv('CHAT_TIMEOUT_SECONDS', '240')))
                try:
                    async with deadline:
                        result = await folder_answer(
                            ident, body.question, [turn.model_dump() for turn in body.history], body.answer_language
                        )
                except TimeoutError:
                    if not deadline.expired():
                        raise
                    result = folders.incomplete(folders.reply_language(body.question, body.answer_language))
            finally:
                folders.request_timings.reset(token)
                generation.request_stats.reset(stats_token)
                timings.update({k: usage.get(k, 0) for k in ('llm_calls', 'prompt_tokens', 'completion_tokens')})
            citations = result['citations']
            verified = result.get('verified') is True and bool(citations)
            if citations and not verified:
                raise ProviderError('Missing verification result')
            timings['verification'] = ('partial' if result.get('partial') else 'passed') if verified else (
                result.get('search_status', 'no_evidence'))
            pages = sorted({c['page'] for c in citations})
            path = 'corrective_rag_extract' if citations else 'refusal_no_evidence'
            ids = [f"{c['doc_id']}:{c['chunk_index']}" for c in citations]
            trace = PipelineTrace(ident)
            trace.data.update(request_id=rid, folder_id=ident, path=path, source='folder',
                              integrity={'passed':verified}, generation={'chunk_ids':ids})
            trace.data['vector_db'].update(queried=True, artifact_id=ident, folder_id=ident,
                                          collection='folder_chunks_v2', chunk_ids=ids, pages=pages)
            trace.data['llm'].update(model=config.LLM_MODEL, used=bool(usage.get('llm_calls')),
                                     prompt_tokens=usage.get('prompt_tokens'), output_tokens=usage.get('completion_tokens'))
            pipeline = dict(trace.pipeline(), folder_id=ident, artifact_id=ident,
                            verification=timings['verification'], citations=citations)
            claims = [block for block in result.get('blocks', []) if block['refs']]
            scores = dict(status='ready', search_status=result.get('search_status', 'searchable'),
                          refusal={'refused': not citations,
                                   'reason_code': None if citations or result.get('search_status') else 'not_in_records'},
                          supported_count=len(claims), scored_sentence_count=len(claims), unsupported_count=0,
                          hallucination_check='Passed' if verified else 'Not applicable')
            answer_text = result['answer']
            timings['ttft_ms'] = round((time.perf_counter()-started)*1000, 2)
            for start in range(0, len(answer_text), 120):
                yield event('token', answer_text[start:start + 120])
                await asyncio.sleep(0)
            outcome = 'answered' if citations else 'refused'
            try:
                await asyncio.to_thread(append_trace, config.DATA, trace)
                if state.get('qa_logger'):
                    who = getattr(request.state, 'principal', {}) or {}
                    entry, sources = build_qa_record(body=body, trace=trace, answer=result['answer'], scores=scores,
                        artifact_source=row['source'], retrieval_ms=timings.get('retrieval_ms'), ttft_ms=timings['ttft_ms'],
                        total_ms=round((time.perf_counter()-started)*1000,2), error=False,
                        session_salt=state['qa_session_salt'], user_id=who.get('id'), role=who.get('role','AUDIENCE'))
                    scores['qa_id'] = state['qa_logger'].enqueue_qa(entry, sources)
            except Exception as exc:
                log.warning('Could not save chat analytics request=%s cause=%s', rid, type(exc).__name__)
            yield event('sources', pages)
            yield event('result', dict(result, audio_ready=verified, verified=verified,
                validation={'crag_grade':('Partial' if result.get('partial') else 'Correct') if verified else 'Incorrect',
                            'claim_checks':[dict(doc_id=c['doc_id'], page=c['page'], supported=verified,
                                                 claims=[i for i, block in enumerate(claims, 1)
                                                         if c['ref'] in block['refs']])
                                            for c in citations],
                            'hallucination_check':scores['hallucination_check']}))
            yield event('done', dict(request_id=rid, groundedness={'ok':verified}, pipeline=pipeline))
            yield event('scores', scores)
        except Exception as exc:
            outcome = type(exc).__name__
            timings['verification'] = 'unavailable'
            log.warning('Chat verification interrupted request=%s cause=%s', rid, outcome)
            yield event('error', 'The guide could not verify an answer. Please try again.')
        finally:
            state['chat_active'] -= 1
            timings['total_ms'] = round((time.perf_counter()-started)*1000, 2)
            state['metrics']['last_chat_ms'] = {k: v for k, v in timings.items() if k.endswith('_ms')}
            logging.getLogger('uvicorn.error').info(json.dumps(
                dict(event='chat', request_id=rid, outcome=outcome, **timings), separators=(',', ':')
            ))

    return StreamingResponse(generate(), media_type='text/event-stream',
        headers={'Cache-Control':'no-store','X-Accel-Buffering':'no','X-Request-ID':rid})


_DIST = config.ROOT / 'frontend' / 'dist'
if config.SERVE_FRONTEND and (_DIST / 'index.html').is_file():
    @app.get('/assets/{asset_path:path}')
    async def prod_assets(asset_path: str):
        assets_root = (_DIST / 'assets').resolve()
        target = (assets_root / asset_path).resolve()
        if not target.is_relative_to(assets_root) or not target.is_file():
            raise HTTPException(404, 'Not found')
        return FileResponse(target, headers={'Cache-Control': 'public, max-age=31536000, immutable'})

    @app.get('/{full_path:path}')
    async def spa_fallback(full_path: str):
        if access.SECONDARY and full_path.rstrip('/') in {'login', 'manager', 'curator', 'change-password', 'setup', 'add-document'}:
            return RedirectResponse(config.PUBLIC_BASE_URL + '/' + full_path.rstrip('/'), status_code=302)
        if full_path.startswith(('api/', 'media/')) or full_path in ('api', 'media'):
            raise HTTPException(404, 'Not found')
        dist_root = _DIST.resolve()
        target = (dist_root / full_path).resolve() if full_path else dist_root / 'index.html'
        if target.is_relative_to(dist_root) and target.is_file() and target != dist_root / 'index.html':
            return FileResponse(target)
        return FileResponse(dist_root / 'index.html', headers={'Cache-Control': 'no-cache, no-store, must-revalidate'})
