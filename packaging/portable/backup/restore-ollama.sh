#!/bin/sh
set -eu

. /backup/restore-common.sh
lock_volume /models

validate_contents() {
    # The archive stores its manifests before the blobs. A single manifest
    # cannot certify an interrupted extract. Check every referenced layer.
    manifests="$1/manifests"
    [ -d "$manifests" ] && [ -n "$(find "$manifests" -type f -print -quit)" ] ||
        stop_restore "No Ollama manifests. Preserve this volume for recovery."
    find "$manifests" -type f -exec sh -ec '
        blobs=$1
        shift
        for file do
            refs=$(grep -Eo "sha256:[0-9a-f]{64}" "$file")
            for ref in $refs; do
                layer="$blobs/$(printf "%s" "$ref" | tr : -)"
                [ -f "$layer" ] && [ -s "$layer" ] || exit 1
            done
        done
    ' sh "$1/blobs" {} + || stop_restore "Missing Ollama layer or invalid manifest. Preserve the existing model files."
}

if [ -f "$pending/complete" ] || { [ ! -d "$pending" ] && [ -d "$root/manifests" ]; }; then
    validate_contents "$root"
    echo "ollama_models already initialized; skipping restore."
    exit 0
fi

restore_volume /backup/ollama_models.tar
touch "$pending/complete"
echo "ollama_models restore completed successfully."
