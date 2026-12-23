"""Operator status and cross-store consistency checks."""

from ..qr.util import decode_image
from ..store import pgvector
from . import jobs, storage as s, watcher


def counts():
    """Status probes need only totals, never filenames, OCR details or errors."""
    with s.database() as db:
        row = db.execute("""SELECT count(*) AS total,
                         count(*) FILTER (WHERE index_status='indexed') AS indexed,
                         count(*) FILTER (WHERE index_status='failed') AS errors
                         FROM documents WHERE status='approved'""").fetchone()
        return dict(indexed=row['indexed'], errors=row['errors'],
                    queued=row['total'] - row['indexed'] - row['errors'])


def report():
    with s.database() as db:
        rows = db.execute(s.DOCS + " WHERE status='approved' ORDER BY d.folder_id, d.id")
        groups = {}
        errors = queued = indexed = 0
        for item in rows:
            group = groups.setdefault(
                item['folder_id'],
                dict(folder=item['folder_name'], status='ready', files=[], chunks=0, error=None),
            )
            group['files'].append(dict(name=item['stored_filename'], error=item['error']))
            group['chunks'] += item['chunk_count']
            if item['index_status'] == 'failed':
                group.update(status='failed', error=item['error'])
                errors += 1
            elif item['index_status'] != 'indexed':
                queued += 1
                if not group['error']:
                    group['status'] = 'processing'
            else:
                indexed += 1
    return dict(
        status='partial' if errors else 'processing' if queued else 'ready',
        documents=list(groups.values()),
        errors=errors,
        queued=queued,
        indexed=indexed,
    )


def check() -> list[str]:
    issues = []
    vectors = pgvector.inventory()
    expected = set()
    with s.database() as db:
        for row in db.execute('SELECT * FROM folders'):
            path = s.qr_path(row)
            expected.add(path)
            try:
                if (
                    path.is_symlink()
                    or decode_image(path.read_bytes()) != row['qr_base'] + '/f/' + row['qr_token']
                ):
                    issues.append(f'QR mismatch: {path}')
            except Exception:
                issues.append(f'Missing or unreadable QR: {path}')
        for row in db.execute(s.DOCS):
            key = row['doc_id']
            if row['cleanup']:
                issues.append(f'Cleanup pending: {key}')
            if row['status'] not in ('pending', 'approved'):
                continue
            try:
                if row['origin'] == 'watch':
                    watcher.source_paths(row, verify=True)
                else:
                    path = s.pdf_path(row)
                    expected.add(path)
                    if not path.is_file() or s.checksum(path) != row['sha256']:
                        issues.append(f'Missing or changed PDF: {key}')
                if row['has_images']:
                    image = s.picture(row)
                    expected.add(image)
                    if not image.is_file():
                        issues.append(f'Missing thumbnail: {key}')
            except (OSError, ValueError):
                issues.append(f'Invalid path: {key}')
            if row['status'] == 'approved':
                if row['index_status'] != 'indexed':
                    issues.append(f"{row['index_status']}: {key}")
                elif not jobs.matches(row, vectors.pop(key, None)):
                    issues.append(f'Vector mismatch: {key}')
    issues.extend(f'Orphan vectors: {key}' for key in vectors)
    issues.extend(
        f'Orphan file: {path}'
        for path in (s.ROOT / 'folders').rglob('*')
        if path.is_file() and path not in expected
    )
    return issues
