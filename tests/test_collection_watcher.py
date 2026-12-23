import os
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.app import config
from backend.app.knowledge import migration, storage, watcher


class CollectionWatcherTests(unittest.TestCase):
    def test_numbered_page_photos_are_one_book_in_numeric_order(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as directory:
            root = Path(directory) / 'documents'
            collection = root / 'folder_a'
            collection.mkdir(parents=True)
            for name in ('History_page_10.png', 'History_page_2.png', 'History_page_1.png'):
                (collection / name).write_bytes(b'page')

            rows, complete = watcher.scan(root)

            self.assertTrue(complete)
            self.assertEqual(len(rows), 1)
            self.assertEqual([p.name for p in rows[0]['paths']], [
                'History_page_1.png', 'History_page_2.png', 'History_page_10.png'
            ])

    def test_missing_documents_mount_is_not_a_complete_empty_scan(self):
        import tempfile
        with tempfile.TemporaryDirectory() as directory:
            self.assertIsNone(watcher.scan(Path(directory) / 'not-mounted'))

    def test_fingerprint_changes_when_a_source_changes(self):
        import tempfile
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / 'documents'
            collection = root / 'folder_a'
            collection.mkdir(parents=True)
            source = collection / 'book.txt'
            source.write_text('first version', encoding='utf-8')
            before, before_size = watcher.fingerprint([source], root)
            source.write_text('second version', encoding='utf-8')
            after, after_size = watcher.fingerprint([source], root)

            self.assertNotEqual(before, after)
            self.assertNotEqual(before_size, after_size)

    def test_watcher_registers_updates_and_removes_a_document(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as directory:
            base = Path(directory)
            root = base / 'documents'
            collection = root / 'folder_a'
            collection.mkdir(parents=True)
            source = collection / 'Book.txt'
            source.write_text('first edition text', encoding='utf-8')
            data = base / 'data'
            storage_root = base / 'storage'
            with patch.object(config, 'DATA', data), patch.object(storage, 'ROOT', storage_root), \
                    patch.dict(os.environ, {'DOCS_DIR': str(root)}):
                migration.migrate()
                group = {'key': 'folder_a/book.txt', 'title': 'Book',
                         'paths': [source], 'relative_paths': [source.relative_to(root).as_posix()]}
                watcher._ingest(group, root)
                with storage.database() as db:
                    row = db.execute("SELECT * FROM documents WHERE origin='watch'").fetchone()
                    self.assertEqual(row['index_status'], 'queued')
                    self.assertEqual(row['status'], 'approved')
                    self.assertEqual(watcher.source_paths(dict(row)), [source])
                    first_id = row['doc_id']
                    first_revision = row['revision']

                source.write_text('changed second edition text', encoding='utf-8')
                watcher._ingest(group, root)
                with storage.database() as db:
                    row = db.execute('SELECT * FROM documents WHERE doc_id=?', (first_id,)).fetchone()
                    self.assertGreater(row['revision'], first_revision)
                    self.assertEqual(row['index_status'], 'queued')

                watcher._remove_missing(root, set())
                with storage.database() as db:
                    row = db.execute('SELECT * FROM documents WHERE doc_id=?', (first_id,)).fetchone()
                    self.assertEqual(row['status'], 'deleted')
                    self.assertTrue(row['cleanup'])
