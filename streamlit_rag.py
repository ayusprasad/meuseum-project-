"""Hosted, exhibit-scoped retrieval over the exported pgvector corpus."""

from __future__ import annotations

import csv
import base64
import gzip
import io
import json
import os
import re
import tempfile
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import urlopen

import numpy as np
import onnxruntime as ort
from huggingface_hub import hf_hub_download
from tokenizers import Tokenizer


ROOT = Path(__file__).resolve().parent
DATA = ROOT / "streamlit_data"
DIMENSIONS = 384
MODEL_REPO = "Max-soji/multilingual-e5-small"
MODEL_REVISION = "3edb918"
MODEL_FILE = "model_quantized_optimized.onnx"
TOKENIZER_FILE = "tokenizer.json"
EXHIBIT_ID_RE = re.compile(r"^(?:CMA|WAM)-\d{1,12}$", re.IGNORECASE)


def open_passages_csv():
    """Open the normal gzip corpus or reassemble base64 parts used for Git hosting."""
    corpus_path = DATA / "museum_passages.csv.gz"
    if corpus_path.is_file():
        return gzip.open(corpus_path, "rt", encoding="utf-8", newline="")
    part_dir = DATA / "museum_passages.parts"
    parts = sorted(part_dir.glob("part-*.b64"))
    if not parts:
        raise FileNotFoundError("The passage corpus is missing from streamlit_data")
    encoded = "".join(part.read_text(encoding="ascii").strip() for part in parts)
    compressed = base64.b64decode(encoded, validate=True)
    return io.TextIOWrapper(gzip.GzipFile(fileobj=io.BytesIO(compressed)), encoding="utf-8", newline="")


@lru_cache(maxsize=1)
def load_index():
    """Load exhibit records and 384D vectors; cache once per Streamlit worker."""
    with gzip.open(DATA / "museum_exhibits.csv.gz", "rt", encoding="utf-8", newline="") as stream:
        exhibits = {
            row["exhibit_id"]: json.loads(row["payload"])
            for row in csv.DictReader(stream)
        }

    ids: list[str] = []
    texts: list[str] = []
    pages: list[int] = []
    sections: list[str] = []
    chunks: list[str] = []
    fact_values: dict[tuple[str, str], dict] = {}
    vectors: list[np.ndarray] = []
    with open_passages_csv() as stream:
        for row in csv.DictReader(stream):
            raw = row["embedding"].strip().strip("[]")
            vector = np.fromstring(raw, sep=",", dtype=np.float32)
            if vector.shape != (DIMENSIONS,) or not np.isfinite(vector).all():
                raise ValueError(f"Invalid embedding in {row['chunk_id']}")
            ids.append(row["exhibit_id"])
            texts.append(row["text"])
            pages.append(int(row["page"]))
            sections.append(row["section"])
            chunks.append(row["chunk_id"])
            if row.get("field"):
                fact_values[(row["exhibit_id"], row["field"])] = {
                    "chunk_id": row["chunk_id"],
                    "page": int(row["page"]),
                    "section": row["section"],
                    "text": row["text"],
                    "value": row.get("value") or "",
                }
            vectors.append(vector)
    matrix = np.vstack(vectors)
    norms = np.linalg.norm(matrix, axis=1)
    if not np.allclose(norms, 1.0, atol=0.02):
        raise ValueError("The exported passage vectors are not normalized E5 vectors")
    return {
        "exhibits": exhibits,
        "ids": np.asarray(ids, dtype=object),
        "texts": texts,
        "pages": np.asarray(pages, dtype=np.int32),
        "sections": sections,
        "chunks": chunks,
        "facts": fact_values,
        "vectors": matrix,
    }


@lru_cache(maxsize=1)
def load_embedder():
    """Fetch the pinned quantized E5 ONNX model once, then cache the session."""
    local_model = ROOT / "app" / ".deps" / "e5" / "model.onnx"
    local_tokenizer = ROOT / "app" / ".deps" / "e5" / TOKENIZER_FILE
    if local_model.is_file() and local_tokenizer.is_file():
        model_path, tokenizer_path = str(local_model), str(local_tokenizer)
    else:
        model_path = hf_hub_download(
            repo_id=MODEL_REPO,
            filename=MODEL_FILE,
            revision=MODEL_REVISION,
        )
        tokenizer_path = hf_hub_download(
            repo_id=MODEL_REPO,
            filename=TOKENIZER_FILE,
            revision=MODEL_REVISION,
        )
    tokenizer = Tokenizer.from_file(tokenizer_path)
    tokenizer.enable_truncation(max_length=512)
    tokenizer.enable_padding(pad_id=1, pad_token="<pad>")
    options = ort.SessionOptions()
    options.intra_op_num_threads = max(1, min(4, os.cpu_count() or 1))
    options.inter_op_num_threads = 1
    session = ort.InferenceSession(model_path, options, providers=["CPUExecutionProvider"])
    return tokenizer, session


