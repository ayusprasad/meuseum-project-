"""Build an independent, atomic BGE index from the existing PostgreSQL passages."""
import os
import psycopg
from bge_embeddings import REVISION, encode

dsn = os.environ["MUSEUM_DATABASE_URL"]
with psycopg.connect(dsn) as conn:
    source = conn.execute("SELECT chunk_id, text FROM museum_passages ORDER BY chunk_id").fetchall()
    if not source:
        raise RuntimeError("No source passages found")
    conn.execute("CREATE TABLE IF NOT EXISTS public.museum_bge_embeddings (chunk_id text PRIMARY KEY REFERENCES public.museum_passages(chunk_id) ON DELETE CASCADE, embedding vector(384) NOT NULL)")
    conn.execute("CREATE TABLE IF NOT EXISTS public.museum_bge_metadata (singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton), revision text NOT NULL, passage_count integer NOT NULL)")
    conn.execute("ALTER TABLE public.museum_bge_metadata ADD COLUMN IF NOT EXISTS corpus_sha256 text")
    conn.execute("DELETE FROM public.museum_bge_embeddings")
    conn.execute("DELETE FROM public.museum_bge_metadata")
    for offset in range(0, len(source), 16):
        batch = source[offset:offset+16]
        vectors = encode([row[1] for row in batch])
        values = [(row[0], "[" + ",".join(format(float(v), ".9g") for v in vec) + "]") for row, vec in zip(batch, vectors, strict=True)]
        with conn.cursor() as cur:
            cur.executemany("INSERT INTO public.museum_bge_embeddings (chunk_id, embedding) VALUES (%s, %s::vector)", values)
        if offset % 160 == 0 or offset + len(batch) == len(source):
            print(f"BGE embedded {offset + len(batch)}/{len(source)}", flush=True)
    conn.execute("INSERT INTO public.museum_bge_metadata (singleton, revision, passage_count, corpus_sha256) SELECT true, %s, %s, corpus_sha256 FROM public.museum_index_metadata WHERE singleton", (REVISION, len(source)))
    count = conn.execute("SELECT count(*) FROM public.museum_bge_embeddings").fetchone()[0]
    if count != len(source):
        raise RuntimeError("BGE index is incomplete")
print(f"Committed {count} BGE vectors; revision {REVISION}", flush=True)
