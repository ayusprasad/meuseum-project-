# Ask the guide

## Search and verification

The chat handler takes the folder ID, visitor question and optional recent history. The server resolves the searchable set from the folder's approved, uncancelled documents with indexed pages. History can resolve references but cannot supply a citation. The document priority parameter and picker have been removed.

Each search includes the original wording. The guide expands common catalogue fields locally and uses the existing local model for other questions. It batches the embeddings, searches each document separately through the existing Rust or pgvector interface, merges overlapping hits and reranks against the question. Each document gets a candidate budget. Relevance and support determine what appears in the answer.

For folder-wide requests, the model selects passage numbers independently for each document. Several documents can share a call. Each selection is restricted to its own document's passage IDs. Large selections are reduced in batches, with checks on the intermediate findings and the final wording against the original passages. This is ranked passage retrieval, so an exhaustive request can still miss material deep in a long book. Folder-wide requests during active indexing return a processing notice.

Simple catalogue values use a deterministic label and value check. Other drafts require a complete verdict and a check for each sentence against its references. The guide can widen the candidate pool once. Before releasing any text, the API rechecks approvals, revisions, filenames and verbatim page excerpts. A failed check cannot produce a verified result. An unavailable verifier produces a retryable error.

## Dependent lookups and page boundaries

For a dependent question, expansion proposes only the first lookup. The guide searches the original, its variants and that lookup across every approved document. Each selection sees the search history, previous evidence and new passages. The model decides whether they answer the entire question or which new lookup to make using a name, event or date copied from the cited text. Independent questions skip the chain. There is no hop count setting. Duplicate queries, repeated evidence, missing links and ambiguous anchors stop the chain.

The guide reserves a conservative upper bound on local inference tokens for each call. Configure GROUNDING_TOKEN_BUDGET (default 160000) and GROUNDING_TIME_SECONDS (default 225) in the root .env, then refresh the stack. The existing 240-second chat deadline includes queueing and final source checks. Leave room for them and the 250-second bridge timeout. If a budget or the model context runs out, the response says it may be incomplete and withholds any unchecked draft.

The verifier checks each step and the links between them, plus each sentence and its sources. A shared keyword or name is insufficient to establish identity. When a link fails, the guide drops that step and everything that depends on it. The shorter answer must pass another check before it can appear with a description of the missing information. A partial result has `partial=true` and a `Partial` grade. Model judgments can still be wrong, so the page viewer exposes the exact passages.

When a retrieved passage appears unfinished, the guide looks up adjacent chunk offsets, constrained by document, folder and source hash. It keeps consecutive fragments together within the same section and preserves both page references. This uses the existing index. No schema change or reindex is needed.

## Artifact captions

The indexing worker backfills missing rows in artifact_descriptions. It reads approved, indexed pages from the cover document or matching records for a folder without an image. The generator builds a short identification using labelled facts, then selects an intact curatorial sentence. Plain documents require an explicit description of the named artifact. A second pass checks the cover, title, accession, fields and exact passage. A failed candidate gets one alternative. Empty results are logged and stored without text. Staff notes remain separate.

Changes to the folder details or publication state invalidate cached descriptions in the same SQLite transaction. The worker checks the source snapshot again before saving. Reads never generate text. Both collection cards and detail pages show the same two sentences, which wrap naturally on small screens.

## Response time and cost

One live run of “What is the material?” against the Shah Jahan folder took 3.54 seconds before and 3.94 seconds after the search change. Both used zero chat-model calls. These are single backend measurements with models loaded, excluding browser latency. They do not establish average latency. Docker stopped responding during the longer follow-up benchmark, so there is no paired live timing for a multi-document question.

The default local Ollama configuration has no metered model API charge. Local compute and electricity still have a cost. The following counts describe a first pass in one language. They exclude embedding, graph and reranker work.

| Request | Chat-model calls |
| --- | --- |
| Exact catalogue value | 0 |
| Ordinary short answer | 3 for expansion, passage selection and verification, up from 2 for a single-source answer |
| Two dependent lookups | 5 for planning, two selections, synthesis and verification |
| Three dependent lookups | 6 for planning, three selections, synthesis and verification |
| Follow-up | Up to 1 additional call for rewriting |
| Long answer needing synthesis | 1 additional call |
| Folder-wide answer | 1 for expansion, 1 per selection batch, 1 for synthesis and 1 for verification, plus extra reduction and verification calls for large selections |

In the 20-document fixture, three variants plus the original produced 80 scoped searches before caching. The two-hop fixture searched 20 documents with six query strings, for 120 scoped searches and five model calls. These counts use scripted model replies. An independently rejected link can require two more calls to write and verify a shorter answer. Real inference time depends on context size, hardware, concurrent indexing and cache state. Requests still share the configured chat deadline.

## Monitoring

The structured chat log includes the request ID, redacted search queries, document IDs, subquestions, individual hop queries and source pages, retrieval passes, verification outcome, model calls, provider-reported prompt and completion tokens, and timings in milliseconds. Token counts exclude embeddings. Only timing fields go to the shared latency metrics. The existing LAN smoke test in `tests/approved-chat.cjs` prints elapsed time, usage and verdicts for the sample folders and checks citations against the live page endpoint.
