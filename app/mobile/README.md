# Museum Guide mobile web app

This Expo project builds the public visitor frontend for the Cloudflare Worker in the repository root. QR labels open `/e/<EXHIBIT_ID>` and the web app loads that exhibit's catalogue record from the same-origin Worker API. The browser never receives the local RAG bearer token or calls the PC directly.

## Development and build

```powershell
pnpm install --frozen-lockfile
pnpm run build:web
pnpm run typecheck
pnpm run test:worker
pnpm exec wrangler deploy --dry-run --config ../../wrangler.jsonc
```

`build:web` reads the repository's checked-in `streamlit_data/exhibits.json`, validates the 200 exhibit IDs, emits one static JSON record per exhibit under `public/data`, and runs `expo export --platform web`. The generated `dist` folder is deployed by Wrangler and is ignored by Git; Cloudflare Workers Builds runs the build command before deploying.

The Expo web app uses same-origin `/api/*` paths. Do not set a public API URL pointing to the PC, and do not add backend credentials to Expo environment variables. The native Expo camera shell remains available for local development; the public visitor flow uses the phone's camera app to open each QR link.

## Worker

`worker/index.ts` is the only public API proxy. It validates the exhibit ID and question, enforces the Cloudflare rate-limit binding, verifies Turnstile if configured, and attaches `MUSEUM_RAG_TOKEN` server-side when forwarding to the `MUSEUM_RAG_URL` Quick Tunnel. It accepts generated answers only when the local API returns status `accepted` with page citations; every other outcome becomes a refusal.

See the repository's [Cloudflare deployment guide](../../CLOUDFLARE_DEPLOYMENT.md) for production build configuration and runtime secrets.
