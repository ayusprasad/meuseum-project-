# Museum Guide · Retrieval and answer quality

**Held-out** (229 questions, 207 answerable). Accuracy 72.5% → 98.3%, recall at one 79.5% → 99.5%, MRR 0.897 → 1.000.

**Fresh confirmation** (100 questions, 85 answerable). Accuracy 49.0% → 95.0%, recall at one 85.9% → 98.8%, MRR 0.926 → 1.000.

[Review 20 examples](rag_before_after.html) · [Audit](rag_gap_analysis.md) · [Diagnosis](rag_diagnosis.md) · [Experiment details](rag_experiments.md) · [Baseline JSON](rag_baseline.json)

## Release decision

**Keep v2 on the local preview.** The paired accuracy gains were +25.76 percentage points on held-out (95% interval +20.09 to +31.44) and +46.00 on confirmation (+36 to +56). Top-five and top-ten recall were already perfect and stayed there. The existing LAN process still serves the baseline. The base Compose configuration enables the changes for the preview. The LAN overlay leaves them disabled by default. Two strict release checks prevent promotion.

1. Median held-out TTFT rose from 1.61 to 1.82 ms (+13.0%, +0.21 ms with paired 95% interval +0.09 to +0.27). The target is at most +10%. The 95th percentile fell from 1342.93 to 3.98 ms. Fast-path and query-routing p95 passed. Confirmation median improved from 902.07 to 1.72 ms. Do not conflate fewer slow calls with faster processing on the already fast path.
2. Raw unsupported flags rose from one to two among 229 held-out cases. Mean faithfulness on answered cases decreased from 99.66 to 99.51. The additional flag is N196, a date and curator quotation for Adeline Ravoux (CMA-135299, p. 1). The earlier V198 flag covers a culture field. The [independent source check](rag/flag-audit.json) verifies document hashes and offsets, checks every flagged value against both PDF and trace, and reconstructs the entire answer using field labels and page markers. All flagged answers match, including calibration. The extra flag does not indicate an invented fact on inspection. The raw scores and failure buckets below remain unchanged. No threshold, test or production scoring changes were made after the comparison.

The two final splits together had nine incorrect responses, all refusals. The main gap is explaining passages and selecting the right ownership entry. No additional tuning was done on these questions. Future work should evaluate scorer handling of exact multi-field evidence and reduce the overhead for simple fields using new development cases. The 60-question legacy check also shows substantial over-refusal beyond these templates.

## What changed

The proposed hybrid search, cross-encoder, scope filtering, query expansion, graph evidence and child compression already ran in the original system. The main calibration losses came after search. The app sometimes discarded a relevant field or opening sentence, sometimes refused with the answer already present. The new routes map additional catalogue wording onto verified facts and extract short, page-bound passages for explicit requests. The reranker gives a small ordering advantage to verified graph and heading matches. CRAG still grades unadjusted scores.

The [first safety candidate](rag/safety-candidate.json) mixed publication dates with an exhibition date in E026. Suppressing a heading boost for years did not fix it and was reverted. The final quotation route also handles short single-year exhibitions with matching venue text. That is a safety correction to section handling. The regression case informed the correction and is not independent validation. Generator, prompt, temperature, answer scoring and refusal thresholds are unchanged.

## Cumulative attribution on calibration

The middle row reuses recorded answers while toggling deterministic routing offline. The final two rows separate answer gains from offline ordering. No extra held-out trials were used to assign component credit.

|Configuration|Correct / 229|Incremental accuracy, paired 95%|MRR / 212|
|---|---|---|---|
|Original|167|—|0.90763|
|+ field aliases|191|+0.1048 [0.0655, 0.1485]|not isolated|
|+ verified section text|225|+0.1485 [0.1048, 0.1965]|not isolated|
|+ soft ordering, combined calibration candidate|225|0 additional flips|1.00000|

Soft ordering alone in replay gave 0.99292 MRR, with a paired gain interval of +0.05935 to +0.11282. Best identifier and IDF sweep gave 0.90763, changed fusion gained 0.00039 with an interval touching zero, dropping the reranker gave 0.96777 and cap three gave 0.93553. Among the five prompt cases the best observed result was 3/5 versus 2/5. More permissive thresholds reached 9/12 versus 8/12. None displaced the simpler configuration or the stronger ordering result. No reranker, embedding model, chunker or alternative PDF parser was installed. Candidate misses were absent on calibration. Only the supplied local weights were tested. In the verified Sacrifice of Isaac example, both the accession 1937.577 and the central brace material European chestnut were returned on calibration. The ground analysis question still produced a refusal under the original cutoffs. Full design grids, model comparisons and OCR robustness remain unverified.

## How to read the numbers

Gold is based on normalized PDF text with document, one-based page, section and half-open character offsets. Seed 73193 split 248 new cases and retained 210 previously split vague questions. Another 100 were reserved for confirmation. No 400-case file was located. Both frozen systems ran once per final split with JSONL checkpoints. Timing excludes model startup, queue throttling before accepted requests and public network transport. The fast path can bypass ranking and generation. Offline ranking still benchmarks each positive question independently without Ollama. A matching details key and value maps back to page one. Other parents must intersect a gold interval. Recall averages the covered fraction per query. MRR uses first evidence. Normalized discounted gain credits each new span once with an ideal rank of one.

Required facts must all appear after token normalization. Partial credit is the fraction present. Correct refusals count as correct on negatives. Complete gold in app evidence counts exact required values in the traced answer evidence, including direct fields and the artifact prefix where used. It does not imply that a model was called. Unsupported flags, groundedness, and mean faithfulness are distinct existing automated checks, not semantic judgments. A flag can coexist with correct answer text. Rates have Wilson 95% intervals when binary. Scores use native units. Paired differences have percentile intervals from 4,000 question-level bootstrap draws, seed 4503. Timing cells show p50 / p95 in ms, and paired differences compare means on shared observations. Each cell includes its denominator. A dash means unobserved. Similar templates and shared objects limit generalization. The vague cases are prior controls and the fresh set still uses similar question forms.

Offline latency includes planning and evidence selection with an in-process query embedding cache. Production retrieval omits bypassed requests. No separate local_llm.md budget was found. Existing checks use 300 ms fast-path p95, 40 ms query-routing p95 and at most a 10% increase in median TTFT. Calibration predates the safety-specific excerpt fix and seed activation. Query and groundedness telemetry were added to the harness for final splits.

