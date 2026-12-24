"""Folder-filtered pgvector storage. SQLite supplies the publication allowlist."""

from __future__ import annotations

import hashlib
import logging
import math
import os
import queue
import re
import threading
import unicodedata
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from itertools import islice
from typing import Any

from ..knowledge.naming import validate_name

LEGACY_DIMENSIONS = 384  # Retained for databases created by the first folder index.
DIMENSIONS = int(os.getenv("EMBEDDING_DIMENSIONS", "1024"))
CHUNK_VERSION = 2
log = logging.getLogger("museum.vectors")

_POOL_MAX = max(2, min(32, int(os.getenv("VECTOR_DB_POOL_SIZE", "8"))))
_POOL_KEY: tuple | None = None
_POOL_LOCK = threading.Lock()
_IDLE: queue.LifoQueue = queue.LifoQueue(maxsize=_POOL_MAX)


def _pool_params() -> dict[str, Any]:
    return dict(
        host=os.getenv("VECTOR_DB_HOST", "postgres"),
        port=int(os.getenv("VECTOR_DB_PORT", "5432")),
        dbname=os.getenv("VECTOR_DB_NAME", "museum_vectors"),
        user=os.getenv("VECTOR_DB_USER", "museum_app"),
        password=os.getenv("VECTOR_DB_PASSWORD", ""),
        connect_timeout=3,
        application_name="museum-guide-rag",
    )


class _PooledConnection:
    """Context manager reusing healthy psycopg connections while matching psycopg.connect()."""

    def __init__(self, conn: Any, key: tuple):
        self._conn = conn
        self._key = key

    def __enter__(self):
        return self._conn

    def __exit__(self, exc_type, exc, tb):
        if self._conn is None:
            return False
        healthy = False
        try:
            if not self._conn.closed and not self._conn.broken:
                if exc_type is None:
                    self._conn.commit()
                else:
                    self._conn.rollback()
                healthy = not self._conn.closed and not self._conn.broken
        except Exception:
            healthy = False
        if healthy and _POOL_KEY == self._key:
            try:
                _IDLE.put_nowait(self._conn)
                self._conn = None
                return False
            except queue.Full:
                pass
        try:
            self._conn.close()
        except Exception:
            pass
        self._conn = None
        return False

    def __getattr__(self, name: str):
        return getattr(self._conn, name)


def close_pool() -> None:
    """Close all idle pooled PostgreSQL connections (safe to call on shutdown or env change)."""
    with _POOL_LOCK:
        while True:
            try:
                conn = _IDLE.get_nowait()
            except queue.Empty:
                break
            try:
                conn.close()
            except Exception:
                pass


def connect():
    global _POOL_KEY
    import psycopg

    params = _pool_params()
    key = (params["host"], params["port"], params["dbname"], params["user"], params["password"])
    with _POOL_LOCK:
        if _POOL_KEY != key:
            while True:
                try:
                    stale = _IDLE.get_nowait()
                except queue.Empty:
                    break
                try:
                    stale.close()
                except Exception:
                    pass
            _POOL_KEY = key
    while True:
        try:
            conn = _IDLE.get_nowait()
        except queue.Empty:
            break
        if not conn.closed and not conn.broken:
            return _PooledConnection(conn, key)
        try:
            conn.close()
        except Exception:
            pass
    return _PooledConnection(psycopg.connect(**params), key)


def migrate_legacy(db) -> None:
    """Move the old QR index intact before creating the incompatible kg_edges.

    SET SCHEMA preserves object IDs, rows, indexes and view dependencies. This
    shares the initialization transaction, so any failure rolls everything back.
    """
    signatures = {
        "kg_edges": {"artifact_id", "index_version", "source_chunk_id", "statement"},
        "kg_nodes": {"artifact_id", "index_version", "properties", "aliases"},
        "chunks": {"artifact_id", "index_version", "qr_key", "qr_payload", "embedding_index"},
        "artifacts": {"artifact_id", "index_version", "qr_key", "qr_payload", "source_sha256"},
        "museum_embeddings": {"artifact_id", "index_version", "qr_key", "qr_payload", "embedding_index"},
    }
    tables = dict(
        db.execute("""
        SELECT table_name, array_agg(column_name::text)
          FROM information_schema.columns WHERE table_schema=current_schema()
         GROUP BY table_name
    """).fetchall()
    )
    if not signatures["artifacts"].issubset(tables.get("artifacts", ())):
        # Avoid touching unrelated graph tables in a database without the former schema.
        signatures.pop("kg_nodes")
        signatures.pop("kg_edges")
    legacy = [name for name, signature in signatures.items() if signature.issubset(tables.get(name, ()))]
    if not legacy:
        return
    # A distinct, transaction-specific schema also protects any previous archive.
    archive = "museum_qr_archive_" + str(int(db.execute("SELECT txid_current()").fetchone()[0]))
    db.execute(f"CREATE SCHEMA {archive}")
    if "artifacts" in legacy and {"artifact_id", "document_version", "chunk_index"}.issubset(
        tables.get("document_chunk_metadata", ())
    ):
        db.execute(f"ALTER VIEW document_chunk_metadata SET SCHEMA {archive}")
    for table in legacy:
        count = db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
        db.execute(f"ALTER TABLE {table} SET SCHEMA {archive}")
        db.execute(
            "INSERT INTO folder_index_cleanup(table_name, removed_rows, archive_schema) VALUES (%s,%s,%s)",
            (table, count, archive),
        )
        log.info("Archived legacy vector table %s.%s (%d rows)", archive, table, count)


