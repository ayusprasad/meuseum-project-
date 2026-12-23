"""Isolated folder review and API tests, run via unittest discover -s /tests.

The app's SQLite schema, filesystem, PDF preflight, HTTP policy and streaming
code run locally. No models, MySQL connections or external services are needed.
"""

import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

import pymupdf
from backend.app import access, config, main
from backend.app.knowledge import documents, jobs, reviews, storage
from backend.app.knowledge.naming import document_name, slugify, validate_name
from backend.app.qr.util import decode_image
from backend.app.store import pgvector
from fastapi import HTTPException
from fastapi.testclient import TestClient

CURATOR = {"id": 8, "role": "CURATOR", "username": "curator"}
MANAGER = {"id": 9, "role": "MANAGER", "username": "manager"}
VISITOR = {"id": None, "role": "AUDIENCE", "guest": True}


def pdf(pages=1, *, attachment=False, password=False):
    with pymupdf.open() as doc:
        for index in range(pages):
            doc.new_page().insert_text(
                (40, 60), f"The document describes a glass object on page {index + 1}."
            )
        if attachment:
            doc.embfile_add("notes.txt", b"additional attachment")
        if password:
            return doc.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="reader", owner_pw="owner")
        return doc.tobytes()


class FolderFixture(unittest.TestCase):
    """Common isolated catalogue used by the review and recovery suites."""

    def setUp(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.root = base / "storage"
        self.enterContext(
            patch.multiple(
                config,
                DATA=base,
                MYSQL_ENABLED=False,
                UPLOAD_ENABLED=True,
                PUBLIC_BASE_URL="https://example.test",
                AUDIENCE_LOGIN_REQUIRED=False,
            )
        )
        self.enterContext(patch.object(storage, "ROOT", self.root))
        self.enterContext(patch.object(reviews, "managers", return_value=[9, 10]))
        self.remove_vectors = self.enterContext(patch.object(pgvector, "delete_document", autospec=True))
        self.inventory = self.enterContext(patch.object(pgvector, "inventory", return_value={}))
        self.prepare_resume = self.enterContext(patch.object(pgvector, "prepare_resume", return_value=1))
        self.index = self.enterContext(patch.object(pgvector, "index_document_resumable", autospec=True))
        self.data = pdf()
        with storage.database(True) as db:
            db.executescript(storage.SCHEMA)
            self.a = storage.create(db, "Folder A", "", "curator")
            self.b = storage.create(db, "Folder B", "", "curator")
        self.ident = self.a["folder_id"]

    def submit(self, doc_id=None, *, folder=None, filename="shared_doc.pdf", data=None, actor=CURATOR):
        return reviews.submit(
            actor, folder or self.ident, filename, BytesIO(self.data if data is None else data), doc_id
        )

    def current(self, doc_id):
        with storage.database() as db:
            return storage.document(db, self.ident, doc_id)

    def denied(self, status, fn, *args, **kwargs):
        with self.assertRaises(HTTPException) as error:
            fn(*args, **kwargs)
        self.assertEqual(error.exception.status_code, status)


class DocumentReviews(FolderFixture):
    def test_committed_pages_are_searchable_during_processing_until_cancelled(self):
        row = self.submit("a198")
        reviews.decide(MANAGER, self.ident, row["doc_id"], "approve")
        job = jobs.claim()
        self.assertEqual(storage.snapshot(self.ident)[1], {})
        self.denied(404, documents.published, self.ident, row["doc_id"])

        with storage.database(True) as db:
            db.execute("UPDATE documents SET chunk_count=1,progress_current=1 WHERE doc_id=?", (row["doc_id"],))
        self.assertEqual(storage.snapshot(self.ident)[1], {row["doc_id"]: row["sha256"]})
        self.assertEqual(documents.published(self.ident, row["doc_id"])["index_status"], "processing")

        with storage.database(True) as db:
            db.execute("UPDATE documents SET cancel_requested=1 WHERE doc_id=?", (row["doc_id"],))
        self.assertEqual(storage.snapshot(self.ident)[1], {})
        self.denied(404, documents.published, self.ident, row["doc_id"])
        self.assertEqual(job["doc_id"], row["doc_id"])

    def test_notation_and_folder_normalization(self):
        self.assertEqual(slugify("  Fólder   A! "), "folder_a")
        self.assertEqual(slugify("E\u0301tude"), slugify("Étude"))
        for name in ("AUX", "資料室", "ä" * 160, "Archive 71 / A & B", "../"):
            with self.subTest(name=name):
                slug = slugify(name)
                self.assertRegex(slug, r"^[a-z0-9]+(_[a-z0-9]+)*$")
                self.assertEqual(slugify(slug), slug)
        filename = document_name("a198", "folder_a")
        self.assertEqual(filename, "doc-a198-folder_a.pdf")
        validate_name(filename, "a198", "folder_a")
        for invalid in ("folder_b", "Folder_A", "../folder_a", "folder__a", "folder a", ""):
            with self.assertRaises(ValueError):
                validate_name(filename, "a198", invalid)
        for invalid in ("", "é", "x_y", "a/b", "a\\b", "A-B", "a\n", "A" * 65):
            with self.assertRaises(ValueError):
                document_name(invalid, "folder_a")
            self.denied(422, self.submit, invalid)
        for invalid in (filename + ".pdf", filename + "\n", "../" + filename, "doc-b198-folder_a.pdf"):
            with self.assertRaises(ValueError):
                validate_name(invalid, "a198", "folder_a")
        self.denied(404, self.submit, folder="missing")

    def test_dynamic_folder_names_and_labels(self):
        with storage.database(True) as db:
            extra = storage.create(db, "資料室", "Any description", "curator")
            self.denied(409, storage.create, db, "Fólder-A", "", "manager")
        self.assertEqual(extra["display_name"], "資料室")
        self.assertEqual(len({f["qr_token"] for f in [self.a, self.b, extra]}), 3)
        for folder in [self.a, self.b, extra]:
            path = self.root / "folders" / folder["folder_name"]
            self.assertTrue((path / "documents").is_dir())
            self.assertEqual(list((path / "qr").iterdir()), [path / "qr" / "folder_qr.png"])
            label = decode_image((self.root / folder["qr_image_path"]).read_bytes())
            self.assertRegex(label, r"^https://example\.test/f/[A-Za-z0-9_-]{43}$")
            self.assertEqual(documents.resolve(label)["folder_id"], folder["folder_id"])
            self.assertEqual(documents.resolve(folder["qr_token"])["folder_name"], folder["folder_name"])
            self.denied(404, documents.resolve, folder["folder_id"])

    def test_metadata_and_same_content_copies_are_independent(self):
        first = self.submit("Id41", filename=r"C:\temp\shared_doc.pdf")
        other = self.submit(folder=self.b["folder_id"])
        extra = self.submit()
        self.assertEqual(first["original_filename"], "shared_doc.pdf")
        self.assertEqual(first["file_path"], "folders/folder_a/documents/doc-Id41-folder_a.pdf")
        self.assertEqual(len({r["doc_id"] for r in [first, other, extra]}), 3)
        for row in [first, other, extra]:
            self.assertEqual(row["status"], "pending")
            self.assertIsNone(row["index_status"])
            self.assertEqual(row["sha256"], first["sha256"])
            self.assertEqual(storage.pdf_path(row).read_bytes(), self.data)
            self.assertEqual(row["size"], len(self.data))
            self.assertIn(row["folder_name"], row["stored_filename"])
            result = documents.public_doc(row)
            self.assertIsNone(result["image_url"])
            self.assertTrue({"file_path", "sha256", "qr_url", "qr_token", "qr_image_path"}.isdisjoint(result))
        self.assertIsNone(jobs.claim())
        self.index.assert_not_called()
        self.denied(409, self.submit, "id41", folder=self.b["folder_id"])
        self.denied(404, documents.published, self.ident, first["doc_id"])

    def test_pdf_preflight_and_legacy_limits(self):
        for value in [
            b"",
            b"not a PDF",
            b"%PDF-1.7\ninvalid\n%%EOF",
            self.data[:-12],
            pdf(password=True),
            pdf(attachment=True),
        ]:
            self.denied(422, self.submit, data=value)
        for filename in ["file.pdf.exe", "notes.exe", "nul\x00.pdf", "line\nbreak.pdf"]:
            self.denied(422, self.submit, filename=filename)
        # Binary PDF bytes disguised as plain text must be rejected.
        self.denied(422, self.submit, filename="notes.txt", data=self.data)
        self.assertFalse(list(self.root.rglob("*.part")))
        self.assertFalse(list(self.root.rglob("*.pdf")))
        with patch.dict(os.environ, KNOWLEDGE_MAX_PAGES="1", UPLOAD_MAX_PAGES="1", KNOWLEDGE_MAX_TEXT="8"):
            row = self.submit(data=pdf(101))
        self.assertEqual(row["status"], "pending")

    def test_streaming_has_no_file_size_cutoff(self):
        # Add a valid PDF comment immediately before startxref, without changing any object offsets.
        header, trailer = self.data.rsplit(b"startxref", 1)
        with tempfile.TemporaryFile() as source:
            source.write(header)
            for _ in range(34):
                source.write(b"%" + b"x" * (1024 * 1024) + b"\n")
            source.write(b"startxref" + trailer)
            size = source.tell()
            source.seek(0)

            class BoundedReader:
                def read(self, count):
                    if not 0 < count <= 1024 * 1024:
                        raise AssertionError(f"Unbounded read: {count}")
                    return source.read(count)

            with patch.dict(os.environ, UPLOAD_MAX_MB="1", KNOWLEDGE_MAX_MB="1"):
                row = reviews.submit(CURATOR, self.ident, "large_doc.pdf", BoundedReader())
        self.assertEqual(row["size"], size)
        self.assertEqual(storage.pdf_path(row).stat().st_size, size)
        self.assertEqual(storage.checksum(storage.pdf_path(row)), row["sha256"])
        self.assertIsNone(jobs.claim())

    def test_provenance_metadata_is_distinct_from_an_attachment(self):
        # The parser permits a C2PA manifest but not arbitrary embedded files.
        with pymupdf.open(stream=self.data, filetype="pdf") as doc:
            stream = doc.get_new_xref()
            doc.update_object(stream, "<< /Type /EmbeddedFile /Subtype /application#2Fc2pa >>")
            doc.update_stream(stream, b"opaque provenance data")
            spec = doc.get_new_xref()
            doc.update_object(
                spec,
                f"""<< /Type /Filespec /Subtype (application/c2pa)
                /AFRelationship /C2PA_Manifest /F (Content Credentials)
                /EF << /F {stream} 0 R >> >>""",
            )
            doc.xref_set_key(doc.pdf_catalog(), "AF", f"[{spec} 0 R]")
            doc.xref_set_key(
                doc.pdf_catalog(),
                "Names",
                f"<< /EmbeddedFiles << /Names [(Content Credentials) {spec} 0 R] >> >>",
            )
            self.assertEqual(doc.embfile_count(), 1)
            self.assertEqual(self.submit(data=doc.tobytes())["status"], "pending")
            doc.xref_set_key(spec, "AFRelationship", "/Data")
            self.denied(422, self.submit, data=doc.tobytes())
            doc.xref_set_key(spec, "AFRelationship", "/C2PA_Manifest")
            doc.xref_set_key(stream, "Subtype", "/text#2Fplain")
            self.denied(422, self.submit, data=doc.tobytes())

    def test_parallel_submissions_compete_for_global_id(self):
        def compete(folder):
            try:
                return self.submit("shared01", folder=folder["folder_id"])["status"]
            except HTTPException as exc:
                return exc.status_code

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(compete, (self.a, self.b)))
        self.assertCountEqual(results, ["pending", 409])
        self.assertEqual(len(list(self.root.rglob("*.pdf"))), 1)
        self.assertFalse(list(self.root.rglob("*.part")))

    def test_parallel_decisions_and_claims_publish_once(self):
        row = self.submit()

        def approve(actor):
            try:
                return reviews.decide(actor, self.ident, row["doc_id"], "approve")["index_status"]
            except HTTPException as exc:
                return exc.status_code

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(approve, [MANAGER, dict(MANAGER, id=10, username="manager2")]))
            claimed = list(pool.map(lambda _: jobs.claim(), range(2)))
        self.assertCountEqual(results, ["queued", 409])
        self.assertEqual([c["doc_id"] for c in claimed if c], [row["doc_id"]])
        updated = self.current(row["doc_id"])
        self.assertEqual(updated["index_status"], "processing")
        self.assertIn(updated["approved_by"], ("manager", "manager2"))
        self.assertEqual(updated["uploaded_by"], "curator")
        self.assertLessEqual(updated["created_at"], updated["decided_at"])
        with storage.database() as db:
            events = list(db.execute("SELECT recipient_id, event FROM folder_notifications"))
            self.assertCountEqual(
                list(map(tuple, events)), [(9, "pending"), (10, "pending"), (8, "approved")]
            )
            self.assertEqual(
                db.execute("SELECT count(*) FROM folder_audit WHERE action='approve'").fetchone()[0], 1
            )

    def test_rejection_removes_staged_data_and_retains_audit(self):
        row = self.submit()
        path = storage.pdf_path(row)
        rejected = reviews.decide(MANAGER, self.ident, row["doc_id"], "reject", "  Review needed  ")
        self.assertEqual(rejected["rejection_reason"], "Review needed")
        self.assertEqual(rejected["status"], "rejected")
        self.assertIsNone(rejected["file_path"])
        self.assertFalse(path.exists())
        self.remove_vectors.assert_called_once_with(row["doc_id"])
        self.assertIsNone(jobs.claim())
        self.denied(409, reviews.decide, MANAGER, self.ident, row["doc_id"], "approve")
        self.denied(409, self.submit, row["doc_id"])
        self.assertNotEqual(self.submit()["doc_id"], row["doc_id"])

    def test_reindex_is_scoped_and_skips_pending_and_rejected(self):
        self.submit("a")
        self.submit("b", folder=self.b["folder_id"])
        self.submit("pending")
        self.submit("rejected")
        reviews.decide(MANAGER, self.ident, "rejected", "reject", "Needs changes")
        reviews.decide(MANAGER, self.ident, "a", "approve")
        reviews.decide(MANAGER, self.b["folder_id"], "b", "approve")
        self.assertIsNotNone(jobs.claim())
        self.assertIsNotNone(jobs.claim())
        self.assertEqual(reviews.reindex(self.ident), 1)
        self.assertEqual(jobs.claim()["doc_id"], "a")
        self.assertIsNone(jobs.claim())
        self.assertEqual(reviews.reindex(), 2)
        self.assertEqual({jobs.claim()["doc_id"], jobs.claim()["doc_id"]}, {"a", "b"})
        self.assertIsNone(jobs.claim())


