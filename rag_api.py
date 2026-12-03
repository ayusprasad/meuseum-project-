"""Authenticated loopback API exposing the museum's local corrective RAG pipeline."""
import hmac
import os
import threading
from typing import Annotated
from urllib.request import urlopen
from urllib.parse import urlparse
import json

import psycopg
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

import bge_embeddings
import streamlit_rag as rag

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
_busy = threading.Lock()
_token = os.environ.get("MUSEUM_RAG_TOKEN", "").strip()
if len(_token) < 40:
    raise RuntimeError("MUSEUM_RAG_TOKEN must contain at least 40 characters")
if os.environ.get("LLM_PROVIDER") != "ollama" or os.environ.get("LLM_MODEL") != "qwen3.5:2b":
    raise RuntimeError("The RAG API must use the local qwen3.5:2b model")
database_url = os.environ.get("MUSEUM_DATABASE_URL", "")
if urlparse(database_url).hostname not in {"127.0.0.1", "localhost", "::1"}:
    raise RuntimeError("A loopback PostgreSQL database URL is required")
if os.environ.get("LLM_BASE_URL", "").rstrip("/") != "http://127.0.0.1:11435":
    raise RuntimeError("A loopback Ollama endpoint is required")

@app.middleware("http")
async def limit_request_size(request: Request, call_next):
    if request.method == "POST":
        try:
            size = int(request.headers.get("content-length", ""))
        except ValueError:
            return JSONResponse({"detail": "Content-Length required"}, status_code=411)
        if size < 0 or size > 8192:
            return JSONResponse({"detail": "Request too large"}, status_code=413)
    return await call_next(request)

def authenticate(authorization: str | None) -> None:
    expected = "Bearer " + _token
    if not authorization or not hmac.compare_digest(authorization, expected):
        raise HTTPException(status_code=401, detail="Unauthorized")

class ChatRequest(BaseModel):
    exhibit_id: str = Field(min_length=3, max_length=30, pattern=r"^(CMA|WAM)-\d{1,12}$")
    question: str = Field(min_length=1, max_length=400)

@app.get("/health")
def health(authorization: Annotated[str | None, Header()] = None):
    authenticate(authorization)
    try:
        with psycopg.connect(os.environ["MUSEUM_DATABASE_URL"], connect_timeout=5) as conn:
            row = conn.execute(
                "SELECT b.revision,b.passage_count,(SELECT count(*) FROM museum_bge_embeddings),"
                "(SELECT count(*) FROM museum_passages),b.corpus_sha256,m.corpus_sha256 "
                "FROM museum_bge_metadata b CROSS JOIN museum_index_metadata m "
                "WHERE b.singleton AND m.singleton"
            ).fetchone()
        if not row or row[0] != bge_embeddings.REVISION or row[1] != row[2] or row[1] != row[3] or not row[4] or row[4] != row[5]:
            raise RuntimeError("BGE index mismatch")
        with urlopen("http://127.0.0.1:11435/api/tags", timeout=5) as response:
            tags = json.load(response)
        if not any(item.get("name") == "qwen3.5:2b" for item in tags.get("models", [])):
            raise RuntimeError("Local model missing")
    except Exception:
        raise HTTPException(status_code=503, detail="Local RAG is not ready")
    return {"status": "ready", "database": "postgresql/pgvector", "embedding": "BAAI/bge-small-en-v1.5", "model": "qwen3.5:2b", "passages": row[1]}

@app.post("/chat")
def chat(body: ChatRequest, authorization: Annotated[str | None, Header()] = None):
    authenticate(authorization)
    question = body.question.strip()
    if not question:
        raise HTTPException(status_code=422, detail="Question cannot be empty")
    if not _busy.acquire(blocking=False):
        raise HTTPException(status_code=503, detail="The local model is busy. Please retry shortly.")
    try:
        answer, sources = rag.answer_question(body.exhibit_id, question)
        status = rag.last_rag_status()
        if status == "unknown_exhibit":
            raise HTTPException(status_code=404, detail="Unknown exhibit")
        return {
            "answer": answer,
            "status": status,
            "sources": [{"chunk_id": s["chunk_id"], "page": s["page"], "section": s["section"], "text": s["text"]} for s in sources],
        }
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=503, detail="Local RAG is unavailable")
    finally:
        _busy.release()