def initialize() -> None:
    with connect() as db:
        db.execute("SELECT pg_advisory_xact_lock(hashtextextended('museum.folder_index_schema', 0))")
        if not db.execute("SELECT 1 FROM pg_extension WHERE extname='vector'").fetchone():
            raise RuntimeError("PostgreSQL pgvector is not initialized")
        db.execute("""
            CREATE TABLE IF NOT EXISTS folder_index_cleanup (
                table_name TEXT NOT NULL,
                removed_rows BIGINT NOT NULL,
                removed_at TIMESTAMPTZ DEFAULT now() NOT NULL
            )
        """)
        db.execute("ALTER TABLE folder_index_cleanup ADD COLUMN IF NOT EXISTS archive_schema TEXT")
        migrate_legacy(db)
        db.execute("""
            CREATE TABLE IF NOT EXISTS folder_documents (
                doc_id TEXT PRIMARY KEY,
                folder_id TEXT NOT NULL,
                folder_name TEXT NOT NULL,
                doc_name TEXT NOT NULL,
                sha256 TEXT NOT NULL,
                embed_model TEXT NOT NULL DEFAULT '',
                indexed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                UNIQUE (doc_id,folder_id,folder_name,doc_name)
            )
        """)
        db.execute("ALTER TABLE folder_documents ADD COLUMN IF NOT EXISTS embed_model TEXT NOT NULL DEFAULT ''")
        db.execute("ALTER TABLE folder_documents ADD COLUMN IF NOT EXISTS chunk_version INTEGER NOT NULL DEFAULT 1")
        db.execute("ALTER TABLE folder_documents ADD COLUMN IF NOT EXISTS index_epoch INTEGER NOT NULL DEFAULT 0")
        db.execute("""
            CREATE TABLE IF NOT EXISTS folder_index_progress (
                doc_id TEXT PRIMARY KEY REFERENCES folder_documents(doc_id) ON DELETE CASCADE,
                last_page INTEGER NOT NULL DEFAULT 0 CHECK (last_page >= 0),
                updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
            )
        """)
        db.execute(f"""
            CREATE TABLE IF NOT EXISTS folder_chunks (
                chunk_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                folder_id TEXT NOT NULL,
                folder_name TEXT NOT NULL,
                doc_id TEXT NOT NULL,
                doc_name TEXT NOT NULL,
                page INTEGER NOT NULL CHECK (page > 0),
                chunk_index BIGINT NOT NULL CHECK (chunk_index >= 0),
                text TEXT NOT NULL CHECK (length(text) > 0),
                embedding VECTOR({LEGACY_DIMENSIONS}) NOT NULL,
                tsv TSVECTOR GENERATED ALWAYS AS (to_tsvector('english', text)) STORED,
                UNIQUE (doc_id,chunk_index),
                FOREIGN KEY (doc_id,folder_id,folder_name,doc_name)
                    REFERENCES folder_documents(doc_id,folder_id,folder_name,doc_name) ON DELETE CASCADE
            )
        """)
        db.execute(f"""
            CREATE TABLE IF NOT EXISTS folder_chunks_v2 (
                chunk_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                folder_id TEXT NOT NULL,
                folder_name TEXT NOT NULL,
                doc_id TEXT NOT NULL,
                doc_name TEXT NOT NULL,
                page INTEGER NOT NULL CHECK (page > 0),
                chunk_index BIGINT NOT NULL CHECK (chunk_index >= 0),
                parent_index BIGINT NOT NULL CHECK (parent_index >= 0),
                section TEXT,
                language TEXT NOT NULL DEFAULT 'und',
                text TEXT NOT NULL CHECK (length(text) > 0),
                embedding VECTOR({DIMENSIONS}) NOT NULL,
                tsv TSVECTOR GENERATED ALWAYS AS (to_tsvector('simple', text)) STORED,
                UNIQUE (doc_id,chunk_index),
                FOREIGN KEY (doc_id,folder_id,folder_name,doc_name)
                    REFERENCES folder_documents(doc_id,folder_id,folder_name,doc_name) ON DELETE CASCADE
            )
        """)
        db.execute("CREATE INDEX IF NOT EXISTS folder_chunks_v2_scope ON folder_chunks_v2(folder_id,doc_id,page)")
        db.execute("CREATE INDEX IF NOT EXISTS folder_chunks_v2_fts ON folder_chunks_v2 USING GIN(tsv)")
        db.execute("CREATE INDEX IF NOT EXISTS folder_chunks_scope ON folder_chunks(folder_id,doc_id,page)")
        db.execute("CREATE INDEX IF NOT EXISTS folder_chunks_fts ON folder_chunks USING GIN(tsv)")
        db.execute("""
            CREATE TABLE IF NOT EXISTS kg_entities (
                folder_id TEXT NOT NULL,
                entity_key TEXT NOT NULL,
                name TEXT NOT NULL,
                aliases JSONB NOT NULL DEFAULT '[]'::jsonb,
                PRIMARY KEY (folder_id,entity_key)
            )
        """)
        db.execute("""
            CREATE TABLE IF NOT EXISTS kg_edges (
                edge_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                folder_id TEXT NOT NULL,
                doc_id TEXT NOT NULL REFERENCES folder_documents(doc_id) ON DELETE CASCADE,
                page INTEGER NOT NULL CHECK(page > 0),
                chunk_index BIGINT NOT NULL CHECK(chunk_index >= 0),
                source_key TEXT NOT NULL,
                relation TEXT NOT NULL,
                target_key TEXT NOT NULL,
                quote TEXT NOT NULL,
                created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                UNIQUE(doc_id,chunk_index,source_key,relation,target_key,quote),
                FOREIGN KEY (folder_id,source_key) REFERENCES kg_entities(folder_id,entity_key),
                FOREIGN KEY (folder_id,target_key) REFERENCES kg_entities(folder_id,entity_key)
            )
        """)
        db.execute("CREATE INDEX IF NOT EXISTS kg_edges_scope ON kg_edges(folder_id,doc_id,page)")
        db.execute("CREATE INDEX IF NOT EXISTS kg_edges_source ON kg_edges(folder_id,source_key)")
        db.execute("CREATE INDEX IF NOT EXISTS kg_edges_target ON kg_edges(folder_id,target_key)")
        db.execute("""
            CREATE TABLE IF NOT EXISTS folder_graph_progress (
                doc_id TEXT PRIMARY KEY REFERENCES folder_documents(doc_id) ON DELETE CASCADE,
                next_chunk BIGINT NOT NULL CHECK (next_chunk >= 0)
            )
        """)


