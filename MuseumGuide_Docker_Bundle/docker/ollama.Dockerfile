FROM ollama/ollama:0.40.25
ENV OLLAMA_HOST=0.0.0.0:11434 OLLAMA_MODELS=/models OLLAMA_KEEP_ALIVE=30m OLLAMA_NUM_PARALLEL=1
COPY docker/ollama-start.sh /usr/local/bin/ollama-start
