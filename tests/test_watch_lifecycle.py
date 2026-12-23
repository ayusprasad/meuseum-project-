"""Watch/queue contracts against a private catalogue. PostgreSQL is mocked by FolderFixture."""

from concurrent.futures import ThreadPoolExecutor
import hashlib
from io import StringIO
import os
from pathlib import Path
import time
from unittest.mock import patch

from backend.app.knowledge import documents, engine, jobs, migration, reviews, storage, watcher

if __package__:
    from .test_document_reviews import FolderFixture, MANAGER, pdf
else:
    from test_document_reviews import FolderFixture, MANAGER, pdf


class WatchFixture(FolderFixture):
    def setUp(self):
        super().setUp()
        self.mount = self.root.parent / 'my documents'
        self.collection = self.mount / 'folder_a'
        self.collection.mkdir(parents=True)
        self.enterContext(patch.dict(os.environ, {
            'DOCS_DIR': str(self.mount), 'DOCS_REQUIRE_MOUNT': 'false',
        }))

    def ingest(self):
        groups, complete = watcher.scan(self.mount)
        self.assertTrue(complete)
        for group in groups:
            watcher._ingest(group, self.mount)
        return groups


class WatchContracts(WatchFixture):
    def test_polling_same_bytes_keeps_revision_and_one_claim(self):
        source = self.collection / 'research notes.md'
        source.write_text('A short note on the bronze object.')
        self.ingest()
        self.ingest()
        with ThreadPoolExecutor(max_workers=4) as pool:
            claims = [r for r in pool.map(lambda _: jobs.claim(), range(4)) if r]
        self.assertEqual(len(claims), 1)
        doc = claims[0]
        self.assertEqual(doc['folder_id'], self.ident)
        self.assertEqual(watcher.source_paths(doc), [source])
        self.ingest()
        row = self.current(doc['doc_id'])
        self.assertEqual(row['revision'], doc['revision'])
        self.assertEqual(documents.public_doc(row)['pipeline_status'], 'processing')

    def test_staff_deletion_does_not_modify_source_or_republish_unchanged_bytes(self):
        source = self.collection / 'record.txt'
        source.write_bytes(b'Curatorial research notes')
        self.ingest()
        row = jobs.claim()
        reviews.decide(MANAGER, self.ident, row['doc_id'], 'delete')
        self.ingest()
        self.assertEqual(source.read_bytes(), b'Curatorial research notes')
        self.denied(404, self.current, row['doc_id'])
        self.assertIsNone(jobs.claim())

    def test_unreadable_collection_is_incomplete(self):
        (self.collection / 'book.pdf').write_bytes(self.data)
        self.ingest()
        with patch.object(watcher, '_groups', return_value=None):
            self.assertEqual(watcher.scan(self.mount), ([], False))
        self.assertEqual(jobs.claim()['folder_id'], self.ident)

    def test_numeric_images_are_sorted_across_extensions_and_ignore_links(self):
        for name in ('02.png', '1.jpg', '10.JPEG'):
            (self.collection / name).write_bytes(b'photo')
        outside = self.mount.parent / 'private.txt'
        outside.write_bytes(b'private')
        (self.collection / 'linked.txt').symlink_to(outside)
        groups, complete = watcher.scan(self.mount)
        self.assertTrue(complete)
        self.assertEqual(len(groups), 1)
        self.assertEqual([p.name for p in groups[0]['paths']], ['1.jpg', '02.png', '10.JPEG'])
        with self.assertRaises(ValueError):
            watcher.fingerprint([self.collection / 'linked.txt'], self.mount)


