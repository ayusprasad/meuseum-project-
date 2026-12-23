"""Regression tests for engineering audit fixes (Rules 1-10)."""

from __future__ import annotations

import asyncio
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fastapi import HTTPException
from PIL import Image

from backend.app import access, config, main, reports
from backend.app.knowledge import jobs, storage
from backend.app.rag import generate
from backend.app.store import pgvector


class FakeRequest:
    def __init__(self, *, host='10.0.0.5', headers=None, chunks=(), cookies=None):
        self.client = type('C', (), {'host': host})()
        self.headers = {k.lower(): v for k, v in (headers or {}).items()}
        self._chunks = list(chunks)
        self.cookies = dict(cookies or {})
        self.state = type('S', (), {'visitor_session': 'cookie-id', 'principal': {}})()

    async def stream(self):
        for chunk in self._chunks:
            yield chunk


class FakeUpload:
    def __init__(self, data: bytes, content_type='image/png', filename='test.png'):
        self._buf = io.BytesIO(data)
        self.content_type = content_type
        self.filename = filename
        self.closed = False

    async def read(self, size=-1):
        return self._buf.read(size)

    async def close(self):
        self.closed = True


class AuditSecurityTests(unittest.IsolatedAsyncioTestCase):
    def test_csp_has_no_external_font_cdns(self):
        self.assertNotIn('fonts.googleapis.com', main.DOCUMENT_POLICY)
        self.assertNotIn('fonts.gstatic.com', main.DOCUMENT_POLICY)
        self.assertIn("font-src 'self'", main.DOCUMENT_POLICY)

    def test_upload_guard_rejects_non_numeric_content_length(self):
        req = FakeRequest(headers={'content-length': 'not-a-number'})
        with mock.patch.object(config, 'UPLOAD_ENABLED', True), mock.patch.object(
            config, 'UPLOAD_MAX_MB', 10, create=True
        ):
            with self.assertRaises(HTTPException) as ctx:
                main._upload_guard(req, 1)
        self.assertEqual(ctx.exception.status_code, 400)

    async def test_stt_rejects_oversized_declared_and_streamed_body(self):
        old_max = main.MAX_STT_BYTES
        main.MAX_STT_BYTES = 16
        main.stt_limits.clear()
        try:
            with mock.patch.object(config, 'STT_BACKEND', 'server'), mock.patch.object(
                main.stt, 'available', return_value=True
            ), mock.patch.dict(main.state, {'chat_active': 0}):
                req = FakeRequest(headers={'content-type': 'audio/wav', 'content-length': '32'})
                with self.assertRaises(HTTPException) as ctx:
                    await main.speech_to_text(req)
                self.assertEqual(ctx.exception.status_code, 413)

                req2 = FakeRequest(headers={'content-type': 'audio/wav'}, chunks=[b'a' * 10, b'b' * 10])
                with self.assertRaises(HTTPException) as ctx2:
                    await main.speech_to_text(req2)
                self.assertEqual(ctx2.exception.status_code, 413)
        finally:
            main.MAX_STT_BYTES = old_max

    async def test_decode_qr_rejects_oversized_image(self):
        old_max = main.MAX_QR_IMAGE_BYTES
        main.MAX_QR_IMAGE_BYTES = 32
        try:
            upload = FakeUpload(b'\x89PNG' + b'0' * 64)
            with self.assertRaises(HTTPException) as ctx:
                await main.decode(upload)
            self.assertEqual(ctx.exception.status_code, 413)
        finally:
            main.MAX_QR_IMAGE_BYTES = old_max

    def test_auth_attempt_sweep_reclaims_expired_and_bounds_size(self):
        buckets = {'old': access.deque([1.0])}
        access._sweep_attempts(buckets, 100.0)
        self.assertNotIn('old', buckets)
        many = {f'u{i}': access.deque([200.0 + i]) for i in range(access._MAX_ATTEMPT_KEYS + 50)}
        access._sweep_attempts(many, 100.0)
        self.assertEqual(len(many), access._MAX_ATTEMPT_KEYS)
        self.assertNotIn('u0', many)

    def test_report_rate_limit_uses_client_ip_not_cookie(self):
        reports._report_limits.clear()
        reports._next_report_sweep = 0.0
        req_a = FakeRequest(host='192.0.2.10', cookies={'museum_visitor': 'a'})
        req_b = FakeRequest(host='192.0.2.10', cookies={'museum_visitor': 'b'})
        key_a = reports._client_key(req_a)
        key_b = reports._client_key(req_b)
        self.assertEqual(key_a, key_b)
        for _ in range(5):
            reports._check_report_rate(key_a)
        with self.assertRaises(HTTPException) as ctx:
            reports._check_report_rate(key_b)
        self.assertEqual(ctx.exception.status_code, 429)

    def test_report_screenshot_checks_dimensions_before_load(self):
        buf = io.BytesIO()
        Image.new('RGB', (100, 100), 'white').save(buf, format='PNG')
        buf.seek(0)
        with mock.patch.object(reports, '_MAX_SCREENSHOT_PIXELS', 1000):
            with mock.patch.object(Image.Image, 'load', side_effect=AssertionError('load called before check')):
                with self.assertRaises(ValueError):
                    reports._save_screenshot(buf)

    async def test_report_cleans_screenshot_when_enqueue_fails(self):
        reports._report_limits.clear()
        buf = io.BytesIO()
        Image.new('RGB', (10, 10), 'white').save(buf, format='PNG')
        upload = FakeUpload(buf.getvalue(), 'image/png', 'shot.png')
        req = FakeRequest(host='192.0.2.99')
        fake_logger = mock.Mock(enqueue_report=mock.Mock(return_value=False))
        with tempfile.TemporaryDirectory() as td:
            with mock.patch.object(config, 'DATA', Path(td)), mock.patch.dict(
                main.state, {'qa_logger': fake_logger}
            ):
                with self.assertRaises(HTTPException) as ctx:
                    await reports.submit_report(
                        req, 'other', 'Valid report message text',
                        name='', email='', page_url='', screenshot=upload,
                    )
                self.assertEqual(ctx.exception.status_code, 503)
                shots = list((Path(td) / 'report_screenshots').glob('*.jpg'))
                self.assertEqual(shots, [])


