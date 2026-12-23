# Start Museum Guide

Double-click **Start Museum Guide.bat** at the workspace root on Windows.
On macOS and Linux use `sh ./start_museum_guide.sh`. Install Python 3.10+,
Node 18+ and Docker with Compose v2 or newer. Use Linux containers. The
supplied workspace includes TypeScript. If it is missing, install npm or
pnpm so the launcher can fetch TypeScript 5.9.3. Keep the workspace,
including `docker-image-source/frontend/dist`, available offline on disk.

The launcher changes to the project directory, creates a local Python virtual
environment on first use, builds the dashboard modules and starts the
`museum_guide` project. The host launcher uses the Python standard library.
The application and model dependencies live in Docker. The first installation
needs the supplied image archive, seed PDFs and internet access for missing
images, packages and the Ollama model. The image entrypoint seeds an empty
state volume and the app runs its existing idempotent database setup.
A fresh installation provisions the read-only dashboard account and the first
manager. The private initial password stays at `/state/manager-password.txt`
inside the app container. Existing users and volumes are retained.

The launcher waits for MySQL, catalogue, indexes, knowledge and the guide
model, then opens the loopback URL. Port 8000 is preferred. If another
program owns it the launcher tries the next available port. The console
prints both addresses. Logs go to `logs/launcher.log`. Keep the console open.
Closing it, Ctrl+C, **Stop Museum Guide.bat**, or
`sh ./start_museum_guide.sh --stop` stops the four services and retains their
data. The independent preview on 8001 and Expo visitor bridge on 8767
are outside this stack.

## Phone setup

Build and install the debug APK from the workspace root on Windows.
The project uses Android SDK tools directly. See [build and signing
instructions](../MuseumShare/Phone/DEVELOPMENT.txt) for dependencies.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\MuseumShare\Phone\build.ps1 -DebugApk
& "$env:TEMP\museum-apk\platform-tools\adb.exe" install -r ".\MuseumShare\Phone\MuseumLens-debug.apk"
```

The [debug APK](../MuseumShare/Phone/MuseumLens-debug.apk) installs as
`org.museum.lens.debug` alongside the older release. On first launch,
select **Server settings** and paste the phone URL from the launcher.
Use **Menu → Server settings** if the network or port changes. Do not
distribute a debuggable build as a release. Omit `-DebugApk` to package
a release with the original signing key and overwrite the workspace
`MuseumLens.apk`. Existing ZIP exports stay unchanged.

Use HTTP only on a trusted private LAN. Restrict network access to the
intended subnet and use loopback or trusted HTTPS for staff sign-in.
The native Android Camera and ZXing scanner works on HTTP after camera
permission. On HTTPS, WebView grants video access to the configured
origin with Android permission. A browser on HTTP can use a photo.
Keep the phone address and `PUBLIC_BASE_URL` reachable from the phone.

## Folder QR lifecycle

A folder owns one QR PNG. A code contains `/f/{qr_token}` on the public
guide origin. Native scanning extracts the case-sensitive token and sends
it only to the configured museum server at `GET /api/qr/resolve?code=...`.
The resolved `folder_id` opens `/artifact/{folder_id}` in the same WebView
used by the dashboard. Links printed for a previous LAN hostname continue
to work through the in-app scanner when the same token still exists.
An ordinary phone camera opens the printed host directly.

Download and print use `GET /api/folders/{folder_id}/qr`. Regenerating a
folder QR invalidates the previous token. Reprint labels after regeneration.
Old document IDs and exhibit links do not resolve as folder tokens.

To verify scanning, follow the [JVM checks](../MuseumShare/Phone/DEVELOPMENT.txt).
On a phone, scan an approved folder, ask a question with evidence across
two PDFs and check the document and page on each citation. Check the
**No picture available** placeholder with an imageless folder. Repeat
with a revoked code, camera access denied and a QR image from the picker.
