#!/bin/sh
# Start only one model server. Reuse local model files on subsequent starts.
set -eu
ready=/tmp/museum-models-ready
rm -f "$ready"
ollama serve &
server=$!
trap 'kill -TERM "$server" 2>/dev/null || true; wait "$server" || true' EXIT
trap 'exit 0' TERM INT
until ollama list >/dev/null 2>&1; do
    kill -0 "$server" || exit 1
    sleep 1
done
ensure_model() {
    if ! ollama show "$1" >/dev/null 2>&1; then
        ollama pull "$1"
    fi
    ollama show "$1" >/dev/null
    echo "Verified $1"
}
ensure_model "$LLM_MODEL"
if [ "$LLM_FAST_MODEL" != "$LLM_MODEL" ]; then ensure_model "$LLM_FAST_MODEL"; fi
ensure_model "$EMBEDDING_MODEL"
if [ "$EMBEDDING_COMPARE_ENABLED" = true ]; then ensure_model "$EMBEDDING_COMPARE_MODEL"; fi
touch "$ready"
wait "$server"
