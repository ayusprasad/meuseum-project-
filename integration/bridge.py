"""Optional adapter between the imported visitor app and the running Docker guide."""

import asyncio
import hmac
import io
import json
import os
import re
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel, Field
from starlette.types import ASGIApp, Message, Receive, Scope, Send


ROOT = Path(__file__).resolve().parent.parent
PUBLIC = ROOT / "app" / "mobile" / "public" / "data" / "exhibits"
DIST = ROOT / "app" / "mobile" / "dist"
MODE = os.environ.get("BRIDGE_MODE", "worker")
GUIDE_URL = os.environ.get("GUIDE_URL", "http://app:8000").rstrip("/")
TOKEN = os.environ.get("MUSEUM_RAG_TOKEN", "")
EXHIBIT = re.compile(r"^(?:CMA|WAM)-\d{1,12}$")
FOLDER_ID = re.compile(r"^[A-Za-z0-9_-]+$")
DOC_ID = re.compile(r"^[A-Za-z0-9]{1,64}$")
UNAVAILABLE = "This information is not available in the documents of this folder."
INCOMPLETE = "The search reached its limit. The answer may be incomplete. Please narrow the question."
CHAT_TIMEOUT = 250.0  # The guide has a 240-second overall inference deadline.
BODY_TIMEOUT = 15.0
BODY_LIMITS = {"worker": 8192, "web": 16384}
GUIDE_SLOTS = asyncio.BoundedSemaphore(32)

if MODE not in {"worker", "web"}:
    raise RuntimeError("BRIDGE_MODE must be worker or web")
if MODE == "worker" and len(TOKEN) < 40:
    raise RuntimeError("MUSEUM_RAG_TOKEN must be at least 40 characters")

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


class ChatBodyLimit:
    """Bound reads before FastAPI buffers JSON, including chunked uploads."""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        if scope["type"] != "http" or scope["method"] != "POST":
            return await self.app(scope, receive, send)
        # Web has room for two JSON-escaped Unicode questions and verification.
        remaining = BODY_LIMITS[MODE]
        deadline = asyncio.get_running_loop().time() + BODY_TIMEOUT

        async def bounded_receive() -> Message:
            nonlocal remaining
            try:
                async with asyncio.timeout_at(deadline):
                    message = await receive()
            except TimeoutError:
                raise HTTPException(408, "Request timed out") from None
            remaining -= len(message.get("body", b""))
            if remaining < 0:
                raise HTTPException(413, "Request too large")
            return message

        await self.app(scope, bounded_receive, send)


app.add_middleware(ChatBodyLimit)


@app.middleware("http")
async def worker_guard(request: Request, call_next):
    if MODE == "worker":
        if not hmac.compare_digest(request.headers.get("authorization", ""), "Bearer " + TOKEN):
            return JSONResponse({"detail": "Unauthorized"}, status_code=401)
    if request.method == "POST":
        declared = request.headers.get("content-length", "0")
        if not declared.isascii() or not declared.isdecimal() or len(declared) > 20:
            return JSONResponse({"detail": "Invalid content length"}, status_code=400)
        if int(declared) > BODY_LIMITS[MODE]:
            return JSONResponse({"detail": "Request too large"}, status_code=413)
    return await call_next(request)


class ChatRequest(BaseModel):
    folder_id: str = Field(pattern=FOLDER_ID.pattern)
    artifact_id: str | None = Field(default=None, pattern=FOLDER_ID.pattern)
    previous: str | None = Field(default=None, max_length=400)
    question: str = Field(min_length=1, max_length=400)


def authorize(authorization: str | None) -> None:
    if not authorization or not hmac.compare_digest(authorization, "Bearer " + TOKEN):
        raise HTTPException(401, "Unauthorized")


def catalogue_record(exhibit_id: str) -> dict:
    if not EXHIBIT.fullmatch(exhibit_id):
        raise HTTPException(404, "Unknown exhibit")
    path = PUBLIC / f"{exhibit_id}.json"
    if not path.is_file():
        raise HTTPException(404, "Unknown exhibit")
    return json.loads(path.read_text(encoding="utf-8"))


@asynccontextmanager
async def guide_client(timeout: float, *, total: float | None = None):
    # A separate cookie jar per request keeps visitor sessions isolated. Bound
    # the number of open clients and the entire exchange, including slow streams.
    if GUIDE_SLOTS.locked():
        raise HTTPException(503, "Museum guide busy")
    try:
        async with GUIDE_SLOTS, asyncio.timeout(total or timeout):
            async with httpx.AsyncClient(timeout=httpx.Timeout(timeout, connect=8.0)) as client:
                yield client
    except (httpx.HTTPError, TimeoutError):
        raise HTTPException(503, "Museum guide unavailable") from None
    except (ValueError, RecursionError):
        raise HTTPException(503, "Invalid museum guide response") from None


