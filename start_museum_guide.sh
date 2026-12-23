#!/bin/sh
set -eu
cd "$(dirname "$0")"
command -v python3 >/dev/null || { echo 'Install Python 3.10+ first.' >&2; exit 1; }
if [ ! -x .venv/bin/python ]; then
  python3 -m venv --without-pip .venv
fi
exec .venv/bin/python scripts/museum_launcher.py "$@"
