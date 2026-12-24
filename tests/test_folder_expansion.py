"""End-to-end folder orchestration, with deterministic model and index responses."""
import os
import unittest
from dataclasses import replace
from unittest.mock import patch

from backend.app.rag import folders, generate
from backend.app.store import pgvector

FOLDER = {"folder_id": "A", "folder_name": "collection", "display_name": "Ada"}
ORIGINAL = "What about his later life?"
VARIANTS = ["later years of Arun", "Arun's final years", "Arun in later life"]


class Models:
    def __init__(self):
        self.embed = self.reranker = self
        self.pairs = []

    def encode(self, texts, **kwargs):
        return [[1.] for _ in texts]

    def predict(self, pairs):
        self.pairs.extend(pairs)
        return [0. if "Irrelevant" in text else 4. for _, text in pairs]


class FolderSearch(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        folders._clear_candidate_cache()
        self.addCleanup(folders._clear_candidate_cache)
        self.enterContext(patch.dict(os.environ, RUST_RETRIEVAL_URL="", GRAPH_RETRIEVAL="0"))
        self.models = Models()
        self.calls = []
        self.maps = []
        self.rows = {}
        self.add("one", "Arun became a teacher.")
        self.enterContext(patch.object(pgvector, "search", side_effect=self.search))
        self.enterContext(patch.object(pgvector, "adjacent_chunks", return_value=[]))
        self.enterContext(patch.object(generate, "fast_json", side_effect=self.provider))
        self.choose = self.enterContext(patch.object(generate, "select_excerpts", return_value=[1]))
        self.verdict = True
        self.conflict = False
        self.variants = VARIANTS

    def add(self, doc, text):
        self.rows[doc] = [pgvector.Evidence("A", "collection", doc, f"doc-{doc}-collection.pdf",
                                            1, 0, text, "a" * 64)]

    def search(self, folder, slug, allowed, q, vector, **kwargs):
        self.assertEqual((folder, slug), ("A", "collection"))
        self.assertEqual(len(allowed), 1)
        doc = next(iter(allowed))
        self.calls.append((doc, q))
        return self.rows[doc]

    async def provider(self, client, instruction, data, **kwargs):
        if "history" in data:
            return {"question": "What did Arun do in later life?"}
        if "documents" in data:
            self.maps.extend(data["documents"].values())
            return {key: [i for i, text in choices.items() if "Irrelevant" not in text]
                    for key, choices in data["documents"].items()}
        if "answer" in data:
            self.audit = data
            if self.verdict is None:
                return None
            return {"supported": True, "conflict": self.conflict,
                    "checks": [self.verdict] * len(data["answer"])}
        if "passages" in data:
            return {"claims": [{"text": item["text"], "refs": [idx]}
                               for idx, item in data["passages"].items()]}
        if self.variants is None:
            raise generate.ProviderError("expansion offline")
        return {"queries": self.variants, "wide": False, "steps": []}

    async def ask(self, question, **kwargs):
        return await folders.answer(FOLDER, question, self.models, object(),
                                    {doc: rows[0].sha256 for doc, rows in self.rows.items()}, **kwargs)

    async def test_vague_question_keeps_original_and_deduplicates(self):
        q = "Later life?"
        with self.assertLogs("museum.retrieval", level="INFO") as logs:
            result = await self.ask(q)
        self.assertEqual([query for _, query in self.calls], [q, *VARIANTS])
        self.assertEqual(self.models.pairs, [(q, "Arun became a teacher.")])
        self.assertEqual(result["blocks"][0]["text"], "Arun became a teacher.")
        self.assertIn("verification=passed", str(logs.output))
        self.assertIn("later years of Arun", str(logs.output))
        self.assertIn("one", str(logs.output))

    async def test_followup_history_resolves_reference_without_becoming_evidence(self):
        result = await self.ask(ORIGINAL, history=[{"role": "user", "text": "Who was Arun?"}])
        self.assertIn(("one", ORIGINAL), self.calls)
        self.assertIn(("one", "What did Arun do in later life?"), self.calls)
        self.assertEqual(self.audit["original"], ORIGINAL)
        self.assertNotIn("Who was Arun", str(result))

    async def test_detailed_multipart_across_documents(self):
        self.add("two", "Arun taught in Pune.")
        self.choose.return_value = [1, 2]
        self.variants = ["Arun's profession", "Where did Arun teach?", "Arun's occupation and city"]
        q = "What career did Arun pursue later and in which city did he work?"
        result = await self.ask(q)
        self.assertEqual({c["doc_id"] for c in result["citations"]}, {"one", "two"})
        self.assertEqual(self.audit["original"], q)
        self.assertEqual(len(self.audit["answer"]), 2)
        self.assertIn("\n- Arun taught in Pune. [2]\n\nSources", result["answer"])

    async def test_twenty_documents_individual_processing_and_no_forced_citations(self):
        self.rows.clear()
        for n in range(20):
            self.add(f"d{n}", f"Record {n} mentions Arun." if n < 19 else "Irrelevant entry.")
        self.rows["d0"].extend(replace(self.rows["d0"][0], chunk_index=n, text=f"Irrelevant {n}.")
                               for n in range(1, 31))
        q = "List all records about Arun."
        result = await self.ask(q)
        self.assertEqual({doc for doc, query in self.calls if query == q}, set(self.rows))
        self.assertEqual(len(self.calls), 80)
        self.assertEqual(len(self.maps), 20)
        self.assertEqual({c["doc_id"] for c in result["citations"]}, set(self.rows) - {"d19"})
        self.assertEqual(len(result["blocks"]), 19)

    async def test_unknown_and_expansion_failure(self):
        self.variants = None
        self.choose.return_value = []
        q = "Which spaceship did Arun fly?"
        self.assertEqual(await self.ask(q), folders._no_answer("en"))
        self.assertEqual(self.calls, [("one", q)])

    async def test_uncited_claim_rejected_and_only_one_deeper_search(self):
        self.verdict = False
        with patch.object(folders, "retrieve", wraps=folders.retrieve) as search:
            result = await self.ask("What did Arun do?")
        self.assertEqual(search.call_count, 2)
        self.assertEqual(len(self.calls), len(set(self.calls)), "do not repeat vector lookups on rejection")
        self.assertEqual(result, folders._no_answer("en"))

    async def test_failed_verifier_never_releases_draft(self):
        self.verdict = None
        with self.assertRaises(generate.ProviderError):
            await self.ask("What did Arun do?")

    async def test_conflict_in_prose(self):
        self.add("two", "Arun never taught.")
        self.choose.return_value = [1, 2]
        self.conflict = True
        result = await self.ask("Did Arun teach?")
        self.assertIn("different accounts", result["answer"])
        self.assertEqual(len(result["citations"]), 2)

    async def test_unapproved_chunk_rejected_before_reranking(self):
        self.rows["one"][0] = replace(self.rows["one"][0], doc_id="other", doc_name="doc-other-collection.pdf")
        with self.assertRaises(ValueError):
            await self.ask("Who was Arun?")
        self.assertEqual(self.models.pairs, [])

    async def test_large_folder_keeps_source_ids_through_reduction(self):
        self.rows.clear()
        for n in range(20):
            self.add(f"d{n}", f"Item {n} is blue " + "with gilt decoration " * 25 + "on paper.")
        provider = self.provider

        async def summarize(client, instruction, data, **kwargs):
            if "one batch" in instruction:
                return {"claims": [{"text": row["text"].split(" with")[0] + ".", "refs": [i]}
                                   for i, row in data["passages"].items()]}
            return await provider(client, instruction, data, **kwargs)

        with patch.object(generate, "fast_json", side_effect=summarize):
            result = await self.ask("Summarize everything.")
        self.assertGreater(len(self.maps), 19)
        self.assertEqual({ref["doc_id"] for ref in result["citations"]}, set(self.rows))
        self.assertIn("gilt decoration", result["citations"][0]["text"])
        self.assertNotIn("gilt decoration", result["answer"])

    async def test_rejected_draft_can_be_corrected_once(self):
        evidence = self.rows["one"][0]
        extra = replace(evidence, chunk_index=1, text="Arun taught from 1946.")
        self.choose.side_effect = [[1], [1, 2]]
        with (patch.object(folders, "retrieve", side_effect=[[evidence], [evidence, extra]]) as search,
              patch.object(folders, "_supported", side_effect=[(False, False), (True, False)])):
            result = await self.ask("What did Arun do and when?")
        self.assertIn("1946", result["answer"])
        self.assertEqual(search.call_count, 2)
        self.assertTrue(search.call_args.kwargs["deeper"])

    async def test_malformed_expansion_and_redacted_diagnostics(self):
        self.variants = ["duplicated", "duplicated", "duplicated"]
        question = "What did Arun do? user@example.com"
        metrics = {}
        token = folders.request_timings.set(metrics)
        try:
            with self.assertLogs("museum.retrieval", level="INFO") as logs:
                await self.ask(question)
        finally:
            folders.request_timings.reset(token)
        self.assertEqual(self.calls, [("one", question)])
        self.assertNotIn("user@example.com", str(logs.output))
        self.assertNotIn("user@example.com", str(metrics))
        self.assertEqual(metrics["documents"], ["one"])

    async def test_compare_ignores_an_invalid_cross_document_selection(self):
        self.add("two", "Arun lived in Pune.")
        provider = self.provider

        async def wrong_number(client, instruction, data, **kwargs):
            if "documents" in data:
                return {"d1": [2], "d2": [1]}
            return await provider(client, instruction, data, **kwargs)

        with (patch.object(generate, "fast_json", side_effect=wrong_number),
              self.assertRaises(generate.ProviderError)):
            await self.ask("Compare both documents.")

    async def test_usage_accumulates_native_and_compatible_provider_totals(self):
        usage = {}
        token = generate.request_stats.set(usage)
        try:
            generate._usage({"prompt_eval_count": 90, "eval_count": 12})
            generate._usage({"usage": {"prompt_tokens": 110, "completion_tokens": 22}})
        finally:
            generate.request_stats.reset(token)
        self.assertEqual(usage, {"prompt_tokens": 200, "completion_tokens": 34})