class FolderAPI(FolderFixture):
    def setUp(self):
        super().setUp()
        # Only session lookup is stubbed. The real middleware checks roles and CSRF.
        self.enterContext(patch.object(access, "enabled", return_value=True))
        self.enterContext(patch.object(access, "SECONDARY", False))
        self.principal = self.enterContext(patch.object(access, "principal_for"))
        self.enterContext(patch.dict(main.limits, clear=True))
        self.enterContext(patch.dict(main.upload_limits, clear=True))
        # Do not run production lifespan hooks in these offline tests.
        self.client = TestClient(main.app, follow_redirects=False)
        self.addCleanup(self.client.close)
        self.route = f"/api/folders/{self.ident}"
        self.sign_in(CURATOR)

    def sign_in(self, actor):
        self.principal.return_value = dict(actor, csrf_hash=access.digest("test_token"))
        self.client.headers["x-csrf-token"] = "test_token"

    def test_access_and_publication(self):
        path = self.route + "/documents"
        files = {"file": ("shared_doc.pdf", self.data, "application/pdf")}
        self.sign_in(VISITOR)
        self.assertEqual(self.client.post(path, files=files).status_code, 401)
        self.assertEqual(self.client.get(path).status_code, 401)
        self.sign_in(CURATOR)
        del self.client.headers["x-csrf-token"]
        self.assertEqual(self.client.post(path, files=files).status_code, 403)
        self.sign_in(CURATOR)
        bad = {"file": ("shared_doc.pdf", self.data, "text/plain")}
        self.assertEqual(self.client.post(path, files=bad).status_code, 415)
        uploaded = self.client.post(path, files=files)
        self.assertEqual(uploaded.status_code, 201, uploaded.text)
        row = uploaded.json()
        doc = f"{path}/{row['doc_id']}"
        self.assertEqual(self.client.get(path).json()["items"], [row])
        self.assertEqual(self.client.get(doc + "/pdf").content, self.data)
        for url in [
            doc + "/approve",
            doc + "/reject",
            self.route + "/reindex",
            self.route + "/qr/regenerate",
            "/api/manager/knowledge/rescan",
        ]:
            self.assertEqual(self.client.post(url).status_code, 403)
        self.assertEqual(self.client.delete(doc).status_code, 403)
        self.sign_in(VISITOR)
        self.assertEqual(self.client.get(doc + "/pdf").status_code, 401)
        self.assertEqual(self.client.get(doc + "/source?page=1").status_code, 404)
        self.assertEqual(self.client.get(doc + "/image").status_code, 404)
        self.sign_in(MANAGER)
        self.assertEqual(self.client.delete(self.route).status_code, 409)
        self.assertEqual(self.client.post(doc + "/approve").json()["index_status"], "queued")
        self.assertEqual(self.client.get(doc + "/source?page=1").status_code, 404)
        self.assertEqual(self.client.delete(doc).status_code, 200)
        self.assertIsNone(jobs.claim())
        self.assertEqual(self.client.get(doc + "/pdf").status_code, 404)
        self.assertEqual(self.client.delete(self.route).status_code, 200)
        self.assertEqual(self.client.get(self.route + "/qr").status_code, 404)
        self.denied(409, self.submit, row["doc_id"], folder=self.b["folder_id"])

    def test_label_rotation_keeps_existing_documents_and_revokes_previous_link(self):
        row = self.submit("label01")
        url = self.route + "/qr"
        original = self.client.get(url + "?download=true")
        self.assertIn("attachment", original.headers["content-disposition"])
        before = decode_image(original.content)
        self.assertEqual(self.client.get(before).headers["location"], "/artifact/" + self.ident)
        self.sign_in(MANAGER)
        self.assertEqual(self.client.post(url + "/regenerate").status_code, 200)
        after = decode_image(self.client.get(url).content)
        self.assertNotEqual(before, after)
        self.assertEqual(self.client.get(before).status_code, 404)
        self.assertEqual(self.client.get(after).headers["location"], "/artifact/" + self.ident)
        self.assertEqual(storage.pdf_path(row).read_bytes(), self.data)
        self.assertEqual(self.client.get(f"{self.route}/documents/label01/qr").status_code, 404)
        self.assertIn(self.client.get(f"/api/artifacts/{self.ident}/qr").status_code, (403, 404))
        self.assertNotIn("qr_url", self.client.get(f"/api/artifacts/{self.ident}").json())

    def test_queue_and_notification_ownership(self):
        self.submit("first")
        self.submit("second", actor=dict(CURATOR, id=11))
        route = "/api/curator/documents"
        self.assertEqual([r["doc_id"] for r in self.client.get(route).json()["items"]], ["first"])
        self.sign_in(MANAGER)
        manager = self.client.get(route).json()
        self.assertEqual(manager["summary"]["pending"], 2)
        self.assertEqual(manager["unread"], 2)
        mark = f"{route}/notifications/{manager['notifications'][0]['id']}/read"
        self.sign_in(CURATOR)
        self.assertEqual(self.client.post(mark).status_code, 404)
        self.sign_in(MANAGER)
        self.assertEqual(self.client.post(mark).status_code, 200)
        self.assertEqual(self.client.get(route).json()["unread"], 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
