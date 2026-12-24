"""Run in the app image. Set TEST_PGVECTOR=1 only on a disposable pgvector DB."""

import hashlib
import json
import os
import unittest
import uuid
from dataclasses import replace
from unittest.mock import patch

import httpx
from backend.app import config
from backend.app.knowledge.naming import document_name
from backend.app.rag import folders, generate
from backend.app.store import pgvector as store

FOLDER = {"folder_id": "A", "folder_name": "folder_a", "display_name": "Folder A"}
SHARED = "The material is stone."
DIGEST = hashlib.sha256(SHARED.encode()).hexdigest()
FIRST = store.Evidence("A", "folder_a", "a1", "doc-a1-folder_a.pdf", 1, 0, SHARED, DIGEST)
SECOND = store.Evidence("A", "folder_a", "a2", "doc-a2-folder_a.pdf", 4, 2, "The date is 1950.", "f" * 64)
APPROVED = {"a1": DIGEST, "a2": SECOND.sha256}


class Models:
    """Equal embeddings force the database to resolve all ties inside its folder filter."""

    def __init__(self):
        self.embed = self.reranker = self

    def encode(self, texts, **kwargs):
        return [[1.0] + [0.0] * (store.DIMENSIONS - 1) for _ in texts]

    def predict(self, pairs):
        return [-10.0] * len(pairs)


