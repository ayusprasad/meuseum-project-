"""Require a folder-aware project snapshot. Diagnostics are implemented by the app."""
from pathlib import Path

app = Path('/app/backend/app')
for module in ('main.py', 'knowledge/storage.py', 'knowledge/documents.py',
               'knowledge/migration.py', 'rag/folders.py', 'store/pgvector.py'):
    source = (app / module).read_text(encoding='utf8')
    compile(source, module, 'exec')
if not (app.parent.parent / 'frontend/dist/index.html').is_file():
    raise RuntimeError('Build the dashboard before snapshotting the source app.')
