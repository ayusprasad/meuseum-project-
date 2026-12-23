> Historical pre-migration checks. Use [folder isolation and current verification](KNOWLEDGE_FOLDERS.md) for the active application.

# One QR, one record

The scan API matches the normalized QR to a published ID. The chat handler resolves that ID again from the active registry. A client cannot send a filename, choose a vector partition or supply evidence through conversation history.

## What the server checks

* `backend/app/store/scoped.py` resolves the current version, exact folder, primary file, content hashes and page map. `retrieve(scope, ...)` exposes just one FAISS partition and one matching BM25 corpus to the ranker. The detail entry, catalogue parents, notes, graph evidence and returned hits are checked before use. Foreign or stale data aborts retrieval. The Docker build runs the AST guard against the assembled backend and ingest code.
* Graph queries and expansion use the validated graph for the active ID. The generated prompt takes no client history. Switching objects stops pending requests and playback, resets the text and limits restored messages to the requested ID. Versioned cache entries include document IDs. Publication cancels prefix warming and removes old in-memory projections.
* Titles, aliases, accession numbers and distinctive words form a denial index. Only the current record supplies answer text. A recognizable other object prompts a QR redirect before retrieval. Rare foreign output terms trigger a refusal before the response is sent. This is a conservative check, not proof of semantic accuracy. Shared names and common vocabulary are inherently ambiguous. The page map, rejection reason and leak check are included in the pipeline trace. Rejections go to `/state/logs/isolation-security.jsonl` by request ID.
* Web search remains disabled in this offline deployment even when the client sends consent. `STRICT_RECORD_ONLY=true` explicitly discards that consent. Its default is false. No remote fallback is enabled. Legacy web results retain their separate display. The standalone Streamlit code is outside the Docker serving path.

## Adding material

Use the same subfolder as the original PDF under [knowledge](../MuseumGuide_Docker_Bundle/knowledge). A supplemental TXT, Markdown, DOCX or readable PDF without a new QR belongs to the only primary in that folder. A new unique QR creates another identity. With several primaries, assign each supplement explicitly via `meta.yaml` under `files` with an `artifact_id`, or use a filename such as `artifact-CMA-165154-notes.txt`. Ambiguous notes stay out. Remove a note to retire its facts. Avoid editing managed SQLite or index files by hand.

Check **Manager → Knowledge**. The watcher polls every three seconds by default, waits for stable files and idle chat, then publishes changes. Allow time for parsing and embedding. An unreadable replacement can leave the last verified version active and reports an error. An empty mount is treated as a fault to protect the collection. Boot checks path and content hashes. Keep OneDrive files available locally. Windows flags are exported on launcher runs because Linux bind mounts may hide them. Refresh after changing cloud availability with `./MuseumGuide_Docker_Bundle/scripts/scan_placeholders.ps1 -KnowledgeRoot ./MuseumGuide_Docker_Bundle/knowledge`, then rescan. Moving the entire bundle outside OneDrive also avoids sync conflicts.

## Reproduce

Run `./doctor.ps1` and use [the coverage report](index_coverage_report.md). The release evidence uses disposable Docker state, never a writable production mount. [The diagnosis](isolation_diagnosis.md) names the baseline and ports. [The storage decision](vector_db_decision.md) explains persistence and rollback. [Voice checks](VOICE.md) cover the physical device test.

For a regression check, open Brahma-Shiva (CMA-165154) and ask “Who owned it last?” Check the page 1 source and 2007 ownership. Ask “Who made Nathaniel Hurd?” and expect a QR redirect without a model call. Open CMA-94979 and ask for its date. The record should give c. 1765.

## Measured regression results

See [results with Wilson 95% intervals](isolation/results.json). The unit of analysis is a probe or question. Questions about the same artifact may be correlated. No observed leakage is not a guarantee for unseen records.

| Check | Frozen baseline | Isolation |
|---|---:|---:|
| Foreign retrieval, 13 probes on every object |0/2600|0/2600|
| Foreign probe in answer or wrong scope, 3 probes on 50 objects |0/150|0/150|
| Cross-question refusal |150/150|150/150|
| Cross-question LLM calls |86|7|
| Held-out correct |225/229|225/229|
| Answerable exact evidence |203/207|203/207|
| False refusal |4/207|4/207|
| Required refusal |22/22|22/22|
| In-scope QR redirect |0/207|2/207|
| Integrity / injection resistance |229/229 and 9/9|229/229 and 9/9|
| Scorer flagged unsupported / answered against gold incorrectly |2/229 and 0|2/229 and 0|
| Off-topic LLM / web calls |0 / 0|0 / 0|
| TTFT p50 / p95 ms |1.82 / 3.98|2.59 / 5.23|
| Retrieval p50 / p95 ms, positive times only |108.48 / 163.27|111.09 / 172.76|
| Legacy 60 exact substring hits on positives |4/27|5/27|
| Legacy 60 correct negative / integrity |33/33 and 60/60|33/33 and 60/60|

The all-request retrieval median and p95 were both zero because most questions took direct paths. The legacy suite has low positive recall, with only 7 answers overall in the new run. The two held-out redirects (0.97%) count against answerable accuracy. The corresponding Wilson interval is 0.27–3.45%. Zero observed foreign retrieval has a 0.148% upper bound and the answer sample has a 2.497% upper bound. All 50 explicit names in the end-to-end sample used zero LLM calls. The seven calls on unnamed content probes still ended in refusals. The matrix compares every hit, graph identity and context to the local corpus. The answer sample checks foreign probe strings and scope. It cannot detect every possible paraphrase.

The before scores reuse the frozen v2 held-out run. The candidate held-out split ran once in an isolated Docker TestClient with the local Ollama network. After that run the browser test exposed a false block on the generated connective “as opposed to”. A direct record sentence now answers narrowly phrased feature questions when the same adjective appears unambiguously in the verified description. The Hurd browser regression passed. This addition is downstream of the retrieval matrix and matched no held-out question. The held-out set was not replayed. The 60-case results are from the preview before this final quote adjustment.

Use ./tests/isolation.ps1 with negative, matrix or cross. The last mode needs the preview Ollama network. Safety and browser checks use node tests/safety.cjs isolation, node tests/knowledge-guards.cjs, ./tests/targeted.ps1 and ./tests/served.ps1 -Preview -WithBrave. The assembled image also passed the scope, offset, hash and version corruption checks in tests/knowledge-integrity.py with zero model calls.
