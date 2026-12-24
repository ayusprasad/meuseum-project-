# Offline acceptance report

The source snapshot contains 202 published objects and two retired rows. It includes the three approved documents, the two rejected reviews, 516 logged questions, 3,608 source links, 210 scans, 386 conversations, 108 audit rows, one feedback row and two staff roles. Usernames are manager and curator. Initial passwords and analytics salts are new for every install. The image does not contain the disposable tests' changes.

## AMD64 build and run

The test used Docker Desktop on Windows, Linux x86-64 containers, Docker Engine 29.10.2 and Compose v5.8.1. The author removed all museum_packtest containers and volumes and custom packaging image tags. Buildx rebuilt each production image with --no-cache. The exact local source image and upstream base images used by the live deployment were retained. The three new image tags were removed again, then loaded from museum-guide.tar. Image IDs matched the build. The archive manifest included all five tags. A scan of the application and seed inputs found no matching source passwords, salts, token values or password hashes.

The clean test used docker compose up -d --pull never --wait with the supplied assets and unused host ports 18080, 18767 and 18766. Both databases became healthy before migration. The init jobs reported schema v10, restored SQLite and MySQL, the expected Gemma manifest, 79 verified ML files and 5,296 restored pgvector chunks. All five init jobs exited 0. All seven long-running services became healthy in 147 seconds after image loading. The second run recreated containers with the same volumes in 51 seconds. All model and seed steps reported cached state. The test compared the database counts and model timestamps across the restart, including the newly written data.

The updated Windows launcher also completed a fresh load and startup in 166 seconds. A follow-up read-only integrity pass verified each of the 202 document hashes, all 2,547 active text chunks and 4,407 active document vectors, the graph, local model presence, MySQL schema version and seed counts. Source session and recovery tables were empty. The shell launcher was exercised through a POSIX shell on Windows. It reloaded the same images, skipped seeding and model downloads, and returned a warm application with 202 records. Both scripts used the same Compose file sent to recipients.

## Functional checks

The request log covers all 67 route declarations. See route-results.txt for the observed status codes. The existing manager blocks bootstrap, and tracing is disabled. Those endpoints returned 403 and 404 as expected. Negative cases also covered unrecognized codes, nonexistent uploads, anonymous management access and unauthorized worker calls.

- Real APIs exercised guest, curator and manager access, password reset, session changes, dashboard, CSV, live scan feed, read-only dashboard queries, tasks, review, reports and screenshots, upload variants, legacy PDF download and unpublish, notifications, knowledge rescan, voice, visitor web and authenticated worker requests.
- A new test PDF was uploaded, approved, indexed and queried. The corrective_rag_local path used one model call and cited the first page when explaining the glass prism's use in demonstrating refraction. Feedback and question review writes succeeded.
- Server Whisper tiny.en transcribed the synthetic question “Who made this sculpture?” and OCR returned “Museum Guide gallery” from the test page.
- Edge browser checks covered responsive layouts, gallery, search, bookmarks, sign-in, dark mode, camera fallback, simulated camera frames, QR printing, answers and sources. The original screenshot opened DOC-706579267322. Separate staff UI navigation tests used role fixtures. Live staff requests were also tested. QR integration tests exercised 14 input formats, live document approval and update, stable identifiers, bulk inserts, ambiguity and deletion.
- The upstream Gemma manifest matched the exported SHA-256 digest. The online model sources were checked against upstream revisions and hashes for the 42 Hugging Face snapshot files and downloaded spaCy, OCR and VAD assets. A separate Docker download probe verified the reranker and was stopped during the embedding download. Full online installation, Docker Hub publication, physical phone hardware, Linux host and macOS hosts were not tested. The complete archive-based install was verified locally.

## Sizes

| Image | AMD64 bytes | ARM64 bytes |
| --- | ---: | ---: |
| museum-share-app:1 | 3,275,103,634 | 2,884,031,505 |
| mysql:8.4.7 | 1,070,491,244 | 1,068,168,498 |
| pgvector/pgvector:1.0.0-pg16-trixie | 679,380,424 | 704,364,481 |
| museum-share-ollama:1 | 675,820,000 | 663,503,925 |
| museum-share-frontend:1 | 100,669,207 | 97,593,485 |

Docker's local size accounting differs from the compressed layer sizes in the export. The transfer files are 1,445,600,256 bytes for museum-guide.tar, 1,318,307,840 bytes for museum-guide-arm64.tar, 4,587,202,560 bytes for assets/gemma4.tar and 1,068,625,920 bytes for assets/ml.tar. Both architectures reuse the identical offline model files.

## ARM64 build

The installed source image is AMD64 only. A separate Buildx build reinstalled the same 115 pinned production dependencies using verified ARM64 and architecture-independent wheels on Python 3.12.9. The ARM64 package passed pip check. Native Caddy, Ollama, MySQL and pgvector builds use the same upstream release versions. Each archive has five release tags. The digest check covered 57 AMD64 content blobs and 58 ARM64 content blobs and validated architecture, config, tags and layer references.

An initial test under emulation hit the original 90-second network timeout during Gemma cold start. The ARM64 startup probe now allows ten minutes for loading. The change is confined to the warm-up call and retains the original model parameters and interactive request deadlines.

The ARM64 validation host is Docker Desktop on Windows x86-64 using QEMU. The test imported the ARM64 image content under temporary ARM64-specific tags to preserve existing running database tags. The five loaded image IDs matched the original ARM64 build. Physical Apple Silicon hardware was unavailable.

The clean ARM64 run used the shared Compose file with only platform and temporary image tag overrides, isolated volumes and ports 18081, 18769 and 18768. It reached all seven healthy services in 558 seconds after image loading under emulation. All five setup jobs exited successfully. The offline import verified the Gemma manifest and 79 ML files and restored 5,296 pgvector chunks. The cold model probe took 143 seconds. The API reported 202 objects, a warm LLM and zero knowledge errors.

The ARM64 integrity check confirmed every source document hash, SQLite integrity, MySQL roles, migrations and history, empty source sessions, local models, graph, 2,547 active text chunks and 4,407 active vectors. The visitor health endpoint and artifact page returned HTTP 200. Edge tests passed for mobile navigation, dark mode, camera denial and fallback, original screenshot upload, QR download and print layout, and simulated live scanning of NDL-1287331 to DOC-706579267322. The full route suite, interactive RAG test and restart timings above apply to AMD64. The temporary test projects were removed. The original deployment remained separate and passed its final health check.