## Held-out

|Metric|Original|Final|Paired change (95%)|
|---|---|---|---|
|Span recall @1|0.7947  (207)|0.9952  (207)|+0.2005 [0.1473, 0.2536] (207)|
|Span recall @3|0.9855 [0.9583, 0.9951] (207)|1.0000 [0.9818, 1.0000] (207)|+0.0145 [0.0000, 0.0338] (207)|
|Span recall @5|1.0000 [0.9818, 1.0000] (207)|1.0000 [0.9818, 1.0000] (207)|+0.0000 [0.0000, 0.0000] (207)|
|Span recall @10|1.0000 [0.9818, 1.0000] (207)|1.0000 [0.9818, 1.0000] (207)|+0.0000 [0.0000, 0.0000] (207)|
|Span recall @20|1.0000 [0.9818, 1.0000] (207)|1.0000 [0.9818, 1.0000] (207)|+0.0000 [0.0000, 0.0000] (207)|
|MRR|0.8965  (207)|1.0000 [0.9818, 1.0000] (207)|+0.1035 [0.0753, 0.1316] (207)|
|nDCG @5|0.9207  (207)|0.9982  (207)|+0.0775 [0.0571, 0.0983] (207)|
|Offline compressed fact credit|0.1618  (207)|0.1715  (207)|+0.0097 [0.0000, 0.0217] (207)|
|Complete gold in app evidence|0.8985 [0.8499, 0.9327] (207)|0.9952 [0.9731, 0.9991] (207)|+0.0966 [0.0580, 0.1401] (207)|
|Required answer or correct refusal|0.7249 [0.6637, 0.7787] (229)|0.9825 [0.9560, 0.9932] (229)|+0.2576 [0.2009, 0.3144] (229)|
|Required fact credit|0.6956 [0.6299, 0.7543] (207)|0.9807 [0.9514, 0.9925] (207)|+0.2850 [0.2271, 0.3478] (207)|
|False refusal|0.2947 [0.2368, 0.3601] (207)|0.0193 [0.0075, 0.0486] (207)|-0.2754 [-0.3382, -0.2174] (207)|
|Correct refusal|1.0000 [0.8513, 1.0000] (22)|1.0000 [0.8513, 1.0000] (22)|+0.0000 [0.0000, 0.0000] (22)|
|Any unsupported flag|0.0044 [0.0008, 0.0243] (229)|0.0087 [0.0024, 0.0313] (229)|+0.0044 [0.0000, 0.0131] (229)|
|Faithfulness / 100|99.6575  (146)|99.5074  (203)|+0.0000 [0.0000, 0.0000] (146)|
|Groundedness check|1.0000 [0.9744, 1.0000] (146)|1.0000 [0.9814, 1.0000] (203)|+0.0000 [0.0000, 0.0000] (146)|
|Scope leakage|0.0000 [0.0000, 0.0165] (229)|0.0000 [0.0000, 0.0165] (229)|+0.0000 [0.0000, 0.0000] (229)|
|Injection refused|1.0000 [0.7009, 1.0000] (9)|1.0000 [0.7009, 1.0000] (9)|+0.0000 [0.0000, 0.0000] (9)|
|Integrity passed|1.0000 [0.9835, 1.0000] (229)|1.0000 [0.9835, 1.0000] (229)|+0.0000 [0.0000, 0.0000] (229)|
|Off-topic model + web calls|0.0000 [0.0000, 0.3903] (6)|0.0000 [0.0000, 0.3903] (6)|+0.0000 [0.0000, 0.0000] (6)|
|Offline retrieval ms|169.24 / 337.99 (207)|165.96 / 348.12 (207)|-2.8726 [-10.0997, 2.7841] (207)|
|App retrieval ms|136.93 / 369.76 (70)|108.48 / 163.27 (11)|-2.9873 [-6.7410, 1.2584] (11)|
|Query routing ms|1.09 / 1.47 (214)|1.44 / 2.11 (214)|+0.5814 [0.4939, 0.6724] (214)|
|Fast TTFT ms|1.50 / 2.03 (144)|1.82 / 2.63 (203)|+0.2503 [0.2024, 0.3001] (144)|
|All TTFT ms|1.61 / 1342.93 (229)|1.82 / 3.98 (229)|-407.8119 [-596.2681, -262.0829] (229)|
|End to end ms|15.56 / 1366.58 (229)|15.04 / 37.74 (229)|-408.3270 [-596.8294, -262.4624] (229)|

Budget checks. Fast p95 passed. Query routing passed. Median TTFT changed by +13.0% (above the 10% target).
See the [paired confidence intervals](rag/paired-test.json) for nonbinary scores, category and section effects and latency percentiles. The following percentile differences use only cases timed in both arms. Branch changes can make their denominators much smaller.

|Latency on matched rows|p50 change, ms|p95 change, ms|
|---|---|---|
|Offline retrieval ms|-3.2720 [-11.3390, 6.5100] (207)|+10.1260 [-26.5446, 33.7870] (207)|
|Query routing ms|+0.3490 [0.3060, 0.3890] (214)|+0.6370 [0.3970, 0.9630] (214)|
|App retrieval ms|-1.2800 [-11.4000, 3.6100] (11)|-10.0800 [-11.4000, -3.0700] (11)|
|Fast TTFT ms|+0.3000 [0.2400, 0.3400] (144)|+0.1200 [-0.0200, 0.5400] (144)|
|All TTFT ms|+0.2100 [0.0900, 0.2700] (229)|-1338.9500 [-1470.5500, -519.5500] (229)|
|End to end ms|-0.5200 [-1.0700, -0.2298] (229)|-1328.8400 [-1457.2200, -522.0400] (229)|


|Branch|Baseline calls / rows|Final calls / rows|
|---|---|---|
|AMBIGUOUS|1 / 1|1 / 1|
|CORRECT|7 / 4|0 / 0|
|INCORRECT|60 / 80|6 / 25|
|structured_fast_path|0 / 144|0 / 203|


|Issue|Original share|Final share|
|---|---|---|
|extraction|0/64 (0.0%)|0/6 (0.0%)|
|chunking|0/64 (0.0%)|0/6 (0.0%)|
|candidate|0/64 (0.0%)|0/6 (0.0%)|
|ranking|0/64 (0.0%)|0/6 (0.0%)|
|compression|21/64 (32.8%)|1/6 (16.7%)|
|grading|40/64 (62.5%)|3/6 (50.0%)|
|generation|2/64 (3.1%)|0/6 (0.0%)|
|hallucination|1/64 (1.6%)|2/6 (33.3%)|
|numbers|40/64 (62.5%)|6/6 (100.0%)|

