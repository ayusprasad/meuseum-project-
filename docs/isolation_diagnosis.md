# Isolation diagnosis before implementation

The pre-edit baseline is Git aae6cb1, Docker museum-guide-rag-v2:local (b3bb5be0497d). The LAN instance used the older f99007519c99 image and its own volume museum_guide_app_state. Preview used b3bb5be0497d with museum_guide_local_app_state. Both had restarted with an interrupted draft mounted, so the clean benchmark uses the immutable image without source mounts. No development server on 5173, native app or project venv was found. Docker 29.10.1 was reachable through both command paths.

Both app containers mount the same 200 folders at /knowledge and use separate /state/museum.db, /state/vectors and /state/index. One primary PDF per folder. 84,665,887 bytes total. Windows attribute mask 0x441000 and size check found zero placeholders and zero empty files. All were readable with distinct SHA-256 digests. The backup copy was checked against all 200 original file hashes. No hydration was needed.

## Verdicts

**Missing vectors** was not reproduced. The [baseline inventory](isolation/coverage-before.json) found 689 catalogue parents plus 200 detail vectors, 889 BM25 rows and 889 FAISS vectors. No stale file hashes, index size or token corpus hash mismatches, low-text records, orphan paths, unmapped files or missing summaries. All 1,472 graph edges verified. Decoding each final-page QR and calling POST /api/scan yielded 200 correct IDs. Two repeated parent hashes occur between CMA-135382 and CMA-136510. The files differ and ownership remains separate.

**Cross-document retrieval** was not demonstrated by the screenshot. The original QR ending in /e/CMA-165154 maps to brahma-shiva/CMA-165154_Brahma_Shiva.pdf, SHA-256 df9a57d2504df6d6ccaccef324ceca708bafacde1ce1f883a1e80b5431911ea3. Page 1 ends the ownership section with “2007- | The Cleveland Museum of Art, Cleveland, OH”. On both Docker ports 8000 and 8001 the scan and question “who owned it last” produced the same 2007 answer. The visitor bridge on 8767 resolved the exhibit and returned it too. The authenticated 8766 worker uses the guide bridge. It was not tested externally. The original ownership path reconstructs pages from local SQL parents without vector search. The two matching parent IDs are in the coverage JSON. A real isolation risk existed for future shared folders and ambiguous supplemental pages. A separate risk was an answer that sounded like a different object when a foreign question failed to trigger the guard.

## Path audit at the clean tag

Paths use MuseumGuide_Docker_Bundle/fixes (F), backend/app under that bundle (A) and the inherited docker-image-source/backend/app (D). Line ranges refer to the original files.

|Path|Finding|
|---|---|
|F/main.py 673–741, F/util.py match|QR index then candidate ID and unique accession lookup. Only resolves identity. Page navigation also permits direct ID.|
|A/knowledge/engine.py 133–204 and A/knowledge/__init__.py 40–68|Folder assignment, including the single-primary shortcut, explicit file overrides and fuzzy matches. The old shared branch appended unassigned content to each primary. Virtual page IDs had no durable filename map. This is the main exposure.|
|D/rag/local_models.py 16–39, D/rag/retrieve.py 1–29, A/rag/query/__init__.py 134–181|FAISS object keyed by ID. BM25 IDF and text limited to passed parents. Fusion and MiniLM reuse those rows. No proof of page-to-file binding at the store.|
|A/kg/__init__.py 103–146, A/rag/query/__init__.py 45–133|Edges on one artifact, evidence version and hashes checked. Shared parents could previously enter the graph. Variants use local graph aliases and a generic schema. Optional proposal cache keyed by ID, normalized text and version.|
|F/main.py 150–159, 719–733 and A/knowledge/engine.py 193–199|Summary and questions generated from that object's graph. Risk inherited from mixed ingestion.|
|F/main.py 1200–1224, 1437–1480 and 1580–1606|Prefix warmer checks ID and time only. Cached answers keyed by ID, question and version. Direct fields and last-owner path lack a file gate. Title guard scans all records, misses short names and spelling errors.|
|F/main.py 1530–1688, F/integrity.py 31–100, F/generate.py 60–88|CRAG expands within one index. Prompt includes local prefix, verified graph and selected spans, no raw history. Generation can introduce unsupported facts. Original gate verifies hashes and ID but lacks a durable source file check.|
|F/main.py 515–520 and 1267–1300, D/rag/roam.py and D/rag/web_fallback.py|No call to roaming retrieval or web answer generation on the live visitor route. Web marked disabled even with consent. No hosted provider or web cache required.|
|F/build-ui.cjs 78–98, F/museum-api.ts, frontend ArtifactPage|Reused session ID and supplied history can affect pronoun intent, not factual prompt text. Old navigation state could restore upload messages. Page chips use current ID and page only.|
|github-source/integration/bridge.py 75–135|Delegates by exhibit ID and checks sources. Standalone Streamlit scripts are not serving these ports.|

## Voice baseline

The served header allows camera and microphone for self, same-origin fetch, blob playback and self scripts. The HTTP LAN address is not a browser secure context. Both localhost apps reported server STT available. The image contains PyAV 19.1.0, faster-whisper 1.2.1, CTranslate2 4.9.3 and Systran tiny.en revision 0d3d19a32d3338f10357c0889762bd8d64bbdeba. F/main.py 596–647 accepts WebM/Opus, Ogg, MP4, MPEG and WAV, strips codec parameters, caps the body at 2 MiB, applies 10 requests/minute and rejects a busy chat. D/voice/stt.py uses offline int8 inference, VAD and a 15-second decoded limit. There is no native installation to test.

The compiled artifact hooks Ge, Xe and ye request microphone access after a click, select a MediaRecorder codec, stop near the backend duration cap, and gate auto-send on confidence of at least .65. The browser-recognition fallback is unreliable on Brave. The speaker waits for both completion and scores and auto-reads only a numeric faithfulness value of at least 72. Missing scores therefore suppress speech. Existing code already strips some markup and chunks sentences, but immediately cancels before speaking. Headless Edge and Brave on Windows enumerated eight and nine voices respectively. Neither browser permission on the user's device nor audible output can be inferred from these automated checks.

## Pre-change leakage matrix

The immutable baseline returned no foreign hits in 2,600 retrieval probes (10 distinctive content probes and 3 explicit names per artifact). This tested 11,271 actual ranked parents, 34 graph facts and 8,649 context spans using the offline BGE, BM25, reranker and selector. The matrix checks identity, membership and foreign probe text. It deliberately goes past the question guard. The production route is tested separately in the 150-request generation sample. The original one-PDF-per-object snapshot cannot expose a mixed folder defect on its own.
