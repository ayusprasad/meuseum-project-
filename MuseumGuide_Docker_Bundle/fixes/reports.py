"""Visitor problem reports, manager inbox and opt-in SMTP outbox (SQLAlchemy Core)."""
from __future__ import annotations

import asyncio
import re
import smtplib
import tempfile
import threading
import time
import uuid
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from PIL import Image, UnidentifiedImageError
from sqlalchemy import desc, insert, select, update

from . import access, config
from .db import mysql as mysql_db
from .qa_logging import session_hash, utc_now_sql

router = APIRouter(prefix='/api')
_report_limits = defaultdict(deque)
_report_limit_lock = threading.Lock()
_next_report_sweep = 0.0
_MAX_REPORT_KEYS = 4096
_MAX_SCREENSHOT_BYTES = 10 * 1024 * 1024
_MAX_SCREENSHOT_PIXELS = 5_000_000
CATEGORIES = {'incorrect_answer', 'broken_qr', 'accessibility', 'upload', 'other'}


def _now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _client_key(request: Request) -> str:
    direct = request.client.host if request.client else ''
    if direct in ('127.0.0.1', '::1', 'localhost'):
        forwarded = (request.headers.get('x-real-ip') or request.headers.get('x-forwarded-for') or '').split(',')[0].strip()
        if forwarded:
            return forwarded[7:] if forwarded.startswith('::ffff:') else forwarded
    if direct:
        return direct[7:] if direct.startswith('::ffff:') else direct
    return getattr(getattr(request, 'state', None), 'visitor_session', 'unknown')


def _check_report_rate(key: str) -> None:
    global _next_report_sweep
    now = time.monotonic()
    cutoff = now - 3600
    with _report_limit_lock:
        if now >= _next_report_sweep:
            for host, events in list(_report_limits.items()):
                if not events or events[-1] < cutoff:
                    del _report_limits[host]
            while len(_report_limits) > _MAX_REPORT_KEYS:
                oldest = min(_report_limits, key=lambda k: _report_limits[k][-1] if _report_limits[k] else 0.0)
                del _report_limits[oldest]
            _next_report_sweep = now + 60
        events = _report_limits[key]
        while events and events[0] < cutoff:
            events.popleft()
        if len(events) >= 5:
            raise HTTPException(429, 'Please wait before sending another report')
        events.append(now)


def _save_screenshot(stream) -> str:
    """Validate dimensions before decoding pixels and save normalized JPEG."""
    with Image.open(stream) as picture:
        if picture.format not in ('PNG', 'JPEG', 'WEBP'):
            raise ValueError('Unsupported screenshot format')
        if picture.width <= 0 or picture.height <= 0 or picture.width * picture.height > _MAX_SCREENSHOT_PIXELS:
            raise ValueError('Screenshot dimensions exceed limit')
        picture.load()
        rgb = picture.convert('RGB')
        folder = config.DATA / 'report_screenshots'
        folder.mkdir(parents=True, exist_ok=True)
        file_name = uuid.uuid4().hex + '.jpg'
        rgb.save(folder / file_name, format='JPEG', quality=82)
        return file_name


@router.post('/reports', status_code=202)
async def submit_report(request: Request, category: str = Form(...), message: str = Form(...),
                        name: str = Form(''), email: str = Form(''), page_url: str = Form(''),
                        screenshot: UploadFile | None = File(None)):
    if category not in CATEGORIES or not 10 <= len(message.strip()) <= 4000 or len(name) > 160 or len(email) > 255 or len(page_url) > 500:
        raise HTTPException(422, 'Please check the report details')
    if email and not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', email):
        raise HTTPException(422, 'Enter a valid email or leave it blank')
    _check_report_rate(_client_key(request))
    visitor = request.state.visitor_session
    file_name = None
    if screenshot is not None:
        try:
            with tempfile.TemporaryFile() as spool:
                received = 0
                while chunk := await screenshot.read(1024 * 1024):
                    received += len(chunk)
                    if received > _MAX_SCREENSHOT_BYTES:
                        raise HTTPException(413, 'Screenshot exceeds maximum allowed size')
                    await asyncio.to_thread(spool.write, chunk)
                if not received:
                    raise ValueError('Empty screenshot')
                spool.seek(0)
                file_name = await asyncio.to_thread(_save_screenshot, spool)
        except HTTPException:
            raise
        except (UnidentifiedImageError, OSError, ValueError):
            raise HTTPException(415, 'Please choose a PNG, JPEG or WebP screenshot')
        finally:
            await screenshot.close()
    who = getattr(request.state, 'principal', {}) or {}
    ident = uuid.uuid4().hex
    logger = __import__('backend.app.main', fromlist=['state']).state.get('qa_logger')
    if logger is None:
        if file_name:
            (config.DATA / 'report_screenshots' / file_name).unlink(missing_ok=True)
        raise HTTPException(503, 'Reports are temporarily unavailable')
    try:
        accepted = logger.enqueue_report({'id': ident, 'created_at': utc_now_sql(),
            'user_id': who.get('id'), 'session_hash': session_hash(visitor, config.MYSQL_SESSION_SALT),
            'name': name.strip() or None, 'email': email.strip() or None, 'category': category,
            'message': message.strip(), 'page_url': page_url.strip() or None, 'screenshot_path': file_name})
    except Exception:
        if file_name:
            (config.DATA / 'report_screenshots' / file_name).unlink(missing_ok=True)
        raise
    if not accepted:
        if file_name:
            (config.DATA / 'report_screenshots' / file_name).unlink(missing_ok=True)
        raise HTTPException(503, 'Report could not be saved. Please retry')
    return {'id': ident, 'accepted': True}


