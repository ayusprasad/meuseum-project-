# Museum Guide runtime fixes

The knowledge Dockerfile packages these Python modules and the built frontend in the application image. The knowledge folder stays mounted read-only. Keep this directory with the bundle. The original image, database volumes, archive and extracted source snapshot remain separate.

Use **Museum: Start Docker stack** in VS Code. The task uses the configured private LAN address if available and falls back to the local computer when that address is absent. On another network, set the intended private IPv4 address in `PUBLIC_BASE_URL` in the bundle's `.env.docker` before restarting with this task. Regenerate printed codes if their address changes. Camera access depends on the browser's secure context. Localhost or HTTPS supports camera access.

The main staff login is [on port 8000](http://127.0.0.1:8000/login). The separate local preview redirects staff navigation there. It has independent data and cookies.

## QR scanner

Choose **Scan QR code** at [the museum PC scanner](http://127.0.0.1:8000/). On localhost and HTTPS, allow the camera and hold the artifact QR inside the frame. Scanning ends when a code is found, the page is hidden, or the visitor stops it. Camera failures, unmatched codes and scans that time out show **Try again**.

On the HTTP LAN address, mobile browsers can offer device photo capture. Some browsers show a file picker instead. On the museum PC use the localhost link above. On a different desktop use HTTPS for live video or choose **Upload a QR image** on the LAN page. Live frames and camera captures are decoded on the device. The guide resolves the decoded text through its own artifact lookup.

## Document scope

The published artifact ID determines QR lookup, catalogue fields, indexed text, retrieval, prompt evidence and cached responses. Missing evidence cannot trigger a search of other records or the internet. Source PDFs and transcript downloads are disabled. A citation opens a scoped text preview.

## Verification

From the workspace root run `./doctor.ps1` to check QR decoding, matching, the record and retrieval. The manager dashboard has the same **Check pipeline** action. A warm-up in progress reports `warmed=false` until the prefix is ready. The running service watches the read-only `knowledge` mount. The sibling `dataset` folder remains an untouched original copy.

From the project root in PowerShell, run the following command while the main app is healthy.

```powershell
Get-Content -Raw -Encoding UTF8 MuseumGuide_Docker_Bundle/fixes/check.py | docker exec -i museum_guide-app-1 python -B -
```

The script uses an in-memory identity database, reads the published collection and decodes the served QR images. It does not change staff accounts.

## Maintenance

The original app export contains compiled frontend assets. The reproducible edits are in `build-ui.cjs`, `scan-controller.js`, `museum-api.ts` `voice.js` and `source-panel.js`. The builder uses the TypeScript installation under `github-source/app/mobile/node_modules`. From the project root, use `node MuseumGuide_Docker_Bundle/fixes/build-ui.cjs` to regenerate versioned assets from the original snapshot. Recalculate the bundle checksums for any intentional file changes before running the offline installer. Rebuild the knowledge image and recreate just the app service to deploy changes. For distribution, export the updated images.tar and refresh docker/isolation-image.txt before calculating checksums.

The pre-change Compose files, workspace file and checksum list are in `museum-before-scope` at the project root. The original image has no registry support. Do not point the legacy app at a changed knowledge database. Preserve all volumes and use a separate restored snapshot for rollback.