async def guide_health() -> bool:
    try:
        async with guide_client(8) as client:
            response = await client.get(f"{GUIDE_URL}/api/health")
            health = _record(response.json())
        return (response.status_code == 200 and health.get("status") == "ok"
                and _record(health.get("readiness")).get("indexes") == "ready"
                and health.get("llm_state") == "warm")
    except HTTPException:
        return False


def _record(value) -> dict:
    return value if isinstance(value, dict) else {}


def translate(events: dict, folder_id: str) -> dict:
    refusal = {"answer": None, "status": "grounding_check_rejected", "sources": []}
    done = _record(events.get("done"))
    pipeline = _record(done.get("pipeline"))
    scores = _record(events.get("scores"))
    result = _record(events.get("result"))
    if result.get("search_status") == "incomplete":
        # This is a status, never a channel for displaying unverified tokens.
        return {"answer": INCOMPLETE, "status": "incomplete", "sources": []}
    citations = pipeline.get("citations")
    tokens = events.get("tokens")
    if not isinstance(tokens, list) or not all(isinstance(t, str) for t in tokens):
        return refusal
    answer = "".join(tokens).strip()
    accepted = (
        "error" not in events and done.get("error", False) is False
        and bool(answer) and isinstance(citations, list) and bool(citations)
        and all(pipeline.get(k) == folder_id for k in ("folder_id", "artifact_id"))
        and result.get("verified") is True
        and isinstance(result.get("answer"), str) and result["answer"].strip() == answer
        and result.get("citations") == citations
        and _record(pipeline.get("integrity")).get("passed") is True
        and _record(done.get("groundedness")).get("ok") is True
        and scores.get("status") == "ready"
        and ("refusal" not in scores or _record(scores["refusal"]).get("refused") is False)
        and scores.get("hallucination_check") == "Passed"
        and type(scores.get("unsupported_count")) is int and scores["unsupported_count"] == 0
    )
    if not accepted:
        return refusal
    validation = _record(result.get("validation"))
    checks = validation.get("claim_checks")
    if (validation.get("hallucination_check") != "Passed"
            or not isinstance(checks, list) or len(checks) != len(citations)):
        return refusal
    sources = []
    for ref, check in zip(citations, checks):
        if (not isinstance(ref, dict) or ref.get("folder_id") != folder_id
                or type(ref.get("page")) is not int or ref["page"] < 1
                or any(not isinstance(ref.get(k), str) or not ref[k].strip() for k in ("doc_id", "doc_name", "text"))
                or not isinstance(check, dict) or check.get("supported") is not True
                or check.get("doc_id") != ref["doc_id"] or check.get("page") != ref["page"]):
            return refusal
        sources.append({"doc_id": ref["doc_id"], "doc_name": ref["doc_name"], "page": ref["page"],
                        "text": (ref.get("text") or "")[:1200]})
    return {"answer": answer, "status": "accepted", "verified": True, "sources": sources}


async def guide_chat(body: ChatRequest) -> dict:
    if body.artifact_id is not None and body.artifact_id != body.folder_id:
        raise HTTPException(404, "Unknown folder")
    payload = {"folder_id": body.folder_id, "question": body.question.strip(), "allow_web": False}
    if body.artifact_id is not None:
        payload["artifact_id"] = body.artifact_id
    if body.previous:
        payload["history"] = [{"role": "user", "text": body.previous}]
    events = {"tokens": []}
    async with guide_client(CHAT_TIMEOUT) as client:
        async with client.stream("POST", f"{GUIDE_URL}/api/chat", json=payload) as response:
            if response.status_code == 404:
                raise HTTPException(404, "Unknown folder")
            if response.status_code != 200:
                raise HTTPException(503, "Museum guide unavailable")
            # The public JSON response must wait for final evidence anyway.
            # Bound the buffer even if a peer never terminates a line.
            raw = bytearray()
            async for chunk in response.aiter_bytes():
                if len(raw) + len(chunk) > 2_000_000:
                    raise HTTPException(503, "Museum guide response too large")
                raw.extend(chunk)
            text = raw.decode("utf-8")
            if len(text) > 500_000:
                raise HTTPException(503, "Museum guide response too large")
            # SSE recognizes CR/LF, never U+2028 or U+2029 inside JSON text.
            event_name = None
            for line in io.StringIO(text, newline=None):
                line = line.rstrip("\n")
                if line.startswith("event: "):
                    event_name = line[7:]
                elif line.startswith("data: ") and event_name:
                    data = json.loads(line[6:])
                    if event_name == "token":
                        events["tokens"].append(data)
                    elif event_name in {"sources", "result", "done", "scores", "error"}:
                        if event_name in events:
                            raise HTTPException(503, "Invalid museum guide response")
                        events[event_name] = data
                elif not line:
                    event_name = None
    if "done" not in events or "scores" not in events:
        raise HTTPException(503, "Incomplete museum guide response")
    return translate(events, body.folder_id)


