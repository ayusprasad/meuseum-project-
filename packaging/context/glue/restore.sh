#!/bin/sh
set -eu
export PGHOST=postgres PGUSER=museum_app PGDATABASE=museum_vectors
export PGPASSWORD="$(cat /run/keys/VECTOR_DB_PASSWORD)"
if [ "$(psql -XAtc "select to_regclass('public.folder_chunks') is not null")" = t ]; then
  echo 'pgvector cached'
elif [ ! -f /vectors/seed.dump ]; then
  echo 'Existing deployment. Backend will reconcile its own persisted catalogue.'
  exit 0
else
  # Owner installed the extension. Do not restore its superuser-only comment.
  pg_restore --list /vectors/seed.dump | grep -v 'EXTENSION .*vector' > /tmp/restore.list
  pg_restore --use-list=/tmp/restore.list --exit-on-error --single-transaction --no-owner --no-privileges --dbname="$PGDATABASE" /vectors/seed.dump
  echo 'pgvector restored'
fi
psql -X -v ON_ERROR_STOP=1 -c "select count(*) as chunks from public.folder_chunks"
rm -f /vectors/seed.dump