class AuditPoolAndReliabilityTests(unittest.TestCase):
    def test_pgvector_pool_reuses_healthy_and_discards_broken(self):
        pgvector.close_pool()

        class FakeConn:
            def __init__(self, broken=False):
                self.closed = False
                self.broken = broken
                self.commits = 0
                self.rollbacks = 0

            def commit(self):
                self.commits += 1

            def rollback(self):
                self.rollbacks += 1

            def close(self):
                self.closed = True

        created = []

        def fake_connect(**kwargs):
            c = FakeConn()
            created.append(c)
            return c

        with mock.patch('psycopg.connect', side_effect=fake_connect):
            with pgvector.connect() as c1:
                self.assertIs(c1, created[0])
            self.assertEqual(created[0].commits, 1)
            with pgvector.connect() as c2:
                self.assertIs(c2, created[0])
            self.assertEqual(len(created), 1)
            c2.broken = True
            with self.assertRaises(RuntimeError):
                with pgvector.connect() as c3:
                    raise RuntimeError('boom')
            self.assertTrue(created[0].closed)
        pgvector.close_pool()

    def test_pgvector_sources_batch_single_query(self):
        fake_conn = mock.Mock()
        fake_conn.execute.return_value.fetchall.return_value = [
            ('doc1', 1, 'hello page 1'),
            ('doc2', 2, 'world page 2'),
        ]
        cm = mock.MagicMock()
        cm.__enter__.return_value = fake_conn
        cm.__exit__.return_value = False
        with mock.patch.object(pgvector, 'connect', return_value=cm):
            result = pgvector.sources_batch('F-1', [('doc1', 1, 'a' * 64), ('doc2', 2, 'b' * 64), ('doc1', 1, 'a' * 64)])
        self.assertEqual(result, {('doc1', 1): 'hello page 1', ('doc2', 2): 'world page 2'})
        self.assertEqual(fake_conn.execute.call_count, 2)  # SET LOCAL + 1 SELECT

    def test_report_smtp_runs_outside_db_transaction(self):
        in_tx = {'active': False}
        smtp_saw_tx = []

        class FakeConn:
            def __enter__(self):
                in_tx['active'] = True
                return self

            def __exit__(self, *args):
                in_tx['active'] = False
                return False

            def execute(self, stmt):
                res = mock.Mock()
                res.all.return_value = [('id1', 'a@b.com', 'subj', 'body', 0)]
                return res

        def fake_smtp(recipient, subject, body):
            smtp_saw_tx.append(in_tx['active'])

        with mock.patch.object(reports, '_mail_configured', return_value=True), mock.patch.object(
            reports.mysql_db, 'rw_connection', side_effect=lambda: FakeConn()
        ), mock.patch.object(reports, '_send_smtp', side_effect=fake_smtp):
            reports._deliver_once()
        self.assertEqual(smtp_saw_tx, [False])

    def test_metrics_exposes_chat_active_and_rejected(self):
        with mock.patch.dict(main.state, {'metrics': {'chat_requests': 5}, 'records': {'a': {}}, 'chat_active': 2}):
            with mock.patch.object(main.access, 'enabled', return_value=True), mock.patch.object(
                main, '_sync_catalog', new=mock.AsyncMock()
            ):
                data = asyncio.run(main.metrics(FakeRequest()))
        self.assertEqual(data['chat_active'], 2)
        self.assertEqual(data['chat_rejected'], 0)
        self.assertEqual(data['chat_requests'], 5)


class AuditHostDetectionTests(unittest.IsolatedAsyncioTestCase):
    async def test_select_excerpts_uses_openai_path_for_non_local_port_11434(self):
        client = mock.AsyncMock()
        resp = mock.Mock()
        resp.raise_for_status = mock.Mock()
        resp.json.return_value = {'choices': [{'message': {'content': '{"sources": [1]}'}}]}
        client.post.return_value = resp
        with mock.patch.object(config, 'LLM_BASE_URL', 'http://example.com:11434/v1'), mock.patch.object(
            config, 'LLM_MODEL', 'test-model'
        ), mock.patch.object(config, 'ROAMING_RAG', False):
            ids = await generate.select_excerpts(client, 'Art', 'Who?', ['Made by X.'])
        self.assertEqual(ids, [1])
        called_url = client.post.call_args.args[0]
        self.assertTrue(called_url.endswith('/chat/completions'), called_url)


if __name__ == '__main__':
    unittest.main()
