"""Characterize cross-cutting middleware without mounting private state."""
import asyncio
import gzip
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from fastapi import HTTPException
from starlette.requests import Request
from starlette.responses import StreamingResponse

from backend.app import access, config, main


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

    async def test_guest_denied_staff_api_even_when_sessions_unavailable(self):
        with patch.object(access, "enabled", return_value=True), patch.object(access, "_session", side_effect=OSError):
            req = request("/api/folders")
            req.scope["headers"].append((b"cookie", f"{access.COOKIE}=example".encode()))
            with self.assertRaises(HTTPException) as exc:
                await access.authorize(req)
            self.assertEqual(exc.exception.status_code, 401)
            self.assertTrue(req.state.principal["guest"])

    async def test_first_manager_setup_is_local_only(self):
        req = request("/api/auth/bootstrap", "POST")
        req.scope["client"] = ("192.0.2.3", 8080)
        self.assertFalse(access._localhost_setup(req))
        self.assertTrue(access._localhost_setup(request("/api/auth/bootstrap", "POST")))
