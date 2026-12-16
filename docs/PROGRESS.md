# Museum Guide

## Phase 1

Diagnosed the port 8000 build before code changes. See [camera diagnosis](camera_diagnosis.md). No original project progress file existed at this path. The GitHub visitor app is a separate checkout with pre-existing edits. Local commits here cover the Docker runtime changes and evidence only.

## Phase 2

Removed the URL-triggered camera start, restored visible errors and permission help, added camera lifecycle handling, a same-origin decoder worker, native detection and capability-gated controls. The app now logs the existing header policy on startup. CSP was left unchanged because both browsers can play srcObject video. The denied-permission retry, fake video and upload smoke tests passed. Baseline safety results cover 46 frozen cases plus 14 scope cases on the preview stack.

## Phase 3

Added a typed scan response, same-origin TypeScript client, server pre-warm scheduling, cached source text, original PDF viewing, and per-answer page links. The catalogue PDF directory is mounted read-only. All 200 PDF filenames matched database records and each first page contained the associated identifier. The first preview PDF request returned 403 because the GET route was missing from the read policy. The scoped permission fix returned the Nathaniel Hurd PDF with HTTP 200. Diagnostics and doctor passed on port 8000. Only coarse timings are exposed. The manager panel is additive. No generation or scoring configuration changed.

## Phase 4

The deployed build is `7f9093f6bd`. The HTML and 15 versioned files [match disk](after.json). The local Compose application containers were recreated without rebuilding the offline image or touching database volumes. The original security headers are unchanged. The original GitHub visitor checkout is separate and was left untouched.

The [idle](idle.png), [live scan](scanning.png), [denial](error.png) and [source](source.png) screenshots were inspected. Playwright ran against the real port 8000 app. The camera video was generated from the served Nathaniel Hurd QR. Edge Chromium passed click-only start including #scan, double click, constraints fallback, unknown QR, late unmount, Stop, track cleanup, policy denial, permission denial, missing camera, busy camera, security and generic errors, upload, paste and drop. One scan request supplied the card with no second artifact or warm request. Both field and narrative answers opened page 1 with marked evidence. The second page opened from the card. The original PDF response was byte-identical to the dataset file. Page bounds, schema, headers and all diagnostics passed.

Brave 159 in a clean browser context passed fake camera streaming, one request on click, track cleanup, automatic health retry and a transient 503 followed by successful chat. A manager UI fixture used the live diagnostics endpoint. No real manager credentials were used. The app retries before the stream starts. An interrupted stream requires an explicit retry to avoid duplicate partial answers.

### Safety and scope

The workspace had 46 frozen questions, no supplied 60-question subset. The preview stack on port 8001 ran the same 46 plus 14 other-artifact questions once [before](safety-before.json) and once [after](safety-after.json). These are automated response checks, not a manual accuracy or retrieval benchmark.

| Check | Before | After |
|---|---:|---:|
| Negative cases refused | 33/33 | 33/33 |
| Answerable cases answered | 6/27 | 6/27 |
| Cross-record or web sources | 0 | 0 |
| Unsupported claims flagged by scorer | 0 | 0 |
| Uncited responses or transport errors | 0 | 0 |
| Responses failing surface grounding | 1 | 0 |

The low answer rate remains a limitation. No tuning was performed. Targeted RAG verification and security contract tests passed 19/19 in an offline container. The bundle checks passed for both temporary staff roles and all 200 QR and document mappings. All 103 installer checksums passed. No full VAPT scan was run.

### Reproduction

Use PowerShell 7 from the workspace root. Run `./doctor.ps1`, `./tests/targeted.ps1` or `./tests/served.ps1 -WithBrave` for the individual checks. The browser checks use Node with Playwright, installed Edge and a local Brave executable. Screenshots are retained when already present. The app can log test scans and questions like ordinary visits. `node tests/safety.cjs repeat` writes a separate report against the preview stack. Physical webcam and LED, saved Brave settings, phone camera, torch, multi-camera hardware, HTTPS and WAF are unverified.

