-- Run once in an empty database after installing pgvector.
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS public.museum_exhibits (
    exhibit_id text PRIMARY KEY,
    payload jsonb NOT NULL
);

CREATE TABLE IF NOT EXISTS public.museum_passages (
    chunk_id text PRIMARY KEY,
    exhibit_id text NOT NULL REFERENCES public.museum_exhibits(exhibit_id) ON DELETE CASCADE,
    page integer NOT NULL CHECK (page > 0),
    section text NOT NULL,
    text text NOT NULL,
    field text,
    value text,
    embedding vector(384) NOT NULL
);

CREATE INDEX IF NOT EXISTS museum_passages_exhibit_page_idx
    ON public.museum_passages (exhibit_id, page);

CREATE TABLE IF NOT EXISTS public.museum_index_metadata (
    singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
    revision text NOT NULL,
    corpus_sha256 text NOT NULL
);

-- Exact search after exhibit_id filtering avoids cross-exhibit results.
-- With this small corpus it is both fast and more predictable than ANN search.

