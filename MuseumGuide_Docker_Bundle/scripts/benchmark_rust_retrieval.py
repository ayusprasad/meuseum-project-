"""Compare the async Rust retrieval endpoint with the Python pgvector path.

The script measures retrieval only. Supply the same query vector and approved
document hashes to both implementations; model inference is reported separately.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path.cwd()))

from backend.app.rag.folders import _rust_search  # noqa: E402
from backend.app.store import pgvector  # noqa: E402


def percentile(values: list[float], fraction: float) -> float:
    ordered = sorted(values)
    return ordered[max(0, math.ceil(fraction * len(ordered)) - 1)]


def measure(call, warmups: int, repetitions: int) -> tuple[list[float], int]:
    count = 0
    for _ in range(warmups):
        count = len(call())
    samples = []
    for _ in range(repetitions):
        started = time.perf_counter()
        rows = call()
        samples.append((time.perf_counter() - started) * 1000)
        count = len(rows)
    return samples, count


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--folder-id', required=True)
    parser.add_argument('--folder-name', required=True)
    parser.add_argument('--approved-json', type=Path, required=True,
                        help='JSON object mapping approved document IDs to SHA-256 hashes')
    parser.add_argument('--question', required=True)
    parser.add_argument('--query-vector-json',
                        help='Use a fixed, precomputed vector instead of calling Ollama')
    parser.add_argument('--rust-url', default=None)
    parser.add_argument('--warmups', type=int, default=5)
    parser.add_argument('--repetitions', type=int, default=50)
    args = parser.parse_args()
    if args.warmups < 0 or not 1 <= args.repetitions <= 10000:
        parser.error('warmups must be non-negative and repetitions must be between 1 and 10000')

    approved = json.loads(args.approved_json.read_text(encoding='utf-8'))
    if not isinstance(approved, dict) or not approved:
        parser.error('approved-json must contain a non-empty document ID to SHA-256 object')
    if args.query_vector_json:
        query_vector = json.loads(args.query_vector_json)
        embedding_ms = None
        embed_model = os.getenv('EMBEDDING_MODEL', 'bge-m3')
    else:
        from backend.app.rag.local_models import OllamaEmbedder

        model = OllamaEmbedder()
        started = time.perf_counter()
        query_vector = model.encode([args.question], normalize_embeddings=True)[0]
        embedding_ms = (time.perf_counter() - started) * 1000
        embed_model = model.model_name
    if not isinstance(query_vector, list) or len(query_vector) != pgvector.DIMENSIONS:
        parser.error(f'query vector must have exactly {pgvector.DIMENSIONS} dimensions')

    rust_url = (args.rust_url or __import__('os').getenv('RUST_RETRIEVAL_URL', '')).rstrip('/')
    if not rust_url:
        parser.error('set RUST_RETRIEVAL_URL or pass --rust-url')
    def python_search():
        return pgvector.search(args.folder_id, args.folder_name, approved, args.question,
                               query_vector, embed_model=embed_model)

    def rust_search():
        return _rust_search(rust_url, args.folder_id, args.folder_name, approved,
                            args.question, query_vector, embed_model)

    python_samples, python_count = measure(python_search, args.warmups, args.repetitions)
    rust_samples, rust_count = measure(rust_search, args.warmups, args.repetitions)
    python_keys = {(row.doc_id, row.page, row.chunk_index) for row in python_search()}
    rust_keys = {(row.doc_id, row.page, row.chunk_index) for row in rust_search()}
    denominator = max(1, min(len(python_keys), len(rust_keys)))
    report = {
        'scope': {'folder_id': args.folder_id, 'approved_documents': len(approved)},
        'query_embedding_ms': embedding_ms,
        'warmups': args.warmups,
        'repetitions': args.repetitions,
        'result_counts': {'python': python_count, 'rust': rust_count},
        'top_k_overlap_fraction': len(python_keys & rust_keys) / denominator,
        'round_trip_ms': {
            'python': {'p50': statistics.median(python_samples), 'p95': percentile(python_samples, .95)},
            'rust': {'p50': statistics.median(rust_samples), 'p95': percentile(rust_samples, .95)},
        },
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
