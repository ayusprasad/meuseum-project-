# Knowledge audit before changes

The running Docker bundle overrides the extracted app with fixes/main.py and compiled Vite assets. The editable original React project is absent. The separate GitHub visitor checkout is preserved.

The read-only SQLite inventory found 200 published originals, 200 distinct normalized payloads, 689 chunks and 378 indexed pages. Only 64 records have a Maker. The PDF inventory below gives files, physical pages, final pages with exactly one matching QR and section counts from 30 shuffled documents (seed 7321). See pdf-audit.jsonl for per-file results. Only the final page was QR-tested, matching the existing importer.

200 578 200 {"Accession number":30,"Date":30,"Culture or place":30,"Materials and technique":30,"Dimensions":30,"Object type":30,"Collection":30,"About the work":30,"ownership history":28,"exhibition history":30,"Curator":29,"Inscription":6,"Maker":6,"About the maker":1}

Offline ingest/__main__.py uses the filename prefix for the ID, reads page-one labelled fields, extracts the largest first image, decodes the rendered final page with ZXing, checks the ID and accepts optional overrides. The last page is excluded. ingest/document.py steps by 180 words, adding 35 preceding words and taking up to 220 from the start position. The fallback summary is generic plus date or place, with three fixed questions. Enrichment is separate. Runtime uploads in ingest/runtime.py use reserved UPL identifiers and stamped QR pages with an approval workflow.

The dashboard sync_catalog upserts MySQL titles, types and sources. dashboard_semantics.load_artifact_facts reads SQLite details and chunks and uses the ID as artifact_no, while the scan API uses the accession number. Both must be preserved. Its publication predicate currently lets any non-uploaded artifact through.

The scope guard and structured exact lookup run before CRAG. LocalModels combines per-ID BGE-small FAISS and BM25 via reciprocal ranks, reranks six candidates with MiniLM. A weak field lookup can try a lexical expansion. Cutoffs default to 0.25 and 0.65 with very-low 0.000014. Ambiguous retrieval goes to a JSON support grader and incorrect retrieval can trigger one rewrite then refusal. No web or roaming is enabled. Scoring and persisted span verification run locally.

The build-ui.cjs artifact patch calls SourceDocuments in source-panel.js with catalogue_payload.documents from scan and artifact routes. The same client links /pdf and the chat dialog uses /source. Remove public file access while retaining scoped page text.

The original server on 8001 began the baseline before editing application code. tests/knowledge-eval.cjs generates 150 vague and 60 paired-relation cases from source fields present verbatim in chunks. A seeded 50/50 split and the separate original 46 cases are checkpointed in baseline_vague.jsonl. The pre-change server lacks resolved intents and exact call counts in its public trace.
