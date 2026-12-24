# Museum Guide

## Windows LAN installation

Double-click **start-museum.bat** in this folder. It starts Docker Desktop if necessary,
checks the Ethernet or Wi-Fi address, builds and starts the stack, verifies each
service and opens the guide. The console can close once the browser opens.
Double-click **stop-museum.bat** to stop this installation and keep its containers.
Use these two files together. The older **Start Museum Guide.bat** and the installer
under `MuseumGuide_Docker_Bundle` have separate port and lifecycle settings.

From PowerShell on this PC, run the following to start all seven services.
Wait for both ready messages before opening the sites. Docker and the local
models can take several minutes to start.

```powershell
Set-Location -LiteralPath 'C:\Users\ayush\OneDrive\Desktop\meuseum docker'
.\start-museum.bat
docker compose ps
```

To stop everything in this project later, run `.\stop-museum.bat` in the same folder.

The root `.env` supplies `MUSEUM_LAN_IP` and existing database and bridge credentials.
Keep it private and back it up with the volumes. The main guide, dashboard, API,
printable labels and redirects use `http://<MUSEUM_LAN_IP>:8000`. The separate Expo
visitor app uses port 8767 on that address. MySQL, pgvector, Ollama, Rust search
and the authenticated worker bridge stay on the Docker network. No public tunnel
is started. Use HTTP only on a trusted LAN. Browsers require trusted HTTPS for
live camera and microphone access on a LAN address. Phone photo capture where supported, and the Android scanner remain available.

