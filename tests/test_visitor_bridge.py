"""End-to-end SSE adapter contracts for LAN visitors and the authenticated Worker."""
import json
import os
import unittest
from unittest.mock import patch

import httpx

with patch.dict(os.environ, BRIDGE_MODE="web"):
    from integration import bridge


class VisitorBridgeTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.client = await self.enterAsyncContext(httpx.AsyncClient(
            transport=httpx.ASGITransport(app=bridge.app), base_url="http://visitor.test"
        ))
        self.events = {}
        self.artifact = {"folder_id": "A", "summary": "Old description."}
        factory = httpx.AsyncClient
        self.enterContext(patch.object(bridge.httpx, "AsyncClient", lambda **kwargs: factory(
            transport=httpx.MockTransport(self.upstream)
        )))

    def upstream(self, request):
        if request.url.path == "/api/qr/resolve":
            return httpx.Response(200, json={"folder_id": "A", "display_name": "Bowl", "folder_name": "A"})
        if request.url.path == "/api/artifacts/A":
            return httpx.Response(200, json=self.artifact)
        self.assertEqual(request.url.path, "/api/chat")
        self.assertEqual(json.loads(request.content)["folder_id"], "A")
        stream = "".join(f"event: {k}\ndata: {json.dumps(v)}\n\n" for k, v in self.events.items())
        return httpx.Response(200, text=stream)

    async def ask(self, worker=False):
        with patch.object(bridge, "MODE", "worker" if worker else "web"), patch.object(bridge, "TOKEN", "x" * 48):
            response = await self.client.post(
                "/chat" if worker else "/api/chat", json={"folder_id": "A", "question": "Colour?"},
                headers={"Authorization": "Bearer " + "x" * 48} if worker else {},
            )
        self.assertEqual(response.status_code, 200)
        return response.json()

    async def test_budget_notice_never_exposes_drafts(self):
        self.events = {
            "token": "draft", "result": {"answer": "draft", "verified": False, "citations": [],
                                        "search_status": "incomplete"},
            "done": {"groundedness": {"ok": False}}, "scores": {"status": "ready"},
        }
        for worker in (False, True):
            result = await self.ask(worker)
            self.assertEqual(result["status" if worker else "outcome"], "incomplete")
            self.assertIn("answer may be incomplete", result["answer"])
            self.assertNotIn("draft", json.dumps(result))
            self.assertEqual(result["sources"], [])

    async def test_only_verified_matching_evidence_accepted(self):
        citations = [{"folder_id": "A", "doc_id": "D", "doc_name": "bowl.pdf", "page": 3, "text": "Blue"}]
        validation = {"hallucination_check": "Passed", "claim_checks": [{"doc_id": "D", "page": 3, "supported": True}]}
        self.events = {
            "token": "Blue",
            "result": {"answer": "Blue", "verified": True, "citations": citations, "validation": validation},
            "done": {"groundedness": {"ok": True}, "pipeline": {
                "artifact_id": "A", "folder_id": "A", "integrity": {"passed": True}, "citations": citations
            }},
            "scores": {"status": "ready", "hallucination_check": "Passed", "unsupported_count": 0},
        }
        for worker in (False, True):
            self.assertEqual((await self.ask(worker))["answer"], "Blue")
            for changes in ({"verified": False}, {"validation": {}}, {"answer": "Red"}, {"citations": []}):
                with patch.dict(self.events["result"], changes):
                    self.assertNotIn("Blue", json.dumps(await self.ask(worker)))
            with patch.dict(citations[0], folder_id="B"):
                self.assertNotIn("Blue", json.dumps(await self.ask(worker)))

    async def test_only_live_verified_caption_returned(self):
        for flag in [False, None, "true", True]:
            self.artifact["description_verified"] = flag
            response = await self.client.get("/api/qr/resolve?code=" + "x" * 43)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.headers.get("cache-control"), "no-store")
            self.assertEqual("description" in response.json(), flag is True)
            self.assertEqual("description_verified" in response.json(), flag is True)
