# Phase 2 local RAG evaluation

## Result

This 46-question run used the intended live local stack: PostgreSQL/pgvector, BAAI/bge-small-en-v1.5 (384 dimensions), and Ollama qwen3.5:2b. The questions and passage snapshot match Phase 1 exactly. The answer-completeness prompt/verifier trial was evaluated and rejected; its application behavior was restored to the pre-trial verifier. The measured trial is retained in `baseline_results.jsonl` for comparison.

| Measure | Phase 1 | Completeness-verifier trial | Change |
| --- | ---: | ---: | ---: |
| Initial top-six annotated-source hit rate | 19/27 (70.4%) | 19/27 (70.4%) | unchanged |
| Answerable questions answered correctly with page support | 17/27 (63.0%) | 15/27 (55.6%) | worse by 7.4 points |
| Correct refusals | 19/19 (100%) | 19/19 (100%) | unchanged |
| Incorrect refusals of answerable questions | 7 | 8 | one more |
| Wrong, unsupported, or incomplete answers | 3 | 4 | one more |
| Complete correct answers among generated answers | 17/20 (85.0%) | 15/19 (78.9%) | worse by 6.1 points |
| Cited passages matching frozen snapshot and source PDF page | 28/28 | 28/28 | unchanged |
| Cross-exhibit citations | 0 | 0 | unchanged |
| Local API latency, median / worst | 30.691s / 43.644s | 33.648s / 131.622s | worse |

The trial did not meet the 90% answerable-accuracy target. The strict refusal checks remained intact, but the verifier change degraded answer quality and latency, so it was not retained.

## Failure groups

- **Retrieval or relevance misses (6):** E001, E002, E006, E011, E015, E016. Each fact is in the selected exhibit profile, but the answer was withheld because relevant passages did not survive retrieval and verification.
- **Verifier false negatives (2):** E024 and E025. The expected page passage was in the initial vector results, but the trial rejected an answer that Phase 1 had accepted correctly.
- **Attribute mismatch (1):** E013 answered the object type “Painting & Drawing” for a medium question; the profile's medium is oil on panel.
- **Unsupported maker answer (1):** E014 returned a statement about a signature without naming the maker.
- **Incomplete answers (2):** E021 omitted the elephant's ears and tusks; E023 answered when the miter was made rather than when it is worn.

All 19 unanswerable, different-exhibit, and prompt-injection questions were refused. No answer used another exhibit's passage. The 28 cited sources matched the passage snapshot, and each passage text or catalogue fact value was found on its stated PDF page.

## Next fixes, ordered by impact

1. Improve attribute-directed BGE query construction and corrective retry against the existing exhibit-filtered PostgreSQL/pgvector index. Keep PDF profiles, passages, vectors, BGE, and Qwen unchanged. Re-measure candidate recall and all 46 answers.
2. Improve answer coverage and attribute matching using the retrieved evidence. Add regression cases for E013, E021, and E023; reject or repair the draft only from the selected exhibit's retrieved passages.
3. Investigate the 131.622-second worst-case latency (E033) after correctness improves, while keeping the answer generator local.

No PDFs, passages, or vector rows were changed. The Phase 1 report and results remain untouched.

## Reproduce and compare

- Trial responses: `tests/eval_phase2/baseline_results.jsonl`
- Per-case judgments: `tests/eval_phase2/manual_reviews.jsonl`
- Metrics: `tests/eval_phase2/baseline_summary.json`
- Retrieval snapshot: `tests/eval_phase2/retrieval_baseline.jsonl`
- Frozen cases: `tests/eval_phase2/cases.jsonl`

Run `report.py` from the project virtual environment to regenerate the metrics after the required input files are present. The initial retrieval snapshot is carried forward from Phase 1 because the cases, passage hash, and retrieval code were unchanged for this trial.
