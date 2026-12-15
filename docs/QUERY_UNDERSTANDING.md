# Question interpretation

The active Docker modules are in MuseumGuide_Docker_Bundle/backend/app/rag/query. The UI changes are in fixes/build-ui.cjs. The supplied frontend was a Vite export. Use the builder to regenerate content-hashed modules.

1. Keep the original question for the scope, instruction and off-topic checks. Client history can resolve a short creator pronoun from a previous visitor turn. It cannot supply an answer or select an artifact.
2. Normalize case, punctuation and small number words. Compare spelling against the object vocabulary with RapidFuzz and correct only close matches to known request words. Person aliases can help identify the local graph node. The graph never transfers evidence across artifacts.
3. Match relation patterns and explicit overview requests. For overview, select up to four distinct reliable aspects and penalize redundant value words. A short high-confidence field question can return a cited template. A record with no evidence can fall back to the existing refusal. Interpretations and alternate lookups appear under the relevant visitor message. They are distinct from the removed initial starter questions.
4. Retrieve with the original plus at most four anchored variants. Reciprocal ranks use a constant of 60, original weight 1 and variant weight 0.45. Verified parent chunks can be boosted. Shared notes receive a lower rank. Only one candidate pool goes to MiniLM per rank operation. The existing CRAG low-confidence retry can perform another retrieval. The generator gets the original question, any resolved question and scoped evidence. It never treats synonyms as evidence.
5. Unknown intents can use cosine similarity against locally embedded schema questions during dense retrieval. These hints cannot trigger a graph-direct answer. KNOWLEDGE_PROPOSALS defaults to false. Enabling it permits a 1.5-second local JSON choice in the middle confidence band. Only allowlisted question strings can become search variants. Cache keys include object, normalized question and version. This opt-in path was not evaluated.
6. The pipeline records the version, graph facts, exact span pointers, intent, interpretation, variants, confidence and timing. The gate verifies the SQLite version, edge, node and source text again before generation. The same verified context goes to scoring. The answer cache includes the version. Web fallback stays disabled.

## Measurement

The confidence values are routing rules, not probabilities. Existing thresholds remain unchanged. See [the report](eval_report.md). The corpus covers templated questions in English and paired attributes, not arbitrary multi-hop reasoning. The displayed catalogue date is not an exact age. Brief explanations use facts rather than invented significance.

For preview-only ablations set KNOWLEDGE_MODE to query, graph or both and recreate the preview app with HOST_PORT 8001. Use the matching argument for node tests/knowledge-eval.cjs. It resumes by case ID, so preserve older JSONL output separately before a fresh run. Restore both before running node tests/safety.cjs knowledge and node tests/knowledge-guards.cjs. The baseline result belongs to the original deployment.