class WatchedSources(WatchFixture):
    def rows(self):
        with storage.database() as db:
            return [dict(row) for row in db.execute(storage.DOCS + " WHERE status='approved'")]

    def test_identical_files_share_index_until_one_changes(self):
        first = self.collection / 'a.txt'
        second = self.collection / 'b.txt'
        for source in (first, second):
            source.write_bytes(b'original')
        self.ingest()
        shared, = self.rows()
        self.assertEqual(shared['sha256'], hashlib.sha256(b'original').hexdigest())
        first.write_bytes(b'revised')
        self.assertEqual(watcher.source_paths(shared, verify=True), [second])
        self.ingest()
        self.assertEqual(len(self.rows()), 2)
        self.assertEqual(self.current(shared['doc_id'])['sha256'], shared['sha256'])
        self.assertEqual(watcher.source_paths(shared), [second])
        first.write_bytes(b'original')
        self.ingest()
        merged, = self.rows()
        self.assertEqual(merged['doc_id'], shared['doc_id'])
        second.unlink()
        watcher._remove_missing(self.mount, {'folder_a/a.txt'})
        self.assertEqual(watcher.source_paths(merged, verify=True), [first])
        self.assertEqual(self.current(shared['doc_id'])['status'], 'approved')

    def test_content_scoped_to_distinct_slug_collisions(self):
        other = self.mount / 'folder a'
        other.mkdir()
        for folder in (self.collection, other):
            (folder / 'report.txt').write_bytes(b'one')
        self.ingest()
        self.ingest()
        self.assertEqual(len({doc['folder_id'] for doc in self.rows()}), 2)

    def test_one_unstable_or_unreadable_scan_never_retires_document(self):
        source = self.collection / 'a.txt'
        source.write_bytes(b'initial')
        poll = watcher.Poller(self.mount).poll
        poll()
        source.write_bytes(b'changing')
        poll()
        self.assertFalse(self.rows())
        poll()
        initial, = self.rows()
        with patch.object(watcher, '_hashes', side_effect=AssertionError('repeated hash')):
            poll()
        source.unlink()
        poll()
        with patch.object(watcher, '_groups', return_value=None):
            poll()
        poll()
        self.assertEqual(len(self.rows()), 1)
        removed = self.mount.parent / 'missing-collection'
        self.collection.rename(removed)
        poll()
        poll()
        self.assertEqual(len(self.rows()), 1)
        removed.rename(self.collection)
        poll()
        poll()
        self.assertFalse(self.rows())
        with storage.database() as db:
            self.assertEqual(db.execute('SELECT cleanup FROM documents WHERE doc_id=?',
                                        (initial['doc_id'],)).fetchone()[0], 1)

    def test_linux_bind_mount_fallback_parses_mountinfo(self):
        with patch.dict(os.environ, DOCS_REQUIRE_MOUNT='true'):
            self.assertFalse(watcher._available(self.mount))
            with patch.object(Path, 'is_mount', return_value=False), patch(
                'builtins.open', return_value=StringIO('45 2 0:9 / /real\\040mount rw - ext4 /dev/abc rw\n')
            ), patch.object(Path, 'is_dir', return_value=True):
                self.assertTrue(watcher._available(Path('/real mount')))

    def test_legacy_fingerprint_upgrade_keeps_document_and_index(self):
        source = self.collection / 'a.txt'
        source.write_bytes(b'original')
        self.ingest()
        before, = self.rows()
        key = source.relative_to(self.mount).as_posix()
        legacy = hashlib.sha256(key.encode() + b'\0original').hexdigest()
        with storage.database(True) as db:
            db.execute("UPDATE documents SET sha256=?,index_status='indexed'", (legacy,))
            db.execute("UPDATE watched_sources SET fingerprint=?", (legacy,))
        self.ingest()
        row, = self.rows()
        self.assertEqual((row['doc_id'], row['sha256'], row['index_status']), (before['doc_id'], legacy, 'indexed'))
        self.assertEqual(watcher.source_paths(row, verify=True), [source])
        source.write_bytes(b'edited')
        with self.assertRaisesRegex(ValueError, 'checksum'):
            watcher.source_paths(row, verify=True)


