#!/bin/sh
set -eu

# Keep the bootstrap administrator separate from the runtime application role.
psql --set ON_ERROR_STOP=on --set app_password="$VECTOR_DB_PASSWORD" \
  --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<'SQL'
CREATE EXTENSION IF NOT EXISTS vector;
CREATE ROLE museum_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD :'app_password';
ALTER DATABASE museum_vectors OWNER TO museum_app;
GRANT USAGE, CREATE ON SCHEMA public TO museum_app;
SQL
