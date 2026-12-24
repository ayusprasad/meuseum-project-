#!/bin/sh
set -eu

. /backup/restore-common.sh
dump_file="/backup/pgvector_state.dump"
verify_archive "$dump_file"

# 01-museum-vector.sh already created the vector extension as superuser.
# Skip EXTENSION and COMMENT on EXTENSION entries so restoring as museum_app succeeds cleanly.
toc_file=$(mktemp)
# Check pg_restore independently. POSIX sh reports only the last pipeline exit.
pg_restore -l "$dump_file" > "$toc_file"
grep -vE ' (EXTENSION|COMMENT) - (EXTENSION )?vector( |$)' "$toc_file" > "$toc_file.filtered"

echo "Restoring pgvector database '${POSTGRES_DB}' from $dump_file..."
pg_restore \
  --username="$POSTGRES_USER" \
  --dbname="$POSTGRES_DB" \
  --no-owner \
  --no-privileges \
  --role=museum_app \
  --exit-on-error \
  --single-transaction \
  --use-list="$toc_file.filtered" \
  "$dump_file"

echo "Ensuring museum_app owns all restored objects in '${POSTGRES_DB}'..."
psql --set ON_ERROR_STOP=on --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<'SQL'
GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO museum_app;
GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public TO museum_app;
SQL

echo "pgvector restore completed."
