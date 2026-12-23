#!/bin/sh
set -eu

dump_file="/backup/pgvector_state.dump"
if [ ! -s "$dump_file" ]; then
  echo "WARNING: $dump_file not found or empty; starting with an empty vector database." >&2
  exit 0
fi

# 01-museum-vector.sh already created the vector extension as superuser.
# Skip EXTENSION and COMMENT on EXTENSION entries so restoring as museum_app succeeds cleanly.
toc_file="/tmp/pg_restore.list"
pg_restore -l "$dump_file" | grep -vE ' (EXTENSION|COMMENT) - (EXTENSION )?vector( |$)' > "$toc_file"

echo "Restoring pgvector database '${POSTGRES_DB}' from $dump_file..."
pg_restore \
  --username="$POSTGRES_USER" \
  --dbname="$POSTGRES_DB" \
  --no-owner \
  --no-privileges \
  --role=museum_app \
  --exit-on-error \
  --use-list="$toc_file" \
  "$dump_file"
rm -f "$toc_file"

echo "Ensuring museum_app owns all restored objects in '${POSTGRES_DB}'..."
psql --set ON_ERROR_STOP=on --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<'SQL'
GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO museum_app;
GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public TO museum_app;
SQL

echo "pgvector restore completed."