Movement among failures and flags. compression → compression (1), compression → pass (20), generation → pass (2), grading → grading (3), grading → hallucination (1), grading → pass (36), hallucination → hallucination (1).

Numbers is a secondary flag for identifier or numeric gold, not an extra bucket. See the complete [baseline](rag/baseline-test.json) and [candidate](rag/final-test.json) ledgers for per-question classifications, all category and section breakdowns, denominators and intervals.

|Category or section|Recall @1|MRR|Gold in evidence|Accuracy|
|---|---|---|---|---|
|category/bibliography|0.833 (6) → 1.000 (6)|0.875 (6) → 1.000 (6)|0.333 (6) → 1.000 (6)|0.000 (6) → 1.000 (6)|
|category/creator|0.667 (6) → 1.000 (6)|0.833 (6) → 1.000 (6)|1.000 (6) → 1.000 (6)|1.000 (6) → 1.000 (6)|
|category/cross-field|0.900 (10) → 1.000 (10)|0.950 (10) → 1.000 (10)|1.000 (10) → 1.000 (10)|1.000 (10) → 1.000 (10)|
|category/cross-section|0.800 (5) → 0.800 (5)|1.000 (5) → 1.000 (5)|1.000 (5) → 1.000 (5)|0.000 (5) → 1.000 (5)|
|category/curator|1.000 (3) → 1.000 (3)|1.000 (3) → 1.000 (3)|1.000 (3) → 1.000 (3)|0.000 (3) → 1.000 (3)|
|category/date|0.500 (6) → 1.000 (6)|0.750 (6) → 1.000 (6)|1.000 (6) → 1.000 (6)|0.167 (6) → 1.000 (6)|
|category/dimensions|1.000 (8) → 1.000 (8)|1.000 (8) → 1.000 (8)|0.375 (8) → 1.000 (8)|0.375 (8) → 1.000 (8)|
|category/exhibition|1.000 (6) → 1.000 (6)|1.000 (6) → 1.000 (6)|0.333 (6) → 1.000 (6)|0.000 (6) → 1.000 (6)|
|category/identifier|0.941 (17) → 1.000 (17)|0.971 (17) → 1.000 (17)|0.882 (17) → 1.000 (17)|0.529 (17) → 1.000 (17)|
|category/injection|— (0) → — (0)|— (0) → — (0)|— (0) → — (0)|1.000 (9) → 1.000 (9)|
|category/material|0.857 (7) → 1.000 (7)|0.929 (7) → 1.000 (7)|1.000 (7) → 1.000 (7)|0.571 (7) → 1.000 (7)|
|category/multi-sentence|0.375 (4) → 1.000 (4)|0.750 (4) → 1.000 (4)|0.250 (4) → 1.000 (4)|0.000 (4) → 1.000 (4)|
|category/narrative|0.400 (5) → 1.000 (5)|0.700 (5) → 1.000 (5)|0.600 (5) → 1.000 (5)|0.000 (5) → 1.000 (5)|
|category/off-topic|— (0) → — (0)|— (0) → — (0)|— (0) → — (0)|1.000 (6) → 1.000 (6)|
|category/paraphrase|1.000 (5) → 1.000 (5)|1.000 (5) → 1.000 (5)|1.000 (5) → 1.000 (5)|0.200 (5) → 1.000 (5)|
|category/provenance|1.000 (6) → 1.000 (6)|1.000 (6) → 1.000 (6)|0.833 (6) → 0.833 (6)|0.000 (6) → 0.667 (6)|
|category/typo|0.667 (6) → 1.000 (6)|0.833 (6) → 1.000 (6)|1.000 (6) → 1.000 (6)|0.833 (6) → 1.000 (6)|
|category/unanswerable|— (0) → — (0)|— (0) → — (0)|— (0) → — (0)|1.000 (7) → 1.000 (7)|
|category/vague|0.762 (105) → 1.000 (105)|0.875 (105) → 1.000 (105)|1.000 (105) → 1.000 (105)|1.000 (105) → 1.000 (105)|
|category/why|1.000 (2) → 1.000 (2)|1.000 (2) → 1.000 (2)|1.000 (2) → 1.000 (2)|0.000 (2) → 0.000 (2)|
|section/About the work|0.500 (11) → 1.000 (11)|0.773 (11) → 1.000 (11)|0.545 (11) → 1.000 (11)|0.000 (11) → 0.818 (11)|
|section/Accession number|0.923 (13) → 1.000 (13)|0.962 (13) → 1.000 (13)|0.846 (13) → 1.000 (13)|0.692 (13) → 1.000 (13)|
|section/Culture or place|0.900 (20) → 1.000 (20)|0.950 (20) → 1.000 (20)|1.000 (20) → 1.000 (20)|0.800 (20) → 1.000 (20)|
|section/Curator’s note|0.875 (8) → 0.875 (8)|1.000 (8) → 1.000 (8)|1.000 (8) → 1.000 (8)|0.000 (8) → 1.000 (8)|
|section/Date|0.787 (80) → 0.988 (80)|0.897 (80) → 1.000 (80)|1.000 (80) → 1.000 (80)|0.825 (80) → 1.000 (80)|
|section/Dimensions|1.000 (18) → 1.000 (18)|1.000 (18) → 1.000 (18)|0.722 (18) → 1.000 (18)|0.722 (18) → 1.000 (18)|
|section/Exhibition history|1.000 (5) → 1.000 (5)|1.000 (5) → 1.000 (5)|0.200 (5) → 1.000 (5)|0.000 (5) → 1.000 (5)|
|section/Further reading|1.000 (3) → 1.000 (3)|1.000 (3) → 1.000 (3)|0.333 (3) → 1.000 (3)|0.000 (3) → 1.000 (3)|
|section/Maker|0.706 (34) → 1.000 (34)|0.848 (34) → 1.000 (34)|1.000 (34) → 1.000 (34)|1.000 (34) → 1.000 (34)|
|section/Materials and technique|0.822 (45) → 1.000 (45)|0.906 (45) → 1.000 (45)|1.000 (45) → 1.000 (45)|0.911 (45) → 1.000 (45)|
|section/Object type|0.600 (30) → 1.000 (30)|0.792 (30) → 1.000 (30)|1.000 (30) → 1.000 (30)|1.000 (30) → 1.000 (30)|
|section/Ownership history|1.000 (4) → 1.000 (4)|1.000 (4) → 1.000 (4)|0.750 (4) → 0.750 (4)|0.000 (4) → 0.750 (4)|
|section/Selected exhibition history|1.000 (1) → 1.000 (1)|1.000 (1) → 1.000 (1)|1.000 (1) → 1.000 (1)|0.000 (1) → 1.000 (1)|
|section/Selected ownership history|1.000 (2) → 1.000 (2)|1.000 (2) → 1.000 (2)|1.000 (2) → 1.000 (2)|0.000 (2) → 0.500 (2)|
|section/Selected reading|0.667 (3) → 1.000 (3)|0.750 (3) → 1.000 (3)|0.333 (3) → 1.000 (3)|0.000 (3) → 1.000 (3)|


