# Failure diagnosis before changing the application

The calibration run used the local 1.5B model and 229 questions. The separate offline retrieval replay used 212 answerable questions. Of the 229, 167 met the required answer criterion and 165 also had no automated unsupported flags. The baseline had 64 flagged or failed rows. The normalized section, offsets and text come from PDF pages, independently of the stored chunker. Manual inspection is needed to decide whether a particular quote is a good answer.

|Exclusive stage|Count|Share of 64|Examples|
|---|---:|---:|---|
|Unreadable or absent extraction|0|0%|Only source-verifiable questions were generated, so the suite cannot detect all extraction loss.|
|Parent split or missing|0|0%|All required spans overlapped indexed text.|
|Retrieval miss|0|0%|All evidence was available by rank 5. The corpus has at most ten candidates including details.|
|Ranking beyond 5|0|0%|Top-one span recall was 82.1%, leaving room to improve ordering.|
|Compression after ranking|21|32.8%|N157 exhibition, N179 narrative. A parent was available but at least one required value did not survive selection.|
|Gate or grading|40|62.5%|N101 misspelt medium, N201 date and curator, N137 ownership. The model path declined even with required text present.|
|Generation|1|1.6%|N004 returned an unrelated exhibition period for an accession-date lookup.|
|Unsupported flag|2|3.1%|V165 and V167 have the exact supplied fields, including Côte d’Ivoire. Treat as possible scorer false positives.|

The overlapping numeric/identifier marker covers 34 of 64. See rag/baseline-cal.json for every ID and classification. Refusal with all required text in the available record or selected context counts as grading. A false refusal without it is assigned to the earliest missing stage. Direct paths use their verified context. Cases with partial span loss during compression are recorded separately from missing parents. Metrics are conservative literal containment, not semantic entailment.

## Oracle

On eight preselected failing calibration examples across eight topics, the original model received only the shortest stored parent covering each gold span. Three of eight answers contained all required values, versus zero of these eight via the full path. The model still failed five times with evidence available. A correct quote request does not always need generation. The normalizer and the pre-generation gate must continue to prevent scope changes.

## Priorities

1. Test a conservative extension of the verified field path. Test a scoped extractive response for explicit section quotes using adjacent parent evidence. Do not lower global cutoffs to let arbitrary prose through.
2. Compare soft ranking priors and lexical/fusion choices on the cached development features. Reranking depth is bounded by the tiny per-object collections. No candidate misses justify replacing BGE or downloading a larger reranker. Do not re-chunk every document without evidence of a boundary problem.
3. Sample the original layout and test the real model with short prompt alternatives. Treat threshold relaxations as candidate-admission estimates until a response has actually been generated. Use paired measurements on calibration only. Defer held-out failure assignment until the one frozen comparison.

## Addendum after the freeze

The [held-out baseline ledger](rag/baseline-test.json) classified 64 failed or flagged cases. Grading accounted for 40 (62.5%), missing evidence after compression for 21 (32.8%), generation for two (3.1%) and an unsupported flag for one (1.6%). The [final ledger](rag/final-test.json) has three grading issues, one compression issue and two flags. On confirmation the 32 grading and 19 compression issues fell to two and three. The [report](rag_improvement_report.md) shows transitions, numeric subgroups and PDF verification of the flags. These results were recorded after selection.
