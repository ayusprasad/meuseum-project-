"""Run in the disposable rag1222 app image with tests and all state mounted read-only.

No generation. Report real BGE, scoped hybrid search and multilingual reranking.
The raw follow-up has no rewrite here. The refusal cases are outside recall.
"""

import json
import math
import os
import statistics
import time
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import patch


def fixture(storage, name):
    with storage.database() as db:
        [row] = db.execute(
            """SELECT f.folder_id,d.doc_id,d.graph_status,d.chunk_count
               FROM folders f JOIN documents d USING(folder_id)
               WHERE f.display_name=? AND d.status='approved' AND d.index_status='indexed'""",
            (name,),
        ).fetchall()
    folder, allowed = storage.snapshot(row["folder_id"])
    if set(allowed) != {row["doc_id"]}:
        raise ValueError("Expected one approved synthetic document")
    return folder, allowed, row["graph_status"]


def graph_snapshot(db, folder, allowed):
    return db.execute(
        """SELECT count(*) FROM kg_edges g JOIN folder_documents d USING(doc_id,folder_id)
           WHERE g.folder_id=%s AND d.doc_id=%s AND d.sha256=%s""",
        (folder["folder_id"], *next(iter(allowed.items()))),
    ).fetchone()[0]


def ranks(rows):
    return list(dict.fromkeys(row.page for row in rows))


def relevance(retrieved, expected, k):
    return len(set(retrieved[:k]).intersection(expected)) / len(expected)


def measure(rows, key):
    return {
        f"recall@{k}": round(statistics.mean(relevance(r[key], r["expected"], k) for r in rows), 4)
        for k in (1, 3, 5)
    }


def synthetic_relations(store, folders, models, case, scan):
    """Optional controlled comparison. Only temporary, session-local graph tables are written.

    The three edges are machine-labelled examples, not LLM extractions. The real
    passage table, Rust service, embeddings and reranker are unchanged.
    """
    folder, allowed, _ = scan
    doc = next(iter(allowed))
    with store.connect() as db:
        db.execute("SET TRANSACTION READ WRITE")
        db.execute("CREATE TEMP TABLE kg_entities (LIKE public.kg_entities INCLUDING DEFAULTS) ON COMMIT DROP")
        db.execute("CREATE TEMP TABLE kg_edges (LIKE public.kg_edges INCLUDING IDENTITY INCLUDING DEFAULTS) ON COMMIT DROP")
        for page, src, rel, dst, quote in [
            (2, "Nira Patel", "designed", "Marula lens", "Nira Patel designed the Marula lens in 1892."),
            (2, "Nira Patel", "studied at", "Harbor School", "Nira Patel studied at the Harbor School."),
            (3, "Harbor School", "is located in", "Lumen Bay", "The Harbor School is located in Lumen Bay."),
        ]:
            chunk, text = db.execute(
                """SELECT c.chunk_index,c.text FROM public.folder_chunks_v2 c
                   JOIN public.folder_documents d USING(folder_id,doc_id)
                   WHERE c.folder_id=%s AND c.doc_id=%s AND d.sha256=%s AND c.page=%s""",
                (folder["folder_id"], doc, allowed[doc], page),
            ).fetchone()
            if quote not in text:
                raise ValueError("Graph fixture quote does not match the indexed page")
            for name in (src, dst):
                db.execute(
                    """INSERT INTO pg_temp.kg_entities(folder_id,entity_key,name)
                       SELECT %s,%s,%s WHERE NOT EXISTS (SELECT 1 FROM pg_temp.kg_entities WHERE entity_key=%s)""",
                    (folder["folder_id"], name, name, name),
                )
            db.execute(
                """INSERT INTO pg_temp.kg_edges(folder_id,doc_id,page,chunk_index,source_key,relation,target_key,quote)
                   VALUES(%s,%s,%s,%s,%s,%s,%s,%s)""",
                (folder["folder_id"], doc, page, chunk, src, rel, dst, quote),
            )
        with (patch.object(store, "connect", return_value=nullcontext(db)),
              patch.dict(os.environ, {"GRAPH_RETRIEVAL": "1"})):
            graph = ranks(store.graph_search(folder["folder_id"], allowed, case[1]))
            combined = ranks(folders.retrieve(folder, case[1], models, allowed))
        db.rollback()
    return {"synthetic_graph_only": graph, "synthetic_graph_plus_hybrid": combined}


