# Museum QR Guide — current build and operation guide

Updated 3 December 2026. This guide describes the current Cloudflare mobile frontend and the existing local RAG backend. Older Streamlit cloud code, E5 exports and Expo-native camera screens are legacy/separate paths. The deployed visitor flow is a mobile web app; it does not require an installed Android APK.

## Visitor flow

A visitor scans a printed exhibit QR with the phone camera. The QR opens a stable Worker URL such as `https://meuseum-project.ayush210prasad.workers.dev/e/CMA-101358`. The page shows that exhibit's catalogue information and accepts questions. The Worker validates requests, applies a rate limit and Turnstile when configured, then proxies the exhibit ID and question to the local PC via HTTPS Quick Tunnel. The local system answers only from the selected exhibit's passages and cites PDF pages; otherwise it refuses.

```mermaid
flowchart TD
    A[Phone camera scans QR] --> B[Cloudflare Worker mobile web app]
    B --> C[Exhibit page and public catalogue record]
    B --> D[Same-origin chat request]
    D --> E[Origin and input validation]
    E --> F[Turnstile verification and per-IP rate limit]
    F --> G[HTTPS Quick Tunnel]
    G --> H[FastAPI on PC: 127.0.0.1:8766]
    H --> I[BGE embeds the visitor question: 384D]
    I --> J[PostgreSQL pgvector query scoped to exhibit ID]
    J --> K[Local Qwen judges retrieved passages]
    K -->|No relevant evidence| L[Rewrite query and retry once]
    L --> J
    K -->|Relevant cited passages| M[Local Qwen generates answer]
    M --> N[Local Qwen checks support and completeness]
    N -->|Pass| O[Answer with PDF page citations]
    N -->|Fail or no evidence| P[Refusal]
    O --> B
    P --> B
```

The Worker does not run the LLM and does not send visitor questions to a cloud LLM or web search. PostgreSQL, Ollama and FastAPI remain loopback-only. The authentication token is a Worker secret, never sent to a visitor's browser. The tunnel address is temporary; a Quick Tunnel restart changes the Worker secret `MUSEUM_RAG_URL` but does not change any QR code.

## Components that implement the current flow

| Layer | Implementation |
| --- | --- |
| Mobile web frontend | Expo web build in `app/mobile`; routes `/e/<EXHIBIT_ID>`, same-origin API client, exhibit display, question form, Turnstile and PDF page citations. |
| Public edge/API proxy | `app/mobile/worker/index.ts`; serves static assets, validates exhibit IDs and questions, enforces origin checks and rate limiting, verifies Turnstile, authenticates the backend call, and fails closed. |
| PC API | `rag_api.py`, FastAPI on `127.0.0.1:8766`; token authentication, request size checks, health checks for PostgreSQL, BGE metadata and Ollama; one active generation at a time. |
| Question embedding and retrieval | `streamlit_rag.py`, `bge_embeddings.py`; pinned BAAI/bge-small-en-v1.5 ONNX model (384D) embeds the visitor question, and exhibit-filtered cosine-distance retrieval uses PostgreSQL/pgvector. |
| Corrective RAG and answer checks | `streamlit_rag.py`; local Qwen relevance assessment, one query rewrite/retrieval retry when evidence is insufficient, JSON answer generation, then a verifier for support and completeness. |
| Local answer model | Ollama `qwen3.5:2b` at `127.0.0.1:11435`, 4,096-token context. |
| Vector store | PostgreSQL 18 database `museum_guide`; passages in `public.museum_passages`, current BGE vectors in `public.museum_bge_embeddings`, metadata in `public.museum_index_metadata` and `public.museum_bge_metadata`. |
| Public catalogue | 200 checked-in exhibit records; build script exports static JSON assets. Catalogue data does not replace the private vector retrieval for answers. |
| Temporary network link | Cloudflare Quick Tunnel from `http://127.0.0.1:8766`; its URL is a secret setting and rotates when restarted. |

