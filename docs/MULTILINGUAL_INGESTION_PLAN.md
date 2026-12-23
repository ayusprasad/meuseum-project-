# Multilingual collection ingestion plan

See [implementation status](IMPLEMENTATION_STATUS.md) for completed work, verification and remaining acceptance items.

## Keep
- The existing FastAPI authentication and folder APIs, streamed chat contract, SQLite publication state, PostgreSQL pgvector, local Ollama, and Python page-streaming parser.
- Existing collection IDs and indexed documents. New work will use additive, versioned schema changes and preserve all volumes.

## Change
- Add a polling watcher on configurable DOCS_DIR with stable-copy checks, hash deduplication, changed-file replacement, safe deletion, progress, retries, and resumable page jobs.
- Expand extraction to PDF, Office, CSV, text, Markdown, and image books. Add multilingual OCR, photo preparation, confidence, quality warnings, and language-aware page/section chunks.
- Upgrade retrieval to multilingual embeddings, language-capable keyword search, reranking, follow-up rewriting, language verification, and persistent source-linked graph data.
- Add a Rust async search service and preserve the current implementation for measured comparison and fallback.

## Add
- Typed job/status/cancel/health APIs and a folder/document status view.
- Reproducible multilingual OCR/RAG and latency/concurrency evaluation.
- A full Docker Compose build for the user’s docker-share bundle with persistent state, health checks, model setup, and the host documents mount.

## Phases
1. Inventory both current code and docker-share deployment, record hardware and source fixtures, and capture safe copies of deployment configuration.
2. Implement watched, resumable, format-aware ingestion and OCR diagnostics.
3. Add the multilingual index and retrieval, then language-aware grounded answers and source-linked graph.
4. Add Rust query serving, API/UI job controls, caching, priorities, and deployment wiring.
5. Run per-phase tests, multilingual OCR/RAG metrics, file-change/restart cases, a 600+ page scanned-book run, and concurrency/load measurements. Report measured results and any unavailable evidence.

## Hardware observed
- Intel Core i7-12700, 12 cores/20 threads, 32 GB RAM, 16 GB Docker memory, and about 695 GB free on C:.
- Intel UHD 770 integrated graphics. No NVIDIA GPU or CUDA runtime was found.
