#!/bin/sh
set -eu

archive="/backup/ollama_models.tar"
manifests="/models/manifests"

if [ -d "$manifests" ] && [ -n "$(find "$manifests" -type f -print -quit 2>/dev/null || true)" ]; then
  echo "ollama_models volume already initialized; skipping restore."
  exit 0
fi

if [ ! -s "$archive" ]; then
  echo "ERROR: $archive is missing or empty, and ollama_models volume is uninitialized." >&2
  exit 1
fi

echo "First run detected: restoring ollama_models volume from $archive (this may take 1-2 minutes)..."
mkdir -p /models
tar -xf "$archive" -C /models

if [ ! -d "$manifests" ] || [ -z "$(find "$manifests" -type f -print -quit 2>/dev/null || true)" ]; then
  echo "ERROR: Restore finished but no Ollama model manifests were found in $manifests!" >&2
  exit 1
fi

echo "ollama_models restore completed successfully."