def _literal(values: Sequence[float]) -> str:
    if len(values) != DIMENSIONS or not all(math.isfinite(x) for x in values) or not any(values):
        raise ValueError(f"Expected a finite, non-zero {DIMENSIONS}-dimensional embedding")
    return "[" + ",".join(format(float(x), ".9g") for x in values) + "]"


_HEADING = re.compile(
    r"^(?:#{1,6}\s+|(?:chapter|part|section|capítulo|sección|अध्याय|प्रकरण|खंड|भाग|পর্ব|অধ্যায়|অধ্যায়)(?:\s|[:.-]|$))",
    re.IGNORECASE,
)


def _sections(text: str) -> Iterator[tuple[str | None, str]]:
    """Yield heading-bounded page segments as exact substrings."""
    start = 0
    heading = None
    for match in re.finditer(r"(?m)^[^\n]+", text):
        line = match[0].strip()
        if len(line) > 240 or not _HEADING.match(line):
            continue
        if match.start() > start:
            yield heading, text[start:match.start()]
        heading, start = line.lstrip("# ").strip(), match.start()
    if text[start:].strip():
        yield heading, text[start:]


def _children(text: str) -> Iterator[str]:
    """Prefer whole paragraphs, then whole sentences, with bounded overlap."""
    start = 0
    while start < len(text):
        end = min(len(text), start + 850)
        if end < len(text):
            region = text[start + 350:end]
            boundary = region.rfind("\n\n")
            if boundary < 0:
                matches = list(re.finditer(r"(?<=[.!?।॥])\s+", region))
                boundary = matches[-1].end() if matches else region.rfind(" ") + 1
            if boundary > 0:
                end = start + 350 + boundary
        chunk = text[start:end].strip()
        if chunk:
            yield chunk
        if end >= len(text):
            break
        start = max(start + 1, end - 120)


def _chunks(pages: Iterable[tuple[int, str]], index: int = 0, section: str | None = None):
    """Parent groups never cross a page or heading, with at most three children."""
    for page, text in pages:
        if type(page) is not int or page < 1:
            raise ValueError("Page numbers must be positive integers")
        for heading, segment in _sections(text):
            section = heading or _section(segment) or section
            parent = index
            for chunk in _children(segment):
                if index - parent >= 3:
                    parent = index
                yield page, chunk, parent, section
                index += 1


def words(text: str) -> list[str]:
    """Keep vowel marks, halants and dependent signs attached to their letters."""
    normalized = unicodedata.normalize("NFKC", text).casefold()
    return "".join(c if c.isalnum() or unicodedata.category(c).startswith("M") else " "
                   for c in normalized).split()