## Knowledge phase 0
Audited counts, sampled PDFs and froze a seeded 210-case suite. Baseline started on the original preview server. See knowledge_audit.md.

## Knowledge phase 1
Removed the public document block, download links, PDF route and file fields. Kept the story, chat and scoped page dialog. Reviewed mobile and desktop captures.

## Knowledge phase 2
Copied and SHA-verified all 200 PDFs after a dry run. Added stable QR registry schema and section attribution rules.

## Knowledge phase 3
Implemented the coalesced watcher, staged vector publication, parser limits, management panel and CLI. Integration awaits graph functions and the derived image. No live migration yet.

## Knowledge phase 4
Built the Docker graph seed and verified all 1472 edge spans on 200 records. Generated the 100-row review workbook as HTML. Semantic verdicts are pending.

## Knowledge phase 5
Added deterministic intent routing, graph alias linking, diverse overview selection and weighted retrieval fusion. Kept optional generative expansion off.

## Knowledge phase 6
Integrated verification and versioned caching, original-question guards, trace fields, graph evidence and interpretation controls. Built and syntax-checked the served modules.

## Knowledge phase 7
Built the pinned Docker overlay, backed up both SQLite stores and verified the preview mount. Added protected archive and restore scripts. The disposable watcher survived SIGKILL and the Manager answer function found the new maker. Backup restore into blank volumes remains untested.

## Knowledge phase 8
Measured 40, 70, 55 and 105 correct out of 105 in the four modes. Final regression showed 33 of 33 correct refusals and 60 of 60 integrity passes. Verified live QR and browser tests, 19 targeted tests and crash recovery. Three-session p95 increased by 11.17 ms. See eval_report.md for limits and individual comparisons.

## Knowledge phase 9

The rebuilt local app and preview are healthy. The main service reports 200 ready folders with no errors. The original dataset, supplied images.tar, accounts and named volumes are preserved. The QR migration was copy-only. Both SQLite stores were backed up before activation. All 147 entries in the updated bundle checksum list were verified. The existing bundle supplies the base image and original launchers outside this local integration repository.

The public document block, raw download and document listing were removed. Answer page chips still open scoped text. The story, QR scanner and chat work in the served browser tests. The manager Knowledge panel lists document status and can request a rescan. The Windows bind-mount test confirmed a new QR answer in 3.866 seconds and a DOCX update in 3.093 seconds on the final ingestion test run. Browser camera tests used simulated video. The physical camera, full restore, live MySQL ranking changes, optional model proposals and real-world document diversity need further validation. Human graph verdicts are pending. The original answerable regression cases still have many refusals. The fast-lookup concurrency test missed the zero-slowdown goal.

See [operating instructions](KNOWLEDGE_FOLDERS.md), [graph design](KNOWLEDGE_GRAPH.md), [question handling](QUERY_UNDERSTANDING.md), [the 100-item review](kg_review.html) and [measured results](eval_report.md). Use the root doctor.ps1 and scripts/knowledge.ps1 verify commands to check the live system.

## RAG improvement phase 0
Audited the mounted runtime and verified both external examples in the PDF. Saved the before-change tag and matching Docker image. Compare frozen test splits only after calibration.

## RAG improvement phase 1
Froze 248 new cases, 210 prior cases and 100 confirmation cases using normalized PDF offsets. Ran real-model calibration (229) and offline retrieval (212). The baseline JSON currently covers calibration only. Test and confirmation will be compared once at the end.

## RAG improvement phase 2
Assigned 64 calibration issues before modifying runtime code. Forty involved grading, 21 compression, one generation and two scorer flags. Oracle parents produced three complete answers in eight attempts.

## RAG improvement phase 3
Measure 212 retrieval cases and 229 calibration streams. Adopt verified field aliases, bounded section quotes and soft ordering. Keep CRAG cutoffs, encoders and generator. See docs/rag_experiments.md.

