"""Characterize cross-cutting middleware without mounting private state."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from fastapi import HTTPException
from starlette.requests import Request
from starlette.responses import StreamingResponse

from backend.app import access, config, main
from backend.app.knowledge import engine, storage
from test_document_reviews import FolderFixture


def request(path="/api/artifacts", method="GET"):
    return Request(dict(type="http", method=method, path=path, scheme="http",
                        client=("testclient", 4071), headers=[(b"accept-encoding", b"gzip")]))


async def serve(req, parts, **kwargs):
    async def stream():
        for part in parts:
            yield part

    async def handler(_):
        return StreamingResponse(stream(), **kwargs)

    with patch.object(access, "authorize"):
        return await main.guard_and_headers(req, handler)


class Middleware(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.enterContext(patch.dict(main.limits, clear=True))
        self.enterContext(patch.dict(main.upload_limits, clear=True))

    async def test_event_stream_not_consumed(self):
        response = await serve(request("/api/chat", "POST"), [b"data: ok\n\n"], media_type="text/event-stream")
        self.assertNotIn("content-encoding", response.headers)
        self.assertEqual([part async for part in response.body_iterator], [b"data: ok\n\n"])
        self.assertTrue(response.headers["x-request-id"])

    async def test_known_json_preserves_body_and_cookie(self):
        data = b'"' + b"x" * 1000 + b'"'
        response = await serve(request(), [data[:500], data[500:]], media_type="application/json",
                               headers={"content-length": str(len(data))})
        self.assertEqual(gzip.decompress(response.body), data)
        self.assertIn("museum_visitor", response.headers["set-cookie"])

    async def test_unbounded_downloads_and_byte_ranges_remain_streams(self):
        for headers in ({}, {"content-length": "50000000"},
                        {"content-length": "600", "content-disposition": "inline"},
                        {"content-length": "600", "content-range": "bytes 0-599/800"}):
            with self.subTest(headers=headers):
                parts = [b"x" * 300, b"y" * 300]
                response = await serve(request(), parts, media_type="text/plain", headers=headers,
                                       status_code=206 if "content-range" in headers else 200)
                self.assertNotIn("content-encoding", response.headers)
                self.assertEqual([part async for part in response.body_iterator], parts)

    async def test_compression_preserves_other_vary_fields(self):
        response = await serve(request(), [b"x" * 600], headers={"content-length": "600", "vary": "Origin"})
        self.assertEqual(set(response.headers["vary"].split(", ")), {"Origin", "Accept-Encoding"})

    async def test_upload_disabled_and_limits(self):
        with patch.object(config, "UPLOAD_ENABLED", False):
            with self.assertRaises(HTTPException) as exc:
                main._upload_guard(request(), 1)
            self.assertEqual(exc.exception.status_code, 404)
        with patch.multiple(config, UPLOAD_ENABLED=True, UPLOAD_RATE_LIMIT_PER_HOUR=2):
            main._upload_guard(request(), 2)
            with self.assertRaises(HTTPException) as exc:
                main._upload_guard(request(), 1)
            self.assertEqual(exc.exception.status_code, 429)

    async def test_upload_slots_are_released_on_failure(self):
        gate = asyncio.BoundedSemaphore(1)
        entered, proceed = asyncio.Event(), asyncio.Event()

        async def handler(req):
            entered.set()
            await proceed.wait()
            raise OSError("private filename")

        with patch.dict(main.state, upload_slots=gate), patch.object(access, "authorize"):
            path = "/api/folders/test/documents"
            first = asyncio.create_task(main.guard_and_headers(request(path, "POST"), handler))
            await entered.wait()
            try:
                self.assertTrue(gate.locked())
                busy = await serve(request(path, "POST"), [b"ignored"])
                self.assertEqual(busy.status_code, 429)
                self.assertTrue(busy.headers["x-request-id"])
            finally:
                proceed.set()
                self.assertEqual((await first).status_code, 500)
            self.assertFalse(gate.locked())

    async def test_expired_hosts_can_be_reclaimed_without_resetting_active_limits(self):
        main.limits["old"].append(900)
        main.limits["current"].append(999)
        main._expire_buckets(main.limits, 940)
        self.assertEqual(set(main.limits), {"current"})

    def test_parallel_upload_limits_share_one_reservation(self):
        def send(_):
            try:
                main.admit_upload(request())
                return 201
            except HTTPException as exc:
                return exc.status_code
        with patch.multiple(config, UPLOAD_ENABLED=True, UPLOAD_RATE_LIMIT_PER_HOUR=3), \
                ThreadPoolExecutor(max_workers=10) as pool:
            self.assertCountEqual(pool.map(send, range(10)), [201] * 3 + [429] * 7)

    async def test_guest_denied_staff_api_even_when_sessions_unavailable(self):
        with patch.object(access, "enabled", return_value=True), patch.object(access, "_session", side_effect=OSError):
            req = request("/api/folders")
            req.scope["headers"].append((b"cookie", f"{access.COOKIE}=example".encode()))
            with self.assertRaises(HTTPException) as exc:
                await access.authorize(req)
            self.assertEqual(exc.exception.status_code, 401)
            self.assertTrue(req.state.principal["guest"])

    async def test_error_log_uses_template_and_request_id_only(self):
        async def handler(req):
            req.scope["route"] = SimpleNamespace(path="/f/{token}")
            raise ValueError("private content")

        with patch.object(access, "authorize"), self.assertLogs(main.log, "ERROR") as captured:
            response = await main.guard_and_headers(request("/f/privatevalue"), handler)
        entry = json.loads(captured.records[0].getMessage())
        self.assertEqual(entry["request_id"], response.headers["x-request-id"])
        self.assertEqual(entry["route"], "/f/{token}")
        self.assertEqual(entry["cause"], "ValueError")
        self.assertNotIn("private", str(captured.output))

    async def test_first_manager_setup_is_local_only(self):
        req = request("/api/auth/bootstrap", "POST")
        req.scope["client"] = ("192.0.2.3", 8080)
        self.assertFalse(access._localhost_setup(req))
        self.assertTrue(access._localhost_setup(request("/api/auth/bootstrap", "POST")))


class Credentials(unittest.TestCase):
    def test_setup_lock_survives_until_commit_or_rollback(self):
        for count, action in [(0, "commit"), (1, "rollback")]:
            with self.subTest(count=count), patch.object(access, "enabled", return_value=True), \
                    patch.object(access.mysql_db, "get_rw_engine") as engine, \
                    patch.object(access, "hash_password", return_value="fixture"), patch.object(access, "audit"):
                conn = engine.return_value.connect.return_value.__enter__.return_value
                conn.dialect.name = "mysql"
                calls = []

                def execute(stmt):
                    sql = str(stmt)
                    calls.append("release" if "RELEASE_LOCK" in sql else "sql")
                    return SimpleNamespace(scalar=lambda: 1 if "GET_LOCK" in sql else count, lastrowid=7)

                conn.execute.side_effect = execute
                conn.commit.side_effect = lambda: calls.append("commit")
                conn.rollback.side_effect = lambda: calls.append("rollback")
                body = access.LoginInput(username="fixture", password="one")
                if count:
                    with self.assertRaises(HTTPException) as exc:
                        access.bootstrap(body, request())
                    self.assertEqual(exc.exception.status_code, 404)
                else:
                    self.assertTrue(access.bootstrap(body, request())["created"])
                self.assertEqual(calls[-2:], [action, "release"])

    def test_change_locks_credentials_before_verifying(self):
        req = request()
        req.state.principal = {"id": 7, "username": "fixture", "role": "CURATOR"}
        body = access.PasswordChange(current_password="old", new_password="new")
        with patch.object(access.mysql_db, "rw_connection") as db, patch.object(access, "hash_password"), \
                patch.object(access, "verify_password", return_value=False):
            execute = db.return_value.__enter__.return_value.execute
            with self.assertRaises(HTTPException) as exc:
                access.change_password(body, req)
            self.assertEqual(exc.exception.status_code, 401)
            self.assertIn("FOR UPDATE", str(execute.call_args.args[0]))


class Health(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.enterContext(patch.dict(main.state, {
            "records": {}, "readiness": {}, "llm_state": "warm", "index_error": None,
        }, clear=True))

    async def test_simultaneous_probes_share_work_and_next_probe_is_fresh(self):
        entered = asyncio.Event()
        release = asyncio.Event()

        async def sync():
            entered.set()
            await release.wait()

        with patch.object(main, "_sync_catalog", side_effect=sync) as refresh, \
                patch.object(main.engine, "counts", return_value=dict(indexed=2, errors=1, queued=3)) as counts:
            tasks = [asyncio.create_task(main.health()) for _ in range(12)]
            await entered.wait()
            tasks[0].cancel()
            release.set()
            with self.assertRaises(asyncio.CancelledError):
                await tasks[0]
            results = await asyncio.gather(*tasks[1:])
            self.assertEqual(refresh.await_count, 1)
            self.assertEqual(counts.call_count, 1)
            self.assertTrue(all(item["readiness"]["knowledge_errors"] == 1 for item in results))
            counts.return_value = dict(indexed=4, errors=0, queued=2)
            self.assertEqual((await main.health())["readiness"]["indexed"], 4)

    async def test_broken_probe_is_not_cached(self):
        with patch.object(main, "_sync_catalog", side_effect=[OSError(), None]), \
                patch.object(main.engine, "counts", return_value=dict(indexed=0, errors=0, queued=0)):
            with self.assertRaises(OSError):
                await main.health()
            self.assertEqual((await main.health())["readiness"]["queued"], 0)


class ProbeCounts(FolderFixture):
    def test_fast_counts_match_full_report_at_all_stages(self):
        with storage.database(True) as db:
            for i, status in enumerate((None, "queued", "processing", "indexed", "failed", "indexed")):
                db.execute("""INSERT INTO documents(doc_id,folder_id,stored_filename,original_filename,size,
                           sha256,status,index_status,uploaded_by,created_at,updated_at)
                           VALUES(?,?,?,?,1,'hash','approved',?,'staff','now','now')""",
                           (str(i), self.ident, f"{i}.txt", "example.txt", status))
            db.execute("UPDATE documents SET status='pending' WHERE doc_id='0'")
        full = engine.report()
        self.assertEqual(engine.counts(), {k: full[k] for k in ("indexed", "queued", "errors")})
