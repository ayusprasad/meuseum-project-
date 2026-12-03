# Museum QR Guide — Cloudflare mobile RAG

Visitors scan a QR code that opens `https://meuseum-project.ayush210prasad.workers.dev/e/<EXHIBIT_ID>`. The mobile web app shows the exhibit record and sends questions to a Cloudflare Worker. The Worker forwards requests through a temporary HTTPS Quick Tunnel to the museum PC, where the existing FastAPI pipeline uses BGE-small-en-v1.5, PostgreSQL/pgvector and local Ollama `qwen3.5:2b`. Only accepted answers with PDF page citations are displayed; otherwise the app refuses or reports that the service is unavailable.

## Current request path

1. The phone opens a stable exhibit-specific QR link on Cloudflare Workers.
2. The Worker serves the Expo web app and static catalogue record, limits chat requests, verifies Turnstile when its production keys are configured, and forwards only the exhibit ID and question.
3. The PC's FastAPI service remains on `127.0.0.1:8766`; the Worker authenticates through a server-side bearer token.
4. The local RAG pipeline embeds the question with pinned BGE (384 dimensions), retrieves only passages for that exhibit from PostgreSQL/pgvector, evaluates relevance and may rewrite/retry once, then drafts and checks an answer using local Ollama Qwen.
5. Unsupported answers and unavailable services fail closed. No cloud LLM or web search is used for answers.

The deployed Streamlit app is a separate legacy frontend. It is not the Cloudflare visitor request path. The Expo/native prototype is not an Android APK for this deployment; visitors use the phone camera to open each QR link in the mobile browser.

## Start the PC backend

First bind PostgreSQL to loopback. From an elevated PowerShell window, run:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File 'C:\Users\ayush\Desktop\museum project\scripts\Set-PostgresLoopback.ps1'
```

The script backs up and verifies `postgresql.conf`, changes only `listen_addresses`, restarts PostgreSQL 18, and verifies that port 5432 is bound only to `127.0.0.1` and/or `::1`.

Then start/restart the local API and Quick Tunnel from a regular PowerShell window:

```powershell
cd 'C:\Users\ayush\Desktop\museum project'
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\start_cloud_backend.ps1 -RestartApi -QuickTunnel
```

Enter the PostgreSQL password at the prompt; it is not saved. Keep the window open and the PC awake. A Quick Tunnel URL changes when restarted; the public QR URL does not.

## QR files

The Cloudflare-specific QR set is in `qr_deployment/cloudflare_worker/`: 200 exhibit PNGs plus `manifest.json`. The existing QR folders and PDF label sheets remain unchanged. Regenerate with `python .\scripts\generate_cloudflare_qr.py --dataset .\streamlit_data\exhibits.json --output .\qr_deployment\cloudflare_worker` only when the catalogue changes.
## Cloudflare setup and checks

The repository root has `wrangler.jsonc`; `app/mobile` contains the Expo frontend and Worker proxy. See [CLOUDFLARE_DEPLOYMENT.md](CLOUDFLARE_DEPLOYMENT.md) for the Workers Build command, production variables/secrets, rate limit, Turnstile, deployment, and live checks. Never put database passwords, API bearer tokens, tunnel URLs or Turnstile secrets in source, GitHub, client-side Expo variables, chat or screenshots.

## Data and source records

The live RAG collection contains 200 exhibit records and 2,370 page-scoped passages from the museum exhibit PDF profiles. The current BGE vectors live in PostgreSQL/pgvector and are checked against the BGE revision and corpus metadata. The E5 export and ingestion modules are separate legacy data paths. Do not modify PDFs, passage text, or vectors without a verified PostgreSQL backup that includes both the BGE passage and embedding tables.

## Local checks

From the repository root:

```powershell
npm install --prefix app/mobile --no-package-lock --no-audit --no-fund
npm run build:web --prefix app/mobile
npm run typecheck --prefix app/mobile
npm run test:worker --prefix app/mobile
```

For the original baseline and the latest comparison run, use `tests\eval\README.md` and `tests\eval_phase2\README.md`. Its API runner uses the Windows-protected bearer token in process memory and never writes it to results. The PostgreSQL retrieval measurement prompts for the database password. Do not send that password in chat.
