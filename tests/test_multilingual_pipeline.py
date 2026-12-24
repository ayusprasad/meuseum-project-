import io
import json
import os
import unittest
from dataclasses import replace
from unittest.mock import patch

import httpx
from backend.app.knowledge import graph
from backend.app.rag import folders, local_models
from backend.app.store import pgvector


class MultilingualPipelineTests(unittest.TestCase):
    def tearDown(self):
        folders._clear_candidate_cache()

    def test_rust_retrieval_client_sends_exact_scope_and_model(self):
        item = {
            "folder_id": "F-1", "folder_name": "folder_a", "doc_id": "doc1",
            "doc_name": "doc-doc1-folder_a.pdf", "page": 4, "chunk_index": 2,
            "text": "The researcher visited a historic fort.", "sha256": "a" * 64,
            "language": "en", "section": "Chapter 2", "parent_index": 0,
        }
        response = httpx.Response(
            200,
            json={"results": [item], "db_ms": 3.2},
            request=httpx.Request("POST", "http://retrieval:8080/retrieve"),
        )
        approved = {"doc1": "a" * 64}
        with (
            patch.dict(os.environ, {"MUSEUM_RAG_TOKEN": "test-secret"}),
            patch.object(folders._RUST_CLIENT, "post", return_value=response) as post,
        ):
            rows = folders._rust_search(
                "http://retrieval:8080", "F-1", "folder_a", approved,
                "What did the researcher visit?", [0.25, 0.5], "bge-m3",
            )
        body = post.call_args.kwargs["json"]
        self.assertEqual(body["approved"], approved)
        self.assertEqual(body["query_vector"], [0.25, 0.5])
        self.assertEqual(body["embed_model"], "bge-m3")
        self.assertEqual(post.call_args.kwargs["headers"]["Authorization"], "Bearer test-secret")
        self.assertEqual(rows[0].doc_id, "doc1")

    def test_ollama_embedder_validates_and_normalizes_vectors(self):
        payload = json.dumps({"embeddings": [[3.0, 4.0]]}).encode()

        class Response(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *_args):
                self.close()

        with patch("backend.app.rag.local_models.urlopen", return_value=Response(payload)) as request:
            embedder = local_models.OllamaEmbedder("http://ollama:11434", "bge-m3", 2)
            query = "Represent this sentence for searching relevant passages: पुस्तक"
            vectors = embedder.encode([query], normalize_embeddings=True)
            cached = embedder.encode([query], normalize_embeddings=True)

        self.assertAlmostEqual(vectors[0][0], 0.6)
        self.assertAlmostEqual(vectors[0][1], 0.8)
        self.assertEqual(vectors, cached)
        self.assertEqual(request.call_count, 1)
        self.assertIn("/api/embed", request.call_args.args[0].full_url)
        self.assertEqual(json.loads(request.call_args.args[0].data)["model"], "bge-m3")

    def test_candidate_cache_reuses_queries_and_invalidates_source_hashes(self):
        folders._clear_candidate_cache()

        class Models:
            class Embed:
                model_name = "bge-m3"

                def encode(self, texts, **_kwargs):
                    return [[1.0] + [0.0] * (pgvector.DIMENSIONS - 1) for _ in texts]

            class Reranker:
                def predict(self, pairs):
                    return [0.0] * len(pairs)

            embed = Embed()
            reranker = Reranker()

        folder = {"folder_id": "F-1", "folder_name": "folder_a"}
        first = pgvector.Evidence(
            "F-1", "folder_a", "doc1", "doc-doc1-folder_a.pdf", 3, 1,
            "The researcher visited a historic fort.", "a" * 64, "en",
        )
        approved = {"doc1": "a" * 64}
        updated = replace(first, sha256="b" * 64)
        with (
            patch.object(pgvector, "search", return_value=[first]) as search,
            patch.object(pgvector, "graph_search", return_value=[]),
        ):
            original = folders.retrieve(folder, "Where did the researcher visit?", Models(), approved)
            repeated = folders.retrieve(folder, "Where did the researcher visit?", Models(), approved)
            self.assertEqual(search.call_count, 1)
            self.assertEqual(original, repeated)
            search.return_value = [updated]
            changed = folders.retrieve(
                folder, "Where did the researcher visit?", Models(), {"doc1": "b" * 64}
            )

        self.assertEqual(search.call_count, 2)
        self.assertEqual(changed[0].sha256, "b" * 64)
        self.assertEqual(folders.retrieve(folder, "Where did the researcher visit?", Models(), {}), [])
        self.assertEqual(len(folders._CANDIDATE_CACHE), 0)

    def test_chunk_language_and_section_hints_preserve_indic_scripts(self):
        self.assertEqual(pgvector._language("हा ग्रंथ एका महान राजाबद्दल आहे आणि त्यांनी राज्य केले."), "mr")
        self.assertEqual(pgvector._language("यह पुस्तक एक महान राजा के बारे में है।"), "hi")
        self.assertEqual(pgvector._language("এই বইটি একজন মহান রাজার সম্পর্কে।"), "bn")
        self.assertEqual(pgvector._section("# Chapter 2: Raigad\nThe fort"), "Chapter 2: Raigad")

    def test_romanized_language_detection_and_explicit_override(self):
        self.assertEqual(folders._question_language("kuthe aahe?", None), "mr")
        self.assertEqual(folders._question_language("pustak ke baare mein batao", None), "hi")
        self.assertEqual(folders._question_language("¿Cómo defendió el fuerte?", None), "es")
        self.assertEqual(folders._question_language("Tell me", "bn"), "bn")

    def test_cross_language_reranker_receives_original_question_and_passage(self):
        folders._clear_candidate_cache()
        question = "संशोधकाने कोणता किल्ला पाहिला?"
        passage = "शोधकर्ता ने किले का दौरा किया।"

        class Embed:
            model_name = "bge-m3"

            def encode(self, texts, **_kwargs):
                return [[1.0] + [0.0] * (pgvector.DIMENSIONS - 1)]

        class Reranker:
            seen = None

            def predict(self, pairs):
                self.seen = pairs
                return [2.0] * len(pairs)

        class Models:
            embed = Embed()
            reranker = Reranker()

        folder = {"folder_id": "F-1", "folder_name": "folder_a"}
        evidence = pgvector.Evidence(
            "F-1", "folder_a", "doc1", "doc-doc1-folder_a.pdf", 8, 2,
            passage, "a" * 64, "hi",
        )
        models = Models()
        with (
            patch.object(pgvector, "search", return_value=[evidence]),
            patch.object(pgvector, "graph_search", return_value=[]),
        ):
            hits = folders.retrieve(folder, question, models, {"doc1": "a" * 64})

        self.assertEqual(hits, [evidence])
        self.assertEqual(models.reranker.seen, [(question, passage)])

    def test_reranker_budget_never_excludes_documents_or_graph_evidence(self):
        folders._clear_candidate_cache()
        question = "Which source records the event?"

        class Embed:
            model_name = "bge-m3"

            def encode(self, texts, **_kwargs):
                return [[1.0] + [0.0] * (pgvector.DIMENSIONS - 1)]

        class Reranker:
            seen = None

            def predict(self, pairs):
                self.seen = pairs
                return [0.0] * len(pairs)

        class Models:
            embed = Embed()
            reranker = Reranker()

        folder = {"folder_id": "F-1", "folder_name": "folder_a"}
        vectors = [
            pgvector.Evidence(
                "F-1", "folder_a", f"doc{index}", f"doc-doc{index}-folder_a.pdf",
                index + 1, index, f"Vector evidence {index}.", f"{index:064x}", "en",
            )
            for index in range(32)
        ]
        graph = pgvector.Evidence(
            "F-1", "folder_a", "graphdoc", "doc-graphdoc-folder_a.pdf", 7, 33,
            "Graph evidence from a source passage.", "f" * 64, "en",
        )
        approved = {item.doc_id: item.sha256 for item in vectors + [graph]}
        models = Models()
        with (
            patch.dict(os.environ, {"RERANK_CANDIDATE_LIMIT": "8"}),
            patch.object(pgvector, "search", side_effect=lambda f, slug, allowed, *a, **kw:
                         [v for v in vectors if v.doc_id in allowed]),
            patch.object(pgvector, "graph_search", return_value=[graph]),
        ):
            folders.retrieve(folder, question, models, approved)

        self.assertEqual(len(models.reranker.seen), len(approved))
        self.assertIn((question, graph.text), models.reranker.seen)

    def test_graph_keeps_only_exactly_cited_source_relations(self):
        batch = [{"chunk_index": 5, "page": 2,
                  "text": "The curator appointed Alex as keeper."}]
        rows = [
            {"chunk_index": 5, "subject": "The curator", "subject_aliases": [],
             "relation": "appointed", "object": "Alex", "object_aliases": [],
             "quote": "The curator appointed Alex as keeper."},
            {"chunk_index": 5, "subject": "The curator", "subject_aliases": [],
             "relation": "dismissed", "object": "Alex", "object_aliases": [],
             "quote": "The curator dismissed Alex as keeper."},
            {"chunk_index": 99, "subject": "The curator", "subject_aliases": [],
             "relation": "appointed", "object": "Alex", "object_aliases": [],
             "quote": "The curator appointed Alex as keeper."},
        ]
        accepted = graph._valid_relations(rows, batch)
        self.assertEqual(len(accepted), 1)
        self.assertEqual(accepted[0]["page"], 2)
        self.assertEqual(accepted[0]["object"], "Alex")


if __name__ == "__main__":
    unittest.main()
