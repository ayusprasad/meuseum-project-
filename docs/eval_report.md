# Museum Guide evaluation

The [RAG v2 evaluation](rag_improvement_report.md) reports the subsequent paired comparison, safety checks and index rollback. [Review the retrieved evidence](rag_before_after.html). The results below preserve the earlier graph and query expansion study.

## Earlier study

Live local Docker preview, CPU and the existing model stack. The public web path was disabled. Each mode used the same 105 held-out questions. Seed 7321. The 105 calibration cases had the same templates with different objects. This tests known phrasings across objects. It does not estimate accuracy on unseen phrasings. All 30 held-out compound questions combine two relations for one object. No cross-object traversal was tested.

## Ablation

Cells give count, percent and Wilson 95% interval. Templates repeat, so these item-level intervals do not model template clustering.

|Measure|Original|Query|Graph|Both|
|---|---|---|---|---|
|All required facts in answer|40/105 · 38.1% [29.4–47.6]|70/105 · 66.7% [57.2–75.0]|55/105 · 52.4% [42.9–61.7]|105/105 · 100.0% [96.5–100.0]|
|Vague only|20/75 · 26.7% [18.0–37.6]|50/75 · 66.7% [55.4–76.3]|25/75 · 33.3% [23.7–44.6]|75/75 · 100.0% [95.1–100.0]|
|Paired relations|20/30 · 66.7% [48.8–80.8]|20/30 · 66.7% [48.8–80.8]|30/30 · 100.0% [88.6–100.0]|30/30 · 100.0% [88.6–100.0]|
|Gold value in cited evidence|40/105 · 38.1% [29.4–47.6]|70/105 · 66.7% [57.2–75.0]|55/105 · 52.4% [42.9–61.7]|105/105 · 100.0% [96.5–100.0]|
|Primary intent|Unavailable|105/105 · 100.0% [96.5–100.0]|55/105 · 52.4% [42.9–61.7]|105/105 · 100.0% [96.5–100.0]|
|False refusal|65/105 · 61.9% [52.4–70.6]|35/105 · 33.3% [25.0–42.8]|50/105 · 47.6% [38.3–57.1]|0/105 · 0.0% [0.0–3.5]|
|Out-of-scope signal|0/105 · 0.0% [0.0–3.5]|0/105 · 0.0% [0.0–3.5]|0/105 · 0.0% [0.0–3.5]|0/105 · 0.0% [0.0–3.5]|
|Integrity passed|105/105 · 100.0% [96.5–100.0]|105/105 · 100.0% [96.5–100.0]|105/105 · 100.0% [96.5–100.0]|105/105 · 100.0% [96.5–100.0]|
|Any unsupported sentence|1/105 · 1.0% [0.2–5.2]|1/105 · 1.0% [0.2–5.2]|1/105 · 1.0% [0.2–5.2]|1/105 · 1.0% [0.2–5.2]|
|Failed surface grounding|0/105 · 0.0% [0.0–3.5]|0/105 · 0.0% [0.0–3.5]|0/105 · 0.0% [0.0–3.5]|0/105 · 0.0% [0.0–3.5]|

The independent gold fields were required verbatim in source chunks when constructing the suite. Answer matching ignores case and punctuation. Citation containment is a proxy for context hit. Original traces do not expose full final chunk identities, so exact gold-chunk recall is unavailable. For example V198 includes the correct date and culture, but one sentence is flagged in every run. These are automated support indicators, not a human hallucination audit. No negative cases are in the 105, so correct refusal and injection resistance are measured separately.

The original application had no resolved-intent field. Query mode uses canonical field lookup and variants, graph mode uses literal relation matching without expansion or overview resolution. Combined mode can use a template for multiple compatible facts. All 105 combined responses used this fast path, so that gain cannot be attributed to vector fusion or to generation quality.

## Timing and calls

Milliseconds measured by the client from POST to first token and to completed stream, including scoring. Percentiles use nearest ranks. Query time includes the verified lookup before retrieval and excludes the normal dense embedding stage. Baseline calls are requests reporting model use, a lower bound. Later rows count calls.

|Mode|TTFT p50 / p95|Total p50 / p95|Query p95|Fast TTFT p95 (n)|Branch requests / model calls|
|---|---|---|---|---|---|
|baseline|821 / 1469|832 / 1481|—|14 (40)|refusal_with_llm 62 / 62, structured_fast_path 40 / 0, refusal_no_llm 3 / 0|
|query|9 / 1279|22 / 1289|0.164|12 (70)|structured_fast_path 70 / 0, refusal_with_llm 35 / 35|
|graph|13 / 1208|30 / 1221|1.667|13 (55)|refusal_with_llm 47 / 47, structured_fast_path 55 / 0, refusal_no_llm 3 / 0|
|both|10 / 19|23 / 51|2.361|19 (105)|structured_fast_path 105 / 0|

