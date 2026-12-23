"""Folder migration with actual PDFs and SQLite, including interrupted reruns."""

import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pymupdf
from backend.app import config
from backend.app.knowledge import migration, storage as s
from backend.app.knowledge.naming import document_name
from backend.app.qr.util import decode_image


class Migration(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.legacy = self.base / "legacy"
        self.enterContext(
            patch.dict(
                os.environ, KNOWLEDGE_DIR=str(self.legacy), KNOWLEDGE_MANIFEST=str(self.base / "empty.json")
            )
        )
        self.enterContext(
            patch.multiple(
                config,
                DATA=self.base,
                UPLOAD_DIR=self.base / "uploads",
                PUBLIC_BASE_URL="https://example.test",
            )
        )
        self.enterContext(patch.object(s, "ROOT", self.base / "storage"))
        old = self.base / "qrs"
        old.mkdir()
        (old / "A.png").write_bytes(b"legacy")
        (old / "keep.txt").write_bytes(b"untouched")
        with pymupdf.open() as doc:
            doc.new_page().insert_text((42, 42), "Material is glass.")
            doc.new_page().insert_text((42, 42), "MUSEUM QR GUIDE\nA")
            data = doc.tobytes()
        with s.database(True) as db:
            db.executescript("""
                CREATE TABLE artifacts(id TEXT, pdf TEXT, title TEXT, publication TEXT,
                                       payload TEXT,normalized TEXT);
                CREATE TABLE uploads(qr_url TEXT);
                CREATE TABLE knowledge_state(artifact_id TEXT,folder TEXT);
                CREATE TABLE artifact_pages(artifact_id TEXT,path TEXT);
                CREATE TABLE knowledge_registry(normalized TEXT);
                INSERT INTO artifacts VALUES ('old','retired.pdf','Archived','retired','old','old');
            """)
            for key in ("A", "B"):
                title = f"Folder {key}"
                folder = self.legacy / title
                folder.mkdir(parents=True)
                (folder / 'shared_doc.pdf').write_bytes(data)
                db.execute(
                    "INSERT INTO artifacts VALUES(?,?,?,'published','old','old')",
                    (key, "shared_doc.pdf", title),
                )
                db.execute("INSERT INTO knowledge_state VALUES(?,?)", (key, title))
                db.execute("INSERT INTO artifact_pages VALUES(?,?)", (key, title + "/shared_doc.pdf"))
            (self.legacy / "Folder A" / "notes.pdf").write_bytes(data)
            db.execute("INSERT INTO artifact_pages VALUES('A','Folder A/notes.pdf')")

    def test_repeat_preserves_identity_and_backups(self):
        migration.migrate()
        with s.database() as db:
            tokens = dict(db.execute("SELECT folder_id,qr_token FROM folders"))
            self.assertEqual(set(tokens), {"A", "B"})
            self.assertEqual(len(set(tokens.values())), 2)
            self.assertFalse(
                migration.tables(db) & {"artifacts", "uploads", "knowledge_registry", "knowledge_state"}
            )
            view = {x[1] for x in db.execute("PRAGMA table_info(artifacts)")}
            self.assertFalse(view & {"payload", "normalized", "qr_url"})
            rows = list(db.execute(s.DOCS))
            self.assertEqual(len(rows), 3)
            for r in rows:
                self.assertEqual(r["stored_filename"], document_name(r["doc_id"], r["folder_name"]))
                self.assertEqual(r["index_status"], "queued")
                with pymupdf.open(s.pdf_path(r)) as file:
                    self.assertEqual(len(file), 1)
                    self.assertIn("Material is glass", file[0].get_text())
        self.assertFalse((self.base / "qrs/A.png").exists())
        self.assertTrue((self.base / "qrs/keep.txt").is_file())
        with pymupdf.open(self.legacy / "Folder A" / "shared_doc.pdf") as source:
            self.assertEqual(len(source), 2)
        backup = self.base / "before-folders.sqlite"
        with sqlite3.connect(backup) as old:
            self.assertEqual(old.execute('SELECT count(*) FROM artifacts').fetchone()[0], 3)
        old.close()
        self.assertIn("A.png", (self.base / "folder-migration.log").read_text())
        with s.database(True) as db:
            db.execute("UPDATE documents SET index_status='indexed'")
        migration.migrate()
        with s.database() as db:
            self.assertEqual(tokens, dict(db.execute("SELECT folder_id,qr_token FROM folders")))
            self.assertEqual(
                db.execute("SELECT count(*) FROM documents WHERE index_status='indexed'").fetchone()[0], 3
            )
            for row in db.execute('SELECT * FROM folders'):
                label = decode_image(s.qr_path(row).read_bytes())
                self.assertEqual(label, config.PUBLIC_BASE_URL + '/f/' + row['qr_token'])

    def test_missing_companion_does_not_drop_the_legacy_index(self):
        (self.legacy / "Folder A" / "notes.pdf").unlink()
        with self.assertRaisesRegex(FileNotFoundError, "notes.pdf"):
            migration.migrate()
        with s.database() as db:
            self.assertIn("artifact_pages", migration.tables(db))
        self.assertTrue((self.base / "qrs/A.png").exists())

    def test_empty_seed_mount_is_retryable(self):
        with s.database(True) as db:
            db.execute("DROP TABLE knowledge_state")
            db.execute("DROP TABLE artifact_pages")
        (self.base / "empty.json").write_text(
            '[{"artifact":"A","path":"a/a.pdf"},{"artifact":"B","path":"b/b.pdf"}]'
        )
        with self.assertRaisesRegex(FileNotFoundError, "KNOWLEDGE_DIR"):
            migration.migrate()
        with s.database() as db:
            self.assertIn("artifacts", migration.tables(db))
            self.assertFalse(db.execute("SELECT * FROM folder_migrations").fetchall())

    def test_missing_managed_file_aborts_cleanup_and_resumes(self):
        path = self.legacy / "Folder B" / "shared_doc.pdf"
        data = path.read_bytes()
        path.unlink()
        with self.assertRaises(FileNotFoundError):
            migration.migrate()
        with s.database() as db:
            self.assertIn("artifacts", migration.tables(db))
            self.assertFalse(db.execute("SELECT * FROM folder_migrations").fetchall())
        self.assertTrue((self.base / "qrs/A.png").exists())
        path.write_bytes(data)
        migration.migrate()
        with s.database() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM documents").fetchone()[0], 3)


if __name__ == "__main__":
    unittest.main()
