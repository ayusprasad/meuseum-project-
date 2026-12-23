# Museum Guide

These instructions cover a fresh **folder-aware export**. Previously generated archives contain the release current at their export date. Maintainers can [build a new snapshot](MAINTAINER.md) from a migrated source. The older measurements under docs are historical.

Use Docker Desktop in Linux container mode on Windows or macOS, or Docker Engine with the current Compose v2 plugin on Linux. Docker is the only runtime prerequisite. No API key, GPU, host Python or Node install is needed. The package uses CPU inference. Allow about 25 GB of free space including the transfer files and give Docker 12–16 GB of RAM if possible. Keep the selected archive and both files under assets on the local disk during installation. In OneDrive choose **Always keep on this device**.

The launchers select an archive using the Docker engine's CPU architecture. You can check it with **docker version --format '{{.Server.Arch}}'**. Keep the archive for your machine, both model files under assets, the Compose file and the launcher together.

| Docker architecture | Typical host | Image archive |
| --- | --- | --- |
| amd64 | Windows or Linux on Intel or AMD, Intel Mac | museum-guide.tar |
| arm64 | Apple Silicon Mac, ARM Linux or Windows on ARM | museum-guide-arm64.tar |

The images run as Linux containers. No Rosetta translation is required for the ARM64 archive. The offline acceptance machine runs Windows and Docker Desktop. See the verification report for the platform tests and their limits.

## Run from the shared folder

On Windows double-click **Start Museum.cmd**. On macOS or Linux open a terminal in the folder and run **sh start.sh**. Both commands load the images and wait for the healthy application. For a manual installation, run these commands in the folder. On ARM64 replace museum-guide.tar with museum-guide-arm64.tar.

```sh
docker image load --input museum-guide.tar
docker compose up -d --pull never --wait
```

For later starts use **docker compose up -d --wait**. The first offline start imports about 5.66 GB of weights from disk into named volumes, with no model downloads. Allow several minutes on an SSD and more on a slow external drive. Online-only first startup downloads the images and approximately 5.66 GB of model files. At 50 Mbps the models alone take at least 15 minutes. Allow 30–90 minutes or more depending on bandwidth and CPU. Follow progress with **docker compose logs -f migrate gemma ml index backend**. The five one-time jobs exit with status 0. Seven servers remain running.

