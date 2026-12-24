"""Exercise the actual SSE handler and final publication checks without writing analytics."""
import asyncio
import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from backend.app import main


class StreamTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.body = main.Chat(folder_id="F", question="Who made it?")
        self.request = SimpleNamespace(state=SimpleNamespace(visitor_session="v"))
        self.row = {"source": "uploaded", "_processing": False, "_names": {"a": "Studio.pdf"},
                    "_search_revision": (("a", 1, 2),)}
        self.approved = {"a": "digest"}
        self.result = {"verified": True, "answer": "Arun", "blocks": [{"text": "Arun", "refs": [1]}], "citations": [
            {"ref": 1, "doc_id": "a", "doc_name": "Studio.pdf", "folder_id": "F", "page": 2,
             "text": "MAKER\nArun", "chunk_index": 1}]}
        self.enterContext(patch.dict(main.state, models=object(), client=object(), metrics={"chat_requests": 0},
                                     chat_active=0, chat_slots=asyncio.Semaphore(1), qa_logger=None))
        self.enterContext(patch.object(main.access, "require"))
        self.enterContext(patch.object(main.graph, "yield_to_chat"))
        self.enterContext(patch.object(main.storage, "database"))
        self.enterContext(patch.object(main.storage, "folder", return_value=self.row))
        self.enterContext(patch.object(main, "append_trace"))
        self.snapshot = self.enterContext(patch.object(main.storage, "snapshot", return_value=(self.row, self.approved)))
        self.pages = self.enterContext(patch.object(main.pgvector, "sources_batch", return_value={("a", 2): "MAKER\nArun"}))
        self.answer = self.enterContext(patch.object(main.folders, "answer", return_value=self.result))

    async def stream(self):
        response = await main.chat(self.body, self.request)
        events = {}
        async for chunk in response.body_iterator:
            event, data = chunk.strip().split("\n")
            events[event.removeprefix("event: ")] = json.loads(data.removeprefix("data: "))
        return events

    async def test_progress_precedes_answer_and_no_priority_parameter(self):
        self.assertNotIn("document_id", main.Chat.model_fields)
        events = await self.stream()
        self.assertEqual(next(iter(events)), "status")
        self.assertEqual(events["token"], "Arun")
        self.assertEqual(events["scores"]["hallucination_check"], "Passed")
        self.assertNotIn("document_id", events["done"]["pipeline"])

    async def test_partial_answer_is_distinct_from_a_complete_answer(self):
        self.result["partial"] = True
        self.result["blocks"].append({"text": "I could not find the school.", "refs": []})
        events = await self.stream()
        self.assertEqual(events["result"]["validation"]["crag_grade"], "Partial")
        self.assertEqual(events["done"]["pipeline"]["verification"], "partial")
        self.assertEqual(events["scores"]["supported_count"], 1)

    async def test_revoked_or_mismatched_sources_never_stream(self):
        self.snapshot.side_effect = [(self.row, self.approved), (self.row, {})]
        self.assertEqual(list(await self.stream()), ["status", "error"])
        self.snapshot.side_effect = None
        self.pages.return_value = {("a", 2): "MAKER\nSomeone else"}
        self.assertEqual(list(await self.stream()), ["status", "error"])

    async def test_missing_verdict_blocks_even_an_exact_page_match(self):
        self.result.pop("verified")
        self.assertEqual(list(await self.stream()), ["status", "error"])

    async def test_unbound_citations_never_stream(self):
        self.result["blocks"][0]["refs"] = [2]
        self.assertEqual(list(await self.stream()), ["status", "error"])

    async def test_limit_reports_incomplete_without_certifying_a_draft(self):
        self.answer.return_value = main.folders.incomplete("en")
        events = await self.stream()
        self.assertIn("may be incomplete", events["token"])
        self.assertEqual(events["done"]["pipeline"]["verification"], "incomplete")
        self.assertFalse(events["result"]["verified"])

    async def test_verification_outage_and_missing_evidence(self):
        self.answer.side_effect = main.ProviderError("unavailable")
        self.assertEqual(list(await self.stream()), ["status", "error"])
        self.answer.side_effect = None
        self.answer.return_value = main.folders._no_answer("en")
        events = await self.stream()
        self.assertFalse(events["done"]["groundedness"]["ok"])
        self.assertFalse(events["done"]["pipeline"]["integrity"]["passed"])
        self.assertNotEqual(events["scores"]["hallucination_check"], "Passed")
