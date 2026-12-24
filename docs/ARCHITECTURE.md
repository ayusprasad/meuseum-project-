# Museum Guide

The `museum_guide` Compose project in `MuseumGuide_Docker_Bundle` serves a React dashboard and FastAPI on port 8000. `docker/knowledge.Dockerfile` extends the supplied application image, removes the inherited document upload and QR implementation, and installs the editable backend and frontend. `docker-image-source` is a reference snapshot of the original image. The UI builder needs its original Vite assets. The deployed browser code comes from `fixes/folder-dist`.

## Write path

The staff session and CSRF checks use the existing MySQL accounts and roles. The FastAPI handlers in `backend/app/knowledge/documents.py` delegate naming, storage, approval and queueing to `naming.py`, `storage.py` and `reviews.py`. SQLite owns publication and identity. Managed PDFs, QR images, thumbnails and the catalogue share the app state volume. The legacy knowledge mount is read-only.

One app process per state volume runs the durable indexing queue in `jobs.py`. PyMuPDF and local OCR process one page at a time in a subprocess. PostgreSQL stores approved document versions and chunks with pgvector and text search. Revocation updates SQLite before downstream cleanup, with a persistent retry flag for interrupted operations. Keep the [data, backup and operating instructions](KNOWLEDGE_FOLDERS.md) with each installation.

## Read path

A token resolves to a folder. `fixes/main.py` streams chat results. In Compose, `backend/app/rag/folders.py` sends the query vector and exact approved-document allowlist to the internal Rust retrieval service. Rust uses an async PostgreSQL pool for folder- and checksum-scoped dense plus multilingual keyword search. Python validates returned evidence, adds source-linked graph matches, and reranks candidates with the pinned multilingual cross-encoder, including across scripts, before building citations. If the service URL is unset for local tests, the original Python pgvector path remains available. MySQL scan and question history retains the existing `artifact_id` column whose value is the stable folder ID. Published catalogue endpoints keep the existing link format.

## Clients

`MuseumShare/Phone` contains the Java Android app. Its WebView uses the same dashboard. Native Camera and ZXing provide QR capture on a private HTTP LAN. The SDK build uses javac, aapt2, D8, zipalign and apksigner. [Phone setup](MOBILE_AND_QR.md) covers signing and scanning.

`app/mobile` contains the Expo visitor app and Worker. Its optional local bridge on port 8767 talks to the museum server. Rebuild and restart that deployment separately when updating it. The [workspace guide](../README_WORKSPACE.md) lists the commands.
