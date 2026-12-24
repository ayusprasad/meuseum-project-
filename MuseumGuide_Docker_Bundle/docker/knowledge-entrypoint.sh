#!/bin/sh
set -eu
python /usr/local/bin/verify-content.py

# This image can start a new installation, never recover by copying a seed
# over an existing catalogue. Leave a partial copy intact for inspection.
if [ ! -f /state/.content-initialized ]; then
    if [ -n "$(ls -A /state)" ]; then
        echo "Unmarked museum state is not empty. Verify the volume and restore from a checked backup." >&2
        exit 1
    fi
    mkdir /state/.seeding
    cp -a /opt/museum/content/. /state/
    test -s /state/museum.db
    touch /state/.content-initialized
    rmdir /state/.seeding
fi
if [ ! -s /state/museum.db ] || [ -L /state/museum.db ]; then
    echo "The museum catalogue is missing, empty or a symbolic link. Check the state volume." >&2
    exit 1
fi
exec python -m uvicorn backend.app.main:app --host 0.0.0.0 --port 8000 --no-access-log
