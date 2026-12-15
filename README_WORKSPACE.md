# Museum project in VS Code

Open `MuseumGuide.code-workspace` in VS Code. Its Explorer shows every project folder together. Use **Terminal → Run Task → Start Museum + Visitor** to start the local services, then choose **Museum: Open in browser** or **Visitor: Open in browser**.

## Add a document

1. Open [the knowledge folder](MuseumGuide_Docker_Bundle/knowledge) and create a subfolder.
2. Drop a readable PDF with one unique QR code into it. Put related DOCX, TXT and Markdown notes beside it.
3. Wait for **Manager → Knowledge → Ready**, then scan the QR. Use **Rescan now** after correcting a file.
4. In the VS Code terminal run `./scripts/knowledge.ps1 status` or `./doctor.ps1` to check the service.
5. See [folder rules](docs/KNOWLEDGE_FOLDERS.md), [the graph review](docs/kg_review.html) and [measured results](docs/eval_report.md).

The app now uses `museum-guide-knowledge:local`, built from the supplied local base image with `docker/knowledge.Dockerfile`. The original archive is unchanged. First build needs internet for free pinned packages. Normal operation runs locally. The host source mount is read-only inside Docker. SQLite, the QR registry, graph and indexes stay on the application volume. Keep the source folder with your backup.

## Where the files are

| Folder | Contents | What runs from it |
| --- | --- | --- |
| `MuseumGuide_Docker_Bundle` | Docker Compose files, Windows run scripts, `.env.docker`, checksums and the 5 GB `images.tar` archive | The existing museum app on `http://127.0.0.1:8000`, MySQL and Ollama |
| `github-source` | Git checkout of `ayusprasad/meuseum-project-`: visitor mobile source, exhibit catalogue, Cloudflare Worker and tests | The local visitor frontend and bridge on `http://127.0.0.1:8767` |
| `github-source/integration` | Adapter code, its Compose file and local bearer-token file | Connects the GitHub visitor app to the existing Docker app without changing the bundle |
| `docker-image-source` | A readable snapshot copied from the running `museum-guide-app:local` image: Python backend, ingestion, database helpers, built frontend, requirements and manifest | Reference copy only; edits here do not change a running container |

Docker keeps live app and MySQL data in the named volumes `museum_guide_app_state` and `museum_guide_mysql_state`. The model and original app are also inside the Docker images. `images.tar` is the offline image archive; it is not a source file to open in an editor.

## Background security checks

For the visual phase view, choose **Terminal → Run Task → Security: Open visual lab** or visit [Visual security lab](http://127.0.0.1:8877/). Select Quick, Full or RAG, then select a phase to see its checks and evidence. The page refreshes every five seconds and shows the background watcher's state. Use **Security: Stop visual lab** to close the local server.

With Docker Desktop running, use **Terminal → Run Task → Start Museum + Visitor + Security Watch**. The watcher runs the isolated quick profile immediately, when selected source files change, and every 15 minutes. It runs in the background until you select **Security: Stop background watch**. Use **Security: Watch status** to check it and **Security: Open Report** for the latest dashboard.

For a visible terminal, select **Security: Watch in terminal** and press Ctrl+C to stop. Run only one watcher at a time. Full and RAG checks remain available as separate tasks. See the [security runbook](github-source/docs/security/RUNBOOK.md).

The background log is in `github-source/vapt/.local/watch/watch.log`. Checks can report findings with a nonzero exit code while the watcher continues. Stopping the watcher lets the current check finish. The watcher checks selected lab inputs, not live HTTP traffic.

## Run and edit

1. Open Docker Desktop and wait for its Linux engine.
2. In VS Code, run **Start Museum + Visitor**. On a new PC, use `MuseumGuide_Docker_Bundle/INSTALL_AND_RUN.bat` once to load `images.tar` and initialize the app.
3. Open the museum app at `http://127.0.0.1:8000/` or the local visitor app at `http://127.0.0.1:8767/`.
4. Edit the GitHub visitor source under `github-source/app/mobile`, then run **Visitor: Rebuild web after source edits**. Restart the integration containers after changing `github-source/integration/bridge.py`.
5. Use the **Status** and **Stop** tasks from VS Code as needed. Stopping containers preserves the named data volumes.

The original editable React source and `docker/build-content` directory used to build the existing museum image were **not included** in the supplied Docker bundle or the public GitHub repository. `docker-image-source/frontend/dist` is the compiled frontend recovered from the image. The existing app runs from its loaded image; rebuilding that app from source would require those missing original files. The GitHub visitor frontend is fully editable here.

`MuseumGuide_Docker_Bundle/.env.docker` and `github-source/integration/.env.local` contain local credentials. Keep them private. The public Cloudflare tunnel remains blocked by outbound port 7844 on this PC's current network; the local apps work without it.
