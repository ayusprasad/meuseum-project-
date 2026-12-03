# Phase 2 comparison run

This folder is a clean copy of the frozen Phase 1 cases and scripts. It is separate from the live collection and leaves the Phase 1 results untouched. Do not edit the cases or expected evidence. The Phase 1 initial retrieval results are carried forward as `retrieval_baseline.jsonl`: both case-file and passage-snapshot SHA-256 hashes match exactly, and the Phase 2 diff leaves `retrieve()` and BGE embedding code unchanged. Re-run the measurement if the vector index or retrieval code changes.

First, run the PostgreSQL loopback configuration script from an elevated PowerShell window if it has not already been applied. Then start the updated local API and demo tunnel from a normal PowerShell window:

```powershell
cd 'C:\Users\ayush\Desktop\museum project'
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\start_cloud_backend.ps1 -RestartApi -QuickTunnel
```

Enter the database password only at its prompt and keep that PowerShell window open. The current Quick Tunnel URL is copied to the clipboard and saved only under the ignored `local_llm\private` directory.

In a second PowerShell window, run the full local API evaluation:

```powershell
cd 'C:\Users\ayush\Desktop\museum project'
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\tests\eval_phase2\run_baseline.ps1
```

The initial retrieval results are carried forward from Phase 1 because the frozen case and passage snapshot hashes match and the Phase 2 fix leaves retrieval and BGE encoding unchanged. Re-measure if the index or retrieval code changes. The 46-question API evaluation uses the current Windows-protected bearer token in process memory and can take a while. The carried-forward `retrieval_baseline.jsonl` and new `baseline_results.jsonl` and `baseline_run.json` are stored only in this folder. Never run it against the Phase 1 `tests\eval` folder because that would conflict with the frozen baseline outputs.

After the run, check all emitted citations against the frozen dataset and PDF pages:

```powershell
.\app\.venv\Scripts\python.exe .\tests\eval_phase2\check_source_provenance.py
```

Then manually review each response against its question and cited passage and save `manual_reviews.jsonl` here. Use the same fields and outcome labels as `tests\eval\manual_reviews.jsonl`. Finally run `report.py`. A refusal is not an answer, page existence alone does not establish support, and an answer that omits a requested part is incorrect. Compare the generated summary with the untouched Phase 1 `baseline_summary.json`.

## First Phase 2 change under review

The local verifier now separately requires factual support and complete coverage of every requested question part. It also calls out common attribute mismatches such as object category versus medium and creation date versus occasion of use. The code regression tests cover the fail-closed behavior when either check fails. This change remains provisional until the complete 46-question review shows its effect.
