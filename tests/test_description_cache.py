"""Exercise publication state, race handling and scope with real SQLite."""
from unittest.mock import patch

from backend.app.knowledge import descriptions, reviews, storage
from test_document_reviews import FolderFixture, MANAGER


class DescriptionCache(FolderFixture):
    def indexed(self):
        self.submit("cover1")
        reviews.decide(MANAGER, self.ident, "cover1", "approve")
        with storage.database(True) as db:
            db.execute("""UPDATE documents SET index_status='indexed', chunk_count=1,
                          has_images=1, page_count=1 WHERE doc_id='cover1'""")

    def caption(self):
        with storage.database() as db:
            return storage.folder(db, self.ident)["caption"]

    def test_backfill_once_and_withdraw(self):
        self.indexed()
        self.submit("pending")
        self.submit("other", folder=self.b["folder_id"])
        with patch.object(descriptions.pgvector, "sources_batch", return_value={("cover1", 1): "page"}) as read, \
             patch.object(descriptions.captions, "describe", return_value=dict(
                 text="Caption", doc_id="cover1", page=1, evidence="page")) as generate:
            descriptions.refresh(self.ident)
            self.assertNotIn(self.ident, descriptions.pending())
            self.assertEqual([self.caption(), self.caption()], ["Caption", "Caption"])
            generate.assert_called_once()
            read.assert_called_once_with(self.ident, [("cover1", 1, self.current("cover1")["sha256"])])
            with storage.database(True) as db:
                db.execute("UPDATE documents SET cancel_requested=1 WHERE doc_id='cover1'")
            self.assertIsNone(self.caption())
            self.assertIn(self.ident, descriptions.pending())
            with self.assertLogs("museum.descriptions", level="WARNING") as records:
                descriptions.refresh(self.ident)
            self.assertIn(self.ident, str(records.output))
            self.assertNotIn(self.ident, descriptions.pending())
            self.assertIsNone(self.caption())
            generate.assert_called_once()

    def test_concurrent_edit_discards_old_result(self):
        self.indexed()

        def edit(*_):
            with storage.database(True) as db:
                db.execute("UPDATE folders SET display_name='Changed' WHERE folder_id=?", (self.ident,))
            return dict(text="Stale", doc_id="cover1", page=1, evidence="page")

        with patch.object(descriptions.pgvector, "sources_batch", return_value={("cover1", 1): "page"}), \
             patch.object(descriptions.captions, "describe", side_effect=edit):
            descriptions.refresh(self.ident)
        self.assertIn(self.ident, descriptions.pending())
        self.assertIsNone(self.caption())
