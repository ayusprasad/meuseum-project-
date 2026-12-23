"""Crash and consistency tests for folder publication. Run with unittest discover -s /tests.

Use real temporary files, SQLite and the isolated PDF parser. Only pgvector's
external commit boundary is simulated here. test_folder_rag exercises real SQL.
"""

import os
from pathlib import Path
from tempfile import NamedTemporaryFile
import unittest
from unittest.mock import patch

import pymupdf
from backend.app.knowledge import engine, graph, jobs, reviews, storage
from backend.app.qr.util import decode_image

if __package__:
    from .test_document_reviews import MANAGER, FolderFixture
else:
    from test_document_reviews import MANAGER, FolderFixture


class RecoveryTests(FolderFixture):
    def setUp(self):
        super().setUp()
        self.vectors = {}
        self.inventory.side_effect = self.vectors.copy
        self.index.side_effect = self.commit
        self.remove_vectors.side_effect = lambda key, **kwargs: self.vectors.pop(key, None)

    def commit(self, row, pages, models, *, start_page, on_page):
        # Consume the actual parser stream before simulating PostgreSQL's atomic commit.
        extracted = []
        for number, text in pages:
            if text.strip():
                extracted.append((number, text))
            if extracted:
                self.vectors[row["doc_id"]] = {
                    "folder_id": row["folder_id"],
                    "folder_name": row["folder_name"],
                    "doc_name": row["stored_filename"],
                    "sha256": row["sha256"],
                    "embed_model": "bge-m3",
                    "index_epoch": row["index_epoch"],
                    "chunk_version": jobs.pgvector.CHUNK_VERSION,
                    "last_page": number,
                    "last_chunk": len(extracted)-1,
                    "chunk_count": len(extracted),
                }
                on_page(number, len(extracted))
        if not extracted:
            raise ValueError("Document has no usable text")
        return len(extracted)

    def claim(self, doc_id="a1", *, data=None):
        self.submit(doc_id, data=data)
        reviews.decide(MANAGER, self.ident, doc_id, "approve")
        job = jobs.claim()
        self.assertEqual(job["doc_id"], doc_id)
        self.assertEqual(self.current(doc_id)["index_status"], "processing")
        self.assertEqual(storage.snapshot(self.ident)[1], {})
        return job

    def publish(self):
        job = self.claim()
        jobs.process(job, None)
        self.assertEqual(self.current("a1")["index_status"], "indexed")
        self.assertEqual(storage.snapshot(self.ident)[1], {"a1": job["sha256"]})
        self.assertEqual(engine.check(), [])
        return job

    def test_only_parser_settings_reach_validation_and_extraction(self):
        private_keys = ("MYSQL_PASSWORD", "VECTOR_DB_PASSWORD", "LLM_API_KEY",
                        "MUSEUM_RAG_TOKEN", "HTTPS_PROXY", "KNOWLEDGE_PRIVATE_KEY")
        settings = {
            "KNOWLEDGE_MAX_PAGES": "35", "KNOWLEDGE_ZIP_RATIO": "100",
            "KNOWLEDGE_OCR_LANGUAGE": "eng+ben", "KNOWLEDGE_OCR_MARKER": str(self.root / "marker"),
            "STORAGE_DIR": str(self.root), "KNOWLEDGE_PACE": "0",
        }
        with (patch.dict(os.environ, {**dict.fromkeys(private_keys, "sensitive"), **settings}),
              patch.object(reviews.subprocess, "Popen", wraps=reviews.subprocess.Popen) as launch):
            doc = self.claim()
            jobs.process(doc, None)
        self.assertEqual(self.current(doc["doc_id"])["index_status"], "indexed")
        self.assertEqual(launch.call_count, 2)
        validation, extraction = (call.kwargs.get("env") for call in launch.call_args_list)
        for env in (validation, extraction):
            self.assertIsNotNone(env)
            self.assertFalse(set(private_keys).intersection(env))
            self.assertEqual(env["KNOWLEDGE_ZIP_RATIO"], "100")
        self.assertNotIn("KNOWLEDGE_OCR_MARKER", validation)
        self.assertNotIn("STORAGE_DIR", validation)
        self.assertEqual(extraction["KNOWLEDGE_PACE"], "1")
        for key in ("KNOWLEDGE_MAX_PAGES", "KNOWLEDGE_OCR_LANGUAGE", "KNOWLEDGE_OCR_MARKER", "STORAGE_DIR"):
            self.assertEqual(extraction[key], settings[key])

    def test_rollback_does_not_reserve_failed_upload(self):
        with (
            patch.object(storage, "audit", side_effect=OSError("disk full")),
            self.assertRaisesRegex(OSError, "disk full"),
        ):
            self.submit("a1")
        with storage.database() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM documents").fetchone()[0], 0)
            self.assertEqual(db.execute("SELECT count(*) FROM folder_notifications").fetchone()[0], 0)
        self.assertFalse(list(self.root.rglob("*.pdf")))
        self.assertFalse(list(self.root.rglob("*.part")))
        self.assertEqual(storage.pdf_path(self.submit("a1")).read_bytes(), self.data)

    def test_existing_unregistered_file_survives_upload_conflict(self):
        path = storage.directory(self.a["folder_name"]) / "documents" / "doc-a1-folder_a.pdf"
        for existing in (b"", b"external file", self.data):
            with self.subTest(size=len(existing)):
                path.write_bytes(existing)
                self.denied(409, self.submit, "a1")
                self.assertEqual(path.read_bytes(), existing)
                self.assertFalse(list(self.root.rglob("*.part")))

    def test_interrupted_upload_quarantines_only_uncommitted_file(self):
        existing = self.submit("a1")
        directory = storage.pdf_path(existing).parent
        orphan = directory / "doc-a2-folder_a.pdf"
        unrelated = directory / "external.txt"
        partial = self.root / ".incoming" / "pending.part"
        orphan.write_bytes(self.data)
        unrelated.write_bytes(b"preserve")
        partial.write_bytes(b"partial")
        with self.assertLogs(jobs.log, level="WARNING"):
            jobs.recover()
        jobs.recover()
        self.assertFalse(orphan.exists())
        self.assertFalse(partial.exists())
        self.assertEqual((self.root / "recovered" / "folder_a" / orphan.name).read_bytes(), self.data)
        self.assertEqual(storage.pdf_path(existing).read_bytes(), self.data)
        self.assertEqual(unrelated.read_bytes(), b"preserve")
        self.assertFalse(self.vectors)
        self.assertIsNone(jobs.claim())

    def test_recovery_preserves_unrelated_files_in_staging(self):
        self.submit("a1")
        path = self.root / ".incoming" / "staff-note.txt"
        path.write_bytes(b"keep")
        jobs.recover()
        self.assertEqual(path.read_bytes(), b"keep")
        self.assertEqual(storage.pdf_path(self.current("a1")).read_bytes(), self.data)

    def test_recovery_quarantines_interrupted_validation_without_overwriting(self):
        incoming = self.root / ".incoming"
        incoming.mkdir()
        for suffix in (".docx", ".pdf", ".png", ".txt"):
            prefix = "tmp" if suffix in (".pdf", ".txt") else "museum-upload-"
            with NamedTemporaryFile(dir=incoming, prefix=prefix, suffix=suffix, delete=False) as staged:
                staged.write(b"unfinished")
            name = Path(staged.name).name
            previous = self.root / "recovered" / ".incoming" / name
            previous.parent.mkdir(exist_ok=True, parents=True)
            previous.write_bytes(b"previous")
            with self.assertLogs(jobs.log, level="WARNING"):
                jobs.recover()
            jobs.recover()
            self.assertFalse((incoming / name).exists())
            self.assertEqual(previous.read_bytes(), b"previous")
            self.assertCountEqual([p.read_bytes() for p in previous.parent.glob("*" + suffix)],
                                  [b"previous", b"unfinished"])
        self.assertIsNone(jobs.claim())

    def test_recovery_and_submission_never_follow_a_staging_link(self):
        outside = self.root.parent / "unmanaged"
        outside.mkdir()
        (outside / "pending.part").write_bytes(b"keep")
        (self.root / ".incoming").symlink_to(outside, target_is_directory=True)
        jobs.recover()
        self.assertEqual((outside / "pending.part").read_bytes(), b"keep")
        self.denied(503, self.submit, "a1")
        self.assertIsNone(jobs.claim())

    def test_recovery_refuses_a_linked_destination(self):
        outside = self.root.parent / "unmanaged"
        outside.mkdir()
        (self.root / "recovered").symlink_to(outside, target_is_directory=True)
        incoming = self.root / ".incoming"
        incoming.mkdir()
        source = incoming / "pending.part"
        source.write_bytes(b"preserve")
        with self.assertLogs(jobs.log, level="WARNING"):
            jobs.recover()
        self.assertEqual(source.read_bytes(), b"preserve")
        self.assertFalse(list(outside.iterdir()))

    def test_uncommitted_label_cleanup_preserves_active_labels(self):
        with self.assertRaisesRegex(OSError, "rolled back"), storage.database(True) as db:
            row = storage.create(db, "Folder C", "", "curator")
            raise OSError("rolled back")
        with self.assertLogs(jobs.log, level="WARNING"):
            jobs.recover()
        jobs.recover()
        self.assertFalse(storage.qr_path(row).exists())
        self.assertEqual(engine.check(), [])

    def test_label_repair_keeps_stable_token(self):
        path = storage.qr_path(self.a)
        path.unlink()
        self.assertTrue(engine.check())
        with storage.database(True) as db:
            storage.refresh_qrs(db)
            storage.refresh_qrs(db)
        self.assertEqual(decode_image(path.read_bytes()), self.a["qr_base"] + "/f/" + self.a["qr_token"])
        self.assertEqual(engine.check(), [])

    def test_interrupted_regeneration_recovers_committed_label(self):
        path = storage.qr_path(self.a)
        # The new PNG replaced the old one but the database transaction rolled back.
        storage.write_qr(dict(self.a, qr_token=self.b["qr_token"]))
        self.assertTrue(engine.check())
        with storage.database(True) as db:
            storage.refresh_qrs(db)
        self.assertEqual(decode_image(path.read_bytes()), self.a["qr_base"] + "/f/" + self.a["qr_token"])
        self.assertEqual(engine.check(), [])

    def test_restart_clears_abandoned_temporary_files(self):
        root = storage.directory(self.a["folder_name"])
        (root / "images").mkdir(exist_ok=True)
        for relative in (
            "qr/label.part",
            "images/a1.part",
            "images/a1.png",
            "documents/doc-a1-folder_a.part",
        ):
            (root / relative).write_bytes(b"incomplete")
        self.assertTrue(engine.check())
        with self.assertLogs(jobs.log, level="WARNING"):
            jobs.recover()
        self.assertEqual(engine.check(), [])

    def test_restart_quarantines_changed_file_from_search_without_overwriting_it(self):
        job = self.publish()
        path = storage.pdf_path(job)
        path.write_bytes(b"edited after publication")
        jobs.recover()
        self.assertEqual(storage.snapshot(self.ident)[1], {})
        self.assertEqual(self.current("a1")["index_status"], "queued")
        with self.assertLogs(jobs.log, level="ERROR"):
            jobs.process(jobs.claim(), None)
        self.assertEqual(self.current("a1")["index_status"], "failed")
        self.assertEqual(path.read_bytes(), b"edited after publication")
        self.assertEqual(self.vectors, {})

    def test_missing_staged_file_cannot_be_approved(self):
        row = self.submit("a1")
        storage.pdf_path(row).unlink()
        self.denied(409, reviews.decide, MANAGER, self.ident, "a1", "approve")
        self.assertEqual(self.current("a1")["status"], "pending")
        self.assertIsNone(jobs.claim())

    def test_staged_change_is_detected_before_extraction(self):
        job = self.claim()
        path = storage.pdf_path(job)
        path.write_bytes(b"edited externally")
        with self.assertLogs(jobs.log, level="ERROR"):
            jobs.process(job, None)
        self.index.assert_not_called()
        self.assertEqual(path.read_bytes(), b"edited externally")
        self.assertEqual(self.current("a1")["index_status"], "failed")
        self.assertEqual(storage.snapshot(self.ident)[1], {})
        self.assertTrue(any("a1" in issue for issue in engine.check()))
        path.write_bytes(self.data)
        self.assertEqual(reviews.reindex(self.ident), 1)
        jobs.process(jobs.claim(), None)
        self.assertEqual(engine.check(), [])

    def test_document_paths_reject_symlinks_and_stale_bindings(self):
        row = self.submit("a1")
        for field, value in (
            ("folder_name", "folder_b"),
            ("file_path", "../outside.pdf"),
            ("doc_id", "other"),
            ("stored_filename", "other.pdf"),
        ):
            with self.subTest(field=field), self.assertRaises(ValueError):
                storage.pdf_path(dict(row, **{field: value}))
        stored = storage.pdf_path(row)
        outside = self.root / "outside.pdf"
        stored.rename(outside)
        stored.symlink_to(outside)
        with self.assertRaises(ValueError):
            storage.pdf_path(row)
        self.assertEqual(outside.read_bytes(), self.data)

    def test_interrupted_index_is_requeued_once(self):
        job = self.claim()
        # Simulate loss of the worker after vector commit, before SQLite publication.
        self.commit(job, [(1, "unpublished")], None, start_page=1, on_page=lambda *_: None)
        jobs.recover()
        jobs.recover()
        self.assertEqual(storage.snapshot(self.ident)[1], {})
        retry = jobs.claim()
        self.assertEqual(retry["id"], job["id"])
        self.assertEqual(retry["attempts"], job["attempts"])
        self.assertIsNone(jobs.claim())
        jobs.process(retry, None)
        jobs.recover()
        self.assertIsNone(jobs.claim())
        self.assertEqual(storage.snapshot(self.ident)[1], {"a1": job["sha256"]})
        self.assertEqual(engine.check(), [])

    def test_periodic_repair_is_idempotent_and_skips_inflight_jobs(self):
        self.publish()
        with storage.database() as db:
            row = db.execute(storage.DOCS + " WHERE doc_id='a1'").fetchone()
            self.assertTrue(jobs.matches(row, self.vectors["a1"]))
        jobs.reconcile()
        self.assertIsNone(jobs.claim())
        self.vectors.clear()
        jobs.reconcile()
        jobs.reconcile()
        job = jobs.claim()
        self.assertEqual(job["index_epoch"], 1)
        jobs.reconcile()
        self.assertIsNone(jobs.claim())
        jobs.process(job, None)
        self.assertEqual(engine.check(), [])
        self.vectors["a1"]["last_chunk"] += 1
        jobs.reconcile()
        self.assertEqual(jobs.claim()["index_epoch"], 2)

    def test_obsolete_chunking_is_requeued_once_and_keeps_the_source(self):
        doc = self.publish()
        self.vectors["a1"]["chunk_version"] -= 1
        jobs.reconcile()
        jobs.reconcile()
        self.assertEqual(storage.snapshot(self.ident)[1], {})
        self.assertEqual(jobs.claim()["index_epoch"], doc["index_epoch"] + 1)
        self.assertIsNone(jobs.claim())
        self.assertEqual(storage.pdf_path(doc).read_bytes(), self.data)

    def test_shutdown_preserves_retries_and_graph_defers_to_ingest(self):
        self.publish()
        with storage.database(True) as db:
            db.execute("UPDATE documents SET graph_status='processing',graph_attempts=3")
        jobs.recover()
        jobs.recover()
        self.assertEqual(self.current("a1")["graph_attempts"], 2)
        self.submit("a2")
        reviews.decide(MANAGER, self.ident, "a2", "approve")
        self.assertIsNone(graph.claim())
        job = jobs.claim()
        jobs.process(job, None, {"stopping": True})
        self.assertEqual(self.current("a2")["index_status"], "processing")
        jobs.recover()
        jobs.process(jobs.claim(), None)
        self.assertEqual(graph.claim()["doc_id"], "a1")

    def test_failure_after_vector_commit_keeps_checkpoint_and_allows_retry(self):
        job = self.claim()

        def disconnected(*args, **kwargs):
            self.commit(*args, **kwargs)
            raise ConnectionError("commit result unknown")

        self.index.side_effect = disconnected
        with self.assertLogs(jobs.log, level="ERROR"):
            jobs.process(job, None)
        self.assertEqual(self.current("a1")["index_status"], "failed")
        self.assertEqual(storage.snapshot(self.ident)[1], {})
        self.assertIn("a1", self.vectors)
        self.assertIsNone(jobs.claim())
        self.assertEqual(storage.pdf_path(job).read_bytes(), self.data)
        self.index.side_effect = self.commit
        reviews.reindex(self.ident)
        jobs.process(jobs.claim(), None)
        self.assertEqual(engine.check(), [])

    def test_superseded_job_cannot_publish_after_reindex(self):
        job = self.claim()

        def superseded(*args, **kwargs):
            count = self.commit(*args, **kwargs)
            reviews.reindex(self.ident)
            return count

        self.index.side_effect = superseded
        jobs.process(job, None)
        self.assertEqual(self.vectors, {})
        self.assertEqual(self.current("a1")["index_status"], "queued")
        self.assertEqual(storage.snapshot(self.ident)[1], {})
        self.index.side_effect = self.commit
        retry = jobs.claim()
        self.assertGreater(retry["revision"], job["revision"])
        jobs.process(retry, None)
        self.assertEqual(engine.check(), [])

    def test_delete_during_index_cannot_publish_late_chunks(self):
        job = self.claim()

        def raced(row, pages, models, **kwargs):
            extracted = list(pages)
            reviews.decide(MANAGER, self.ident, "a1", "delete")
            return self.commit(row, extracted, models, **kwargs)

        self.index.side_effect = raced
        jobs.process(job, None)
        self.assertEqual(storage.snapshot(self.ident)[1], {})
        self.assertFalse(storage.pdf_path(job).exists())
        self.assertEqual(self.vectors, {})
        self.denied(404, self.current, "a1")
        self.assertEqual(engine.check(), [])

    def test_cleanup_failure_immediately_revokes_access_and_retries(self):
        job = self.publish()
        cleanup = self.remove_vectors.side_effect
        self.remove_vectors.side_effect = ConnectionError("storage unavailable")
        with self.assertLogs(reviews.log, level="ERROR"):
            self.denied(503, reviews.decide, MANAGER, self.ident, "a1", "delete")
        self.assertEqual(storage.snapshot(self.ident)[1], {})
        self.assertIn("a1", self.vectors)
        self.assertTrue(any("a1" in issue for issue in engine.check()))
        self.remove_vectors.side_effect = cleanup
        jobs.retry_cleanup()
        jobs.retry_cleanup()
        self.assertFalse(storage.pdf_path(job).exists())
        self.assertEqual(self.vectors, {})
        self.assertEqual(engine.check(), [])

    def test_one_unavailable_cleanup_does_not_block_startup_or_other_retries(self):
        for key in ("a1", "a2"):
            self.submit(key)
            with patch.object(reviews, "cleanup", side_effect=OSError("fixture")), self.assertLogs(reviews.log):
                self.denied(503, reviews.decide, MANAGER, self.ident, key, "reject")
        original = reviews.cleanup

        def cleanup(row):
            if row["doc_id"] == "a1":
                raise PermissionError("private path")
            return original(row)

        with patch.object(reviews, "cleanup", side_effect=cleanup), self.assertLogs(jobs.log) as logs:
            jobs.recover()
        self.assertNotIn("private path", str(logs.output))
        self.assertIn("PermissionError", str(logs.output))
        self.assertTrue(self.current("a1")["cleanup"])
        self.assertFalse(self.current("a2")["cleanup"])
        self.assertFalse(storage.snapshot(self.ident)[1])
        jobs.retry_cleanup()
        self.assertFalse(self.current("a1")["cleanup"])
        self.assertEqual(engine.check(), [])

    def test_startup_uses_cleanup_queue_for_revoked_vectors(self):
        self.publish()
        cleanup = self.remove_vectors.side_effect
        self.remove_vectors.side_effect = ConnectionError("storage unavailable")
        with self.assertLogs(reviews.log, level="ERROR"):
            self.denied(503, reviews.decide, MANAGER, self.ident, "a1", "delete")
        self.remove_vectors.reset_mock()
        with self.assertLogs(jobs.log, level="WARNING"):
            jobs.recover()
        self.remove_vectors.assert_called_once_with("a1")
        self.assertEqual(storage.snapshot(self.ident)[1], {})
        self.assertIn("a1", self.vectors)
        self.remove_vectors.side_effect = cleanup
        jobs.retry_cleanup()
        self.assertEqual(engine.check(), [])

    def test_committed_job_survives_restart_and_unknown_vectors_are_removed(self):
        job = self.publish()
        self.vectors["orphan"] = self.vectors["a1"].copy()
        self.assertTrue(any("orphan" in issue for issue in engine.check()))
        jobs.recover()
        jobs.recover()
        self.remove_vectors.assert_called_once_with("orphan")
        self.assertIsNone(jobs.claim())
        self.assertEqual(storage.snapshot(self.ident)[1], {"a1": job["sha256"]})
        self.assertEqual(engine.check(), [])

    def test_vector_metadata_mismatch_fails_closed_on_restart(self):
        self.publish()
        for key, incorrect in (
            ("folder_id", self.b["folder_id"]),
            ("folder_name", "folder_b"),
            ("doc_name", "different.pdf"),
            ("sha256", "changed"),
            ("chunk_count", 0),
        ):
            with self.subTest(field=key):
                self.vectors["a1"][key] = incorrect
                self.assertTrue(any("a1" in issue for issue in engine.check()))
                jobs.recover()
                self.assertEqual(storage.snapshot(self.ident)[1], {})
                self.assertEqual(self.current("a1")["index_status"], "queued")
                jobs.process(jobs.claim(), None)
                self.assertEqual(engine.check(), [])

    def test_delete_removes_pdf_thumbnail_and_chunks(self):
        with pymupdf.open() as source, pymupdf.open() as doc:
            sheet = source.new_page(width=100, height=100)
            sheet.draw_rect((10, 10, 90, 90), fill=(0, 0, 1))
            page = doc.new_page()
            page.insert_text((30, 40), "The figure illustrates the pattern on the base.")
            page.insert_image((20, 60, 120, 160), pixmap=sheet.get_pixmap())
            job = self.claim(data=doc.tobytes())
        jobs.process(job, None)
        self.assertEqual(self.current("a1")["has_images"], 1)
        image = storage.picture(job)
        self.assertTrue(image.read_bytes().startswith(b"\x89PNG"))
        self.assertEqual(engine.check(), [])
        reviews.decide(MANAGER, self.ident, "a1", "delete")
        self.assertFalse(image.exists())
        self.assertFalse(storage.pdf_path(job).exists())
        self.assertEqual(self.vectors, {})
        self.assertEqual(engine.check(), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