def _language(text: str) -> str:
    """Fast Unicode script hint; generated response language is checked separately."""
    # A script alias in parentheses should not change the language of its sentence.
    sample = re.sub(r"\([^()]{1,120}\)", "", text)
    if not any(char.isalpha() for char in sample):
        sample = text
    if sum("\u0980" <= char <= "\u09ff" for char in sample) > 1:
        return "bn"
    if sum("\u0900" <= char <= "\u097f" for char in sample) > 1:
        if sum(c.isascii() and c.isalpha() for c in sample) > 3 * sum("\u0900" <= c <= "\u097f" for c in sample):
            return "en"
        tokens = set(words(text))
        marathi = {"आहे", "आहेत", "आणि", "मध्ये", "झाली", "त्यांनी", "काय", "यांनी", "कुठे", "सांगा",
                   "मधील", "कोण", "कधी", "कोठे", "कोणत्या", "होता", "होती", "होते", "केले", "त्याचे",
                   "त्याची", "कसा", "कशी", "का", "कसे", "म्हणून", "झाला", "बद्दल", "कुणी", "तयार"}
        hindi = {"है", "हैं", "का", "क्या", "कब", "कहाँ", "कहां", "कौन", "कैसे", "था", "थी", "थे",
                 "ने", "और", "में", "के", "की", "इस", "उस", "यह", "वह", "बताओ", "बताइए", "क्यों"}
        score = len(tokens & marathi) - len(tokens & hindi)
        return "mr" if score > 0 or (score == 0 and any(c in text for c in "ळऱॲ")) else "hi"
    tokens = set(words(text))
    if tokens & {"el", "los", "las", "una", "que", "con", "para", "cómo", "cuándo", "porqué", "fue",
                 "dónde", "qué", "quién", "está", "esta", "era", "del", "hecho", "es"}:
        return "es"
    if re.search(r"[a-z]", text, re.IGNORECASE):
        return "en"
    return "und"


def _section(text: str) -> str | None:
    for line in text.splitlines()[:8]:
        candidate = line.strip().lstrip("# ").strip()
        if _HEADING.match(candidate):
            return candidate[:240]
        if 3 <= len(candidate) <= 120 and (candidate.isupper() or text.lstrip().startswith("#")):
            return candidate[:240]
    return None


def _lock(db, doc_id: str) -> None:
    # A delete racing an in-flight first index must serialize even before a row exists.
    db.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 1))", (doc_id,))


def index_document(document: Mapping[str, Any], pages: Iterable[tuple[int, str]], models: Any) -> int:
    """Replace one document atomically. Keep only a single embedding batch in memory."""
    doc_id = document["doc_id"]
    name = document["stored_filename"]
    validate_name(name, doc_id, document["folder_name"])
    metadata = (doc_id, document["folder_id"], document["folder_name"], name)
    model_name = getattr(models.embed, "model_name", os.getenv("EMBEDDING_MODEL", "bge-m3"))
    chunks = _chunks(pages)
    count = 0
    with connect() as db:
        _lock(db, doc_id)
        db.execute("DELETE FROM folder_documents WHERE doc_id=%s AND folder_id=%s", metadata[:2])
        db.execute(
            """
            INSERT INTO folder_documents (doc_id,folder_id,folder_name,doc_name,sha256,embed_model,chunk_version)
            VALUES (%s,%s,%s,%s,%s,%s,%s)
        """,
            (*metadata, document["sha256"], model_name, CHUNK_VERSION),
        )
        with db.cursor() as cur:
            while batch := list(islice(chunks, 16)):
                vectors = models.embed.encode(
                    [text for _, text, _, _ in batch], normalize_embeddings=True, show_progress_bar=False
                )
                with cur.copy("""
                    COPY folder_chunks_v2 (doc_id,folder_id,folder_name,doc_name,page,chunk_index,
                        parent_index,section,language,text,embedding)
                    FROM STDIN
                """) as stream:
                    for (page, text, parent, section), vector in zip(batch, vectors, strict=True):
                        stream.write_row((*metadata, page, count, parent, section, _language(text),
                                          text, _literal(vector)))
                        count += 1
        if not count:
            raise ValueError("Document has no usable text")
    return count


def prepare_resume(document: Mapping[str, Any], models: Any) -> int:
    """Ensure the versioned index exists and return the first uncommitted page."""
    doc_id = document["doc_id"]
    name = document["stored_filename"]
    validate_name(name, doc_id, document["folder_name"])
    model_name = getattr(models.embed, "model_name", os.getenv("EMBEDDING_MODEL", "bge-m3"))
    epoch = document.get("index_epoch", 0)
    with connect() as db:
        _lock(db, doc_id)
        existing = db.execute(
            """SELECT folder_id,folder_name,doc_name,sha256,embed_model,chunk_version,index_epoch
               FROM folder_documents WHERE doc_id=%s""",
            (doc_id,),
        ).fetchone()
        progress = db.execute(
            "SELECT last_page FROM folder_index_progress WHERE doc_id=%s", (doc_id,)
        ).fetchone()
        expected = (document["folder_id"], document["folder_name"], name, document["sha256"], model_name,
                    CHUNK_VERSION, epoch)
        if existing and existing[-1] > epoch:
            raise RuntimeError("Index generation superseded")
        if not existing or tuple(existing) != expected or not progress:
            # Page checkpoints depend on the exact source, embedder and chunk boundaries.
            db.execute("DELETE FROM folder_documents WHERE doc_id=%s", (doc_id,))
            db.execute(
                """INSERT INTO folder_documents(doc_id,folder_id,folder_name,doc_name,sha256,embed_model,chunk_version,index_epoch)
                   VALUES(%s,%s,%s,%s,%s,%s,%s,%s)""",
                (doc_id, *expected),
            )
            db.execute("INSERT INTO folder_index_progress(doc_id,last_page) VALUES(%s,0)", (doc_id,))
            return 1
        return int(progress[0]) + 1