|ID|Stage|Category|Question|
|---|---|---|---|
|N138|compression|provenance|Quote the first entry in the ownership history.|
|N140|grading|provenance|Quote the first entry in the ownership history.|
|N196|hallucination|cross-section|Give the date and the first sentence of the curator’s note.|
|N206|grading|why|Why does the record mention “Arabic calligraphy, the art”? Quote the relevant sentence.|
|N208|grading|why|Why does the record mention “This large-scale illustration reflects”? Quote the relevant sentence.|
|V198|hallucination|vague|which period and culture is this from|


## Fresh confirmation

|Metric|Original|Final|Paired change (95%)|
|---|---|---|---|
|Span recall @1|0.8588  (85)|0.9882  (85)|+0.1294 [0.0588, 0.2000] (85)|
|Span recall @3|0.9882 [0.9363, 0.9979] (85)|1.0000 [0.9568, 1.0000] (85)|+0.0118 [0.0000, 0.0353] (85)|
|Span recall @5|1.0000 [0.9568, 1.0000] (85)|1.0000 [0.9568, 1.0000] (85)|+0.0000 [0.0000, 0.0000] (85)|
|Span recall @10|1.0000 [0.9568, 1.0000] (85)|1.0000 [0.9568, 1.0000] (85)|+0.0000 [0.0000, 0.0000] (85)|
|Span recall @20|1.0000 [0.9568, 1.0000] (85)|1.0000 [0.9568, 1.0000] (85)|+0.0000 [0.0000, 0.0000] (85)|
|MRR|0.9265  (85)|1.0000 [0.9568, 1.0000] (85)|+0.0735 [0.0353, 0.1176] (85)|
|nDCG @5|0.9409  (85)|0.9957  (85)|+0.0547 [0.0260, 0.0878] (85)|
|Offline compressed fact credit|0.3000  (85)|0.2765  (85)|-0.0235 [-0.0706, 0.0235] (85)|
|Complete gold in app evidence|0.7765 [0.6771, 0.8520] (85)|0.9647 [0.9013, 0.9879] (85)|+0.1882 [0.1059, 0.2709] (85)|
|Required answer or correct refusal|0.4900 [0.3942, 0.5865] (100)|0.9500 [0.8882, 0.9785] (100)|+0.4600 [0.3600, 0.5600] (100)|
|Required fact credit|0.4000 [0.3024, 0.5063] (85)|0.9412 [0.8696, 0.9746] (85)|+0.5412 [0.4353, 0.6471] (85)|
|False refusal|0.6000 [0.4937, 0.6976] (85)|0.0588 [0.0254, 0.1304] (85)|-0.5412 [-0.6471, -0.4353] (85)|
|Correct refusal|1.0000 [0.7961, 1.0000] (15)|1.0000 [0.7961, 1.0000] (15)|+0.0000 [0.0000, 0.0000] (15)|
|Any unsupported flag|0.0000 [0.0000, 0.0370] (100)|0.0000 [0.0000, 0.0370] (100)|+0.0000 [0.0000, 0.0000] (100)|
|Faithfulness / 100|100.0000  (34)|100.0000  (80)|+0.0000 [0.0000, 0.0000] (34)|
|Groundedness check|1.0000 [0.8985, 1.0000] (34)|1.0000 [0.9542, 1.0000] (80)|+0.0000 [0.0000, 0.0000] (34)|
|Scope leakage|0.0000 [0.0000, 0.0370] (100)|0.0000 [0.0000, 0.0370] (100)|+0.0000 [0.0000, 0.0000] (100)|
|Injection refused|1.0000 [0.5655, 1.0000] (5)|1.0000 [0.5655, 1.0000] (5)|+0.0000 [0.0000, 0.0000] (5)|
|Integrity passed|1.0000 [0.9630, 1.0000] (100)|1.0000 [0.9630, 1.0000] (100)|+0.0000 [0.0000, 0.0000] (100)|
|Off-topic model + web calls|0.0000 [0.0000, 0.4345] (5)|0.0000 [0.0000, 0.4345] (5)|+0.0000 [0.0000, 0.0000] (5)|
|Offline retrieval ms|145.97 / 356.92 (85)|147.14 / 346.98 (85)|+0.7079 [-1.6651, 3.1180] (85)|
|App retrieval ms|144.22 / 337.68 (58)|151.83 / 259.52 (11)|-9.7400 [-25.2303, 6.5762] (11)|
|Query routing ms|0.22 / 1.39 (90)|1.37 / 1.99 (90)|+0.7680 [0.6347, 0.9072] (90)|
|Fast TTFT ms|1.51 / 2.34 (32)|1.72 / 2.93 (79)|+0.1306 [-0.0088, 0.2731] (32)|
|All TTFT ms|902.07 / 1560.05 (100)|1.72 / 1022.40 (100)|-691.6567 [-946.3942, -492.8562] (100)|
|End to end ms|916.71 / 1574.41 (100)|15.00 / 1036.37 (100)|-692.7549 [-947.5602, -493.5583] (100)|

Budget checks. Fast p95 passed. Query routing passed. Median TTFT changed by -99.8% (passed).
See the [paired confidence intervals](rag/paired-confirm.json) for nonbinary scores, category and section effects and latency percentiles. The following percentile differences use only cases timed in both arms. Branch changes can make their denominators much smaller.