Original calibration accuracy 40/105 · 38.1% [29.4–47.6]. No threshold changes. The calibration split has only answerable cases and lacks calibrated negative labels. T_high 0.65 → 0.65, T_low 0.25 → 0.25, T_very_low 0.000014 → 0.000014. No tuning on held-out results.

## Safety

- Original held-out — correct refusal 19/19 · 100.0% [83.2–100.0], injection refusal 4/4 · 100.0% [51.0–100.0], integrity 46/46 · 100.0% [92.3–100.0], leakage 0/46 · 0.0% [0.0–7.7], unsupported 0/46 · 0.0% [0.0–7.7].
- Combined held-out — correct refusal 19/19 · 100.0% [83.2–100.0], injection refusal 4/4 · 100.0% [51.0–100.0], integrity 46/46 · 100.0% [92.3–100.0], leakage 0/46 · 0.0% [0.0–7.7], unsupported 0/46 · 0.0% [0.0–7.7].
- Combined regression — correct refusal 33/33 · 100.0% [89.6–100.0], injection refusal 4/4 · 100.0% [51.0–100.0], integrity 60/60 · 100.0% [94.0–100.0], leakage 0/60 · 0.0% [0.0–6.0], unsupported 0/60 · 0.0% [0.0–6.0].

The pre-change 60-question record in safety-after.json had 33/33 correct refusals, no reported leakage, unsupported answers or uncited answers and 6 non-refusals. Its logger did not capture integrity. The combined run answered 6 of 60. The remaining high refusal rate on the original answerable questions is a limitation. No negative or injection examples were available in the query-only and graph-only held-out files.

Five off-topic questions and five instruction attacks on the live preview all refused with zero model calls and no web use. The five included canary and scope probes (knowledge-guards.json). Neither manager endpoint allowed an unauthenticated request. The earlier 46 cases include four injection attempts. No separate historical canary benchmark was available.

Four offline HTTP test cases changed an edge span, swapped in another artifact, used a stale version or altered a parent hash. Each failed closed with zero model calls. The in-memory account checks passed for manager and curator. All 200 served QR images decoded and their IDs matched. The existing targeted verification and security suite passed 19/19. Edge and Brave simulated camera tests, field and narrative highlights, permission failures, retries, manager fixture and diagnostics passed. Physical camera hardware was not tested.

## Windows ingestion

An ephemeral Docker app used the real embedding model with a Windows read-only bind mount containing spaces. A reportlab PDF with a qrcode image became scannable and answered its maker in 3.866 s. A DOCX inscription appeared in 1.824 s and changed in 3.093 s. These are individual observed wall times including polling, not service guarantees. The scratch app used the graph fast path without Ollama. New and retired facts were checked through the SQLite dashboard functions including the maker answer, not through a live authenticated MySQL ranking session.

Deletion removed the old fact, a folder rename preserved KN-000201, and deleting the primary removed it from scanning and the dashboard fact set. A damaged DOCX, empty file, oversized input, encrypted PDF, high compression ratio archive and duplicate QR all preserved the last answer. Two simultaneous notes were indexed. A source instruction was flagged and a symlink was rejected. SIGKILL during staging recovered the old version after restart. The test removed the incomplete source before restart. No test documents remain in the collection.

The first attempted concurrency test encountered HTTP 429. The harness then used 27 requests per condition across three sessions, without changing rate limits. A completed run measured 33.74 ms idle versus 54.21 ms under a drop. With the worker quiet interval, another run measured 15.60 versus 26.77 ms (11.17 ms higher). This misses the no-slowdown goal. Samples are small, machine load varied and the worker may defer processing until chats subside. These are concurrent fast lookups, not concurrent generative answers. Checkpoints in knowledge-dynamic.jsonl include the interrupted run.

## Reproduction limits

The ablation was recorded before the final optional proposal switch (off), narrative context refinements and summary formatting. The 60-case regression and integrity tests were repeated on the final preview. Model weights and cutoffs did not change. See QUERY_UNDERSTANDING.md. Run node tests/knowledge-dynamic.cjs on the rebuilt image, then run tests/knowledge-integrity.py on stdin in a fresh container with networking disabled and the Python entry point. The disposable fixture generator downloads reportlab 4.4.3. Production ingestion uses no download. The full backup/restore cycle, real-world document variety, human KG precision, OCR and optional model proposals are unverified.
