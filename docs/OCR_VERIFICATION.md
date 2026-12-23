# Page extraction and OCR

The parser keeps physical PDF page numbers and ordered photo numbers. Both sides of a detected spread remain under one source-page citation. The quality report is available to staff through `GET /api/folders/{folder_id}/documents/{doc_id}/status`. Inspect `ocr_pages` for the page number, engine, confidence from 0 to 100 when available, blur, split and retake indicators. Rephotograph a page flagged for blur, no text or a score below 65. Confidence is an engine estimate. Manually check hard-to-read names and numbers even on high-scoring pages.

## Choosing an engine

The Docker build argument `PADDLE_OCR` controls installation. Configure it in the Docker share's `.env` before building.

| Mode | Behavior |
| --- | --- |
| `auto` | Try installing CPU PaddleOCR in an isolated Python environment for up to 180 seconds, then keep the built-in Tesseract path on install failure. |
| `off` | Use Tesseract offline. |
| `required` | Require a successful CPU PaddleOCR package installation. |
| `vl` | Require the additional document parsing packages for local PaddleOCR-VL. Plan extra model storage and memory. |

On a connected host use `docker compose build --no-cache backend` to retry a previously cached fallback. The installation marker is `/opt/paddle/ready` inside the backend. It certifies the package import only. Model weights download on first use to a private cache under `STORAGE_DIR/.ocr-models`. A failed model is bypassed for the rest of that document and for five minutes on subsequent documents. Check the actual engine in the status report.

The default uses script detection to choose a Latin or Devanagari mobile recognizer. Set `KNOWLEDGE_PADDLE_LANG` to `en`, `es`, `hi` or `mr` only for a known, uniform collection deployment. The PaddleOCR 3.8.0 mobile language map lacks Bengali. Bengali pages use Tesseract with `ben` first when the script is detected. `KNOWLEDGE_PADDLE_VL=auto` attempts VL on detected ruled tables with the VL installation. Set it to `always` to try every scan or `off` to bypass VL. A worker has `KNOWLEDGE_PADDLE_TIMEOUT` seconds per image, default 90. The main OCR fallback uses local `eng+hin+mar+ben+spa` language data. A timeout or model failure can add latency to a cold first page.

The parser streams pages, requires a new page acknowledgement when invoked by the indexer and skips previously completed PDF pages and photos. It rejects photos exceeding 128 MiB or 64 million pixels and PDF images over 64 million pixels. CSV records, rendered spreadsheet rows and extracted slide text have a 1,048,576-character limit. XLSX shared strings use a private SQLite scratch file. Malformed documents and individual extreme page objects can still exhaust a decoder's memory. Running-margin detection uses the last six PDF pages and retains early examples until a pattern repeats. Geometry correction uses conservative heuristics for perspective, small skew, smooth book curvature and separated two-page spreads. Some shadows, gutters, multi-column layouts and handwritten text will still need review.

## Measured on 22 December 2026

The corpus was page 1 of the first five PDFs in sorted `dataset/*.pdf` order. A script rasterized each page at 200 dpi, ran extraction, then computed character edit distance against the normalized text layer. All labels were machine-generated. These are English museum records rendered as scans. No human transcription was supplied.

| One CPU, 768 MiB cap | Character errors | p50 | p95 | Pages/s | Peak parser RSS |
| --- | --- | --- | --- | --- | --- |
| Original PyMuPDF OCR | 690 / 7,920 (8.71%) | 3.338 s | 4.102 s | 0.304 | 331,664 KiB |
| New Tesseract and preprocessing, initial | 352 / 7,920 (4.44%) | 2.270 s | 3.373 s | 0.417 | 295,544 KiB |
| New Tesseract and preprocessing, repeat | 352 / 7,920 (4.44%) | 3.039 s | 3.860 s | 0.317 | 309,688 KiB |

Peak parser RSS includes the fixture and excludes child processes such as the new Tesseract CLI. Concurrent machine activity varied between runs. The timing excludes embeddings and answer generation.

One synthetic image per language used Nirmala at size 42. These fixtures also informed tuning. English had 0/80 edits, Hindi 0/69, Marathi 0/78, Bengali 9/69 and Spanish 0/81. Overall error was 9/377 (2.39%). Bengali error of 13.04% despite 88.64 engine confidence shows why independent review matters.

The isolated parser, format and OCR suite passed 23 tests, including a 1,001-page generated digital PDF, image-only pages, rotated and skewed recognition, shared spreadsheet strings, cooldown and fallback. Tesseract listed all five language packs plus orientation data. Docker offline fallback completed. PaddleOCR and VL inference remain **NOT VERIFIED** due to slow package downloads and timeouts. Adapter tests use mocks. Real phone photos, a curator-labelled book and held-out language accuracy remain **NOT VERIFIED**.

## Reproduce the OCR benchmark

Run from the repository root using PowerShell with Docker Desktop and the existing `museum-share-app:2` base image. The first command uses the updated source. For the baseline omit the `knowledge` bind mount. Omit `--font` and its mount if the indicated local font is unavailable.

```powershell
docker run --rm --network none --cpus 1 --memory 768m --entrypoint python `
    -e PYTHONPATH=/app -e OPENBLAS_NUM_THREADS=1 -e OMP_NUM_THREADS=1 `
    -v "$($PWD.Path)/tests:/tests:ro" -v "$($PWD.Path)/dataset:/data:ro" `
    -v "$($PWD.Path)/MuseumGuide_Docker_Bundle/backend/app/knowledge:/app/backend/app/knowledge:ro" `
    -v "C:/Windows/Fonts/Nirmala.ttc:/Nirmala.ttc:ro" `
    museum-share-app:2 /tests/benchmark_document_ocr.py /data --font /Nirmala.ttc
```

For the individual measurements, run once with just `/data` as the script argument and once with just `--font /Nirmala.ttc`. This avoids shared process startup and peak-memory effects.
