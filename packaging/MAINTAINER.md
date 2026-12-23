# Rebuilding on the author PC

Recipients only need the deployment folder. These scripts rebuild the release from the original workspace and its running source containers. The current museum-guide-folders:local image supplies the installed Linux runtime. The offline transfer contains the production runtime, migrated data and live UI in the images. The generated context/live, context/seed and context/visitor directories stay out of Git.

When using the shared recipe, put it back in the original workspace as packaging and copy docker-compose.yml, .env.example, README.md, docs, Start Museum.cmd and start.sh from the transfer folder into that packaging directory. Run the following in the project's packaging folder with PowerShell 7.4 or newer and Docker Desktop. Migrate the museum_guide source and finish indexing before export. Keep its app, databases and Ollama running. Pause collection changes during export. Review any new private data before release. The exporter stops for additional users, reports, mail or settings requiring review. Use an empty output directory for a new release.

```powershell
$share = Join-Path $HOME 'MuseumGuideExport'
New-Item -ItemType Directory -Path $share -ErrorAction Stop
Push-Location ../github-source/app/mobile
pnpm run build:web
Pop-Location
./snapshot.ps1
./export-assets.ps1 $share
./build.ps1 -Clean
./save.ps1 $share
Copy-Item README.md,'Start Museum.cmd',start.sh,docs -Destination $share -Recurse -Force
python check-export.py $share
```

The installed web bundle is copied from the running container, so apply any approved frontend build there before snapshotting. The packaging check verifies the snapshot includes the folder modules and the web bundle. Each capture preserves previous staging directories under unique names excluded from the Docker context. These local snapshots can contain private data. Keep them private alongside your offline backups. The running source and its files are unchanged. The migration service uses the installed SQL migrations and a logical data snapshot. The PG restore script is embedded with escaped dollar signs in docker-compose.yml to keep the Hub deployment self-contained. Keep it synchronized with context/glue/restore.sh.

For acceptance, run ../tests/voice-fixtures.ps1 then ./accept.ps1 $share, ./verify-qr.ps1 and ./restart.ps1 $share. Only use these scripts with the disposable museum_packtest project. Acceptance requires the current packaging tags and removes those three tags before testing docker load. Use HOST_PORT 18080, VISITOR_PORT 18767 and BRIDGE_PORT 18766 for these tests. Run the browser fixtures in ../tests/folder-browser.cjs and ../tests/folder-chat-ui.cjs with Playwright and Edge. Run legacy.py through docker compose exec -T -u 0 backend python - in the disposable project. Capture Compose logs from backend, visitor and worker in route-evidence.log before and after restart and run coverage.py. Re-run audit.py with Python 3.11+ to refresh the source inventory. Update the dated results for any new release before sharing.

## Native Linux ARM64 images

The ARM64 recipe uses the same Python version and exact package pins from the deployed runtime, including torch 2.15.0+cpu. It installs pre-hashed AArch64 or platform-independent wheels on python:3.12.9-slim-bookworm. The architecture-independent folder catalogue comes from the same snapshot as AMD64. The spaCy model loads from the shared ML volume. The production image does not contain model weights. The ARM64-only arm-warmup.py adapter raises the startup probe deadline to 600 seconds to handle slow cold loads. The developer needs Buildx with ARM64 support, Python 3.11 or newer, and the complete source context prepared above.

```powershell
./build-arm64.ps1 -Destination $share -Python python
python validate-images.py $share
python check-export.py $share
```

The package lock is arm-wheel-index.json. The helper arm-wheels.py can refresh it from the audited package list when creating a new release. Review any lock changes before using them. Build under temporary ARM64 tags to preserve the local AMD64 installation. The exporter assigns the normal five release names in a second Docker archive and verifies the content digests. It does not modify the Linux filesystems.

For emulated acceptance on an AMD64 desktop, use ./arm-test.ps1 -Share $share -Python python. It validates the final archive, loads its images under disposable architecture-specific names and compares every image ID with the build. Its Compose override specifies Linux ARM64 under the museum_packtest_arm project with ports 18081, 18769 and 18768. Physical ARM64 recipients only need the main Compose file. Run a real host acceptance pass on each hardware target available before a wider rollout.
