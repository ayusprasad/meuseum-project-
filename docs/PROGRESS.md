# Museum Guide

## Phase 1

Diagnosed the port 8000 build before code changes. See [camera diagnosis](camera_diagnosis.md). No original project progress file existed at this path. The GitHub visitor app is a separate checkout with pre-existing edits. Local commits here cover the Docker runtime changes and evidence only.

## Phase 2

Removed the URL-triggered camera start, restored visible errors and permission help, added camera lifecycle handling, a same-origin decoder worker, native detection and capability-gated controls. The app now logs the existing header policy on startup. CSP was left unchanged because both browsers can play srcObject video. The denied-permission retry, fake video and upload smoke tests passed. Baseline safety results cover 46 frozen cases plus 14 scope cases on the preview stack.

## Phase 3

Added a typed scan response, same-origin TypeScript client, server pre-warm scheduling, cached source text, original PDF viewing, and per-answer page links. The catalogue PDF directory is mounted read-only. All 200 PDF filenames matched database records and each first page contained the associated identifier. The first preview PDF request returned 403 because the GET route was missing from the read policy. The scoped permission fix returned the Nathaniel Hurd PDF with HTTP 200. Diagnostics and doctor passed on port 8000. Only coarse timings are exposed. The manager panel is additive. No generation or scoring configuration changed.
