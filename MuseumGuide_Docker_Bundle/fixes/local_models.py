"""Local Ollama embeddings plus the packaged passage reranker."""
import json
import logging
import math
import os
import threading
import time
from collections import OrderedDict
from pathlib import Path
from urllib.request import Request, urlopen

os.environ.setdefault('HF_HOME', str(Path(__file__).resolve().parents[3] / 'data' / 'models'))
import torch
from sentence_transformers import CrossEncoder

EMBED_MODEL = os.getenv('EMBEDDING_MODEL', 'bge-m3')
EMBEDDING_BASE_URL = os.getenv('EMBEDDING_BASE_URL', 'http://ollama:11434').rstrip('/')
EMBEDDING_DIMENSIONS = int(os.getenv('EMBEDDING_DIMENSIONS', '1024'))
RERANK_MODEL = os.getenv(
    'RERANK_MODEL', 'cross-encoder/mmarco-mMiniLMv2-L12-H384-v1'
)
log = logging.getLogger('museum')


class OllamaEmbedder:
    """Batch embeddings through Ollama without duplicating model weights in the app."""

    model_name = EMBED_MODEL

    def __init__(self, base_url=EMBEDDING_BASE_URL, model=EMBED_MODEL, dimensions=EMBEDDING_DIMENSIONS):
        self.base_url = base_url.rstrip('/')
        self.model_name = model
        self.dimensions = dimensions
        self._query_cache = OrderedDict()
        self._query_cache_lock = threading.RLock()

    def get_sentence_embedding_dimension(self):
        return self.dimensions

    def encode(self, texts, normalize_embeddings=True, show_progress_bar=False):
        if not isinstance(texts, (list, tuple)) or not texts or any(not isinstance(x, str) for x in texts):
            raise ValueError('Embedding input must be a non-empty list of strings')
        query_key = (self.model_name, self.dimensions, texts[0]) if (
            normalize_embeddings and
            len(texts) == 1 and texts[0].startswith(
                'Represent this sentence for searching relevant passages: '
            )
        ) else None
        if query_key is not None:
            with self._query_cache_lock:
                cached = self._query_cache.get(query_key)
                if cached and cached[0] > time.monotonic():
                    self._query_cache.move_to_end(query_key)
                    return [list(cached[1])]
                if cached:
                    self._query_cache.pop(query_key, None)
        body = json.dumps({'model': self.model_name, 'input': list(texts), 'truncate': False,
                           'keep_alive': '30m'}, ensure_ascii=False).encode()
        request = Request(self.base_url + '/api/embed', body, {'Content-Type': 'application/json'}, method='POST')
        with urlopen(request, timeout=max(30, int(os.getenv('EMBEDDING_TIMEOUT', '180')))) as response:
            result = json.loads(response.read())
        vectors = result.get('embeddings')
        if not isinstance(vectors, list) or len(vectors) != len(texts):
            raise RuntimeError('Ollama returned an invalid embedding batch')
        output = []
        for vector in vectors:
            if not isinstance(vector, list) or len(vector) != self.dimensions:
                raise RuntimeError(f'{self.model_name} must return {self.dimensions}-dimensional vectors')
            values = [float(value) for value in vector]
            norm = math.sqrt(sum(value * value for value in values))
            if not norm or not math.isfinite(norm) or any(not math.isfinite(value) for value in values):
                raise RuntimeError('Ollama returned a non-finite embedding')
            output.append([value / norm for value in values] if normalize_embeddings else values)
        if query_key is not None:
            with self._query_cache_lock:
                self._query_cache[query_key] = (time.monotonic() + 300.0, tuple(output[0]))
                self._query_cache.move_to_end(query_key)
                while len(self._query_cache) > 512:
                    self._query_cache.popitem(last=False)
        return output


class LocalModels:
    def __init__(self, data):
        os.environ.setdefault('HF_HOME', str(data / 'models'))
        threads = int(os.getenv('MODEL_CPU_THREADS', '0'))
        if threads > 0:
            torch.set_num_threads(threads)
        self.embed = OllamaEmbedder()
        rerank_max_length = max(64, min(512, int(os.getenv('RERANK_MAX_LENGTH', '256'))))
        try:
            self.reranker = CrossEncoder(
                RERANK_MODEL, local_files_only=True, max_length=rerank_max_length
            )
        except (OSError, RuntimeError) as exc:
            log.warning('Reranker unavailable (%s); continuing without reranking', type(exc).__name__)
            self.reranker = None
        self.manifest = {}
        self.indexes = {}
        self.corpora = {}
        if self.embed.get_sentence_embedding_dimension() != EMBEDDING_DIMENSIONS:
            raise RuntimeError(f'The multilingual pgvector index expects {EMBEDDING_DIMENSIONS}-dimensional embeddings')
        self.embed.encode(['museum artifact'], normalize_embeddings=True)
        if self.reranker is not None:
            try:
                self.reranker.predict([('museum artifact', 'museum artifact')])
            except (OSError, RuntimeError, TimeoutError) as exc:
                log.warning('Reranker warm-up unavailable (%s); continuing without reranking', type(exc).__name__)
                self.reranker = None
