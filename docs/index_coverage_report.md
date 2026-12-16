# Index coverage

The [original inventory](isolation/coverage-before.json) and [full watcher rebuild](isolation/coverage-after.json) enumerate every file, source hash, QR payload, resolved artifact, page counts, extracted characters, parents, vectors, BM25, graph, summary, version and error flags. Rebuild used the Docker app with disposable state and the read-only Windows knowledge mount. It rehashed sources and reused verified extraction for identical files. No original file or active identity was replaced.

| Measure | Baseline | Rebuilt |
|---|---:|---:|
| PDFs and artifact IDs |200|200|
| Correct embedded QR → scan API → folder |200|200|
| Catalogue parents + detail entries |689 + 200|689 + 200|
| FAISS vectors |889|889|
| BM25 rows |889|889|
| Graph nodes / edges |1672 / 1472|1672 / 1472|
| Summaries |200|200|
| Missing, stale, orphaned, low-text, unmapped or mismatched |0|0|

The two repeated parent hashes between CMA-135382 and CMA-136510 are still present in distinct PDFs. Each record has its own partition. All 200 IDs were preserved. The isolated watcher advanced the seed's version from 2 to 3. Live versions depend on the deployment's seed setting and its own watcher history. Rebuilding unchanged live data is unnecessary. The bundled seed was built offline. The live watcher reconciles against the mounted folder on startup.

The [ownership trace](isolation/ownership-after.json) identifies page 1 of CMA-165154_Brahma_Shiva.pdf, with chunk IDs and the file digest. This direct record answer required zero model calls. The injected note check used a 1-second poll on a copy. The default is 3 seconds. Larger files or an active chat can take longer.

Reproduce with `./tests/isolation.ps1 coverage` in VS Code. Use a new output directory for a new run.