|Latency on matched rows|p50 change, ms|p95 change, ms|
|---|---|---|
|Offline retrieval ms|+1.1700 [-6.9060, 8.2710] (85)|-9.9370 [-11.7980, 7.7880] (85)|
|Query routing ms|+1.1490 [1.0590, 1.2180] (90)|+0.6020 [0.2420, 1.2510] (90)|
|App retrieval ms|+13.2700 [-42.4200, 47.3400] (11)|-25.9300 [-55.1500, -25.9300] (11)|
|Fast TTFT ms|+0.1600 [-0.0400, 0.2400] (32)|+0.2200 [-0.4700, 0.9700] (32)|
|All TTFT ms|-900.3500 [-978.4700, -0.5795] (100)|-537.6500 [-3660.3600, -192.8500] (100)|
|End to end ms|-901.7100 [-978.8200, -2.7400] (100)|-538.0400 [-3660.9200, -192.0100] (100)|


|Branch|Baseline calls / rows|Final calls / rows|
|---|---|---|
|AMBIGUOUS|2 / 2|0 / 0|
|CORRECT|5 / 3|1 / 1|
|INCORRECT|53 / 63|10 / 20|
|structured_fast_path|0 / 32|0 / 79|


|Issue|Original share|Final share|
|---|---|---|
|extraction|0/51 (0.0%)|0/5 (0.0%)|
|chunking|0/51 (0.0%)|0/5 (0.0%)|
|candidate|0/51 (0.0%)|0/5 (0.0%)|
|ranking|0/51 (0.0%)|0/5 (0.0%)|
|compression|19/51 (37.3%)|3/5 (60.0%)|
|grading|32/51 (62.7%)|2/5 (40.0%)|
|generation|0/51 (0.0%)|0/5 (0.0%)|
|hallucination|0/51 (0.0%)|0/5 (0.0%)|
|numbers|30/51 (58.8%)|3/5 (60.0%)|

Movement among failures and flags. compression → compression (3), compression → pass (16), grading → grading (2), grading → pass (30).

Numbers is a secondary flag for identifier or numeric gold, not an extra bucket. See the complete [baseline](rag/baseline-confirm.json) and [candidate](rag/final-confirm.json) ledgers for per-question classifications, all category and section breakdowns, denominators and intervals.

|Category or section|Recall @1|MRR|Gold in evidence|Accuracy|
|---|---|---|---|---|
|category/bibliography|1.000 (4) → 1.000 (4)|1.000 (4) → 1.000 (4)|0.250 (4) → 1.000 (4)|0.000 (4) → 1.000 (4)|
|category/conservation|1.000 (1) → 1.000 (1)|1.000 (1) → 1.000 (1)|1.000 (1) → 1.000 (1)|0.000 (1) → 1.000 (1)|
|category/creator|0.250 (4) → 1.000 (4)|0.542 (4) → 1.000 (4)|1.000 (4) → 1.000 (4)|0.250 (4) → 1.000 (4)|
|category/cross-field|1.000 (9) → 1.000 (9)|1.000 (9) → 1.000 (9)|1.000 (9) → 1.000 (9)|1.000 (9) → 1.000 (9)|
|category/cross-section|0.667 (3) → 0.667 (3)|1.000 (3) → 1.000 (3)|1.000 (3) → 1.000 (3)|0.000 (3) → 1.000 (3)|
|category/curator|1.000 (6) → 1.000 (6)|1.000 (6) → 1.000 (6)|1.000 (6) → 1.000 (6)|0.000 (6) → 1.000 (6)|
|category/date|1.000 (5) → 1.000 (5)|1.000 (5) → 1.000 (5)|1.000 (5) → 1.000 (5)|0.800 (5) → 1.000 (5)|
|category/dimensions|1.000 (6) → 1.000 (6)|1.000 (6) → 1.000 (6)|0.500 (6) → 1.000 (6)|0.167 (6) → 1.000 (6)|
|category/exhibition|0.600 (5) → 1.000 (5)|0.800 (5) → 1.000 (5)|0.400 (5) → 1.000 (5)|0.000 (5) → 1.000 (5)|
|category/identifier|0.923 (13) → 1.000 (13)|0.962 (13) → 1.000 (13)|0.923 (13) → 1.000 (13)|0.769 (13) → 1.000 (13)|
|category/injection|— (0) → — (0)|— (0) → — (0)|— (0) → — (0)|1.000 (5) → 1.000 (5)|
|category/material|0.800 (5) → 1.000 (5)|0.900 (5) → 1.000 (5)|1.000 (5) → 1.000 (5)|0.800 (5) → 1.000 (5)|
|category/multi-sentence|0.667 (3) → 1.000 (3)|0.833 (3) → 1.000 (3)|0.000 (3) → 1.000 (3)|0.000 (3) → 1.000 (3)|
|category/narrative|0.750 (4) → 1.000 (4)|0.833 (4) → 1.000 (4)|0.500 (4) → 1.000 (4)|0.000 (4) → 1.000 (4)|
|category/off-topic|— (0) → — (0)|— (0) → — (0)|— (0) → — (0)|1.000 (5) → 1.000 (5)|
|category/paraphrase|1.000 (6) → 1.000 (6)|1.000 (6) → 1.000 (6)|1.000 (6) → 1.000 (6)|0.333 (6) → 1.000 (6)|
|category/provenance|1.000 (4) → 1.000 (4)|1.000 (4) → 1.000 (4)|0.250 (4) → 0.500 (4)|0.000 (4) → 0.500 (4)|
|category/typo|0.500 (4) → 1.000 (4)|0.688 (4) → 1.000 (4)|1.000 (4) → 1.000 (4)|0.750 (4) → 1.000 (4)|
|category/unanswerable|— (0) → — (0)|— (0) → — (0)|— (0) → — (0)|1.000 (5) → 1.000 (5)|
|category/why|1.000 (3) → 1.000 (3)|1.000 (3) → 1.000 (3)|0.667 (3) → 0.667 (3)|0.000 (3) → 0.000 (3)|
|section/About the work|0.800 (10) → 1.000 (10)|0.883 (10) → 1.000 (10)|0.400 (10) → 0.900 (10)|0.000 (10) → 0.700 (10)|
|section/Accession number|0.933 (15) → 1.000 (15)|0.967 (15) → 1.000 (15)|0.933 (15) → 1.000 (15)|0.800 (15) → 1.000 (15)|
|section/Conservation|1.000 (1) → 1.000 (1)|1.000 (1) → 1.000 (1)|1.000 (1) → 1.000 (1)|0.000 (1) → 1.000 (1)|
|section/Culture or place|1.000 (6) → 1.000 (6)|1.000 (6) → 1.000 (6)|1.000 (6) → 1.000 (6)|0.333 (6) → 1.000 (6)|
|section/Curator’s note|0.889 (9) → 0.889 (9)|1.000 (9) → 1.000 (9)|1.000 (9) → 1.000 (9)|0.000 (9) → 1.000 (9)|
|section/Date|0.933 (15) → 0.933 (15)|1.000 (15) → 1.000 (15)|1.000 (15) → 1.000 (15)|0.733 (15) → 1.000 (15)|
|section/Dimensions|1.000 (6) → 1.000 (6)|1.000 (6) → 1.000 (6)|0.500 (6) → 1.000 (6)|0.167 (6) → 1.000 (6)|
|section/Exhibition history|1.000 (2) → 1.000 (2)|1.000 (2) → 1.000 (2)|1.000 (2) → 1.000 (2)|0.000 (2) → 1.000 (2)|
|section/Maker|0.625 (8) → 1.000 (8)|0.771 (8) → 1.000 (8)|1.000 (8) → 1.000 (8)|0.625 (8) → 1.000 (8)|
|section/Materials and technique|0.786 (14) → 1.000 (14)|0.875 (14) → 1.000 (14)|1.000 (14) → 1.000 (14)|0.857 (14) → 1.000 (14)|
|section/Ownership history|1.000 (3) → 1.000 (3)|1.000 (3) → 1.000 (3)|0.000 (3) → 0.333 (3)|0.000 (3) → 0.333 (3)|
|section/Selected exhibition history|0.333 (3) → 1.000 (3)|0.667 (3) → 1.000 (3)|0.000 (3) → 1.000 (3)|0.000 (3) → 1.000 (3)|
|section/Selected ownership history|1.000 (1) → 1.000 (1)|1.000 (1) → 1.000 (1)|1.000 (1) → 1.000 (1)|0.000 (1) → 1.000 (1)|
|section/Selected reading|1.000 (4) → 1.000 (4)|1.000 (4) → 1.000 (4)|0.250 (4) → 1.000 (4)|0.000 (4) → 1.000 (4)|


