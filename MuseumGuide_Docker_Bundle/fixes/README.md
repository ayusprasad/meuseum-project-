# Museum Guide dashboard

The FastAPI container serves the compiled React dashboard and the visitor guide on one origin. The Android WebView uses this same interface. [Workspace setup and migration](../../README_WORKSPACE.md) covers the database, the worker and the address to use on phones.

## Staff workflow

Use **Folders** as a curator or **Documents → Artifact folders** as a manager. Search or create a folder, then open it to see the display name, stable storage name, folder QR, and documents. The **Download QR code** and **Print QR code** controls refer to the whole folder. Regenerating the QR invalidates previous links. Replace printed labels after a rotation or a change of public address.

Choose **Add document**, select one or more PDFs, and optionally enter a different alphanumeric ID for each file. The browser reads the five-byte PDF signature and sends one multipart upload for each selected file. The server generates the final filename. The form keeps the original name as metadata. If an upload fails, retry only the unsubmitted files.

**My uploads** shows personal submissions and notifications. Managers use **Approval queue** or the folder page to review a pending PDF. Approval queues extraction and indexing. Rejection removes the PDF and sends a reason to its uploader. An approved document is searchable once its status reads **Indexed**. Managers can delete a document or reindex a folder. Delete all documents before deleting a folder. The **Knowledge** tab shows indexing progress and can reindex all folders.

## Visitor guide

The collection and saved list use the public catalogue at `/api/artifacts`. The `id` on a collection card is a folder ID. The scanner submits an opaque token or a URL ending in `/f/{token}` to the local API. Opening a valid link in a browser also leads to `/artifact/{folder_id}` and the scoped chat. Live camera access in a browser requires localhost or trusted HTTPS. The Android app has a native scanner for local HTTP.

The guide posts `folder_id` and the question to `/api/chat`. Citations identify each PDF by its stored filename, document ID, and page. Click a page chip to read the document excerpt with the supporting text highlighted. Missing pictures show **No picture available**. The guide starts silent. Visitors can request playback of a verified answer or enable playback for voice questions.

## Editing and building

The supplied Vite export under `docker-image-source/frontend/dist` is the input to `build-ui.cjs`. The builder compiles the editable JSX, CSS, scanner, voice, and source viewer overlays and checks the TypeScript API client. It writes versioned assets into `fixes/folder-dist`. The Dockerfile copies this directory into the app image. The old `fixes/dist` directory is excluded. Rebuild the application image after updating the frontend.

Run from the workspace root with Node and the TypeScript installation in `github-source/app/mobile/node_modules`. The three fixture tests use Playwright and Edge without contacting a running server.

```powershell
node MuseumGuide_Docker_Bundle/fixes/build-ui.cjs --check
node MuseumGuide_Docker_Bundle/fixes/build-ui.cjs
node tests/document-review-ui.cjs
node tests/folder-chat-ui.cjs
node tests/staff-dashboard.cjs
```

The following checks use the isolated Compose project defined by `tests/compose.folder-test.yaml`. The workflow checks create test users and temporary folders. Use a dedicated project and volumes. The live scanner and gallery checks require an indexed folder with suitable text for a question about materials or dates.

```powershell
$env:MUSEUM_URL = 'http://127.0.0.1:18148'
node tests/document-workflow.cjs --project museum_foldertest
node tests/document-review-browser.cjs --project museum_foldertest
node tests/qr-refresh.cjs --project museum_foldertest
node tests/qr-browser.cjs
node tests/gallery-proof.cjs
./tests/served.ps1 -Project museum_foldertest
```
