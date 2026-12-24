#!/bin/sh
set -eu

. /backup/restore-common.sh
lock_volume /state
sentinel="$root/.content-initialized"

validate_contents() {
    db="$1/museum.db"
    [ ! -L "$db" ] && [ -f "$db" ] && [ -s "$db" ] || stop_restore "Missing or invalid catalogue. Preserve this volume for recovery."
    # Existing installations can have a committed WAL after a crash. Leave
    # recovery to the app, which opens SQLite as its normal unprivileged user.
    if [ -f "$sentinel" ] && [ -s "$db-wal" ]; then
        return 0
    fi
    python -B - "$db" <<'PY'
from pathlib import Path
import sqlite3
import sys

uri = Path(sys.argv[1]).as_uri() + "?mode=ro&immutable=1"
try:
    with sqlite3.connect(uri, uri=True) as db:
        if db.execute("PRAGMA quick_check(1)").fetchone() != ("ok",):
            raise sqlite3.DatabaseError()
except sqlite3.DatabaseError:
    sys.exit("ERROR: Catalogue failed SQLite validation. Preserve this volume for recovery.")
PY
}

[ ! -L "$sentinel" ] || stop_restore "Unsafe initialization marker."
if [ -f "$sentinel" ]; then
    validate_contents "$root"
    echo "app_state already initialized; skipping restore."
    exit 0
fi

restore_volume /backup/app_state.tar.gz
chown -R 10001:10001 /state
touch "$sentinel"
echo "app_state restore completed successfully."
