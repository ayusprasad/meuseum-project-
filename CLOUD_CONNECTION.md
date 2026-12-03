# Cloudflare connection — Museum QR Guide

## Architecture

The public mobile web app is served by Cloudflare Worker `meuseum-project` at `https://meuseum-project.ayush210prasad.workers.dev`. Each QR should encode `https://meuseum-project.ayush210prasad.workers.dev/e/<EXHIBIT_ID>`.

The Worker serves static frontend/catalogue assets and proxies same-origin `/api/chat` requests through an HTTPS Cloudflare Quick Tunnel to FastAPI at `http://127.0.0.1:8766`. The PC API authenticates the Worker with a random bearer token and runs the existing local pipeline: BGE question embedding → exhibit-filtered PostgreSQL/pgvector retrieval → relevance evaluation and one corrective rewrite/retrieval attempt → local Ollama Qwen answer → grounding and completeness verification → answer with PDF page sources or refusal. The Worker returns only accepted answers with a page citation. PostgreSQL and Ollama are not exposed through the tunnel.

## Bind PostgreSQL to localhost

PostgreSQL was found listening on `0.0.0.0:5432` and `[::]:5432`, which violates the local-only design. Run the reversible config change from an elevated PowerShell process:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File 'C:\Users\ayush\Desktop\museum project\scripts\Set-PostgresLoopback.ps1'
```

The script first makes and hashes a configuration backup, changes `listen_addresses` to `127.0.0.1,::1`, restarts PostgreSQL 18 and verifies the sockets. If verification fails, it restores the backup and restarts the original configuration.

## Start the PC API and temporary tunnel

From a regular PowerShell process:

```powershell
cd 'C:\Users\ayush\Desktop\museum project'
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\start_cloud_backend.ps1 -RestartApi -QuickTunnel
```

Enter the PostgreSQL password only in the hidden prompt. This starts/checks Ollama, restarts the verified API listener to load the current code, authenticates the API with the current Windows DPAPI token, and runs cloudflared to `http://127.0.0.1:8766`. Keep this PowerShell window open and the PC awake. The Quick Tunnel hostname changes after a restart; save the current HTTPS hostname for the Worker secret.

The temporary tunnel is suitable for a demo, not a stable public service. Cloudflare terminates HTTPS and relays traffic to the PC. Anyone who can reach the public Worker can submit chat requests subject to Turnstile and the configured per-IP rate limit. Turnstile, input limits, origin checks and fail-closed responses mitigate abuse; they do not provide guaranteed availability.

## Worker production variables and secrets

In Cloudflare Dashboard → Workers & Pages → `meuseum-project` → Settings → Variables and Secrets, configure the **Production** environment:

| Name | Type | Value |
| --- | --- | --- |
| `MUSEUM_RAG_URL` | Secret | Current `https://<random>.trycloudflare.com` URL from the running Quick Tunnel |
| `MUSEUM_RAG_TOKEN` | Secret | The same API bearer token held in the PC's `local_llm/private/rag-token.dpapi` file |
| `TURNSTILE_SITE_KEY` | Text | Site key from the Turnstile widget restricted to `meuseum-project.ayush210prasad.workers.dev` |
| `TURNSTILE_SECRET_KEY` | Secret | Secret key for that widget |

Never store these values in GitHub, frontend environment variables, logs, chat or screenshots. The Worker sends the API token only to the tunnel backend and sends the Turnstile secret only to Cloudflare Siteverify. If either Turnstile key is configured, the Worker requires both and refuses chats without a valid one-time token for the exact Worker host and `museum_chat` action.

The Worker also applies a 15-request-per-minute-per-IP Cloudflare rate limit. No login is required for museum visitors. The sitekey is public by design; the secret key and API bearer token are not.

## Worker build and deploy

The production Cloudflare Workers Build settings are:

- Production branch: `main`
- Root directory: `/`
- Build: `npm install --prefix app/mobile --no-package-lock --no-audit --no-fund && npm run build:web --prefix app/mobile`
- Deploy: `npx wrangler deploy`

The build creates the static Expo web app and per-exhibit JSON from the checked-in 200-record catalogue. The Worker source is `app/mobile/worker/index.ts`; root configuration is `wrangler.jsonc`. After pushing the reviewed changes to `main`, wait for the production build to finish and check the public URL. Do not call the Worker ready just because the static page loads: `/api/health` must report ready and a supported exhibit question must return a cited answer through the live tunnel.

## Local verification

From `app/mobile`:

```powershell
pnpm install --frozen-lockfile
pnpm run build:web
pnpm run typecheck
pnpm run test:worker
pnpm exec wrangler deploy --dry-run --config ..\..\wrangler.jsonc
```

For all 46 frozen local-RAG questions, follow `tests\eval\README.md`. Ask the owner to run any script that prompts for the PostgreSQL password. Keep the evaluation output separate from live passages and vectors.