Open [the dashboard](http://localhost:8000) or [the additional visitor app](http://localhost:8767). The API and streaming answers use the dashboard origin. The authenticated visitor bridge is on loopback port 8766. MySQL, PostgreSQL, Ollama and the raw backend have no host ports. Check [readiness](http://localhost:8000/api/health) for a warm LLM and ready indexes. The packaging subfolder contains author tools only. Run Compose in this top-level folder.

## Folder storage

One folder corresponds to one artifact. A curator or manager creates a folder and submits PDFs for review. Managers approve or reject submissions. Only indexed, approved documents contribute to chat answers. Processing is asynchronous. The upload route has request-rate controls and streams PDFs without a file size or page count cap.

The SQLite catalogue and managed files live together in the state volume. The server keeps a single label at `/state/storage/folders/<slug>/qr/folder_qr.png` and each PDF at `/state/storage/folders/<slug>/documents/doc-<id>-<slug>.pdf`. Labels encode `/f/<token>` on PUBLIC_BASE_URL. Rotating a label invalidates its previous token. Keep the state, pg, mysql, keys and existing knowledge volumes together. The knowledge volume is a read-only source for upgrades. New snapshots exclude that legacy tree and all deleted or rejected PDF bytes.

Run the consistency check in the backend container. The launcher reads the PostgreSQL password from the private credentials volume before calling the same checker used in the primary project.

    docker compose exec backend python /glue/start.py check

Use the manager dashboard to reindex a folder. Back up the data volumes before upgrading any existing installation.

### Staff accounts

Use username **manager** or **curator**. Each installation generates different initial credentials. Run the corresponding local command in your own terminal. Treat the output as private. Change the initial passwords in the app after signing in. These files hold initial values only. If connecting a separate worker client, read its token with the third command.

```sh
docker compose exec -u 0 backend cat /run/keys/MANAGER_PASSWORD
docker compose exec -u 0 backend cat /run/keys/CURATOR_PASSWORD
docker compose exec -u 0 backend cat /run/keys/MUSEUM_RAG_TOKEN
```

Optional settings can be supplied by copying **.env.example** to **.env** before the first run. Leave generated secret settings empty unless supplying your own. Keep .env private and retain it alongside your volumes. Changing it later does not rotate existing database passwords.

### Phone access

For a phone on the same trusted Wi-Fi, set MUSEUM_BIND=0.0.0.0 and PUBLIC_BASE_URL to the computer's LAN origin such as http://192.168.1.20:8000 in .env. Apply with **docker compose up -d --wait**. Allow the dashboard port on the private network. Set the phone app's Server settings to the same origin. HTTP phone browsers can restrict camera and microphone access. Use the native scanner, QR image upload or a trusted HTTPS origin. Keep staff access on a trusted computer. The public Cloudflare tunnel is deliberately outside local startup.

## Stop, restart or reset

```sh
docker compose stop
docker compose up -d --wait
docker compose ps -a
```

**docker compose down** removes this deployment's containers and network while retaining data. Keep all named volumes together. **docker compose down --volumes** permanently deletes this deployment's changes, accounts and caches. Only use that reset after backing up anything needed. Then repeat the start command to restore the original exported snapshot with new generated credentials.

## Share privately

This is a point-in-time copy of the collection. It contains source documents, pending submissions, review metadata including rejections and redacted Q&A analytics. It excludes source passwords, login sessions, recovery codes, private keys and server backups. Limit distribution to authorized recipients. Check rights to the documents, images, model files and recorded text before sharing. Do not publish the app image publicly or send an initialized .env file.

### Option A · Private Docker Hub repositories

Create private repositories named museum-share-app, museum-share-frontend and museum-share-ollama. Replace YOUR_NAMESPACE throughout with your Docker Hub account or organization. Use a dedicated publishing environment. The two archives have identical local tags. The commands push the first architecture before loading the second one and then publish a combined manifest. Restore your host's matching archive afterwards.

```sh
docker login
docker image load --input museum-guide.tar
docker tag museum-share-app:1 YOUR_NAMESPACE/museum-share-app:1-amd64
docker push YOUR_NAMESPACE/museum-share-app:1-amd64
docker tag museum-share-frontend:1 YOUR_NAMESPACE/museum-share-frontend:1-amd64
docker push YOUR_NAMESPACE/museum-share-frontend:1-amd64
docker tag museum-share-ollama:1 YOUR_NAMESPACE/museum-share-ollama:1-amd64
docker push YOUR_NAMESPACE/museum-share-ollama:1-amd64
docker image load --input museum-guide-arm64.tar
docker tag museum-share-app:1 YOUR_NAMESPACE/museum-share-app:1-arm64
docker push YOUR_NAMESPACE/museum-share-app:1-arm64
docker tag museum-share-frontend:1 YOUR_NAMESPACE/museum-share-frontend:1-arm64
docker push YOUR_NAMESPACE/museum-share-frontend:1-arm64
docker tag museum-share-ollama:1 YOUR_NAMESPACE/museum-share-ollama:1-arm64
docker push YOUR_NAMESPACE/museum-share-ollama:1-arm64
docker buildx imagetools create --tag YOUR_NAMESPACE/museum-share-app:1 YOUR_NAMESPACE/museum-share-app:1-amd64 YOUR_NAMESPACE/museum-share-app:1-arm64
docker buildx imagetools create --tag YOUR_NAMESPACE/museum-share-frontend:1 YOUR_NAMESPACE/museum-share-frontend:1-amd64 YOUR_NAMESPACE/museum-share-frontend:1-arm64
docker buildx imagetools create --tag YOUR_NAMESPACE/museum-share-ollama:1 YOUR_NAMESPACE/museum-share-ollama:1-amd64 YOUR_NAMESPACE/museum-share-ollama:1-arm64
```

Grant recipients read access. Share docker-compose.yml and .env.example. Set IMAGE_PREFIX=YOUR_NAMESPACE/ in the recipient copy of .env.example, including the trailing slash. A recipient can save this as .env or use **docker compose --env-file .env.example up -d --wait** after **docker login**. The two standard database images come from their original repositories. If using .env, **docker compose up** starts the whole stack in the foreground. Startup uses the pinned models from Ollama, Hugging Face, GitHub and PyPI. A digest mismatch stops setup. Use the matching assets directory for a fully reproducible install.

### Option B · Offline archive

Use the command matching the local images in a release environment. The included ARM64 build scripts can also export under temporary tags and assign the standard names in the resulting file.

```sh
docker image save --platform linux/amd64 --output museum-guide.tar museum-share-app:1 museum-share-frontend:1 museum-share-ollama:1 mysql:8.4.7 pgvector/pgvector:1.0.0-pg16-trixie
```

On an ARM64 installation use the corresponding command.

```sh
docker image save --platform linux/arm64 --output museum-guide-arm64.tar museum-share-app:1 museum-share-frontend:1 museum-share-ollama:1 mysql:8.4.7 pgvector/pgvector:1.0.0-pg16-trixie
```

Copy the matching image archive (or both for mixed groups), docker-compose.yml, both assets archives, .env.example, the start scripts and this README together. A Docker image archive alone does not contain the model volumes. Use a filesystem that accepts files larger than 4 GB. Load and start with the commands above. Saving the images again will not capture later database changes. Re-export from the source project to distribute an updated snapshot.

## Troubleshooting

- **Port already in use** — set HOST_PORT, VISITOR_PORT and BRIDGE_PORT to free ports in .env, for example 18080, 18767 and 18766. Set PUBLIC_BASE_URL to the correct browser origin if overriding it. Run **docker compose up -d --wait** and use the new port. Keep separate deployments in distinct Compose projects.
- **Docker unavailable** — start Docker Desktop, wait for the Linux engine, then check **docker info** and **docker compose version**.
- **Memory pressure or exit 137** — stop other large local workloads and increase Docker's memory allocation. Check **docker stats**.
- **Disk full or incomplete transfer** — check **docker system df**, free space on both the host and Docker disk, and verify the archive hashes in SHA256SUMS.txt. Keep the assets directory beside the YAML. Retry the start command.
- **Setup failed** — use **docker compose ps -a** and **docker compose logs --tail=80**. Check the earliest failed stage. Restore the original .env if credential checks fail. Restore missing offline assets or allow HTTPS access to model hosts for the online path. Completed seed and model stages are cached.
- **Saved credentials appear invalid** — use the original local installation's credentials and the correct address. Cookies can overlap on different ports of the same hostname. Test in a fresh browser profile.
