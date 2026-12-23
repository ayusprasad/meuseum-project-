#!/bin/sh
set -eu
cd "$(dirname "$0")"
arch=$(docker version --format '{{.Server.Arch}}')
case "$arch" in
  amd64|x86_64) archive=museum-guide.tar ;;
  arm64|aarch64) archive=museum-guide-arm64.tar ;;
  *) echo "Unsupported Docker architecture $arch" >&2; exit 1 ;;
esac
if [ ! -f "$archive" ]; then
  echo "Copy $archive into this folder to start on $arch." >&2
  exit 1
fi
docker image load --input "$archive"
docker compose up -d --pull never --wait
docker compose port frontend 8000
