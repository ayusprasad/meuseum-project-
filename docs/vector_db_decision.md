# Vector storage decision

Keep the existing local [FAISS CPU 1.16.1](https://pypi.org/project/faiss-cpu/1.16.1/) and SQLite 3.40.1 deployment. The bundled FAISS version was measured in the image. [FAISS is MIT licensed](https://github.com/facebookresearch/faiss/blob/main/LICENSE) and [SQLite is public domain](https://www.sqlite.org/copyright.html). This app uses exact inner product over normalized BGE embeddings and per-record BM25. It has very small, independent partitions. The protection comes from opening one physical partition through the server, not from a client-supplied vector filter.

## Decision evidence

The Docker host reported 20 CPUs and 16,609,280,000 bytes available to Docker. A full offline watcher rebuild from the validated 200-file snapshot completed in 64.66 s. Peak process RSS through vector timing was 1,249,208 KiB including application models. For 800 warm top-three FAISS calls after 200 warmups, p95 was 0.0031 ms or less. These timings exclude embedding, loading and the graph. In the separate 2,600-probe matrix, p95 including scope resolution, ranking and reranking was 287.635 ms with repeated query embeddings memoized. The injected foreign hit was rejected. No foreign chunk or fact appeared before or after. See [coverage](index_coverage_report.md) and [the isolation tests](../tests/isolation.ps1).

| Candidate and checked release | Windows and Linux Docker | Scope and persistence |
|---|---|---|
| [Qdrant client 1.20.1](https://pypi.org/project/qdrant-client/1.20.1/) · [Apache 2.0](https://github.com/qdrant/qdrant-client) | Python client, local mode or separate Linux server | [Tenant keyword indexes](https://qdrant.tech/documentation/guides/multitenancy/) and doc filters are viable. A shared collection still needs mandatory app checks and coordinated version publication with SQLite. |
| [Chroma 1.5.9](https://pypi.org/project/chromadb/1.5.9/) · [Apache 2.0](https://github.com/chroma-core/chroma) | Windows and Linux wheels | Persistent collection with metadata filtering. Would add a second catalogue and require guarded queries. |
| [LanceDB 0.42.1](https://pypi.org/project/lancedb/0.42.1/) · [Apache 2.0](https://github.com/lancedb/lancedb) | Windows and Linux wheels | Persistent tables and prefilters. Version publication would still need coordination with graph and QR state. |
| FAISS + SQLite | Windows wheels and the tested Linux image | The store isolates by registry ID before ranking. There is no global vector collection in the request path. |

Only the deployed option was benchmarked. No speed or memory comparison is inferred for alternatives. There is no external vector port, new paid dependency or additional service to back up.

Each publication stages a fresh immutable vector and BM25 directory. The transaction switches the SQLite path, version, file and page digests, registry, parents and graph together. Removals retire the live pointer. The application publishes in memory while chat is idle. The seed is installed only on matching content. The doctor checks active partition counts and text hashes. Back up the whole app state volume while stopped, together with the knowledge folder and MySQL. Keep the prior image and database snapshot together for rollback. Do not swap a SQLite file while the app is running.