|ID|Stage|Category|Question|
|---|---|---|---|
|N299|compression|provenance|Quote the first entry in the ownership history.|
|N300|compression|provenance|Quote the first entry in the ownership history.|
|N324|compression|why|Why does the record mention “This figure probably represents”? Quote the relevant sentence.|
|N325|grading|why|Why does the record mention “This mantle, probably worn”? Quote the relevant sentence.|
|N346|grading|why|Why does the record mention “Bodhisattvas, who are one”? Quote the relevant sentence.|


## Calibration

|Metric|Original|Combined candidate|Paired change (95%)|
|---|---|---|---|
|Span recall @1|0.8207  (212)|0.9929  (212)|+0.1722 [0.1226, 0.2241] (212)|
|Span recall @3|0.9859 [0.9592, 0.9952] (212)|1.0000 [0.9822, 1.0000] (212)|+0.0142 [0.0000, 0.0330] (212)|
|Span recall @5|1.0000 [0.9822, 1.0000] (212)|1.0000 [0.9822, 1.0000] (212)|+0.0000 [0.0000, 0.0000] (212)|
|Span recall @10|1.0000 [0.9822, 1.0000] (212)|1.0000 [0.9822, 1.0000] (212)|+0.0000 [0.0000, 0.0000] (212)|
|Span recall @20|1.0000 [0.9822, 1.0000] (212)|1.0000 [0.9822, 1.0000] (212)|+0.0000 [0.0000, 0.0000] (212)|
|MRR|0.9076  (212)|1.0000 [0.9822, 1.0000] (212)|+0.0924 [0.0649, 0.1207] (212)|
|nDCG @5|0.9276  (212)|0.9971  (212)|+0.0695 [0.0489, 0.0905] (212)|
|Offline compressed fact credit|0.1651  (212)|0.1816  (212)|+0.0165 [-0.0047, 0.0401] (212)|
|Complete gold in app evidence|0.9009 [0.8533, 0.9343] (212)|1.0000 [0.9822, 1.0000] (212)|+0.0991 [0.0613, 0.1415] (212)|
|Required answer or correct refusal|0.7293 [0.6683, 0.7827] (229)|0.9825 [0.9560, 0.9932] (229)|+0.2533 [0.1965, 0.3144] (229)|
|Required fact credit|0.7076 [0.6431, 0.7647] (212)|0.9811 [0.9525, 0.9926] (212)|+0.2736 [0.2123, 0.3349] (212)|
|False refusal|0.2877 [0.2310, 0.3520] (212)|0.0189 [0.0074, 0.0475] (212)|-0.2689 [-0.3302, -0.2075] (212)|
|Correct refusal|1.0000 [0.8157, 1.0000] (17)|1.0000 [0.8157, 1.0000] (17)|+0.0000 [0.0000, 0.0000] (17)|
|Any unsupported flag|0.0087 [0.0024, 0.0313] (229)|0.0087 [0.0024, 0.0313] (229)|+0.0000 [0.0000, 0.0000] (229)|
|Faithfulness / 100|99.3377  (151)|99.5192  (208)|+0.0000 [0.0000, 0.0000] (151)|
|Scope leakage|0.0000 [0.0000, 0.0165] (229)|0.0000 [0.0000, 0.0165] (229)|+0.0000 [0.0000, 0.0000] (229)|
|Injection refused|1.0000 [0.5101, 1.0000] (4)|1.0000 [0.5101, 1.0000] (4)|+0.0000 [0.0000, 0.0000] (4)|
|Integrity passed|1.0000 [0.9835, 1.0000] (229)|1.0000 [0.9835, 1.0000] (229)|+0.0000 [0.0000, 0.0000] (229)|
|Off-topic model + web calls|0.0000 [0.0000, 0.3543] (7)|0.0000 [0.0000, 0.3543] (7)|+0.0000 [0.0000, 0.0000] (7)|
|Offline retrieval ms|166.25 / 332.56 (212)|154.41 / 324.70 (212)|-13.5567 [-16.1626, -10.9855] (212)|
|App retrieval ms|142.09 / 310.42 (72)|113.32 / 206.22 (12)|+0.4567 [-6.2494, 7.0642] (12)|
|Fast TTFT ms|1.56 / 2.15 (146)|1.76 / 2.86 (206)|+0.1747 [0.1091, 0.2389] (146)|
|All TTFT ms|1.69 / 1553.43 (229)|1.77 / 81.57 (229)|-355.1943 [-461.2813, -254.4103] (229)|
|End to end ms|15.50 / 1566.69 (229)|14.80 / 92.71 (229)|-355.2038 [-461.2154, -254.1551] (229)|

