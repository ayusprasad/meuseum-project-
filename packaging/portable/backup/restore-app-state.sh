#!/bin/sh
set -eu

sentinel="/state/.content-initialized"
db="/state/museum.db"
archive="/backup/app_state.tar.gz"

if [ -f "$sentinel" ] && [ -s "$db" ]; then
  echo "app_state volume already initialized ($db present); skipping restore."
  exit 0
fi

if [ ! -s "$archive" ]; then
  echo "ERROR: $archive is missing or empty, and app_state volume is uninitialized." >&2
  exit 1
fi

echo "First run detected: restoring app_state volume from $archive..."
mkdir -p /state
tar -xzf "$archive" -C /state

if [ ! -s "$db" ]; then
  echo "ERROR: Restore finished but $db is missing!" >&2
  exit 1
fi

touch "$sentinel"
chown -R 10001:10001 /state
echo "app_state restore completed successfully."