def main():
    if (os.getenv("MUSEUM_STACK") != "rag1222" or not Path("/documents/.rag-test-only").is_file()
            or os.getenv("RUST_RETRIEVAL_URL") != "http://retrieval:8080"):
        raise SystemExit("Only run on the isolated rag1222 network with synthetic documents and Rust retrieval")
    for key in ("VECTOR_DB_PASSWORD", "MUSEUM_RAG_TOKEN"):
        os.environ[key] = Path("/run/keys", key).read_text().strip()
    os.environ["PGOPTIONS"] = "-c default_transaction_read_only=on"
    from backend.app.knowledge import storage
    from backend.app.rag import folders, local_models
    from backend.app.store import pgvector as store

    labels = json.loads(Path(__file__).with_name("rag_labels.json").read_text(encoding="utf-8"))
    scan = fixture(storage, labels["collection"])
    book = fixture(storage, "Long expedition RAG acceptance")
    with store.connect() as db:
        print(json.dumps({
            name: {"graph_state": data[2], "edges": graph_snapshot(db, *data[:2])}
            for name, data in [("scan", scan), ("book", book)]
        }), flush=True)
    models = local_models.LocalModels(Path("/state"))
    cases = labels["questions"] + [["en", "What was the code name of the final expedition?", [606], "Cobalt Orchard"]]
    rows = []
    for i, case in enumerate(cases):
        language, question, expected, _, *prior = case
        if not expected:
            continue
        folder, allowed, _ = book if i == len(cases) - 1 else scan
        timings = {}
        token = folders.request_timings.set(timings)
        try:
            with patch.dict(os.environ, {"GRAPH_RETRIEVAL": "1"}):
                start = time.perf_counter()
                live = ranks(folders.retrieve(folder, question, models, allowed))
                timings["total_ms"] = round((time.perf_counter() - start) * 1000, 2)
        finally:
            folders.request_timings.reset(token)
        with patch.dict(os.environ, {"GRAPH_RETRIEVAL": "0"}):
            without = ranks(folders.retrieve(folder, question, models, allowed))
        vector = models.embed.encode(["Represent this sentence for searching relevant passages: " + question])[0]
        hybrid = ranks(folders._cached_candidates(folder, question, vector, models, allowed))
        python = ranks(store.search(folder["folder_id"], folder["folder_name"], allowed, question, vector))
        with store.connect() as db:
            dense = [r[0] for r in db.execute(
                """SELECT c.page FROM folder_chunks_v2 c JOIN folder_documents d USING(doc_id,folder_id)
                   WHERE c.folder_id=%s AND d.doc_id=%s AND d.sha256=%s AND d.embed_model=%s
                   ORDER BY c.embedding <=> %s::vector,c.chunk_id LIMIT 8""",
                (folder["folder_id"], *next(iter(allowed.items())), models.embed.model_name, store._literal(vector)),
            )]
        row = dict(case=i, language=language, detected=folders.reply_language(question, None), expected=expected,
                   raw_followup=bool(prior), dense=dense, hybrid=hybrid[:8], rust_python_same=hybrid == python,
                   reranked_without_graph=without, live=live, ms=timings)
        if len(expected) > 1:
            row.update(synthetic_relations(store, folders, models, case, scan))
        rows.append(row)
        print(json.dumps(row), flush=True)
    for label, sample in [("all_answerable", rows), ("standalone", [r for r in rows if not r["raw_followup"]])]:
        summary = {key: measure(sample, key) for key in ("dense", "hybrid", "reranked_without_graph", "live")}
        summary.update(sample=label, n=len(sample), exact_rust_python=sum(r["rust_python_same"] for r in sample),
                       correct_language_route=sum(r["language"] == r["detected"] for r in sample))
        ms = sorted(r["ms"]["total_ms"] for r in sample)
        summary["retrieval_ms"] = {"p50": statistics.median(ms), "p95": ms[math.ceil(.95*len(ms))-1]}
        print(json.dumps(summary), flush=True)


if __name__ == "__main__":
    main()
