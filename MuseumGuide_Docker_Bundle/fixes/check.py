"""Run via docker exec -i <app> python -B - with this file on stdin."""
import json
import secrets
import sqlite3
from datetime import timedelta
from urllib.request import urlopen

from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, insert, select, update
from sqlalchemy.pool import StaticPool
from backend.app import access, config
from backend.app.db import mysql as db
from backend.app.qr.util import decode_image, match, normalize
from backend.app.rag.integrity import pre_generation_gate
from backend.app.rag.structured import record_answer, transcript
from backend.app.scoring.scorer import support


def accounts():
    # Override the connection factory in this process only. Test accounts
    # and all their logs disappear with the in-memory engine.
    engine = create_engine('sqlite://', poolclass=StaticPool, connect_args={'check_same_thread': False})
    db.rw_connection = engine.begin
    for table in (db.users, db.user_sessions, db.audit_log):
        table.create(engine)
    app = FastAPI()
    app.include_router(access.router)

    @app.middleware('http')
    async def auth(request: Request, call_next):
        await access.authorize(request)
        return await call_next(request)

    with TestClient(app) as client:
        for role in ('MANAGER', 'CURATOR'):
            username = role.lower() + '-test'
            password = secrets.token_urlsafe(22)
            body = dict(username=' ' + username.upper() + ' ', password=password)
            with engine.begin() as conn:
                conn.execute(insert(db.users).values(username=username, role=role, display_name=role,
                    password_hash=access.hash_password(password), created_at=access._now()))
            for _ in range(13):
                login = client.post('/api/auth/login', json=body)
                assert login.status_code == 200 and login.json()['role'] == role
                me = client.get('/api/auth/me').json()
                assert me['role'] == role and me['csrf_token'] == login.json()['csrf_token']
                assert client.post('/api/auth/logout', headers={'X-CSRF-Token': me['csrf_token']}).is_success
                assert client.get('/api/auth/me').json()['guest']
            with engine.begin() as conn:
                conn.execute(update(db.users).where(db.users.c.username == username).values(
                    failed_logins=5, locked_until=access._now() - timedelta(minutes=1)))
            assert client.post('/api/auth/login', json=dict(body,password='invalid')).status_code == 401
            with engine.begin() as conn:
                row = conn.execute(select(db.users).where(db.users.c.username == username)).first()
                assert row.failed_logins == 1 and row.locked_until is None
            assert client.post('/api/auth/login', json=body).is_success
            print(role, 'session, CSRF, repeated sign-in and lock expiry passed')


def collection():
    con = sqlite3.connect('file:/state/museum.db?mode=ro', uri=True)
    con.row_factory = sqlite3.Row
    records = [dict(r) for r in con.execute("SELECT * FROM artifacts WHERE publication='published'")]
    index = {normalize(r['id']): r['id'] for r in records}
    dated = owners = 0
    for r in records:
        ident = r['id']
        chunks = [dict(c) for c in con.execute("SELECT * FROM chunks WHERE artifact_id=? ORDER BY rowid", (ident,))]
        assert chunks and all(c['artifact_id']==ident for c in chunks), ident
        if r['source']=='original':
            assert ident in chunks[0]['text'] and ident in transcript(ident,chunks), ident
            assert match(r['payload'], index)==ident
        with urlopen(f'http://127.0.0.1:8000/media/qrs/{ident}.png', timeout=10) as response:
            qr = decode_image(response.read())
        assert qr == f'{config.PUBLIC_BASE_URL}/artifact/{ident}' and match(qr, index)==ident, ident
        details = json.loads(r['details'])
        if details.get('Date'):
            result = record_answer('What date does the museum record give?',r,details,chunks)
            assert result and details['Date'] in result[0], ident
            dated += 1
        owner = record_answer('who owned it last',r,details,chunks)
        if owner:
            owners += 1
        if ident=='CMA-94979':
            assert '1765' in result[0] and 'Cleveland Museum of Art' in owner[0] and '1915' in owner[0]
            assert owner[1]==1 and support(owner[0],owner[2])['supported']
    assert not match('https://museum.invalid/partial',{'https://museum.invalid/partial/link':'OTHER'})
    assert not pre_generation_gate(None,'A',{},'',[{'artifact_id':'B'}])['passed']
    assert not pre_generation_gate(None,'A',{},'',[],web_docs=[{}])['passed']
    print(len(records),'published QR round trips and document links verified,',dated,'dates,',owners,'complete latest ownership entries')


if __name__ == '__main__':
    accounts()
    collection()
