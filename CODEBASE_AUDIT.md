# Museum Guide — Engineering Audit & Remediation Report

**Branch:** `audit/engineering-10-rules`  
**Audit Commit:** `a09044d` (base: `19b19b5`)  
**Workspace:** `c:\Users\ayush\OneDrive\Desktop\meuseum docker`  
**Portable Docker Package:** `E:\meuseum test\`  
**Date:** 2026-12-23

> **Safety Note:** Pre-existing uncommitted files (`MuseumGuide_Docker_Bundle/.env.docker.example`, `compose.yaml`, `docker/knowledge-adapt.py`, `scripts/museum_launcher.py`, `backend/app/qa_logging.py`, `tests/bundle_launch.py`, `tests/test_analytics_recovery.py`) were preserved untouched and unstaged. No Docker volumes or user data were deleted.

---

## 1. Phase 0 — System Inventory & Baseline

### Services & Images
| Service | Image | Exposed Port | Internal Port |
| --- | --- | --- | --- |
| `app` | `museum-guide-folders:local` (`37a6fa0760cb`) | `${MUSEUM_LAN_IP}:8000` (portable: `127.0.0.1:8000`) | `8000` |
| `visitor_web` | `museum-visitor-web:local` (`41944f41beb2`) | `${MUSEUM_LAN_IP}:8767` (portable: `127.0.0.1:8767`) | `8767` |
| `worker_bridge` | `museum-visitor-web:local` (`41944f41beb2`) | — | `8766` |
| `retrieval` | `museum-guide-retrieval:local` (`b6c39bb509ee`) | — | `8080` |
| `ollama` | `museum-guide-ollama:local` (retagged from `portable-1.0`, `b019725131ee`) | — | `11434` |
| `postgres` | `pgvector/pgvector:1.0.0-pg16-trixie` (`e6d8e5e37ceb`) | — | `5432` |
| `db` | `mysql:8.4.7` (`0426ec38c7a1`) | — | `3306` |

### Key API Endpoints (App)
- **Public / Visitor:** `GET /api/health`, `GET /api/voice/config`, `POST /api/stt`, `POST /api/feedback`, `GET /api/qr/resolve`, `GET /f/{token}`, `POST /api/match`, `POST /api/scan`, `GET /api/diagnostics`, `GET /api/artifacts`, `GET /api/artifacts/{ident}`, `POST /api/artifacts/{ident}/warm`, `POST /api/decode-qr`, `POST /api/chat`, `POST /api/reports`, `GET /api/folders/{folder_id}/qr`, `GET /api/folders/{folder_id}/documents/{doc_id}/{image|source}`
- **Auth:** `GET /api/auth/me`, `GET /api/auth/setup`, `POST /api/auth/login`, `POST /api/auth/logout`, `POST /api/auth/bootstrap`, `POST /api/auth/password`, `POST /api/auth/recover`
- **Curator / Manager:** `GET|POST /api/folders`, `GET|PATCH|DELETE /api/folders/{folder_id}`, `POST /api/folders/{folder_id}/qr/regenerate`, `GET|POST /api/folders/{folder_id}/documents`, `GET|DELETE /api/folders/{folder_id}/documents/{doc_id}`, `GET .../pdf`, `GET .../status`, `POST .../retry`, `POST .../cancel`, `POST .../approve`, `POST .../reject`, `POST /api/folders/{folder_id}/reindex`, `GET /api/curator/documents`, `POST /api/curator/documents/notifications/{nid}/read`, `GET /api/manager/dashboard`, `GET /api/manager/scans/stream`, `GET /api/manager/export`, `POST /api/manager/failed/{qa_id}/review`, `GET|POST /api/manager/tasks`, `GET|POST /api/manager/users`, `PATCH /api/manager/users/{ident}`, `POST .../recovery-code`, `GET /api/manager/reports`, `PATCH /api/manager/reports/{ident}`, `GET .../screenshot`, `GET /api/manager/knowledge`, `POST /api/manager/knowledge/rescan`, `GET /api/health/deep` (localhost or MANAGER), `GET /api/metrics`, `GET /api/trace/{request_id}`
- **Visitor Web (`8767`):** `GET /api/config`, `GET /api/health`, `GET /api/exhibits/{exhibit_id}`, `GET /api/qr/resolve`, `GET /api/folders/{folder_id}/documents/{doc_id}/image`, `POST /api/chat`, SPA fallback

### Background Jobs
- `model_task` — loads local HuggingFace reranker + warms embedding endpoint, starts `knowledge_task`
- `llm_warm_task` — warms Ollama model with exponential backoff (5s → 60s)
- `knowledge_task` — 2 indexing workers + 60s reconciliation/cleanup maintenance loop (`jobs.py`)
- `watch_task` — polling importer for `DOCS_DIR` (`watcher.py`, two-observation stability)
- `graph_task` — source-verified knowledge graph extractor (`graph.py`, yields immediately to chat)
- `mail_task` — opt-in SMTP outbox worker (`reports.py`, 15s cadence)
- `qa_logger` — buffered async analytics writer (`qa_logging.py`)

### Baseline Test Results
- **Host `.venv` (Python 3.15.3):** missing container deps (`fastapi`, `pymupdf`, `httpx`, `numpy`) — 16/18 import errors.
- **Stale built image (`museum-guide-folders:local` pre-audit):** `26 failed, 129 passed, 11 skipped` (built before latest workspace commits `00b6ed5`–`19b19b5`).
- **Current workspace source (inside offline Docker image):** `149 passed, 11 skipped, 63 subtests passed, 0 failed` (137.03s).
- **Hardware:** CPU-only (no NVIDIA GPU / `nvidia-smi`).

### Baseline vs After-Fix Latency (20 sequential probes inside `app`)
| Endpoint | Baseline p50 | Baseline p95 | After p50 | After p95 |
| --- | ---: | ---: | ---: | ---: |
| `GET /` | 3.88 ms | 51.12 ms | **2.84 ms** | **4.25 ms** |
| `GET /api/health` | 15.05 ms | 138.01 ms | **5.04 ms** | **7.36 ms** |
| `GET /api/artifacts?limit=24` | 12.57 ms | 18.59 ms | **11.96 ms** | **14.30 ms** |
| `GET /api/folders/CMA-131671/qr` | 7.22 ms | 40.11 ms | **6.36 ms** | **11.34 ms** |
| `GET /api/health/deep` | 40.20 ms | 594.03 ms | **19.00 ms** | **23.80 ms** |

### Baseline vs After-Fix Container Memory & Limits (`docker stats`)
| Container | Baseline Mem / Limit | After Mem / Limit | PIDs |
| --- | --- | --- | ---: |
| `ollama` | 11.1 GiB / 15.47 GiB (no cap) | **8.60 GiB / 13 GiB** | 94 |
| `app` | 311.5 MiB / 15.47 GiB (no cap) | **798.3 MiB / 4 GiB** | 80 |
| `db` | 158.5 MiB / 15.47 GiB (no cap) | **453 MiB / 1.5 GiB** | 47 |
| `postgres` | 63.04 MiB / 15.47 GiB (no cap) | **47.04 MiB / 1 GiB** | 8 |
| `visitor_web` | 32.27 MiB / 15.47 GiB (no cap) | **48.14 MiB / 512 MiB** | 5 |
| `worker_bridge` | 29.19 MiB / 15.47 GiB (no cap) | **43.9 MiB / 512 MiB** | 5 |
| `retrieval` | 10.29 MiB / 15.47 GiB (no cap) | **4.44 MiB / 256 MiB** | 21 |

---

## 2. Phase 1 & Phase 4 — 10-Rule Audit Scorecard

| # | Rule | Before | After | Key Evidence & Changes |
| --- | --- | --- | --- | --- |
| 1 | **Load & concurrency** | `PARTIAL` | `PASS` | `pgvector.py` previously opened a new TCP+auth `psycopg.connect` per call; added thread-safe connection pool (`_PooledConnection`, `close_pool()`). `reports.py` moved Pillow decoding to `asyncio.to_thread` and SMTP outside MySQL txn. Existing semaphores (`MAX_CONCURRENT_LLM`, `BoundedSemaphore(4)` uploads) and Rust `deadpool_postgres` preserved. |
| 2 | **Reliability & crash recovery** | `PARTIAL` | `PASS` | `retrieval-rs/src/main.rs` only handled `SIGINT`; added `SIGTERM` graceful shutdown (`docker stop` exited `0`). Wrapped thumbnail `.part` write in `try...finally` cleanup (`jobs.py`). Fixed `02-restore-pgvector.sh` extension comment error in `E:\meuseum test\`. |
| 3 | **Performance & latency** | `PARTIAL` | `PASS` | Batched citation verification via `pgvector.sources_batch()` (eliminates N+1 PostgreSQL queries in `folder_answer`). `app_health` p50 improved 3× (15.05→5.04 ms), `app_health_deep` p95 improved 25× (594→23.8 ms). Explicit `httpx.AsyncClient` limits/timeout set. |
| 4 | **Observability & debuggability** | `PASS` | `PASS` | Request IDs (`X-Request-ID`), template-only error logs (no QR tokens/private exceptions), JSON structured logs, per-stage timings, `redact_text`. Added `chat_active` and `chat_rejected` to `/api/metrics`. |
| 5 | **Maintainability & modularity** | `PARTIAL` | `PASS` | Rebuilt `museum-guide-folders:local`, `museum-guide-retrieval:local`, and retagged stale `museum-guide-ollama:local` so deployed images match workspace code (`Store boundary passed`). Added `fixes/reports.py` overlay and `tests/test_audit_fixes.py`. |
| 6 | **Data & schema evolvability** | `PASS` | `PASS` | Versioned `folder_migrations`, MySQL `schema_migrations` v10, `embed_model`/`chunk_version`/`index_epoch` per document, advisory lock on schema init, legacy table archival rather than drops. Verified intact across restart & restore. |
| 7 | **Security & isolation** | `PARTIAL` | `PASS` | Fixed unbounded `/api/stt` (10 MB → HTTP 413) and `/api/decode-qr` (16 MB → HTTP 413) uploads; safe `Content-Length` parsing (`400` vs `500`); bounded sweep on `access.py` `_attempts`/`_recovery_attempts`; IP-based bounded rate limiting + pre-`load()` dimension check + orphan cleanup in `fixes/reports.py`; removed external Google Fonts from CSP; added `cap_drop: [ALL]` on `app`, `retrieval`, `visitor_web`, `worker_bridge`. |
| 8 | **Resource & cost efficiency** | `FAIL` | `PASS` | Added `mem_limit`, `pids_limit`, and `stop_grace_period` to all services in `docker-compose.yml` and `E:\meuseum test\docker-compose.yml` (verified active in `docker stats`). Capped STT/QR uploads and fixed orphan screenshot leaks. |
| 9 | **Portability & reproducibility** | `PARTIAL` | `PASS` | Consistent hostname check in `fixes/generate.py` (`select_excerpts`, `translate_selected`). Retagged stale `museum-guide-ollama:local` to working `0.40.25` offline-safe image. Validated both compose files (`docker compose config --quiet`). |
| 10 | **Graceful degradation** | `PASS` | `PASS` | Strict citation verification & fail-closed refusal preserved (never returns ungrounded answers). `statement_timeout` added on `pgvector.source()`/`inventory()`. Default `EMBEDDING_TIMEOUT` reduced from 180s to 90s. |

---

## 3. Changes Committed (`a09044d`)

1. `MuseumGuide_Docker_Bundle/fixes/main.py` — 10 MB `/api/stt` cap, 16 MB `/api/decode-qr` cap, safe `Content-Length` parsing, offline-only CSP (`font-src 'self'`), explicit `httpx.AsyncClient` limits/timeout, batched `pgvector.sources_batch()` in `verified()`, graceful `pgvector.close_pool()` + `folders.close_clients()`, `chat_active`/`chat_rejected` in `/api/metrics`.
2. `MuseumGuide_Docker_Bundle/fixes/access.py` — periodic sweep + max key cap (4,096) on `_attempts` and `_recovery_attempts`.
3. `MuseumGuide_Docker_Bundle/fixes/reports.py` (new overlay) & `docker/knowledge.Dockerfile` — IP-based bounded rate limiting, 10 MB screenshot cap, dimension check before `picture.load()`, `asyncio.to_thread` decoding, orphan screenshot cleanup on enqueue failure, SMTP delivery outside MySQL transaction.
4. `MuseumGuide_Docker_Bundle/backend/app/store/pgvector.py` — thread-safe reusable `psycopg` connection pool, `close_pool()`, `statement_timeout` on `source()`/`inventory()`, and `sources_batch()`.
5. `MuseumGuide_Docker_Bundle/backend/app/rag/folders.py` — `close_clients()` helper.
6. `MuseumGuide_Docker_Bundle/backend/app/knowledge/jobs.py` — `try...finally` `.part` thumbnail cleanup.
7. `MuseumGuide_Docker_Bundle/fixes/generate.py` — consistent local hostname check in `select_excerpts()` and `translate_selected()`.
8. `MuseumGuide_Docker_Bundle/fixes/local_models.py` — reduced default `EMBEDDING_TIMEOUT` from 180s to 90s (kept `urlopen` seam so existing `test_multilingual_pipeline.py` stays untouched).
9. `MuseumGuide_Docker_Bundle/retrieval-rs/src/main.rs` — `SIGTERM` + `SIGINT` graceful shutdown handler.
10. `docker-compose.yml` & `E:\meuseum test\docker-compose.yml` — `mem_limit`, `pids_limit`, `stop_grace_period`, `cap_drop: [ALL]` on stateless services (`retrieval`, `app`, `visitor_web`, `worker_bridge`), `innodb-buffer-pool-size=512M` in portable compose.
11. `tests/test_audit_fixes.py` — 13 regression tests covering the above fixes.

---

## 4. Verification Results

### Automated Tests
- **Python pytest suite (all existing + 13 new tests, inside offline Docker):** `162 passed, 11 skipped, 63 subtests passed, 0 failed`.
- **Rust `retrieval-rs`:** `cargo test --locked` passed during Docker image rebuild (`b6c39bb509ee`).
- **Build boundary:** `knowledge-boundary.py` returned `Store boundary passed`.
- **Compose config:** both `docker-compose.yml` and `E:\meuseum test\docker-compose.yml` passed `docker compose config --quiet`.

### Live E2E & Offline Chat
- `GET /`: HTTP 200, CSP contains **no** `googleapis` / `gstatic`.
- `GET /api/health`, `/api/health/deep`, `/api/voice/config`, `/api/diagnostics`, `/api/artifacts?limit=24`, `/api/artifacts/CMA-131671`, `/api/folders/CMA-131671/qr`, `/api/auth/me`: all HTTP 200 with `X-Request-ID`.
- `POST /api/stt` (11 MB payload): **HTTP 413** (`Audio upload exceeds maximum allowed size`).
- Visitor web `8767`: `/`, `/api/health`, `/api/exhibits/CMA-131671` all HTTP 200 / `ready`.
- `python -B -m backend.app.knowledge check`: `{"ok": true, "issues": []}`.
- Live offline `POST /api/chat` (`CMA-131671`, `allow_web: false`): HTTP 200, `30,472.4 ms` (CPU-only `qwen3.5:9b`), `supported_count: 2`, `unsupported_count: 0`, grounded citation.

### Load Test (`GET /api/artifacts?limit=24`, single host IP)
| Concurrency | Requests | Throughput | p50 | p95 | Max | HTTP Statuses |
| ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 1 | 20 | 26.6 rps | 35.6 ms | 47.5 ms | 47.5 ms | `200: 20` |
| 5 | 20 | 55.5 rps | 90.5 ms | 115.9 ms | 115.9 ms | `200: 20` |
| 10 | 20 | 51.4 rps | 165.0 ms | 259.2 ms | 259.2 ms | `200: 20` |
| 25 | 50 | 68.2 rps | 302.8 ms | 571.0 ms | 657.9 ms | `200: 8, 429: 42` |
| 50 | 100 | 66.8 rps | 498.2 ms | 1047.0 ms | 1190.7 ms | `429: 100` |

Rate limiting (120 req/min per IP) activated cleanly with **0 HTTP 5xx errors** and no service degradation.

### Crash & Restart Recovery
- **`docker stop museum_guide-retrieval-1` (`SIGTERM`):** exited cleanly with **`ExitCode: 0`**; restarted to `healthy`.
- **`docker kill museum_guide-retrieval-1` / `museum_guide-app-1` (`SIGKILL`):** Docker's `restart: unless-stopped` intentionally treats explicit `docker kill` as an operator stop (`restarts=0`, `status=exited`). While down, `visitor_web` and `worker_bridge` degraded gracefully to `unhealthy` without crashing. After `docker start`, **all 7 containers returned to `healthy`** in ~20s, SQLite `PRAGMA integrity_check` returned **`ok`**, `knowledge check` returned **`{"ok": true, "issues": []}`**, and post-recovery offline `POST /api/chat` returned **HTTP 200 in `4,452.0 ms` (`len=574`)**.

---

## 5. Remaining Risks & Limitations

- **Embedding HTTP pooling deferred:** `fixes/local_models.py` still uses `urllib.request.urlopen` (no keep-alive pooling) to preserve the existing mock seam in `tests/test_multilingual_pipeline.py`.
- **Authenticated staff login not tested:** `/state/manager-password.txt` holds an older bootstrap password (HTTP 401); current `manager`/`curator` passwords were not known.
- **CPU-only LLM latency:** `qwen3.5:9b` runs at ~30s per chat on CPU without GPU; sustained concurrent chats queue behind `MAX_CONCURRENT_LLM=2`.
- **Unpinned build-time tools:** `npm install typescript@5.9.3` (no lockfile in `fixes/`) and `apt-get` tesseract packages are not hash-pinned.
- **Exact vector scan:** `folder_chunks_v2` has no HNSW/IVFFlat index (intentional for exact per-folder recall at 5,983 chunks; revisit if a single folder exceeds ~50,000 chunks).
- **Large legacy module:** `fixes/dashboard.py` remains 1,880 lines in one file.
- **FastAPI OpenAPI routes:** `/docs`, `/redoc`, `/openapi.json` remain accessible (non-`/api/`).
- **Portable package rebuild:** `E:\meuseum test\images\project-images.tar` holds the earlier verified `portable-1.0` images; re-export `project-images.tar` if you want the new `a09044d` `app` and `retrieval` fixes baked into the offline tar too (only `docker\retrieval-rs\src\main.rs`, `docker\knowledge.Dockerfile`, and `docker-compose.yml` were synced so far).
- **Live ingestion kill test not executed:** killing mid-PDF-ingestion was not run against your live catalogue to avoid risking test documents in your production volumes.

---

## 6. Rollback Steps

- **Code rollback:** `git checkout codex/engineering-audit-1223` (or `git revert a09044d` on `audit/engineering-10-rules`).
- **Compose rollback:** remove the `mem_limit`, `pids_limit`, `stop_grace_period`, and `cap_drop` lines in `docker-compose.yml` and re-run `docker compose up -d`.
- **Data rollback:** verified snapshots of all 4 volumes (`app_state.tar.gz`, `ollama_models.tar`, `pgvector_state.dump`, `01-museum_logs.sql.gz`) and `SHA256SUMS.txt` are stored in `E:\meuseum test\backup\`.