def _index_page(document: Mapping[str, Any], page: int, text: str, models: Any) -> int:
    doc_id = document["doc_id"]
    name = document["stored_filename"]
    validate_name(name, doc_id, document["folder_name"])
    metadata = (doc_id, document["folder_id"], document["folder_name"], name)
    with connect() as db:
        _lock(db, doc_id)
        last = db.execute(
            """SELECT last_page FROM folder_index_progress JOIN folder_documents USING(doc_id)
               WHERE doc_id=%s AND sha256=%s AND index_epoch=%s AND chunk_version=%s""",
            (doc_id, document["sha256"], document.get("index_epoch", 0), CHUNK_VERSION)
        ).fetchone()
        if not last:
            raise RuntimeError("Index checkpoint disappeared")
        if page <= int(last[0]):
            return int(db.execute(
                "SELECT count(*) FROM folder_chunks_v2 WHERE doc_id=%s", (doc_id,)
            ).fetchone()[0])
        if page != int(last[0]) + 1:
            raise ValueError("Source page order changed; refusing to skip an unindexed page")
        db.execute("DELETE FROM folder_chunks_v2 WHERE doc_id=%s AND page=%s", (doc_id, page))
        previous = db.execute(
            "SELECT chunk_index,section FROM folder_chunks_v2 WHERE doc_id=%s ORDER BY chunk_index DESC LIMIT 1",
            (doc_id,),
        ).fetchone()
        next_index = previous[0] + 1 if previous else 0
        chunks = _chunks([(page, text)], next_index, previous[1] if previous else None)
        with db.cursor() as cur:
            while batch := list(islice(chunks, 16)):
                vectors = models.embed.encode(
                    [chunk for _, chunk, _, _ in batch], normalize_embeddings=True, show_progress_bar=False
                )
                with cur.copy("""
                    COPY folder_chunks_v2 (doc_id,folder_id,folder_name,doc_name,page,chunk_index,
                        parent_index,section,language,text,embedding)
                    FROM STDIN
                """) as stream:
                    for (chunk_page, chunk, parent, section), vector in zip(batch, vectors, strict=True):
                        chunk_index = next_index
                        stream.write_row((*metadata, chunk_page, chunk_index, parent,
                                          section, _language(chunk), chunk, _literal(vector)))
                        next_index += 1
        # Page rows and their checkpoint commit together. A crash cannot advance only one side.
        db.execute(
            "UPDATE folder_index_progress SET last_page=%s,updated_at=now() WHERE doc_id=%s",
            (page, doc_id),
        )
        return next_index


def index_document_resumable(
    document: Mapping[str, Any],
    pages: Iterable[tuple[int, str]],
    models: Any,
    *,
    start_page: int,
    on_page: Any = None,
) -> int:
    """Commit pages separately so a restart can resume without re-embedding them."""
    count = 0
    expected = start_page
    for page, text in pages:
        if page < start_page:
            continue
        if page != expected:
            raise ValueError("Source page order changed; refusing to skip an unindexed page")
        count = _index_page(document, page, text, models)
        if on_page:
            on_page(page, count)
        expected += 1
    if expected == start_page:
        with connect() as db:
            count = int(db.execute(
                "SELECT count(*) FROM folder_chunks_v2 WHERE doc_id=%s", (document["doc_id"],)
            ).fetchone()[0])
    return count


def delete_document(doc_id: str, *, version=None) -> None:
    with connect() as db:
        _lock(db, doc_id)
        if version is not None and not db.execute(
            "SELECT 1 FROM folder_documents WHERE doc_id=%s AND sha256=%s AND index_epoch=%s",
            (doc_id, version["sha256"], version.get("index_epoch", 0))
        ).fetchone():
            return
        old = db.execute("DELETE FROM folder_documents WHERE doc_id=%s RETURNING folder_id", (doc_id,)).fetchone()
        if old:
            _discard_orphans(db, old[0])


def _discard_orphans(db, folder_id: str) -> None:
    db.execute("""
        DELETE FROM kg_entities e WHERE e.folder_id=%s
         AND NOT EXISTS (SELECT 1 FROM kg_edges x WHERE x.folder_id=e.folder_id
                          AND (x.source_key=e.entity_key OR x.target_key=e.entity_key))
    """, (folder_id,))