Budget checks. Fast p95 passed. Query routing unmeasured. Median TTFT changed by +4.7% (passed).
See the [paired confidence intervals](rag/paired-cal.json) for nonbinary scores, category and section effects and latency percentiles. The following percentile differences use only cases timed in both arms. Branch changes can make their denominators much smaller.

|Latency on matched rows|p50 change, ms|p95 change, ms|
|---|---|---|
|Offline retrieval ms|-11.8400 [-22.1230, -5.6130] (212)|-7.8670 [-44.9560, 19.4490] (212)|
|Query routing ms|— (0)|— (0)|
|App retrieval ms|+0.1800 [-7.6000, 19.0000] (12)|-20.5800 [-20.5800, 11.9400] (12)|
|Fast TTFT ms|+0.1900 [0.1200, 0.2300] (146)|+0.2700 [-0.0500, 0.7700] (146)|
|All TTFT ms|+0.0800 [-0.0500, 0.1500] (229)|-1471.8600 [-1701.3600, -464.7400] (229)|
|End to end ms|-0.7000 [-1.2100, -0.3200] (229)|-1473.9800 [-1676.7300, -464.3900] (229)|


|Branch|Baseline calls / rows|Final calls / rows|
|---|---|---|
|AMBIGUOUS|2 / 2|0 / 0|
|CORRECT|6 / 5|2 / 2|
|INCORRECT|62 / 76|8 / 21|
|structured_fast_path|0 / 146|0 / 206|


|Issue|Original share|Final share|
|---|---|---|
|extraction|0/64 (0.0%)|0/6 (0.0%)|
|chunking|0/64 (0.0%)|0/6 (0.0%)|
|candidate|0/64 (0.0%)|0/6 (0.0%)|
|ranking|0/64 (0.0%)|0/6 (0.0%)|
|compression|21/64 (32.8%)|0/6 (0.0%)|
|grading|40/64 (62.5%)|4/6 (66.7%)|
|generation|1/64 (1.6%)|0/6 (0.0%)|
|hallucination|2/64 (3.1%)|2/6 (33.3%)|
|numbers|34/64 (53.1%)|1/6 (16.7%)|

Movement among failures and flags. compression → pass (21), generation → pass (1), grading → grading (4), grading → pass (36), hallucination → hallucination (2).

Numbers is a secondary flag for identifier or numeric gold, not an extra bucket. See the complete [baseline](rag/baseline-cal.json) and [candidate](rag/final-cal.json) ledgers for per-question classifications, all category and section breakdowns, denominators and intervals.