@router.get('/manager/reports')
async def list_reports(request: Request):
    access.require(request, 'MANAGER')
    r = mysql_db.problem_reports
    with mysql_db.rw_connection() as conn:
        rows = conn.execute(
            select(
                r.c.id, r.c.created_at, r.c.name, r.c.email, r.c.category, r.c.message,
                r.c.page_url, r.c.screenshot_path, r.c.status, r.c.assigned_to, r.c.resolution_note,
            ).order_by(desc(r.c.created_at)).limit(300)
        ).mappings().all()
        return {'items': [dict(row) for row in rows]}


class ReportChange(BaseModel):
    status: str
    resolution_note: str = Field(default='', max_length=4000)
    assigned_to: int | None = None
    reply: bool = False


@router.patch('/manager/reports/{ident}')
async def change_report(ident: str, body: ReportChange, request: Request):
    actor = access.require(request, 'MANAGER')
    if body.status not in ('new', 'in_progress', 'resolved') or not re.fullmatch(r'[0-9a-f]{32}', ident):
        raise HTTPException(422, 'Invalid report update')
    r, ob = mysql_db.problem_reports, mysql_db.email_outbox
    now = _now()
    note_clean = body.resolution_note.strip()
    with mysql_db.rw_connection() as conn:
        row = conn.execute(select(r.c.email).where(r.c.id == ident)).first()
        if not row:
            raise HTTPException(404, 'Report not found')
        recipient = row[0]
        conn.execute(
            update(r)
            .where(r.c.id == ident)
            .values(status=body.status, resolution_note=note_clean or None, assigned_to=body.assigned_to)
        )
        queued = bool(body.reply and recipient and note_clean and _mail_configured())
        if queued:
            conn.execute(
                insert(ob).values(
                    id=uuid.uuid4().hex,
                    report_id=ident,
                    recipient=recipient,
                    subject='Museum guide report update',
                    body=note_clean,
                    created_at=now,
                    attempts=0,
                    next_attempt_at=now,
                )
            )
    access.audit('report_update', ident, principal=actor, details={'status': body.status, 'reply': body.reply})
    return {'ok': True, 'email_queued': queued}


@router.get('/manager/reports/{ident}/screenshot')
async def report_screenshot(ident: str, request: Request):
    access.require(request, 'MANAGER')
    if not re.fullmatch(r'[0-9a-f]{32}', ident):
        raise HTTPException(404, 'Screenshot unavailable')
    r = mysql_db.problem_reports
    with mysql_db.rw_connection() as conn:
        row = conn.execute(select(r.c.screenshot_path).where(r.c.id == ident)).first()
    if not row or not row[0] or not re.fullmatch(r'[0-9a-f]{32}\.jpg', row[0]):
        raise HTTPException(404, 'Screenshot unavailable')
    target = config.DATA / 'report_screenshots' / row[0]
    if not target.is_file():
        raise HTTPException(404, 'Screenshot unavailable')
    return FileResponse(target, media_type='image/jpeg', headers={'Cache-Control': 'private, no-store'})


def _mail_configured():
    return config.SMTP_ENABLED and all((config.SMTP_HOST, config.SMTP_USER, config.SMTP_PASSWORD,
                                        config.SMTP_FROM, config.MANAGER_NOTIFY_EMAIL))


def _send_smtp(recipient: str, subject: str, body: str) -> None:
    message = EmailMessage()
    message['From'], message['To'], message['Subject'] = config.SMTP_FROM, recipient, subject
    message.set_content(body)
    if config.SMTP_PORT == 465:
        with smtplib.SMTP_SSL(config.SMTP_HOST, config.SMTP_PORT, timeout=8) as smtp:
            smtp.login(config.SMTP_USER, config.SMTP_PASSWORD)
            smtp.send_message(message)
    else:
        with smtplib.SMTP(config.SMTP_HOST, config.SMTP_PORT, timeout=8) as smtp:
            smtp.starttls()
            smtp.login(config.SMTP_USER, config.SMTP_PASSWORD)
            smtp.send_message(message)


def _deliver_once():
    if not _mail_configured():
        return
    ob = mysql_db.email_outbox
    now = _now()
    # Fetch pending batch and release the DB transaction before blocking SMTP I/O.
    with mysql_db.rw_connection() as conn:
        pending = list(conn.execute(
            select(ob.c.id, ob.c.recipient, ob.c.subject, ob.c.body, ob.c.attempts)
            .where(ob.c.delivered_at.is_(None), ob.c.next_attempt_at <= now)
            .order_by(ob.c.created_at)
            .limit(5)
        ).all())
    for ident, recipient, subject, body, attempts in pending:
        try:
            _send_smtp(recipient, subject, body)
        except Exception:
            delay = min(3600, 30 * 2 ** min(int(attempts), 7))
            with mysql_db.rw_connection() as conn:
                conn.execute(
                    update(ob)
                    .where(ob.c.id == ident)
                    .values(attempts=int(attempts) + 1, next_attempt_at=_now() + timedelta(seconds=delay))
                )
        else:
            with mysql_db.rw_connection() as conn:
                conn.execute(
                    update(ob).where(ob.c.id == ident).values(delivered_at=_now(), attempts=int(attempts) + 1)
                )


async def outbox_worker():
    while True:
        try:
            await asyncio.to_thread(_deliver_once)
        except Exception:
            pass  # SMTP and MySQL outages never break visitor requests.
        await asyncio.sleep(15)