def inventory() -> dict[str, dict]:
    with connect() as db:
        db.execute("SET LOCAL statement_timeout='10s'")
        rows = db.execute("""
            SELECT d.doc_id,d.folder_id,d.folder_name,d.doc_name,d.sha256,d.embed_model,count(c.chunk_id),
                   max(i.last_page),max(g.next_chunk),max(c.chunk_index),d.index_epoch,d.chunk_version
              FROM folder_documents d LEFT JOIN folder_chunks_v2 c USING (doc_id)
              LEFT JOIN folder_index_progress i USING (doc_id)
              LEFT JOIN folder_graph_progress g USING (doc_id)
             GROUP BY d.doc_id
        """).fetchall()
    return {
        doc: {
            "folder_id": folder,
            "folder_name": slug,
            "doc_name": name,
            "sha256": sha,
            "embed_model": model,
            "chunk_count": count,
            "last_page": last, "graph_cursor": graph, "last_chunk": last_chunk, "index_epoch": epoch,
            "chunk_version": chunk_version,
        }
        for doc, folder, slug, name, sha, model, count, last, graph, last_chunk, epoch, chunk_version in rows
    }


def source(folder_id: str, doc_id: str, page: int, sha256: str) -> str:
    """Return the approved page text for a citation, never a same-named document."""
    with connect() as db:
        db.execute("SET LOCAL statement_timeout='5s'")
        row = db.execute(
            """
            SELECT string_agg(c.text,' ' ORDER BY c.chunk_index)
              FROM folder_chunks_v2 c JOIN folder_documents d USING (doc_id,folder_id)
             WHERE c.folder_id=%s AND c.doc_id=%s AND c.page=%s AND d.sha256=%s
        """,
            (folder_id, doc_id, page, sha256),
        ).fetchone()
    return row[0] or ""


def sources_batch(folder_id: str, items: Sequence[tuple[str, int, str]]) -> dict[tuple[str, int], str]:
    """Fetch approved page texts for multiple (doc_id, page, sha256) tuples in one query."""
    unique = list(dict.fromkeys(items))
    if not unique:
        return {}
    doc_ids = [d for d, _, _ in unique]
    pages = [p for _, p, _ in unique]
    hashes = [h for _, _, h in unique]
    with connect() as db:
        db.execute("SET LOCAL statement_timeout='5s'")
        rows = db.execute(
            """
            WITH req AS (
                SELECT * FROM unnest(%s::text[], %s::integer[], %s::text[]) AS r(doc_id, page, sha256)
            )
            SELECT c.doc_id, c.page, string_agg(c.text, ' ' ORDER BY c.chunk_index)
              FROM req r
              JOIN folder_chunks_v2 c
                ON c.folder_id=%s AND c.doc_id=r.doc_id AND c.page=r.page
              JOIN folder_documents d
                ON d.doc_id=c.doc_id AND d.folder_id=c.folder_id AND d.sha256=r.sha256
             GROUP BY c.doc_id, c.page
            """,
            (doc_ids, pages, hashes, folder_id),
        ).fetchall()
    return {(doc_id, page): text or "" for doc_id, page, text in rows}


@dataclass(frozen=True)
class Evidence:
    folder_id: str
    folder_name: str
    doc_id: str
    doc_name: str
    page: int
    chunk_index: int
    text: str
    sha256: str
    language: str = "und"
    section: str | None = None
    parent_index: int = 0


def adjacent_chunks(folder_id: str, folder_name: str, approved: Mapping[str, str],
                    positions: Sequence[tuple[str, int]]) -> list[Evidence]:
    """Fetch only the requested offsets of currently approved document versions."""
    keys = sorted({(doc, index, approved[doc]) for doc, index in positions if doc in approved and index >= 0})
    if not keys:
        return []
    docs, indices, hashes = map(list, zip(*keys, strict=True))
    with connect() as db:
        db.execute("SET LOCAL statement_timeout='5s'")
        rows = db.execute("""
            WITH requested AS (
                SELECT * FROM unnest(%s::text[], %s::bigint[], %s::text[]) AS r(doc_id,chunk_index,sha256)
            )
            SELECT c.folder_id,c.folder_name,c.doc_id,c.doc_name,c.page,c.chunk_index,c.text,d.sha256,
                   c.language,c.section,c.parent_index
              FROM folder_chunks_v2 c
              JOIN folder_documents d USING (folder_id,doc_id)
              JOIN requested r ON r.doc_id=c.doc_id AND r.chunk_index=c.chunk_index AND r.sha256=d.sha256
             WHERE c.folder_id=%s AND c.folder_name=%s
        """, (docs, indices, hashes, folder_id, folder_name)).fetchall()
    return [Evidence(*row) for row in rows]


