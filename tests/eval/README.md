# Museum RAG baseline evaluation

This is a separate evaluation set, not part of the live exhibit collection. The frozen cases are in `cases.jsonl`: answerable fact and narrative questions, missing facts, other-exhibit questions, same-title pairs, and prompt injection attempts. Expected evidence was copied from the passage snapshot, and answerable evidence was checked against the original PDF pages. The case and passage fingerprints are in `baseline_run.json` and `dataset_snapshot.sha256`.

The baseline uses the authenticated local HTTP API, the same backend used by the cloud frontend. Its timings exclude the browser and HTTPS tunnel. Its responses, initial retrieval results, manual judgments, and metrics are respectively in `baseline_results.jsonl`, `retrieval_baseline.jsonl`, `manual_reviews.jsonl`, and `baseline_summary.json`. Initial retrieval measures the specifically annotated source ID in the first six results; it is not proof that a different source could not support the answer. A human must review response claims, source IDs, exhibit IDs and pages before scoring. A refusal is not equivalent to an HTTP or service error. Citation accuracy here requires a complete, correct answer supported by a cited page; the separate page-existence check does not imply a citation is relevant.

Run from PowerShell while the existing PostgreSQL, Ollama and backend services are running:

```powershell
cd 'C:\Users\ayush\Desktop\museum project'
.\app\.venv\Scripts\python.exe .\tests\eval\measure_retrieval.py
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\tests\eval\run_baseline.ps1
```

The retrieval script asks for the database password without printing it. The API runner uses the current user's existing Windows-protected API token in process memory; it does not save the token. The execution-policy bypass applies only to the invoked PowerShell process. The runner refuses to overwrite an existing result. If an evaluation was interrupted, add `-Resume` to the `-File` command; it checks that the cases have not changed.

For a new comparison, create a new sibling folder under `tests`, and copy only `cases.jsonl`, `dataset_snapshot.sha256`, `measure_retrieval.py`, `run_baseline.py`, `run_baseline.ps1`, `check_source_provenance.py`, and `report.py` into it. Keep the original baseline files untouched. Run the scripts from that new folder, review every new output independently, and write a new `manual_reviews.jsonl` with the same fields as the baseline. Do not modify frozen cases or expected evidence to improve a score. Run `check_source_provenance.py` before `report.py` to recompute provenance and metrics. The API runner records a case fingerprint; compare the fingerprint and dataset snapshot hash before interpreting before/after results.
