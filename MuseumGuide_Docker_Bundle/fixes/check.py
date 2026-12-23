"""Run via docker exec -i <app> python -B - with this file on stdin."""
import secrets
from datetime import timedelta

from backend.app.db import mysql as db
from backend.app.qr.util import decode_image
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, insert, select, update
from sqlalchemy.pool import StaticPool

from backend.app import access, config
from backend.app.knowledge import documents, storage
from backend.app.knowledge import engine as catalogue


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
            body = {'username': ' ' + username.upper() + ' ', 'password': password}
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
    """Verify folder labels, published file integrity and the vector inventory without changes."""
    issues = catalogue.check()
    assert not issues, issues
    with storage.database() as database:
        rows = database.execute("SELECT * FROM folders").fetchall()
    tokens = set()
    for row in rows:
        ident = row["folder_id"]
        label = decode_image(storage.qr_path(row).read_bytes())
        assert label == config.PUBLIC_BASE_URL + "/f/" + row["qr_token"], ident
        assert row["qr_token"] not in tokens, ident
        tokens.add(row["qr_token"])
        assert documents.resolve(label)["folder_id"] == ident, ident
    print(len(rows), "folder labels and document links verified")


if __name__ == "__main__":
    accounts()
    collection()