def embed_query(question: str) -> np.ndarray:
    tokenizer, session = load_embedder()
    encoded = tokenizer.encode("query: " + question)
    ids = np.asarray([encoded.ids], dtype=np.int64)
    mask = np.asarray([encoded.attention_mask], dtype=np.int64)
    available = {
        "input_ids": ids,
        "attention_mask": mask,
        "token_type_ids": np.zeros_like(ids),
    }
    feed = {item.name: available[item.name] for item in session.get_inputs()}
    hidden = session.run(None, feed)[0]
    active = mask[:, :, None]
    pooled = (hidden * active).sum(axis=1) / np.maximum(active.sum(axis=1), 1)
    vector = pooled[0]
    norm = np.linalg.norm(vector)
    if vector.shape != (DIMENSIONS,) or not np.isfinite(vector).all() or norm <= 0:
        raise RuntimeError("The query embedding was invalid")
    return (vector / norm).astype(np.float32)


STOP_WORDS = {
    "a", "about", "an", "and", "are", "as", "at", "be", "by", "can", "could",
    "describe", "did", "do", "does", "for", "from", "give", "how", "i", "in", "is",
    "it", "its", "me", "of", "on", "or", "please", "tell", "that", "the", "their",
    "them", "this", "to", "was", "what", "when", "where", "which", "who", "why",
    "with", "would", "you", "your", "exhibit", "object", "artwork", "work", "piece",
    "statue", "painting", "sculpture", "artifact", "artefact",
}


def retrieve(exhibit_id: str, question: str, limit: int = 8):
    index = load_index()
    query = embed_query(question)
    database_url = os.environ.get("MUSEUM_DATABASE_URL", "").strip()
    if database_url:
        import psycopg
        vector = "[" + ",".join(format(float(value), ".9g") for value in query) + "]"
        with psycopg.connect(database_url, connect_timeout=5) as connection:
            rows = connection.execute(
                """
                SELECT chunk_id, page, section, text,
                       embedding <=> %s::vector(384) AS distance
                FROM public.museum_passages
                WHERE exhibit_id = %s
                ORDER BY embedding <=> %s::vector(384), chunk_id
                LIMIT %s
                """,
                (vector, exhibit_id, vector, max(1, min(int(limit), 12))),
            ).fetchall()
        return [
            {
                "chunk_id": row[0],
                "page": int(row[1]),
                "section": row[2],
                "text": row[3],
                "similarity": 1.0 - float(row[4]),
            }
            for row in rows
        ]
    mask = index["ids"] == exhibit_id
    positions = np.flatnonzero(mask)
    if not len(positions):
        return []
    scores = index["vectors"][positions] @ query
    order = np.argsort(-scores)[:limit]
    return [
        {
            "chunk_id": index["chunks"][int(positions[i])],
            "page": int(index["pages"][int(positions[i])]),
            "section": index["sections"][int(positions[i])],
            "text": index["texts"][int(positions[i])],
            "similarity": float(scores[i]),
        }
        for i in order
    ]


def answer_question(exhibit_id: str, question: str):
    """Return source wording only; require semantic and lexical relevance."""
    index = load_index()
    exhibit = index["exhibits"].get(exhibit_id)
    if not exhibit:
        return None, []
    plain = question.casefold()
    fact_field = None
    if re.search(r"\b(material|materials|medium|technique|made of|crafted from)\b", plain):
        fact_field = "material"
    elif re.search(r"\b(maker|artist|who made|who created)\b", plain):
        fact_field = "maker"
    elif re.search(r"\b(date|year|when made|when created|how old)\b", plain):
        fact_field = "date"
    elif re.search(r"\b(culture|origin|where from|place of origin)\b", plain):
        fact_field = "culture"
    elif re.search(r"\b(dimensions|measurements|height|width|size)\b", plain):
        fact_field = "dimensions"
    if fact_field:
        fact = index["facts"].get((exhibit_id, fact_field))
        if fact and fact["value"] and fact["value"].casefold() in fact["text"].casefold():
            return f"{fact_field.replace('_', ' ').title()}: {fact['value']}", [fact]
    rows = retrieve(exhibit_id, question)
    terms = {
        term for term in re.findall(r"[\w'-]+", question.casefold())
        if len(term) > 2 and term not in STOP_WORDS
    }
    for row in rows:
        source_terms = set(re.findall(r"[\w'-]+", row["text"].casefold()))
        overlap = terms & source_terms
        if row["similarity"] >= 0.35 and overlap:
            # Prefer the exact passage, never a free-form generated paraphrase.
            return row["text"], [row]
    return None, []


def parse_exhibit_code(value: str) -> str | None:
    value = value.strip()
    if EXHIBIT_ID_RE.fullmatch(value):
        return value.upper()
    try:
        parsed = urlparse(value)
    except ValueError:
        return None
    match = re.search(r"/e/((?:CMA|WAM)-\d{1,12})(?:/|$)", parsed.path, re.IGNORECASE)
    if match:
        return match.group(1).upper()
    query_id = None
    for part in parsed.query.split("&"):
        key, _, item = part.partition("=")
        if key.casefold() in {"exhibit", "id"}:
            query_id = item.replace("%2D", "-").replace("%2d", "-")
    return query_id.upper() if query_id and EXHIBIT_ID_RE.fullmatch(query_id) else None


def qr_bytes(url: str) -> bytes:
    import qrcode
    from io import BytesIO

    output = BytesIO()
    qrcode.make(url).save(output, format="PNG")
    return output.getvalue()