class GroundingTests(unittest.IsolatedAsyncioTestCase):
    async def ask(self, rows, selection, support=True, question="What material and date?"):
        folders._clear_candidate_cache()
        def provider(request):
            body = json.loads(request.content)
            prompt = body["messages"][0]["content"]
            self.assertIn(FOLDER["display_name"], prompt)
            if "queries" in body["format"]["properties"]:
                result = {"queries": ["material", "creation date", "material and year"], "wide": False, "steps": []}
            elif "sources" in body["format"]["properties"]:
                self.assertEqual(body["options"]["temperature"], 0)
                result = selection
            else:
                result = {"supported": support, "conflict": False,
                          "checks": [support] * len(json.loads(body["messages"][1]["content"])["answer"])}
            return httpx.Response(200, json={"message": {"content": json.dumps(result)}})

        async with httpx.AsyncClient(transport=httpx.MockTransport(provider)) as client:
            with (
                patch.object(store, "search", side_effect=lambda f, slug, allowed, *a, **kw:
                             [r for r in rows if r.doc_id in allowed]),
                patch.object(store, "graph_search", return_value=[]),
                patch.object(store, "adjacent_chunks", return_value=[]),
                patch.multiple(
                    config,
                    LLM_BASE_URL="http://localhost:11434/v1",
                    LLM_MODEL="test",
                    LLM_FAST_MODEL="test",
                ),
            ):
                return await folders.answer(FOLDER, question, Models(), client, APPROVED)

    async def test_verbatim_multi_document_citations(self):
        result = await self.ask([FIRST, SECOND], {"sources": [1, 2, 1], "comment": "fabricated"})
        self.assertNotIn("fabricated", result["answer"])
        self.assertEqual(
            result["answer"],
            "The material is stone. [1]\n- The date is 1950. [2]\n\nSources\n[1] doc-a1-folder_a.pdf p. 1\n[2] doc-a2-folder_a.pdf p. 4",
        )
        self.assertEqual([(c["doc_id"], c["page"]) for c in result["citations"]], [("a1", 1), ("a2", 4)])

    async def test_wrapped_catalogue_values_are_separately_citable(self):
        page = "DATE\n1950\nMATERIALS AND TECHNIQUE\nblue glass and\ncopper\nMAKER\nunknown"
        answer = await self.ask([replace(FIRST, text=page)], {"sources": [2]}, question="What material?")
        self.assertEqual(answer["citations"][0]["text"], "MATERIALS AND TECHNIQUE\nblue glass and\ncopper")
        self.assertIn(answer["citations"][0]["text"], page)

    async def test_exact_field_does_not_mix_values_or_ignore_qualifiers(self):
        dated = replace(FIRST, text="DATE\nc. 1630\nMAKER\nG. A. Bell\nCOLLECTION\nPortraits")
        for question, expected in [("What is the date?", "c. 1630"), ("Who made it?", "G. A. Bell")]:
            answer = await self.ask([dated], {"sources": []}, question=question)
            self.assertIn(expected, answer["answer"])
            self.assertIn(expected, answer["citations"][0]["text"])
        page = replace(FIRST, text="DATE\n1950\nMATERIALS AND TECHNIQUE\nblue glass\nMAKER\nunknown")
        result = await self.ask([page], {"sources": []}, question="What is the date?")
        self.assertEqual(result["citations"][0]["text"], "DATE\n1950")
        result = await self.ask([page], {"sources": []}, question="What material is this object made of?")
        self.assertEqual(result["citations"][0]["text"], "MATERIALS AND TECHNIQUE\nblue glass")
        for question in ("What is the date of restoration?", "Who made it?", "What is the date and place?"):
            result = await self.ask([page], {"sources": []}, question=question)
            self.assertEqual(result["citations"], [])
        other = replace(SECOND, text="DATE\n1959\nMAKER\nunknown")
        result = await self.ask([page, other], {"sources": [1]}, question="What is the date?")
        self.assertEqual({(c["doc_id"],c["page"],c["text"]) for c in result["citations"]},
                         {("a1",1,"DATE\n1950"), ("a2",4,"DATE\n1959")})
        self.assertIn("1950",result["answer"])
        self.assertIn("1959",result["answer"])

    async def test_unanswered_or_invalid_response_fails_closed(self):
        for rows, selected, verdict in [
            ([], [], True),
            ([FIRST], [], False),
            ([FIRST], [1], False),
            ([FIRST], [0], True),
            ([FIRST], [2], True),
            ([FIRST], [True], True),
            ([FIRST], ["invented answer"], True),
        ]:
            answer = await self.ask(rows, {"sources": selected}, verdict, "What is the weight?")
            self.assertIn("not available", answer["answer"])
            self.assertEqual(answer["citations"], [])

    async def test_cross_language_answer_translates_but_keeps_verbatim_citation(self):
        from unittest.mock import AsyncMock
        with (
            patch.object(folders, "retrieve", return_value=[FIRST]),
            patch.object(generate, "select_excerpts", new=AsyncMock(return_value=[1])),
            patch.object(folders, "_supported", new=AsyncMock(return_value=(True, False))),
            patch.object(generate, "translate_selected", new=AsyncMock(
                return_value=["सामग्री पत्थर है।"])),
        ):
            result = await folders.answer(
                FOLDER, "Yeh kis cheez se bana hai?", Models(), None, APPROVED, answer_language="hi"
            )
        self.assertIn("सामग्री पत्थर है।", result["answer"])
        self.assertIn("p. 1", result["answer"])
        self.assertEqual(result["citations"][0]["text"], FIRST.text)

    async def test_foreign_or_stale_passages_never_reach_model(self):
        for bad in [
            replace(FIRST, folder_id="B"),
            replace(FIRST, folder_name="folder_b"),
            replace(FIRST, sha256="e" * 64),
            replace(FIRST, doc_name=SECOND.doc_name),
        ]:
            with self.assertRaises(ValueError):
                await self.ask([bad], {"sources": [1]})

    async def test_empty_folder_skips_retrieval(self):
        with patch.object(store, "search") as search:
            answer = await folders.answer(FOLDER, "Tell me about it", Models(), None, {})
            self.assertIn("not available", answer["answer"])
            search.assert_not_called()