async def guide_get(client: httpx.AsyncClient, path: str) -> httpx.Response:
    try:
        response = await client.get(GUIDE_URL + path)
    except httpx.HTTPError:
        raise HTTPException(503, "Museum guide unavailable") from None
    if response.status_code in {400, 404, 422}:
        raise HTTPException(404, "Unknown folder")
    if response.status_code != 200:
        raise HTTPException(503, "Museum guide unavailable")
    return response


@app.get("/api/qr/resolve")
async def resolve(code: str):
    if not re.fullmatch(r"[A-Za-z0-9_-]{43}", code):
        raise HTTPException(404, "Unknown folder")
    async with guide_client(30, total=60) as client:
        folder = _record((await guide_get(client, f"/api/qr/resolve?code={code}")).json())
        ident = folder.get("folder_id")
        if (not isinstance(ident, str) or not FOLDER_ID.fullmatch(ident)
                or any(not isinstance(folder.get(k), str) for k in ("folder_name", "display_name"))):
            raise HTTPException(503, "Invalid folder response")
        item = _record((await guide_get(client, f"/api/artifacts/{ident}")).json())
    if item.get("folder_id") != ident:
        raise HTTPException(503, "Invalid folder response")
    caption = item.get("summary") if item.get("description_verified") is True else None
    image = item.get("image_url")
    if not isinstance(image, str) or not re.fullmatch(
        rf"/api/folders/{re.escape(ident)}/documents/[A-Za-z0-9]{{1,64}}/image", image
    ):
        image = None
    return JSONResponse({
        "folder_id": ident, "folder_name": folder["folder_name"], "display_name": folder["display_name"],
        **({"description": caption, "description_verified": True} if isinstance(caption, str) and caption.strip() else {}),
        "details": {
            key: value for key, value in _record(item.get("details")).items() if isinstance(value, str)
        },
        "image_url": image,
    }, headers={"Cache-Control": "no-store"})


@app.get("/api/folders/{folder_id}/documents/{doc_id}/image")
async def folder_image(folder_id: str, doc_id: str):
    if not FOLDER_ID.fullmatch(folder_id) or not DOC_ID.fullmatch(doc_id):
        raise HTTPException(404, "Unknown folder")
    async with guide_client(30) as client:
        response = await guide_get(client, f"/api/folders/{folder_id}/documents/{doc_id}/image")
    if response.headers.get("content-type") != "image/png":
        raise HTTPException(404, "Image unavailable")
    return Response(response.content, media_type="image/png", headers={"Cache-Control": "no-store"})


@app.get("/health")
async def worker_health(authorization: str | None = Header(default=None)):
    if MODE != "worker":
        raise HTTPException(404)
    authorize(authorization)
    ready = await guide_health()
    return JSONResponse({"status": "ready" if ready else "unavailable"},
                        status_code=200 if ready else 503)


@app.post("/chat")
async def worker_chat(body: ChatRequest, authorization: str | None = Header(default=None)):
    if MODE != "worker":
        raise HTTPException(404)
    authorize(authorization)
    return await guide_chat(body)


@app.get("/api/config")
async def web_config():
    if MODE != "web":
        raise HTTPException(404)
    return {"turnstileSiteKey": None}


@app.get("/api/health")
async def web_health():
    if MODE != "web":
        raise HTTPException(404)
    ready = await guide_health()
    return JSONResponse({"status": "ready" if ready else "unavailable"},
                        status_code=200 if ready else 503)


@app.get("/api/exhibits/{exhibit_id}")
async def web_exhibit(exhibit_id: str):
    if MODE != "web":
        raise HTTPException(404)
    return await asyncio.to_thread(catalogue_record, exhibit_id)


@app.post("/api/chat")
async def web_chat(body: ChatRequest, request: Request):
    if MODE != "web":
        raise HTTPException(404)
    origin = request.headers.get("origin")
    if origin and origin != str(request.base_url).rstrip("/"):
        raise HTTPException(403, "Origin mismatch")
    result = await guide_chat(body)
    if result["status"] == "incomplete":
        return {"outcome": "incomplete", "answer": INCOMPLETE, "sources": []}
    if result["status"] != "accepted" or result.get("verified") is not True:
        return {"outcome": "unknown", "answer": UNAVAILABLE, "sources": []}
    return {"outcome": "answered", "verified": True, "answer": result["answer"], "sources": result["sources"]}


@app.get("/{path:path}")
async def web_files(path: str):
    if MODE != "web":
        raise HTTPException(404)
    if path.startswith("api/"):
        raise HTTPException(404)
    target = (DIST / path).resolve()
    if target.is_file() and target.is_relative_to(DIST.resolve()):
        return FileResponse(target)
    index = DIST / "index.html"
    if not index.is_file():
        raise HTTPException(503, "Visitor app has not been built")
    return FileResponse(index)