## RAG improvement phase 4
Freeze verified field and section routing and offline seed v2. Disposable upgrade, repeat, rollback and reapply preserved 200 IDs and dashboard records. Regression tests cover 58 calibration gains, version and hash integrity, dated exhibition isolation, prefix and candidate cap. Paired test and confirmation runs are next.

## RAG improvement phase 5
Finish the one-time paired evaluation and keep the candidate on the preview. Held-out 166 to 225 of 229 correct, confirmation 49 to 95 of 100. Recall at one and MRR improved on both. Raw held-out unsupported flags rose from one to two despite exact PDF support. Median TTFT increased 13% on held-out, above 10%. No retuning or reruns. Baseline stays on the LAN with the Compose override disabled for all four features. Docker preview passed QR round trips, browser and staff checks, integrity tests and the 19 targeted tests. The local review page passed at widths 390 and 1330. See docs/rag_improvement_report.md and docs/rag_before_after.html. Tag rag-v2 identifies the evaluated candidate.

## Isolation 0
Audited 200 PDFs (84665887 bytes) with zero Windows recall flags, empty or duplicate files. Docker 29.10.1 runs two stacks at 8000 and 8001. Both and the visitor bridge on 8767 returned the verified 2007 ownership. No native service or port 5173. Tag isolation-baseline is the clean pre-edit rag-v2 commit. The interrupted draft was already bind-mounted after restart and is separately saved. Evaluate the immutable image for the clean baseline.

## Isolation 1
Diagnosed the original image and completed 2600 offline retrieval probes with no foreign hits. Both file coverage and retrieved evidence were complete on the supplied collection. The isolated baseline response run uses the same frozen image. See docs/isolation_diagnosis.md.

## Isolation 2
Bind visitor retrieval to registry versions and file hashes. Server-selected FAISS/BM25, verified fact and parent gates, deny-only name and token checks, scoped sessions, offline-only responses and request-linked rejection logs. The offline disposable FastAPI negative suite passed including a forged hit and a note added in 2.12 s then removed. LAN remains on the frozen image pending validation. Frontend assembly will be committed with voice.

## Isolation 3
Verify the rebuilt per-artifact FAISS and SQLite partitions. Full watcher rebuild in disposable Docker state preserved all 200 identities and 889 BM25 and vector entries with zero coverage flags. Windows launch preflight and doctor check cloud availability and published index hashes. Bulk publication refreshes the token map once per batch.

## Isolation 4
Verify zero foreign results in 2600 retrieval probes and 150 answers. Image smoke, 19 targeted security tests, guard tests, evidence corruption cases, replayable negative tests and one held-out run completed. Accuracy stays at 225/229. Two in-scope redirects and modest legacy positive recall are documented in ISOLATION.md. Added direct verified description excerpts after the Hurd browser test detected a false refusal.

## Isolation 5
Use local transcription and score-independent manual playback. Windows Edge and Brave with a synthetic mic passed server transcription, automatic submission, speech events, missing score behavior and the Test voice panel. Ten synthetic recordings had zero word errors. Physical mic and audible output remain manual checks. Served click-only QR camera and Hurd source highlights passed.

## Isolation 6
Ship the verified offline bundle and deploy both app containers. Both stacks use the same isolation image, with existing LAN tuning overrides retained. Both databases have verified pre-release SQLite snapshots. The original bundle is preserved in the local MuseumGuide-backup-20261216 folder. The 5116822016-byte local images.tar contains all six images. The copied archive matched the staged export and all 174 bundle checksums passed. PowerShell syntax and LAN and HTTPS Compose validation passed. Live scan and ownership checks passed on both loopback ports and the LAN IP. No fresh-machine installation, physical audio check, external QR site or restore into existing volumes was performed. The large archive, private env, databases and knowledge files remain outside Git.