def search(
    folder_id: str,
    folder_name: str,
    approved: Mapping[str, str],
    question: str,
    query_vector: Sequence[float],
    limit: int = 32,
    embed_model: str | None = None,
) -> list[Evidence]:
    """Exact scoped cosine and script-neutral keyword ranks fused with a document penalty.

    Filter before ranking. A global ANN scan can exhaust its candidate budget on
    unrelated folders, even when a SQL filter is applied to the returned neighbors.
    """
    if not approved:
        return []
    with connect() as db:
        db.execute("SET LOCAL statement_timeout='5s'")
        rows = db.execute(
            """
            WITH allowed AS (
                SELECT * FROM unnest(%s::text[],%s::text[]) AS a(doc_id,sha256)
            ), terms AS MATERIALIZED (
                SELECT websearch_to_tsquery('simple',
                    array_to_string(tsvector_to_array(to_tsvector('simple',%s)), ' OR ')) AS query
            ), corpus AS MATERIALIZED (
                SELECT c.chunk_id,c.doc_id,c.embedding <=> %s::vector AS distance,
                       ts_rank_cd(c.tsv,(SELECT query FROM terms),32) AS keyword
                  FROM folder_chunks_v2 c
                  JOIN folder_documents d USING (doc_id,folder_id)
                  JOIN allowed a ON a.doc_id=c.doc_id AND a.sha256=d.sha256
                 WHERE c.folder_id=%s AND c.folder_name=%s AND d.embed_model=%s
            ), ranks AS (
                SELECT chunk_id,doc_id,
                       1.0/(60 + row_number() OVER (ORDER BY distance,chunk_id)) +
                       CASE WHEN keyword > 0 THEN
                           1.0/(60 + row_number() OVER (ORDER BY keyword DESC,chunk_id))
                           ELSE 0 END AS score
                  FROM corpus
            ), candidates AS (
                SELECT chunk_id, score /
                    (1 + 0.12 * (row_number() OVER (PARTITION BY doc_id ORDER BY score DESC,chunk_id)-1)) AS weight
                  FROM ranks
                 ORDER BY weight DESC,chunk_id LIMIT %s
            )
            SELECT c.folder_id,c.folder_name,c.doc_id,c.doc_name,c.page,c.chunk_index,c.text,d.sha256,
                   c.language,c.section,c.parent_index
              FROM candidates
              JOIN folder_chunks_v2 c USING (chunk_id)
              JOIN folder_documents d USING (doc_id,folder_id)
             WHERE c.folder_id=%s
             ORDER BY candidates.weight DESC,c.chunk_id
        """,
            (
                list(approved),
                list(approved.values()),
                question,
                _literal(query_vector),
                folder_id,
                folder_name,
                embed_model or os.getenv("EMBEDDING_MODEL", "bge-m3"),
                limit,
                folder_id,
            ),
        ).fetchall()
    return [Evidence(*row) for row in rows]


def graph_cursor(document: Mapping[str, Any]) -> int:
    with connect() as db:
        row = db.execute("""
            SELECT COALESCE(p.next_chunk,0) FROM folder_documents d
              LEFT JOIN folder_graph_progress p USING(doc_id)
             WHERE d.doc_id=%s AND d.folder_id=%s AND d.sha256=%s
        """, (document["doc_id"], document["folder_id"], document["sha256"])).fetchone()
    if not row:
        raise ValueError("Graph document is no longer the indexed source")
    return row[0]


def graph_replace(document: Mapping[str, Any], relations: Sequence[Mapping[str, Any]],
                  *, checkpoint: tuple[int, int] | None = None) -> None:
    """Replace all edges, or commit a bounded worker batch and its resume cursor together."""
    import json

    folder_id = document["folder_id"]
    doc_id = document["doc_id"]

    def entity(name: str) -> str:
        normalized = " ".join(unicodedata.normalize("NFKC", name).casefold().split())
        return hashlib.sha256((folder_id + "\0" + normalized).encode()).hexdigest()

    with connect() as db:
        _lock(db, doc_id)
        row = db.execute("SELECT sha256,index_epoch FROM folder_documents WHERE doc_id=%s AND folder_id=%s",
                         (doc_id, folder_id)).fetchone()
        if not row or row[0] != document["sha256"] or row[1] != document.get("index_epoch", 0):
            raise ValueError("Graph document is no longer the indexed source")
        if checkpoint is None or checkpoint[0] == 0:
            db.execute("DELETE FROM kg_edges WHERE doc_id=%s", (doc_id,))
            db.execute("DELETE FROM folder_graph_progress WHERE doc_id=%s", (doc_id,))
        else:
            current = db.execute("SELECT next_chunk FROM folder_graph_progress WHERE doc_id=%s", (doc_id,)).fetchone()
            if not current or current[0] != checkpoint[0]:
                raise ValueError("Graph checkpoint changed")
        for item in relations:
            source_name, target_name = item["subject"].strip(), item["object"].strip()
            relation, quote = item["relation"].strip(), item["quote"].strip()
            source_key, target_key = entity(source_name), entity(target_name)
            for key, name, aliases in (
                (source_key, source_name, item.get("subject_aliases", [])),
                (target_key, target_name, item.get("object_aliases", [])),
            ):
                aliases = [a.strip() for a in aliases if isinstance(a, str) and a.strip()
                           and a.strip() != name and a.strip() in quote]
                aliases = list(dict.fromkeys(aliases))[:12]
                db.execute("""
                    INSERT INTO kg_entities(folder_id,entity_key,name,aliases)
                    VALUES(%s,%s,%s,%s::jsonb)
                    ON CONFLICT(folder_id,entity_key) DO UPDATE SET aliases=(
                        SELECT COALESCE(jsonb_agg(DISTINCT value),'[]'::jsonb)
                          FROM jsonb_array_elements_text(kg_entities.aliases || EXCLUDED.aliases) AS alias(value)
                    )
                """, (folder_id, key, name, json.dumps(aliases, ensure_ascii=False)))
            db.execute("""
                INSERT INTO kg_edges(folder_id,doc_id,page,chunk_index,source_key,relation,target_key,quote)
                VALUES(%s,%s,%s,%s,%s,%s,%s,%s)
                ON CONFLICT DO NOTHING
            """, (folder_id, doc_id, item["page"], item["chunk_index"], source_key,
                  relation, target_key, quote))
        if checkpoint is not None:
            db.execute("""
                INSERT INTO folder_graph_progress(doc_id,next_chunk) VALUES(%s,%s)
                ON CONFLICT(doc_id) DO UPDATE SET next_chunk=EXCLUDED.next_chunk
            """, (doc_id, checkpoint[1]))
        if not checkpoint or not checkpoint[0]:
            _discard_orphans(db, folder_id)