The daily launcher uses `--no-recreate` to keep existing containers. After code
or service changes, use the refresh command below to replace affected containers
and retain the four external volumes. If the PC's address changes, stop the guide
and update `MUSEUM_LAN_IP` in `.env` before refreshing. Check the new QR codes
and reprint labels after an IP change.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\museum-docker.ps1 start -Refresh
```

If the browser reports repeated failed health checks, run `docker info`.
If Docker itself hangs, cancel the command with Ctrl+C. Once it is safe to
interrupt any other containers, run `docker desktop restart --timeout 120`,
then `.\start-museum.bat` and reload the page. If Docker responds normally,
use the commands below to check for unhealthy services.

The following commands show status and logs from the root directory.

```powershell
docker compose ps
docker compose logs --tail 80 app retrieval ollama
docker compose exec -T app python -B -m backend.app.knowledge status
```

The first start after an index upgrade re-embeds approved documents in the
background. Search results expand as pages finish. The guide can serve visitors
while the queue drains. A normal stop preserves committed pages. When indexing
finishes, the background graph worker processes citations and yields to chat.
Use `docker compose exec -T app python -B -m backend.app.knowledge check` after
the queue empties to check the catalogue, labels and vector records together.

For a local verification, use Node.js 24 with Playwright and Microsoft Edge.
`node tests/lan-smoke.cjs` checks both sites, staff access gates, the API and QR
links with external requests blocked. Once the bird manuscript is indexed,
`node tests/lan-chat.cjs` checks answers on both sites against that document.
These requests create normal visitor analytics and chat history.

For a rebuild after an image cleanup, keep the original `museum_guide_app_state`,
`museum_guide_mysql_state`, `museum_guide_pgvector_state` and `museum_guide_ollama_models`
volumes together. The supplied `images.tar` contains the base Python runtime, original
Vite export, collection and MySQL image. The Dockerfiles compile the dashboard
overlays, Expo site and Rust service and prepare the local model server. The
reranker installer checks the seven local files in `tmp/multilingual-reranker-*`
against the packaging manifest. It is only needed if the model cache is missing.

```powershell
docker load -i .\MuseumGuide_Docker_Bundle\images.tar
.\scripts\seed-reranker.ps1
docker compose build --no-cache
docker compose up -d
```

The instructions below describe the original bundle and development workflows.

The primary dashboard and Android app use one QR per artifact folder. A folder can hold any number of PDFs. Scans open a chat that searches that folder's approved, indexed documents. [Architecture](docs/ARCHITECTURE.md) · [Staff workflow](docs/DOCUMENT_WORKFLOW.md) · [API, migration and recovery](docs/KNOWLEDGE_FOLDERS.md) · [Phone setup](docs/MOBILE_AND_QR.md)

## Upgrade an existing installation first

The first start of this version upgrades the catalogue and replaces the previous document index and labels. Keep a private copy of `MuseumGuide_Docker_Bundle/.env.docker` and the previous release. Make the original knowledge tree available locally. Allow disk space for a backup, copied PDFs and a rebuilt vector index. Run once from the workspace root with PowerShell and Docker Desktop in Linux container mode.

For the existing private LAN setup, verify `PUBLIC_BASE_URL` in `.env.docker` points to this PC's private HTTP address and includes the correct `HOST_PORT`. Inspect the origin and listeners in the first command. Use the second command during a maintenance window.

```powershell
.\scripts\upgrade-folders.ps1 -Lan -ValidateOnly
.\scripts\upgrade-folders.ps1 -Lan
```

For loopback or an existing HTTPS reverse proxy, omit `-Lan` and set the reachable public origin in `PUBLIC_BASE_URL`. The base Compose listener uses `MUSEUM_BIND` or 127.0.0.1. HTTPS proxies must forward `/f/` and `/api/` to the app without request body limits. Only expose the private LAN listener on a trusted network.

The helper builds the UI and app, stops `museum_guide`, backs up the three data volumes and original sources under `MuseumGuide_Docker_Bundle/backups`, starts the stack, waits for background indexing and runs the consistency check. Source files and old bookmarks are retained. Replace **all previous printed labels** with the PNG for each folder. Old per-document codes no longer work.

For an installation already running this release, these commands safely repeat migration and report progress. Wait for zero queued and zero errors before checking. To rebuild from managed PDFs, run `.\scripts\knowledge.ps1 reindex` or use `-FolderId` for a single folder.

```powershell
.\scripts\knowledge.ps1 migrate
.\scripts\knowledge.ps1 status
.\scripts\knowledge.ps1 check
```

On first installation use `MuseumGuide_Docker_Bundle/INSTALL_AND_RUN.bat`. After setup, **Start Museum Guide.bat** starts the dashboard and prints the phone address. Keep the loopback URL or trusted HTTPS for staff sign-in. Read [phone setup](docs/MOBILE_AND_QR.md) for the debug APK and signing commands.

## Add a folder and PDFs

Create or select a folder in **Folders**. Upload PDFs with **Add document**. A manager reviews each submission. After **Indexed** appears, scan the folder QR and check a source citation. Changing documents preserves the existing label. Regenerating a label invalidates the previous token.

The default managed layout in the app state volume is

```text
/state/storage/
  folders/
    <folder_name>/
      documents/
        doc-<uniqueId>-<folder_name>.pdf
      qr/
        folder_qr.png
      images/
        <uniqueId>.png       (optional)