Older Streamlit frontend files, legacy FastAPI modules, original ingestion scripts and the E5 index are not part of this Cloudflare-to-PC chat path. Do not mix E5 vectors with BGE question embeddings.

## Data and evaluation scope

The current PDF profile set contains 200 exhibits (Cleveland and Walters) and the live passage snapshot contains 2,370 English passages. Each vector stores 384 dimensions from the pinned BGE revision. The frozen question evaluation is separate from the live collection and must remain under `tests/eval` (or a sibling evaluation folder). Do not change PDFs, passage JSONL or vectors while tuning answer quality. Before any requested data/vector change, make and verify a PostgreSQL backup that includes both BGE tables; the older `database/museum_guide.backup` may not include them.

The Phase 1 evaluation found 17/27 answerable questions fully correct with page support (63%), 19/19 required refusals, 3 wrong/incomplete accepted answers, and 7 incorrect refusals. It found the current PostgreSQL service listening on `0.0.0.0:5432` and `[::]:5432`; run the loopback script below and verify before exposing the API through a tunnel. Phase 2 is in progress; do not treat the new verifier change as proven until the frozen 46-question evaluation is rerun against the restarted API.

## Local prerequisites and start

PostgreSQL, BGE model files, the 200-exhibit vector index, Ollama and local Qwen must already be installed. First, from an **elevated** PowerShell window, bind PostgreSQL to loopback:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File 'C:\Users\ayush\Desktop\museum project\scripts\Set-PostgresLoopback.ps1'
```

This creates and verifies a `postgresql.conf` backup, changes only `listen_addresses`, restarts PostgreSQL 18 and confirms only `127.0.0.1`/`::1` are listening. It restores the configuration if verification fails.

Then, from a regular PowerShell window, restart the API with current code and launch the demo tunnel:

```powershell
cd 'C:\Users\ayush\Desktop\museum project'
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\start_cloud_backend.ps1 -RestartApi -QuickTunnel
```

The launcher prompts for the database password without saving it; keep it in the prompt, not chat. It verifies the local model and BGE/PostgreSQL health and prints the temporary tunnel address. Leave this process and the PC awake.

## Cloudflare build and settings

The Cloudflare Workers Build production branch is `main`, root `/`; build command:

```text
npm install --prefix app/mobile --no-package-lock --no-audit --no-fund && npm run build:web --prefix app/mobile
```

Deploy command: `npx wrangler deploy`. Root config: `wrangler.jsonc`. The repository is connected to Cloudflare Worker `meuseum-project`; its stable visitor domain is `meuseum-project.ayush210prasad.workers.dev`.

In Worker Production → Settings → Variables and Secrets, configure:

- `MUSEUM_RAG_URL` (Secret): current Quick Tunnel HTTPS URL.
- `MUSEUM_RAG_TOKEN` (Secret): same Windows-protected token used by the local FastAPI API.
- `TURNSTILE_SITE_KEY` (Text): public sitekey for the Worker hostname.
- `TURNSTILE_SECRET_KEY` (Secret): matching private widget key.

The Worker uses a 15-requests-per-minute per-IP binding and validates Turnstile action `museum_chat` plus the exact hostname. If one Turnstile key is set without the other, chat fails closed. Never put secrets in GitHub, build variables, the web bundle, logs, chat or screenshots.

## Verification commands

From the repository root:

```powershell
npm install --prefix app/mobile --no-package-lock --no-audit --no-fund
npm run build:web --prefix app/mobile
npm run typecheck --prefix app/mobile
npm run test:worker --prefix app/mobile
```

`tests/eval/README.md` describes the frozen 46-question evaluation. Ask the owner to run any PostgreSQL password-prompting script. The local answer evaluation uses the same authenticated FastAPI service as the Worker. For true end-to-end verification, require all of: Worker `/api/health` ready, current Quick Tunnel reachable, supported local BGE/pgvector/Qwen query with a page citation, an unsupported query refused, and an exhibit-isolation check. Static HTML loading alone is not a successful RAG deployment.