class JobLifecycle(WatchFixture):
    def setUp(self):
        super().setUp()
        self.enterContext(patch.object(documents, 'staff', return_value=MANAGER))

    def watched(self, content=b'Museum item', *, name='record.txt'):
        (self.collection / name).write_bytes(content)
        self.ingest()
        return jobs.claim()

    def test_queue_upgrade_idempotent_on_previous_catalogue(self):
        self.submit('archive')
        with storage.database(True) as db:
            for column in ('priority', 'attempts', 'retry_at'):
                db.execute(f'ALTER TABLE documents DROP COLUMN {column}')
        migration.migrate()
        migration.migrate()
        self.assertEqual(self.current('archive')['priority'], 10)
        self.assertEqual(storage.pdf_path(self.current('archive')).read_bytes(), self.data)
        with storage.database() as db:
            self.assertEqual(db.execute('PRAGMA integrity_check').fetchone()[0], 'ok')

    def test_watch_claim_precedes_seed_and_corrupt_file_is_terminal(self):
        self.submit('seed')
        reviews.decide(MANAGER, self.ident, 'seed', 'approve')
        with storage.database(True) as db:
            db.execute("UPDATE documents SET priority=0 WHERE doc_id='seed'")
        doc = self.watched(b'corrupt', name='corrupt.pdf')
        self.assertEqual(doc['origin'], 'watch')
        self.index.side_effect = lambda row, pages, models, **kwargs: len(list(pages))
        with self.assertLogs(jobs.log, level='ERROR'):
            jobs.process(doc, None)
        row = self.current(doc['doc_id'])
        self.assertEqual(row['index_status'], 'failed')
        self.assertIsNone(row['retry_at'])
        self.assertEqual(jobs.claim()['doc_id'], 'seed')
        self.assertEqual(engine.report()['errors'], 1)

    def test_transient_errors_back_off_stop_and_allow_staff_retry(self):
        doc = self.watched()
        ident = doc['doc_id']
        self.prepare_resume.side_effect = ConnectionError('private diagnostic')
        for attempt in range(1, 5):
            started = time.time()
            with self.assertLogs(jobs.log, level='ERROR') as logs:
                jobs.process(doc, None)
            self.assertNotIn('private diagnostic', str(logs.output))
            failed = self.current(ident)
            self.assertEqual(failed['attempts'], attempt)
            self.assertIsNone(jobs.claim())
            if attempt < 4:
                self.assertGreaterEqual(failed['retry_at'] - started, 5 * 2 ** (attempt - 1))
                with patch.object(jobs.time, 'time', return_value=failed['retry_at'] + 1):
                    doc = jobs.claim()
            else:
                self.assertIsNone(failed['retry_at'])
        documents.retry_document(self.ident, ident, None)
        retry = jobs.claim()
        self.assertEqual((retry['attempts'], retry['priority']), (1, 30))

    def test_queued_cancel_and_retry_keep_the_same_source_and_change_generation(self):
        self.submit('Book7')
        doc = reviews.decide(MANAGER, self.ident, 'Book7', 'approve')
        self.assertEqual(documents.cancel_document(self.ident, 'Book7', None),
                         {'status': 'cancelled', 'doc_id': 'Book7'})
        self.assertIsNone(jobs.claim())
        self.assertFalse(storage.snapshot(self.ident)[1])
        self.assertEqual(documents.retry_document(self.ident, 'Book7', None),
                         {'status': 'queued', 'doc_id': 'Book7'})
        retry = jobs.claim()
        self.assertEqual(retry['sha256'], doc['sha256'])
        self.assertEqual(retry['index_epoch'], doc['index_epoch'] + 1)
        self.assertEqual(storage.pdf_path(retry).read_bytes(), self.data)

    def test_queued_cancellation_targets_only_the_claimed_generation(self):
        self.submit('Book7')
        doc = reviews.decide(MANAGER, self.ident, 'Book7', 'approve')

        def after_cancel(key, *, version=None):
            # The next request may arrive between SQLite commit and vector cleanup.
            documents.retry_document(self.ident, 'Book7', None)
            self.assertEqual(key, doc['doc_id'])
            self.assertIsNotNone(version)
            self.assertEqual(version['sha256'], doc['sha256'])
            self.assertEqual(version['index_epoch'], doc['index_epoch'])
            self.assertGreater(self.current(key)['index_epoch'], version['index_epoch'])

        self.remove_vectors.side_effect = after_cancel
        self.assertEqual(documents.cancel_document(self.ident, 'book7', None),
                         {'status': 'cancelled', 'doc_id': 'book7'})
        self.remove_vectors.assert_called_once()
        self.assertEqual(jobs.claim()['doc_id'], 'Book7')

    def test_cancellation_racing_publication_survives_restart(self):
        def close_call(job, pages, models, **kwargs):
            self.assertTrue(list(pages))
            kwargs['on_page'](1, 1)
            self.assertIn(job['doc_id'], storage.snapshot(self.ident)[1])
            documents.cancel_document(self.ident, job['doc_id'], None)
            return 1

        self.index.side_effect = close_call
        row = self.watched()
        with self.assertLogs(jobs.log, level='ERROR'):
            jobs.process(row, None)
        jobs.recover()
        failed = self.current(row['doc_id'])
        self.assertEqual(failed['index_status'], 'failed')
        self.assertEqual(failed['error'], 'Ingestion cancelled')
        self.assertFalse(storage.snapshot(self.ident)[1])
        self.assertIsNone(jobs.claim())

    def test_ocr_report_includes_skipped_pages_after_retry_and_rejects_changed_content(self):
        doc = self.watched(pdf(3), name='book.pdf')
        ident = doc['doc_id']
        meta = dict(doc_id=ident, revision=doc['revision'])
        quality = dict(engine='tesseract', confidence=41.2, blur=True, retake=True, split=False)
        jobs._record_page(meta, dict(page=1, page_count=3, ocr_quality=quality))
        jobs._record_page(meta, dict(page=1, page_count=3, ocr_quality=quality))
        status = documents.document_status(self.ident, ident, None)
        self.assertEqual(status['ocr_pages'], [dict(page=1, **quality)])
        self.assertEqual((status['ocr_count'], status['retake_count']), (1, 1))
        self.assertTrue(status['has_pdf'])
        self.assertEqual(documents.preview(self.ident, ident, None).media_type, 'application/pdf')
        jobs.recover()
        self.assertEqual(documents.document_status(self.ident, ident, None)['ocr_count'], 1)
        (self.collection / 'book.pdf').write_bytes(b'changed')
        self.denied(404, documents.preview, self.ident, ident, None)
        self.ingest()
        self.assertEqual(documents.document_status(self.ident, ident, None)['ocr_count'], 0)

    def test_pdf_progress_chat_priority_early_search_and_cache_revision(self):
        state = {'chat_active': 1}
        doc = self.watched(pdf(3), name='book.pdf')
        ident = doc['doc_id']
        progress = []

        def index(job, pages, models, **kwargs):
            for number, _ in pages:
                self.assertFalse(state['chat_active'])
                kwargs['on_page'](number, number)
                row = documents.document_status(self.ident, ident, None)
                progress.append(row['progress'])
                folder, approved = storage.snapshot(self.ident)
                self.assertEqual(approved[ident], doc['sha256'])
                self.assertEqual(folder['_search_revision'], ((ident, doc['revision'], number),))
                state['chat_active'] = 1
            return len(progress)

        self.index.side_effect = index
        with patch.object(jobs.time, 'sleep', side_effect=lambda delay: state.update(chat_active=0)):
            jobs.process(doc, None, state)
        self.assertEqual(progress, [dict(current=i, total=3) for i in (1, 2, 3)])
        self.assertEqual(self.current(ident)['index_status'], 'indexed')
        self.assertEqual(self.current(ident)['graph_status'], 'queued')
        self.inventory.return_value = {ident: dict(
            folder_id=self.ident, folder_name=doc['folder_name'], sha256=doc['sha256'],
            doc_name=doc['stored_filename'], chunk_count=3, embed_model='bge-m3',
            chunk_version=jobs.pgvector.CHUNK_VERSION,
        )}
        self.assertEqual(engine.check(), [])