```

The lowercase folder slug is stable, including after a display-name edit. The original upload name is metadata. `knowledge/` is now a read-only migration source. Use the dashboard to add files. A label is never inserted into an uploaded PDF.

## Optional visitor deployment

The root stack includes the Expo web app and Worker bridge. To run the same build as Cloudflare Workers Builds from the repository root, use Node.js 24 with npm.

~~~powershell
npm install --prefix app/mobile --no-package-lock --no-audit --no-fund
npm run build:web --prefix app/mobile
npm run typecheck --prefix app/mobile
npm run test:worker --prefix app/mobile
~~~

The Worker entry point, public exhibit catalogue and bridge are tracked alongside the app. Pull requests run the visitor workflow plus a Wrangler dry run. See [guide search and captions](docs/guide-search.md) for retrieval budgets, verification and backfill. Refresh the local stack after editing the app or bridge.

For an old Worker label export, run the first command to inventory the PNGs. The second verifies each backup before removing its corresponding old export.

```powershell
.\.venv\Scripts\python.exe .\github-source\scripts\archive_cloudflare_qr.py
.\.venv\Scripts\python.exe .\github-source\scripts\archive_cloudflare_qr.py --archive "$env:USERPROFILE\legacy-worker-labels.zip"
```

## Development

Open `MuseumGuide.code-workspace` in VS Code. The [dashboard guide](MuseumGuide_Docker_Bundle/fixes/README.md) describes rebuilding the frontend. The [folder tests](docs/KNOWLEDGE_FOLDERS.md#verification-on-a-disposable-stack) use a separate Compose project. Older RAG reports and benchmark runs describe the previous release.

## Where the files are

| Folder | Contents | What runs from it |
| --- | --- | --- |
| `MuseumGuide_Docker_Bundle` | Docker Compose files, Windows run scripts, `.env.docker`, checksums and the offline `images.tar` archive | The existing museum app on `http://127.0.0.1:8000`, MySQL, pgvector and Ollama |
| `github-source` | Legacy standalone checkout, optional for archived tools | The main stack uses app/mobile and integration in this repository |
| `github-source/integration` | Adapter code, its Compose file and local bearer-token file | Connects the GitHub visitor app to the existing Docker app without changing the bundle |
| `docker-image-source` | A readable snapshot copied from the running `museum-guide-app:local` image: Python backend, ingestion, database helpers, built frontend, requirements and manifest | Reference copy only; edits here do not change a running container |

The named volumes `museum_guide_app_state`, `museum_guide_mysql_state` and `museum_guide_pgvector_state` store live files, accounts and retrieval data. The model and original app are also inside the Docker images. `images.tar` is the offline image archive; it is not a source file to open in an editor.

## Background security checks

For the visual phase view, choose **Terminal → Run Task → Security: Open visual lab** or visit [Visual security lab](http://127.0.0.1:8877/). Select Quick, Full or RAG, then select a phase to see its checks and evidence. The page refreshes every five seconds and shows the background watcher's state. Use **Security: Stop visual lab** to close the local server.

With Docker Desktop running, use **Terminal → Run Task → Start Museum + Visitor + Security Watch**. The watcher runs the isolated quick profile immediately, when selected source files change, and every 15 minutes. It runs in the background until you select **Security: Stop background watch**. Use **Security: Watch status** to check it and **Security: Open Report** for the latest dashboard.

For a visible terminal, select **Security: Watch in terminal** and press Ctrl+C to stop. Run only one watcher at a time. Full and RAG checks remain available as separate tasks. See the [security runbook](github-source/docs/security/RUNBOOK.md).

The background log is in `github-source/vapt/.local/watch/watch.log`. Checks can report findings with a nonzero exit code while the watcher continues. Stopping the watcher lets the current check finish. The watcher checks selected lab inputs, not live HTTP traffic.

## Run and edit

1. Open Docker Desktop and wait for its Linux engine.
2. In VS Code, run **Start Museum + Visitor**. On a new PC, use `MuseumGuide_Docker_Bundle/INSTALL_AND_RUN.bat` once to load `images.tar` and initialize the app.
3. Open the museum app at `http://127.0.0.1:8000/` or the local visitor app at `http://127.0.0.1:8767/`.
4. Edit the visitor source under `app/mobile`, then refresh the stack. Do the same after changing `integration/bridge.py`.
5. Use the **Status** and **Stop** tasks from VS Code as needed. Stopping containers preserves the named data volumes.

The original Vite export is available in `docker-image-source/frontend/dist`. The workspace provides editable React overlays and a derived Docker image build. Keep both the original export and the base image available for rebuilds.

Keep local credentials in `MuseumGuide_Docker_Bundle/.env.docker` and `github-source/integration/.env.local` private.
