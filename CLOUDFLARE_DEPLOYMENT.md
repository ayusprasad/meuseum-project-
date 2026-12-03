# Cloudflare mobile RAG deployment

## Public visitor URL

The Cloudflare Worker serves the mobile web app at:

`https://meuseum-project.ayush210prasad.workers.dev`

QR labels should encode `https://meuseum-project.ayush210prasad.workers.dev/e/<EXHIBIT_ID>`. This host stays stable. The PC connection uses a Quick Tunnel, whose `trycloudflare.com` address changes whenever it is restarted.

## Visitor request path

1. A QR opens `/e/CMA-...` or `/e/WAM-...` on the Worker. The Worker serves the Expo web app and the selected public catalogue record.
2. The browser posts the exhibit ID, question, and optional Turnstile token to the same-origin `/api/chat` route.
3. The Worker checks the input and origin, applies a 15-request-per-minute-per-IP Cloudflare limit, verifies Turnstile when the production keys are configured, and sends only the exhibit ID and question to the FastAPI API through the Quick Tunnel. The API bearer token is a Worker secret; it is never sent to the browser.
4. FastAPI stays on `127.0.0.1:8766`, authenticates the Worker, embeds the question with BGE, retrieves from PostgreSQL/pgvector filtered to that exhibit, runs the local corrective RAG stages, and returns a verified answer or refusal from local `qwen3.5:2b`.
5. The Worker returns only an accepted answer with cited passage pages. It converts all other RAG outcomes to a refusal and does not expose backend error details.

PostgreSQL and Ollama must remain bound to loopback. Do not publish their ports or the FastAPI port directly to the Internet. The Windows PC must stay awake with PostgreSQL, Ollama, the API and `cloudflared` running.

## Cloudflare Workers Builds

The repository-root `wrangler.jsonc` defines the Worker entry point, static asset directory and rate-limit binding. Set the existing `meuseum-project` Workers Build configuration to:

- Root directory: `/`
- Build command: `npm install --prefix app/mobile --no-package-lock --no-audit --no-fund && npm run build:web --prefix app/mobile`
- Deploy command: `npx wrangler deploy`
- Production branch: `main`

The build exports the Expo app and copies the 200 checked-in catalogue records into per-exhibit static JSON files before Wrangler deploys them. Do not change the project root to `app/mobile`; the production Wrangler config is at the repository root.

## Worker secrets and variables

Under **Workers & Pages → meuseum-project → Settings → Variables and secrets**, configure the Production environment:

| Name | Type | Value |
| --- | --- | --- |
| `MUSEUM_RAG_URL` | Secret | Current `https://<random>.trycloudflare.com` URL printed by cloudflared |
| `MUSEUM_RAG_TOKEN` | Secret | Same bearer token used by the local API |
| `TURNSTILE_SITE_KEY` | Text | Public key for the Turnstile widget restricted to `meuseum-project.ayush210prasad.workers.dev` |
| `TURNSTILE_SECRET_KEY` | Secret | Private key for that widget |

Keep the RAG token encrypted on the PC; it is stored in `local_llm/private/rag-token.dpapi`. Never paste it into source code, GitHub, build variables, screenshots or chat. If either Turnstile key is set, the Worker requires both and validates each single-use token at Cloudflare Siteverify before forwarding the chat request.

## Start the PC backend and Quick Tunnel

From PowerShell on the museum PC:

```powershell
cd 'C:\Users\ayush\Desktop\museum project'
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\start_cloud_backend.ps1 -RestartApi -QuickTunnel
```

The script prompts for the PostgreSQL password without saving it, checks the local RAG services, and starts a temporary Cloudflare Quick Tunnel to `http://127.0.0.1:8766`. Keep that process open. Update the Production `MUSEUM_RAG_URL` secret whenever the displayed Quick Tunnel address changes. The public QR links do not change.
A tunnel address is not usable until authenticated health succeeds. The startup script checks the tunnel `/health` endpoint before reporting success. If the temporary hostname returns Cloudflare `530/1033`, do not save it as the Worker URL yet. The PC must allow outbound Cloudflare Tunnel traffic on port `7844` (UDP for QUIC or TCP for HTTP/2); allow it in the host/network firewall or retry from a network that permits it.
## Generate separate Cloudflare QR codes

The current exhibit links use the stable Worker hostname, while the PC Quick Tunnel can rotate. Generate QR images without modifying the legacy PNGs or PDF label sheets:

```powershell
python .\scripts\generate_cloudflare_qr.py --dataset .\streamlit_data\exhibits.json --output .\qr_deployment\cloudflare_worker
```

The output folder contains one `<EXHIBIT_ID>.png` per catalogue record and a `manifest.json`. On the Desktop project, the equivalent output is `C:\Users\ayush\Desktop\museum project\qr_deployment\cloudflare_worker`. Regenerate only after the catalogue changes, and scan a sample after the Worker is deployed before printing.

For a future session, the current bearer token remains protected by Windows DPAPI. If the local RAG token is rotated, update the Worker `MUSEUM_RAG_TOKEN` secret to match.

## Local build and checks

From `app/mobile`:

```powershell
pnpm install --frozen-lockfile
pnpm run build:web
pnpm run typecheck
pnpm run test:worker
pnpm exec wrangler deploy --dry-run
```

The Worker tests cover static exhibit loading, ID validation, same-origin checks, rate limits, Turnstile, bearer-token isolation, citation forwarding and fail-closed behavior. They use mocked backend responses and do not replace an end-to-end test against the running local RAG service.

`GET /api/health` returns only `ready` or `unavailable`. It does not reveal the local model name, passage count, or API details.
