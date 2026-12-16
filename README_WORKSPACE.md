# Museum project in VS Code

Open `MuseumGuide.code-workspace` in VS Code. Its Explorer shows every project folder together. Use **Terminal → Run Task → Start Museum + Visitor** to start the local services, then choose **Museum: Open in browser** or **Visitor: Open in browser**.

## Add a document

1. Open [the knowledge folder](MuseumGuide_Docker_Bundle/knowledge) and create a subfolder.
2. Drop a readable PDF with one unique QR code into it. Put related DOCX, TXT and Markdown notes beside it.
3. Wait for **Manager → Knowledge → Ready**, then scan the QR. Use **Rescan now** after correcting a file.
4. In the VS Code terminal run `./scripts/knowledge.ps1 status` or `./doctor.ps1` to check the service.
5. See [folder rules](docs/KNOWLEDGE_FOLDERS.md), [the graph review](docs/kg_review.html) and [measured results](docs/eval_report.md).

The app now uses `museum-guide-knowledge:local`, built from the supplied local base image with `docker/knowledge.Dockerfile`. The refreshed images.tar contains the ready-to-run knowledge image and original base images. Only rebuilding dependencies from scratch needs internet. Normal operation runs locally. The host source mount is read-only inside Docker. SQLite, the QR registry, graph and indexes stay on the application volume. Keep the source folder with your backup.

## RAG pipeline

**Isolation v1** covers the [local preview](http://127.0.0.1:8001) and [LAN app](http://10.240.13.95:8000). The LAN override keeps the four earlier tuning switches off. The preview defaults below remain on. Both enforce artifact isolation. See [scope checks](docs/ISOLATION.md), [coverage](docs/index_coverage_report.md), [storage](docs/vector_db_decision.md) and [voice](docs/VOICE.md).

| Symptom | Action |
|---|---|
| Mic unavailable in Brave | Open [localhost](http://127.0.0.1:8000) or the trusted HTTPS profile. Click **Test voice**, grant mic access and try the 3-second recording. |
| No voices | Install a Windows speech voice, restart Brave and play the test sentence. Check output and tab mute. |
| OneDrive placeholder | Select **Always keep on this device**, wait for sync and rerun the start task or placeholder scan. Use a folder outside OneDrive if sync is unreliable. |
| Incorrect QR or missing evidence | Check Manager → Knowledge, verify the PDF's embedded QR and review **How was this checked?**. The guide refuses unverified evidence. |

See the [measured changes](docs/rag_improvement_report.md), [20 comparisons](docs/rag_before_after.html) and [pre-change audit](docs/rag_gap_analysis.md). Each QR resolves to one artifact. The app checks the stored version and evidence before using field answers or bounded section excerpts. Other questions use the existing expansion, local BGE and BM25 retrieval, reciprocal rank fusion, MiniLM reranking and CRAG. The Ollama model remains `museum-guide:1.5b`. The source lives in [query](MuseumGuide_Docker_Bundle/backend/app/rag/query), [knowledge](MuseumGuide_Docker_Bundle/backend/app/knowledge) and the [API](MuseumGuide_Docker_Bundle/fixes/main.py).

|Compose environment variable|Default|Effect when enabled|
|---|---|---|
|`RAG_FIELD_ALIASES`|true|Match more field phrases, including date questions with the current object's exact accession. Requires the existing query and graph routes.|
|`RAG_SECTION_QUOTES`|true|Quote verified opening lines or a short matching dated exhibition entry.|
|`RAG_SECTION_PRIOR`|true|Add 0.10 for an evidence or heading match when ordering results. CRAG grades original probabilities.|
|`RAG_SEED_V2`|true|Activate the rebuilt offline index on unchanged catalogue records.|

For rollback, put the desired setting in `MuseumGuide_Docker_Bundle/.env.docker`, for example `RAG_SEED_V2=false`. Set all four to false for the former retrieval behavior. Recreate just the app using the same Compose project and files as the running instance. For the current LAN stack, run these commands from the VS Code workspace root.

```powershell
Push-Location MuseumGuide_Docker_Bundle
docker compose --env-file .env.docker -p museum_guide -f compose.yaml -f compose.lan.yaml up -d --wait --no-deps --pull never --no-build app
Pop-Location
./doctor.ps1
```

To opt into v2 on the LAN, explicitly set all four to true after reviewing the release criteria. Removing overrides restores each stack's own defaults. Switching back selects the original vectors and increments the version to invalidate cached answers. The previous index remains on disk. Changes to files managed by the watcher retain their own index. The base image archive is unchanged. The local Git and Docker references are `rag-baseline`, `rag-v2`, `museum-guide-rag-baseline:local` and `museum-guide-rag-v2:local`. Use the flags for live rollback since the Compose project mounts source files.

The [offline build](MuseumGuide_Docker_Bundle/docker/knowledge.Dockerfile) uses the watcher's staging implementation on existing catalogue parents. The PDF parser, chunker, models and revisions are unchanged. Use `./scripts/knowledge.ps1 rebuild` for an explicit full watcher reindex after changing indexing rules. When changing model or chunk formats in future, update the pinned revisions, rebuild the seed and migrate edited records before serving. There is no automatic format migration for a future model.

## Where the files are

| Folder | Contents | What runs from it |
| --- | --- | --- |
| `MuseumGuide_Docker_Bundle` | Docker Compose files, Windows run scripts, `.env.docker`, checksums and the offline `images.tar` archive | The existing museum app on `http://127.0.0.1:8000`, MySQL and Ollama |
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
