"""Compare BGE-M3 and Qwen3-Embedding on curator-reviewed passage labels.

Corpus JSONL rows: {"id":"book-a:p12","text":"..."}
Query JSONL rows: {"query":"...","relevant":["book-a:p12"]}
Run inside the app image after the model-init job, with the two input files mounted read-only.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import statistics
import time
from urllib.request import Request, urlopen


def records(path: str) -> list[dict]:
    with open(path, encoding="utf-8") as source:
        rows = [json.loads(line) for line in source if line.strip()]
    if not rows:
        raise ValueError(f"No rows in {path}")
    return rows


def embed(model: str, texts: list[str], endpoint: str) -> tuple[list[list[float]], float]:
    started = time.perf_counter()
    body = json.dumps({"model": model, "input": texts, "truncate": True}, ensure_ascii=False).encode()
    request = Request(endpoint.rstrip("/") + "/api/embed", body, {"Content-Type": "application/json"})
    with urlopen(request, timeout=600) as response:
        vectors = json.loads(response.read()).get("embeddings")
    if not isinstance(vectors, list) or len(vectors) != len(texts):
        raise RuntimeError(f"Invalid embedding response from {model}")
    dimension = len(vectors[0])
    if dimension < 1 or any(len(vector) != dimension for vector in vectors):
        raise RuntimeError(f"Inconsistent embedding dimensions from {model}")
    return vectors, (time.perf_counter() - started) * 1000


def cosine(left: list[float], right: list[float]) -> float:
    numerator = sum(a * b for a, b in zip(left, right, strict=True))
    left_norm = math.sqrt(sum(value * value for value in left))
    right_norm = math.sqrt(sum(value * value for value in right))
    return numerator / (left_norm * right_norm) if left_norm and right_norm else -1.0


def percentile(values: list[float], percent: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    return ordered[round((len(ordered) - 1) * percent)]


def evaluate(model: str, corpus: list[dict], queries: list[dict], endpoint: str, top_k: int) -> dict:
    corpus_vectors, corpus_ms = embed(model, [row["text"] for row in corpus], endpoint)
    query_vectors, query_embed_ms = [], []
    for query in queries:
        vector, elapsed = embed(model, [query["query"]], endpoint)
        query_vectors.append(vector[0])
        query_embed_ms.append(elapsed)
    doc_ids = [row["id"] for row in corpus]
    recalls, reciprocal_rank, search_ms = [], [], []
    for vector, query in zip(query_vectors, queries, strict=True):
        started = time.perf_counter()
        ranking = sorted(range(len(corpus)), key=lambda i: cosine(vector, corpus_vectors[i]), reverse=True)
        search_ms.append((time.perf_counter() - started) * 1000)
        relevant = set(query["relevant"])
        if not relevant or not relevant.issubset(set(doc_ids)):
            raise ValueError("Each query needs relevant IDs present in the corpus")
        ranked_ids = [doc_ids[index] for index in ranking]
        recalls.append(bool(set(ranked_ids[:top_k]) & relevant))
        reciprocal_rank.append(next((1 / rank for rank, ident in enumerate(ranked_ids, 1) if ident in relevant), 0))
    return {
        "model": model,
        "dimensions": len(corpus_vectors[0]),
        "corpus_count": len(corpus),
        "query_count": len(queries),
        f"recall@{top_k}": round(sum(recalls) / len(recalls), 4),
        "mrr": round(sum(reciprocal_rank) / len(reciprocal_rank), 4),
        "corpus_embed_ms": round(corpus_ms, 2),
        "query_embed_p50_ms": round(percentile(query_embed_ms, .5), 2),
        "query_embed_p95_ms": round(percentile(query_embed_ms, .95), 2),
        "exact_search_p50_ms": round(statistics.median(search_ms), 2),
        "exact_search_p95_ms": round(percentile(search_ms, .95), 2),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", required=True)
    parser.add_argument("--queries", required=True)
    parser.add_argument("--models", nargs="+", default=["bge-m3", "qwen3-embedding:0.6b"])
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--ollama", default=os.getenv("EMBEDDING_BASE_URL", "http://ollama:11434"))
    args = parser.parse_args()
    corpus, queries = records(args.corpus), records(args.queries)
    if any(not row.get("id") or not row.get("text") for row in corpus):
        raise ValueError("Corpus rows require id and text")
    if any(not row.get("query") or not isinstance(row.get("relevant"), list) for row in queries):
        raise ValueError("Query rows require query and a relevant ID list")
    print(json.dumps([evaluate(model, corpus, queries, args.ollama, args.top_k) for model in args.models], indent=2))


if __name__ == "__main__":
    main()