@unittest.skipUnless(os.getenv("TEST_PGVECTOR") == "1", "requires disposable PostgreSQL + vector")
class PgvectorTests(unittest.TestCase):
    def setUp(self):
        schema = "folder_test_" + uuid.uuid4().hex
        connect = store.connect
        with connect() as db:
            db.execute(f"CREATE SCHEMA {schema}")

        def cleanup():
            with connect() as db:
                db.execute(f"DROP SCHEMA {schema} CASCADE")

        def scoped():
            db = connect()
            db.execute(f"SET search_path={schema},public")
            return db

        self.addCleanup(cleanup)
        change = patch.object(store, "connect", scoped)
        self.addCleanup(change.stop)
        change.start()
        store.initialize()
        self.models = Models()

    def index(self, doc_id, folder, text):
        slug = "folder_" + folder.lower()
        row = {
            "doc_id": doc_id,
            "folder_id": folder,
            "folder_name": slug,
            "original_filename": "shared_doc.pdf",
            "stored_filename": document_name(doc_id, slug),
            "sha256": hashlib.sha256(text.encode()).hexdigest(),
        }
        store.index_document(row, [(3, text)], self.models)
        return row

    def test_hard_scope_shared_document_source_and_deletion(self):
        self.index("b1", "B", SHARED)
        foreign = self.index("b2", "B", "Only folder B contains this precise phrase.")
        self.index("a1", "A", SHARED)
        second = self.index("a2", "A", "The date is 1950.")
        snapshot = {"a1": DIGEST, "b1": DIGEST, "b2": foreign["sha256"], "a2": second["sha256"]}
        # Deliberately include other folders in the allowlist. Even a perfect keyword
        # and vector match there must not be scored in this folder.
        hits = folders.retrieve(FOLDER, "Only folder B contains this precise phrase.", self.models, snapshot)
        self.assertEqual({h.doc_id for h in hits}, {"a1", "a2"})
        self.assertTrue(all(h.folder_id == "A" and h.folder_name == "folder_a" for h in hits))
        self.assertEqual(store.source("A", "a1", 3, DIGEST), SHARED)
        self.assertFalse(store.source("A", "b1", 3, DIGEST))
        self.assertFalse(store.source("A", "a1", 3, "incorrect"))
        snapshot["a2"] = "stale"
        hits = folders.retrieve(FOLDER, "date", self.models, snapshot)
        self.assertEqual([h.doc_id for h in hits], ["a1"])
        store.delete_document("a1")
        store.delete_document("a1")
        self.assertFalse(folders.retrieve(FOLDER, "material", self.models, snapshot))
        self.assertEqual(store.source("B", "b1", 3, DIGEST), SHARED)
        self.assertNotIn("a1", store.inventory())
        with store.connect() as db:
            self.assertEqual(
                db.execute("SELECT count(*) FROM folder_chunks_v2 WHERE doc_id='a1'").fetchone()[0], 0
            )

    def test_adjacent_chunks_scoped_by_folder_version_and_offset(self):
        first = self.index("a1", "A", SHARED)
        other = self.index("b1", "B", SHARED)
        store.index_document(first, [(1, "Work started in"), (2, "1950.")], self.models)
        both = {"a1": first["sha256"], "b1": other["sha256"]}
        positions = [("a1", 1), ("a1", 1), ("b1", 0)]
        rows = store.adjacent_chunks("A", "folder_a", both, positions)
        self.assertEqual([(item.doc_id, item.page, item.text) for item in rows], [("a1", 2, "1950.")])
        self.assertFalse(store.adjacent_chunks("A", "folder_b", both, positions))
        self.assertFalse(store.adjacent_chunks("A", "folder_a", {"a1": "outdated"}, positions))
        self.assertFalse(store.adjacent_chunks("A", "folder_a", {}, positions))

    def test_failed_replacement_rolls_back_batches(self):
        doc = self.index("a1", "A", SHARED)
        with self.assertRaises(ValueError):
            store.index_document(doc, [(1, "New text " * 5000), (0, "bad")], self.models)
        self.assertEqual(store.source("A", "a1", 3, DIGEST), SHARED)
        self.assertEqual(store.inventory()["a1"]["chunk_count"], 1)

    def test_resumable_index_commits_pages_and_skips_completed_pages(self):
        text_hash = hashlib.sha256(b"resume-book").hexdigest()
        doc = {
            "doc_id": "resumebook",
            "folder_id": "A",
            "folder_name": "folder_a",
            "stored_filename": document_name("resumebook", "folder_a"),
            "sha256": text_hash,
        }
        start = store.prepare_resume(doc, self.models)
        self.assertEqual(start, 1)
        self.assertEqual(
            store.index_document_resumable(doc, [(1, "First committed page.")], self.models, start_page=start),
            1,
        )

        resumed = store.prepare_resume(doc, self.models)
        self.assertEqual(resumed, 2)
        count = store.index_document_resumable(
            doc,
            [(1, "Do not embed the completed page again."), (2, "Second page about the historic site.")],
            self.models,
            start_page=resumed,
        )
        self.assertEqual(count, 2)
        self.assertEqual(store.source("A", "resumebook", 1, text_hash), "First committed page.")
        self.assertEqual(store.source("A", "resumebook", 2, text_hash), "Second page about the historic site.")
        with store.connect() as db:
            self.assertEqual(
                db.execute("SELECT last_page FROM folder_index_progress WHERE doc_id='resumebook'").fetchone()[0], 2
            )

    def test_stale_worker_cannot_reset_or_delete_a_newer_checkpoint(self):
        doc = self.index("a1", "A", SHARED)
        latest = dict(doc, index_epoch=1)
        self.assertEqual(store.prepare_resume(latest, self.models), 1)
        store.index_document_resumable(latest, [(1, SHARED)], self.models, start_page=1)
        with self.assertRaisesRegex(RuntimeError, "superseded"):
            store.prepare_resume(doc, self.models)
        store.delete_document(doc["doc_id"], version=doc)
        self.assertEqual(store.prepare_resume(latest, self.models), 2)
        self.assertEqual(store.source("A", "a1", 1, DIGEST), SHARED)

    def test_incompatible_chunking_restarts_a_partial_index(self):
        doc = self.index("a1", "A", SHARED)
        self.assertEqual(store.prepare_resume(doc, self.models), 1)
        store.index_document_resumable(doc, [(1, SHARED)], self.models, start_page=1)
        self.assertEqual(store.prepare_resume(doc, self.models), 2)
        with store.connect() as db:
            db.execute("UPDATE folder_documents SET chunk_version=%s WHERE doc_id=%s",
                       (store.CHUNK_VERSION - 1, doc["doc_id"]))
        self.assertEqual(store.prepare_resume(doc, self.models), 1)
        current = store.inventory()[doc["doc_id"]]
        self.assertEqual(current["chunk_version"], store.CHUNK_VERSION)
        self.assertEqual((current["last_page"], current["chunk_count"]), (0, 0))

    def test_cleanup_is_logged_and_repeatable(self):
        with store.connect() as db:
            db.execute("""CREATE TABLE artifacts (artifact_id text, index_version int, qr_key text,
                        qr_payload text, source_sha256 text)""")
            db.execute("INSERT INTO artifacts VALUES ('A',1,'retired','retired','sha')")
        store.initialize()
        store.initialize()
        with store.connect() as db:
            self.assertEqual(
                db.execute("SELECT table_name,removed_rows FROM folder_index_cleanup").fetchall(),
                [("artifacts", 1)],
            )

    def test_graph_hits_return_approved_source_chunks_and_replace_atomically(self):
        text = "The curator appointed Alex as keeper."
        doc = self.index("a1", "A", text)
        store.graph_replace(doc, [{
            "chunk_index": 0, "page": 3, "subject": "The curator",
            "subject_aliases": [], "relation": "appointed",
            "object": "Alex", "object_aliases": [], "quote": text,
        }])
        hits = store.graph_search("A", {"a1": doc["sha256"]}, "Who did the curator appoint?")
        self.assertEqual([(item.doc_id, item.page, item.text) for item in hits], [("a1", 3, text)])
        self.assertEqual(store.graph_search("B", {"a1": doc["sha256"]}, "curator Alex"), [])
        store.graph_replace(doc, [])
        self.assertEqual(store.graph_search("A", {"a1": doc["sha256"]}, "curator Alex"), [])


if __name__ == "__main__":
    unittest.main()
