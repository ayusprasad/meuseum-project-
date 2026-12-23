"""Read-only report for the active folder catalogue. Run inside the app container."""
import json
from backend.app.knowledge import engine, storage
from backend.app.store import pgvector


def coverage() -> dict:
    inventory = pgvector.inventory()
    with storage.database() as db:
        folders = db.execute("SELECT count(*) FROM folders").fetchone()[0]
        rows = [
            dict(folder_id=r['folder_id'], folder_name=r['folder_name'], doc_id=r['doc_id'],
                 filename=r['stored_filename'], pages=r['page_count'], status=r['index_status'],
                 chunks=r['chunk_count'], vectors=inventory.get(r['doc_id'], {}).get('chunk_count', 0))
            for r in db.execute(storage.DOCS+" WHERE status='approved' ORDER BY d.id")
        ]
    return dict(folders=folders, approved=len(rows), documents=rows, issues=engine.check())


if __name__ == '__main__':
    result = coverage()
    print(json.dumps(result, indent=2))
    raise SystemExit(int(bool(result['issues'])))
