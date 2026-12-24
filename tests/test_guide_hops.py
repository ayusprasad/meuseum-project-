"""Exercise search, JSON schemas, independent link review and page attribution."""
import asyncio
import json
import os
import unittest
from dataclasses import replace
from unittest.mock import patch

import httpx
from backend.app import config
from backend.app.rag import folders, generate
from backend.app.store import pgvector
from test_folder_expansion import Models

FOLDER = {"folder_id": "A", "folder_name": "collection", "display_name": "River mural"}
QUESTION = "Where did the artist who painted the River mural train?"
FIRST = "Who painted the River mural?"
SECOND = "Where did {fact} train?"
PAINTER = "Mira Das painted the River mural."
TRAINING = "Mira Das, painter of the River mural, trained at Lotus Academy."
ADDRESS = "Lotus Academy, the school that trained the River mural painter, was in Pune."
STATE = "Pune, the city where Lotus Academy trained mural painters, is in Maharashtra."


def row(doc, page, text, index=0):
    return pgvector.Evidence("A", "collection", doc, f"doc-{doc}-collection.pdf", page, index, text, "a" * 64)


class GuideHops(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        folders._clear_candidate_cache()
        self.addCleanup(folders._clear_candidate_cache)
        self.enterContext(patch.dict(os.environ, RUST_RETRIEVAL_URL="", GRAPH_RETRIEVAL="0"))
        self.enterContext(patch.multiple(config, LLM_BASE_URL="http://ollama:11434/v1",
                                         LLM_FAST_MODEL="test", LLM_MODEL="test"))
        self.enterContext(patch.object(pgvector, "search", side_effect=self.search))
        self.neighbors = self.enterContext(patch.object(pgvector, "adjacent_chunks", return_value=[]))
        # The fake provider knows its script, but the application receives only
        # the first question. Each evidence selection can propose one next step.
        self.steps = [FIRST, SECOND]
        self.queries = ["artist training", "mural painter", "school of the painter"]
        self.calls, self.prompts, self.audits = [], [], []
        self.hits = {FIRST: row("catalogue", 3, PAINTER),
                     "Where did Mira Das train?": row("letters", 17, TRAINING)}
        self.approved = {"catalogue": "a" * 64, "letters": "a" * 64}
        self.anchors = ["Mira Das", "Lotus Academy", "Pune"]
        self.sufficient = 2
        self.reject_second = self.broken_verifier = False
        self.metrics, self.usage = {}, {}

    def search(self, folder_id, folder_name, approved, question, *args, **kwargs):
        self.assertEqual((folder_id, folder_name), ("A", "collection"))
        self.assertEqual(len(approved), 1)
        doc = next(iter(approved))
        self.calls.append((doc, question))
        hit = self.hits.get(question)
        return [hit] if hit and hit.doc_id == doc else []

    def model(self, request):
        body = json.loads(request.content)
        fields = body["format"]["properties"]
        data = json.loads(body["messages"][1]["content"])
        self.prompts.append(data)
        if "queries" in fields:
            self.assertIn("steps", fields)
            result = {"queries": self.queries, "wide": False, "steps": self.steps[:1]}
        elif "anchor" in fields:
            self.assertEqual(fields["next"]["type"], "string")
            self.assertTrue(set(self.queries).issubset(data["queries"]))
            hop = len(data["previous"]) + 1
            complete = hop == self.sufficient
            result = {"refs": list(map(int, data["candidates"])), "linked": True,
                      "anchor": self.anchors[hop-1], "complete": complete,
                      "next": self.steps[hop] if not complete and hop < len(self.steps) else ""}
        elif "sources" in fields:
            result = {"sources": list(map(int, data["excerpts"]))}
        elif "claims" in fields:
            refs = list(map(int, data["passages"]))
            text = " ".join(p["text"] for p in data["passages"].values())
            result = {"claims": [{"text": text, "refs": refs}]}
        else:
            self.audits.append(data)
            result = {"checks": [True] * len(data["answer"]), "supported": True, "conflict": False}
            if "steps_ok" in fields:
                count = len(data["steps"])
                result["steps_ok"] = [True] * count
                if self.reject_second and count >= 2:
                    result["steps_ok"][1] = False
                if self.broken_verifier:
                    result.pop("steps_ok")
        return httpx.Response(200, json={"message": {"content": json.dumps(result)},
                                         "prompt_eval_count": 50, "eval_count": 10})

    async def ask(self, question=QUESTION):
        token = folders.request_timings.set(self.metrics)
        stats = generate.request_stats.set(self.usage)
        try:
            async with httpx.AsyncClient(transport=httpx.MockTransport(self.model)) as client:
                return await folders.answer(FOLDER, question, Models(), client, self.approved)
        finally:
            generate.request_stats.reset(stats)
            folders.request_timings.reset(token)

    async def test_two_hops_across_twenty_documents_stop_when_sufficient(self):
        self.approved.update({f"other{i}": "a" * 64 for i in range(18)})
        self.steps.append("What city housed {fact}?")
        with self.assertLogs("museum.retrieval", level="INFO") as logs:
            result = await self.ask()
        for q in (QUESTION, FIRST, "Where did Mira Das train?"):
            self.assertEqual({doc for doc, query in self.calls if query == q}, set(self.approved))
        self.assertEqual(len(self.calls), 20 * 6)
        self.assertEqual(self.usage["llm_calls"], 5)
        self.assertEqual(len(self.metrics["hops"]), 2)
        self.assertIn("Mira Das", str(logs.output))
        self.assertNotIn("What city housed Lotus Academy?", str(self.calls))
        self.assertEqual([(ref["doc_id"], ref["page"]) for ref in result["citations"]],
                         [("catalogue", 3), ("letters", 17)])
        self.assertEqual(self.audits[0]["steps"][1]["refs"], [2])
        self.assertFalse(result["partial"])

    async def test_three_hops_include_all_pages(self):
        self.steps.append("What city housed {fact}?")
        self.sufficient = 3
        self.hits["What city housed Lotus Academy?"] = row("catalogue", 30, ADDRESS)
        result = await self.ask("In which city was the school that trained the River mural painter?")
        self.assertIn("Pune", result["answer"])
        self.assertEqual([ref["page"] for ref in result["citations"]], [3, 17, 30])
        self.assertEqual(self.metrics["retrieval_passes"], 3)
        self.assertEqual(self.usage["llm_calls"], 6)

    async def test_model_extends_chain_beyond_three_hops(self):
        self.steps.extend(["What city housed {fact}?", "In which state is {fact}?"])
        self.anchors.append("Maharashtra")
        self.sufficient = 4
        self.hits["What city housed Lotus Academy?"] = row("gazette", 30, ADDRESS)
        self.hits["In which state is Pune?"] = row("gazette", 52, STATE, 1)
        self.approved["gazette"] = "a" * 64
        question = "Which state contains the city where the River mural painter's school was located?"
        result = await self.ask(question)
        self.assertFalse(result["partial"])
        self.assertIn("Maharashtra", result["answer"])
        self.assertEqual([c["page"] for c in result["citations"]], [3, 17, 30, 52])
        self.assertEqual(self.metrics["retrieval_passes"], 4)
        self.assertEqual(len(self.audits[0]["steps"]), 4)
        selections = [data for data in self.prompts if "candidates" in data]
        self.assertEqual([data["subquestion"] for data in selections], list(self.hits))
        for index, (query, hit) in enumerate(self.hits.items()):
            self.assertCountEqual([doc for doc, q in self.calls if q == query], self.approved.keys())
            if index:
                self.assertIn(hit.text, str(selections[index]["candidates"]))
                self.assertIn(self.anchors[index-1], str(selections[index]["previous"]))

    async def test_repeated_search_after_normalization_stops_before_retrieval(self):
        self.steps.append(" WHERE   DID {fact} train? ")
        self.anchors[1] = "Mira Das"
        self.sufficient = 3
        result = await self.ask("Where and when did the River mural painter train?")
        normalized = [(doc, " ".join(query.casefold().split())) for doc, query in self.calls]
        self.assertEqual(len(normalized), len(set(normalized)))
        self.assertEqual(self.metrics["retrieval_passes"], 2)
        self.assertTrue(result["partial"])
        self.assertIn("Lotus Academy", result["answer"])

    async def test_new_query_with_identical_evidence_stops_and_keeps_supported_prefix(self):
        self.steps.append("What city housed {fact}?")
        self.sufficient = 3
        self.hits["Where did Mira Das train?"] = self.hits[FIRST]
        result = await self.ask()
        self.assertEqual(self.metrics["retrieval_passes"], 2)
        self.assertTrue(result["partial"])
        self.assertIn(PAINTER, result["answer"])
        self.assertEqual([c["page"] for c in result["citations"]], [3])
        self.assertEqual(len(self.audits[0]["steps"]), 1)

    def assert_incomplete(self, result):
        self.assertTrue(result["partial"])
        self.assertEqual(result["search_status"], "incomplete")
        self.assertIn("may be incomplete", result["answer"].lower())
        self.assertEqual(result["citations"], [])
        self.assertNotIn("Lotus Academy", result["answer"])

    async def test_token_budget_exhaustion_never_exposes_unverified_draft(self):
        with patch.dict(os.environ, GROUNDING_TOKEN_BUDGET="1"):
            self.assert_incomplete(await self.ask())

    async def test_deadline_cancels_slow_model_and_reports_incomplete_search(self):
        model = self.model

        async def slow_model(request):
            await asyncio.sleep(0.05)
            return model(request)

        with patch.dict(os.environ, GROUNDING_TIME_SECONDS="0.001"), patch.object(self, "model", slow_model):
            self.assert_incomplete(await self.ask())

    async def test_missing_second_fact_keeps_only_supported_prefix(self):
        self.hits.pop("Where did Mira Das train?")
        result = await self.ask()
        self.assertTrue(result["partial"])
        self.assertIn(PAINTER, result["answer"])
        self.assertIn("Where did Mira Das train?", result["answer"])
        self.assertNotIn("Lotus Academy", result["answer"])
        self.assertEqual(len(result["citations"]), 1)
        self.assertEqual(self.metrics["hops"][-1]["result"], "missing_link")

    async def test_shared_name_does_not_survive_independent_review(self):
        self.hits["Where did Mira Das train?"] = row("letters", 17, "Mira Das, the sprinter, trained at Elm.")
        self.reject_second = True
        result = await self.ask()
        self.assertTrue(result["partial"])
        self.assertNotIn("Elm", str(result))
        self.assertEqual(len(self.audits), 2)
        self.assertNotIn("Elm", str(self.audits[1]))
        self.assertEqual(self.metrics["retrieval_passes"], 2)

    async def test_invented_anchor_is_never_searched(self):
        self.anchors[0] = "Unknown artist"
        result = await self.ask()
        self.assertTrue(result["partial"])
        self.assertNotIn("Unknown artist", str(self.calls))
        self.assertEqual(len(self.metrics["hops"]), 1)

    async def test_unavailable_link_review_fails_closed(self):
        self.broken_verifier = True
        with self.assertRaises(generate.ProviderError):
            await self.ask()

    async def test_simple_question_fetches_neighbor_without_hop_planning_call(self):
        self.steps = []
        q = "Where did Mira train?"
        self.hits = {q: row("catalogue", 4, "Mira studied at the")}
        self.neighbors.return_value = [row("catalogue", 5, "Lotus Academy in Pune.", 1)]
        result = await self.ask(q)
        self.assertNotIn("hops", self.metrics)
        self.assertEqual(self.metrics["subquestions"], [])
        self.assertEqual(self.neighbors.call_args.args[3], [("catalogue", 1)])
        self.assertIn("Mira studied at the Lotus Academy in Pune.", result["answer"])
        self.assertEqual([(c["page"], c["text"]) for c in result["citations"]],
                         [(4, "Mira studied at the"), (5, "Lotus Academy in Pune.")])

    def test_backward_continuation_and_section_boundaries(self):
        tail = row("catalogue", 8, "the River mural.", 5)
        start = row("catalogue", 8, "Mira Das painted", 4)
        self.neighbors.return_value = [start]
        self.assertEqual(folders._continuations(FOLDER, self.approved, [tail]), [start, tail])
        for changed in [replace(start, page=5), replace(start, text="A separate sentence."),
                        replace(start, section="Other")]:
            self.neighbors.return_value = [changed]
            current = replace(tail, section="Main")
            self.assertEqual(folders._continuations(FOLDER, self.approved, [current]), [current])

    def test_neighbor_validation_rejects_foreign_stale_or_unrequested_rows(self):
        item = row("catalogue", 1, "The artist was")
        right = row("catalogue", 2, "Mira Das.", 1)
        for bad in [replace(right, folder_id="B"), replace(right, sha256="b" * 64),
                    replace(right, chunk_index=3), row("other", 2, "Mira Das.", 1)]:
            self.neighbors.return_value = [bad]
            with self.assertRaises(ValueError):
                folders._continuations(FOLDER, self.approved, [item])