def graph_search(folder_id: str, approved: Mapping[str, str], question: str, limit: int = 12) -> list[Evidence]:
    """Find graph-related chunks, but return their indexed source text for grounded answers."""
    if not approved:
        return []
    terms = [word for word in words(question) if len(word) >= 3]
    terms = [word for word in terms if word not in {"what", "when", "where", "which", "with", "from", "into", "about"}]
    if not terms:
        return []
    patterns = ["%" + word.replace("%", "\\%").replace("_", "\\_") + "%" for word in terms[:12]]
    try:
        with connect() as db:
            db.execute("SET LOCAL statement_timeout='1200ms'")
            db.execute("SET LOCAL lock_timeout='350ms'")
            rows = db.execute("""
                WITH allowed AS (
                    SELECT * FROM unnest(%s::text[],%s::text[]) AS a(doc_id,sha256)
                ), edges AS MATERIALIZED (
                    SELECT g.doc_id,g.chunk_index,g.source_key,g.target_key,g.folder_id,g.quote,d.sha256
                      FROM kg_edges g JOIN folder_documents d USING(doc_id,folder_id)
                      JOIN allowed a ON a.doc_id=g.doc_id AND a.sha256=d.sha256
                     WHERE g.folder_id=%s
                ), names AS MATERIALIZED (
                    SELECT DISTINCT e.entity_key,e.name,
                        CASE WHEN position(a.value in g.quote)>0 THEN a.value END AS alias
                      FROM edges g JOIN kg_entities e ON e.folder_id=g.folder_id
                       AND e.entity_key IN (g.source_key,g.target_key)
                      LEFT JOIN LATERAL jsonb_array_elements_text(e.aliases) a(value) ON true
                ), aliases AS (
                    SELECT lower(alias) AS alias,min(entity_key) AS entity_key FROM names
                     WHERE alias IS NOT NULL GROUP BY lower(alias) HAVING count(DISTINCT entity_key)=1
                ), entities AS MATERIALIZED (
                    SELECT DISTINCT n.entity_key,coalesce(a.entity_key,n.entity_key) AS canonical,n.name,n.alias
                      FROM names n LEFT JOIN aliases a ON lower(n.name)=a.alias
                ), matched AS (
                    SELECT DISTINCT canonical FROM entities
                     WHERE lower(name) LIKE ANY(%s::text[]) OR lower(alias) LIKE ANY(%s::text[])
                ), links AS MATERIALIZED (
                    SELECT DISTINCT g.doc_id,g.chunk_index,g.sha256,g.folder_id,
                           s.canonical AS src,t.canonical AS dst
                      FROM edges g JOIN entities s ON g.source_key=s.entity_key
                      JOIN entities t ON g.target_key=t.entity_key
                ), direct AS MATERIALIZED (
                    SELECT * FROM links WHERE src IN (SELECT canonical FROM matched)
                        OR dst IN (SELECT canonical FROM matched)
                ), neighbors AS (
                    SELECT src FROM direct UNION SELECT dst FROM direct
                ), ranked AS (
                    SELECT folder_id,doc_id,chunk_index,sha256,min(hop) AS hop FROM (
                        SELECT *,1 AS hop FROM direct
                        UNION ALL
                        SELECT *,2 AS hop FROM links WHERE src IN (SELECT src FROM neighbors)
                            OR dst IN (SELECT src FROM neighbors)
                    ) x GROUP BY folder_id,doc_id,chunk_index,sha256
                )
                SELECT c.folder_id,c.folder_name,c.doc_id,c.doc_name,c.page,c.chunk_index,c.text,g.sha256,
                       c.language,c.section,c.parent_index
                  FROM ranked g JOIN folder_chunks_v2 c USING(folder_id,doc_id,chunk_index)
                 ORDER BY row_number() OVER (PARTITION BY g.hop ORDER BY c.page,c.chunk_id),g.hop LIMIT %s
            """, (list(approved), list(approved.values()), folder_id, patterns, patterns, limit)).fetchall()
    except Exception as exc:
        import psycopg
        if not isinstance(exc, (psycopg.Error, TimeoutError, ConnectionError)):
            raise
        log.warning("Knowledge graph lookup unavailable; retaining vector results (%s)", type(exc).__name__)
        return []
    return [Evidence(*row) for row in rows]
