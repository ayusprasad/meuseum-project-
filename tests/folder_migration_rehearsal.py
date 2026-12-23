"""Exercise the existing catalogue on a private copy and an isolated database schema."""

import os
from pathlib import Path
import sqlite3
import tempfile
import uuid

from backend.app import config
from backend.app.knowledge import jobs, engine, migration, storage
from backend.app.store import pgvector
from backend.app.rag.local_models import LocalModels


def main():
    assert os.environ.get("MUSEUM_STACK") == "museum_foldertest"
    with tempfile.TemporaryDirectory() as directory:
        model_data = config.DATA
        config.DATA = Path(directory)
        storage.ROOT = config.DATA / "storage"
        with sqlite3.connect("file:/original/museum.db?mode=ro", uri=True) as original:
            with sqlite3.connect(config.DATA / "museum.db") as db:
                original.backup(db)
            active = {
                r[0]
                for r in original.execute(
                    "SELECT id FROM artifacts WHERE publication='published' AND deleted_at IS NULL"
                )
            }
        original.close()
        db.close()
        schema = 'rehearsal_' + uuid.uuid4().hex
        connect = pgvector.connect
        with connect() as pg:
            pg.execute(f"CREATE SCHEMA {schema}")

        def scoped():
            conn = connect()
            conn.execute(f"SET search_path={schema},public")
            return conn

        pgvector.connect = scoped
        try:
            migration.migrate()
            pgvector.initialize()
            with storage.database() as db:
                tokens = dict(db.execute('SELECT folder_id,qr_token FROM folders'))
                assert set(tokens) == active and len(set(tokens.values())) == len(active)
            jobs.recover()
            print('Migrated', len(active), 'published artifacts')
            models = LocalModels(model_data)
            while job := jobs.claim():
                jobs.process(job, models)
                if job['id'] % 25 == 0:
                    print('Processed', job['id'])
            migration.migrate()
            pgvector.initialize()
            jobs.recover()
            assert not jobs.claim()
            with storage.database() as db:
                assert tokens == dict(db.execute('SELECT folder_id,qr_token FROM folders'))
                print(
                    'Documents, pages, chunks:',
                    tuple(
                        db.execute(
                            'SELECT count(*),sum(page_count),sum(chunk_count) FROM documents'
                        ).fetchone()
                    ),
                )
            issues = engine.check()
            assert not issues, issues
            print("PASS complete migration, idempotence, labels, files and vector inventory")
        finally:
            with connect() as pg:
                pg.execute(f"DROP SCHEMA {schema} CASCADE")


if __name__ == '__main__':
    main()
