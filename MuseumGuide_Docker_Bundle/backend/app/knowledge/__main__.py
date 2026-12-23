"""Operator commands for the same SQLite volume and pgvector service as FastAPI."""

import argparse
import json

from ..store import pgvector
from . import engine, migration, reviews


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        'command', choices=['migrate', 'check', 'verify', 'status', 'reindex', 'rebuild', 'ingest']
    )
    parser.add_argument('--folder-id')
    args = parser.parse_args()
    if args.command == 'migrate':
        migration.migrate()
        pgvector.initialize()
    elif args.command in ('reindex', 'rebuild', 'ingest'):
        print(json.dumps({'queued': reviews.reindex(args.folder_id)}))
        return
    elif args.command in ('check', 'verify'):
        issues = engine.check()
        print(json.dumps({'ok': not issues, 'issues': issues}, indent=2))
        raise SystemExit(int(bool(issues)))
    print(json.dumps(engine.report(), indent=2))


if __name__ == '__main__':
    main()
