#!/bin/sh
# Run only inside the isolated PostgreSQL fixture container from the README.
set -eu
[ "${MUSEUM_PG_FIXTURE:-}" = "tmpfs" ] || exit 2
[ ! -e /tmp/data ] && [ -f /input/restore-common.sh ] || exit 2
for cmd in sh awk cut basename sha256sum mktemp grep pg_restore pg_dump psql initdb pg_ctl; do command -v "$cmd"; done
export PGPORT=55441 PGHOST=/tmp PGUSER=postgres PGDATABASE=postgres POSTGRES_USER=postgres POSTGRES_DB=target
initdb -D /tmp/data -A trust -E UTF8 --no-locale >/dev/null
pg_ctl -D /tmp/data -o "-c listen_addresses='' -c port=55441 -c unix_socket_directories=/tmp -c shared_buffers=4MB -c max_connections=8 -c maintenance_work_mem=4MB" -l /tmp/server.log start
trap 'pg_ctl -D /tmp/data -m fast stop' EXIT
cp /input/restore-common.sh /backup/
cp /input/pgvector-init/02-restore-pgvector.sh /backup/
psql -Xv ON_ERROR_STOP=1 <<'SQL'
CREATE ROLE museum_app;
CREATE DATABASE target OWNER museum_app;
CREATE DATABASE conflict OWNER museum_app;
CREATE EXTENSION vector;
CREATE TABLE public.folder_chunks(id int, label text);
INSERT INTO public.folder_chunks VALUES (1,'fixture');
CREATE TABLE public.z_last(id int);
\c target
CREATE EXTENSION vector;
\c conflict
CREATE EXTENSION vector;
CREATE TABLE public.z_last(id int);
SQL
pg_dump --format=custom --no-owner --no-acl -f /backup/pgvector_state.dump
sha256sum /backup/pgvector_state.dump | sed 's|/backup/|backup/|' > /backup/SHA256SUMS.txt
sh /backup/02-restore-pgvector.sh
test "$(psql -XAt -d target -c 'SELECT count(*) FROM folder_chunks')" = 1
if POSTGRES_DB=conflict sh /backup/02-restore-pgvector.sh > /tmp/conflict.log 2>&1; then
    echo 'Expected conflict' >&2
    exit 1
fi
grep -q 'relation "z_last" already exists' /tmp/conflict.log
test "$(psql -XAt -d conflict -c "SELECT to_regclass('public.folder_chunks') IS NULL")" = t
echo "Synthetic PostgreSQL import and conflict rollback verified."