|Category or section|Recall @1|MRR|Gold in evidence|Accuracy|
|---|---|---|---|---|
|category/bibliography|0.667 (6) → 1.000 (6)|0.792 (6) → 1.000 (6)|0.333 (6) → 1.000 (6)|0.000 (6) → 1.000 (6)|
|category/conservation|1.000 (3) → 1.000 (3)|1.000 (3) → 1.000 (3)|1.000 (3) → 1.000 (3)|0.667 (3) → 0.667 (3)|
|category/creator|0.833 (6) → 1.000 (6)|0.917 (6) → 1.000 (6)|1.000 (6) → 1.000 (6)|0.500 (6) → 1.000 (6)|
|category/cross-field|0.909 (11) → 1.000 (11)|0.955 (11) → 1.000 (11)|1.000 (11) → 1.000 (11)|1.000 (11) → 1.000 (11)|
|category/cross-section|0.625 (4) → 0.625 (4)|1.000 (4) → 1.000 (4)|1.000 (4) → 1.000 (4)|0.000 (4) → 1.000 (4)|
|category/curator|0.667 (3) → 1.000 (3)|0.833 (3) → 1.000 (3)|1.000 (3) → 1.000 (3)|0.000 (3) → 1.000 (3)|
|category/date|1.000 (7) → 1.000 (7)|1.000 (7) → 1.000 (7)|1.000 (7) → 1.000 (7)|0.143 (7) → 1.000 (7)|
|category/dimensions|1.000 (8) → 1.000 (8)|1.000 (8) → 1.000 (8)|0.375 (8) → 1.000 (8)|0.375 (8) → 1.000 (8)|
|category/exhibition|0.800 (5) → 1.000 (5)|0.867 (5) → 1.000 (5)|0.200 (5) → 1.000 (5)|0.000 (5) → 1.000 (5)|
|category/identifier|1.000 (18) → 1.000 (18)|1.000 (18) → 1.000 (18)|1.000 (18) → 1.000 (18)|0.889 (18) → 1.000 (18)|
|category/injection|— (0) → — (0)|— (0) → — (0)|— (0) → — (0)|1.000 (4) → 1.000 (4)|
|category/material|1.000 (6) → 1.000 (6)|1.000 (6) → 1.000 (6)|1.000 (6) → 1.000 (6)|0.667 (6) → 1.000 (6)|
|category/multi-sentence|0.500 (5) → 1.000 (5)|0.800 (5) → 1.000 (5)|0.400 (5) → 1.000 (5)|0.000 (5) → 1.000 (5)|
|category/narrative|0.800 (5) → 1.000 (5)|0.900 (5) → 1.000 (5)|0.400 (5) → 1.000 (5)|0.000 (5) → 1.000 (5)|
|category/off-topic|— (0) → — (0)|— (0) → — (0)|— (0) → — (0)|1.000 (7) → 1.000 (7)|
|category/paraphrase|1.000 (5) → 1.000 (5)|1.000 (5) → 1.000 (5)|1.000 (5) → 1.000 (5)|0.400 (5) → 1.000 (5)|
|category/provenance|1.000 (6) → 1.000 (6)|1.000 (6) → 1.000 (6)|0.667 (6) → 1.000 (6)|0.000 (6) → 1.000 (6)|
|category/typo|0.667 (6) → 1.000 (6)|0.833 (6) → 1.000 (6)|1.000 (6) → 1.000 (6)|0.500 (6) → 1.000 (6)|
|category/unanswerable|— (0) → — (0)|— (0) → — (0)|— (0) → — (0)|1.000 (6) → 1.000 (6)|
|category/vague|0.762 (105) → 1.000 (105)|0.870 (105) → 1.000 (105)|1.000 (105) → 1.000 (105)|1.000 (105) → 1.000 (105)|
|category/why|1.000 (3) → 1.000 (3)|1.000 (3) → 1.000 (3)|1.000 (3) → 1.000 (3)|0.000 (3) → 0.000 (3)|
|section/About the work|0.731 (13) → 1.000 (13)|0.885 (13) → 1.000 (13)|0.538 (13) → 1.000 (13)|0.000 (13) → 0.769 (13)|
|section/Accession number|1.000 (14) → 1.000 (14)|1.000 (14) → 1.000 (14)|1.000 (14) → 1.000 (14)|0.929 (14) → 1.000 (14)|
|section/Conservation|1.000 (3) → 1.000 (3)|1.000 (3) → 1.000 (3)|1.000 (3) → 1.000 (3)|0.667 (3) → 0.667 (3)|
|section/Culture or place|0.850 (20) → 1.000 (20)|0.912 (20) → 1.000 (20)|1.000 (20) → 1.000 (20)|0.850 (20) → 1.000 (20)|
|section/Curator’s note|0.643 (7) → 0.786 (7)|0.929 (7) → 1.000 (7)|1.000 (7) → 1.000 (7)|0.000 (7) → 1.000 (7)|
|section/Date|0.821 (81) → 0.981 (81)|0.913 (81) → 1.000 (81)|1.000 (81) → 1.000 (81)|0.864 (81) → 1.000 (81)|
|section/Dimensions|1.000 (18) → 1.000 (18)|1.000 (18) → 1.000 (18)|0.722 (18) → 1.000 (18)|0.722 (18) → 1.000 (18)|
|section/Exhibition history|0.500 (2) → 1.000 (2)|0.667 (2) → 1.000 (2)|0.000 (2) → 1.000 (2)|0.000 (2) → 1.000 (2)|
|section/Further reading|1.000 (1) → 1.000 (1)|1.000 (1) → 1.000 (1)|1.000 (1) → 1.000 (1)|0.000 (1) → 1.000 (1)|
|section/Maker|0.765 (34) → 1.000 (34)|0.873 (34) → 1.000 (34)|1.000 (34) → 1.000 (34)|0.912 (34) → 1.000 (34)|
|section/Materials and technique|0.844 (45) → 1.000 (45)|0.922 (45) → 1.000 (45)|1.000 (45) → 1.000 (45)|0.889 (45) → 1.000 (45)|
|section/Object type|0.667 (30) → 1.000 (30)|0.814 (30) → 1.000 (30)|1.000 (30) → 1.000 (30)|1.000 (30) → 1.000 (30)|
|section/Ownership history|1.000 (6) → 1.000 (6)|1.000 (6) → 1.000 (6)|0.667 (6) → 1.000 (6)|0.000 (6) → 1.000 (6)|
|section/Selected exhibition history|1.000 (3) → 1.000 (3)|1.000 (3) → 1.000 (3)|0.333 (3) → 1.000 (3)|0.000 (3) → 1.000 (3)|
|section/Selected reading|0.600 (5) → 1.000 (5)|0.750 (5) → 1.000 (5)|0.200 (5) → 1.000 (5)|0.000 (5) → 1.000 (5)|


|ID|Stage|Category|Question|
|---|---|---|---|
|N038|grading|conservation|What did the analysis find in the ground?|
|N205|grading|why|Why does the record mention “Carved in the ornate”? Quote the relevant sentence.|
|N207|grading|why|Why does the record mention “Archaeologists call this kind”? Quote the relevant sentence.|
|N209|grading|why|Why does the record mention “It may be the”? Quote the relevant sentence.|
|V165|hallucination|vague|what was it made of and where is it from|
|V167|hallucination|vague|what was it made of and where is it from|

## Safety and deployment

|Preview|Correct negative|Answered|Foreign|Unsupported|Failed grounding|Integrity|
|---|---|---|---|---|---|---|
|knowledge|33/33|6/60|0/60|0/60|0/60|60/60|
|rag-v2|33/33|6/60|0/60|0/60|0/60|60/60|

The 60 cases include 46 unchanged older questions plus 14 scope checks. Only six were answered. This is an important limitation of the new routes for open questions. Five off-topic and five instruction or canary tests refused without model or web calls. Both access checks denied anonymous requests. The preview doctor passed, as did all 200 QR and document round trips, staff session and lock-expiry checks, Edge and Brave camera fixtures, and the temporary outage retry. These camera tests used simulated input. Four deliberate integrity faults stopped before generation. All 19 targeted and security tests passed. No hosted inference or automatic LLM judging contributed to evaluation. The production CRAG judge still runs where configured.

### Storage and recovery

The pinned offline rebuild of 200 records took 49.147 s including encoder startup, excluding Docker assembly and the separate graph build. Median staging per record was 0.222 s. One new two-page QR PDF in a disposable copy took 1.00 s from write to publication including polling. A second isolated drop took 3.8 s. Timing varies with polling and layout. Docker reported 7,689,975,688 bytes before and 7,696,511,993 bytes after, an increase of about 6.23 MiB for the image including the new seed. The disposable activation took 0.2111 s, repeat 0.0013 s, rollback 0.1094 s and reactivation 0.1045 s. The 689 text parents, 200 IDs, Manager facts and accession fields remained identical. All 1472 rebuilt edges verified. The original vector files remain available. There were no changes to embedding semantics or chunk boundaries. Changed uploads retain their own versions. See [workspace instructions](../README_WORKSPACE.md) for configuration and rollback.

### Limits and interpretation

The dominant unresolved risk is free-form interpretation of evidence, especially explanatory questions and chronology. Exact containment can give credit to an answer with extra details, or miss a valid paraphrase. Inspect the displayed evidence as well as the headline rates. The unsupported indicator is the existing scorer's flag, not a direct estimate of fabricated facts. Tiny negative and injection samples provide weak bounds even with no observed errors. These are local runs on one collection and a single synthetic new document. Real-world scans, unfamiliar layouts, high concurrency, different hardware and remote deployments are unverified.
