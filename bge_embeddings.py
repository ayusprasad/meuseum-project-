"""Local BGE embedding for museum passages and visitor questions."""
from functools import lru_cache
from pathlib import Path
import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

ROOT = Path(__file__).resolve().parent
REVISION = "BAAI/bge-small-en-v1.5:5c38ec7c405ec4b44b94cc5a9bb96e735b38267a:onnx"
QUERY_PREFIX = "Represent this sentence for searching relevant passages: "

@lru_cache(maxsize=1)
def runtime():
    base = ROOT / "app" / ".deps" / "bge"
    tokenizer = Tokenizer.from_file(str(base / "tokenizer.json"))
    tokenizer.enable_truncation(max_length=512)
    tokenizer.enable_padding(pad_id=0, pad_token="[PAD]")
    options = ort.SessionOptions()
    options.intra_op_num_threads = 4
    options.inter_op_num_threads = 1
    session = ort.InferenceSession(str(base / "onnx" / "model.onnx"), options, providers=["CPUExecutionProvider"])
    return tokenizer, session

def encode(texts, query=False):
    tokenizer, session = runtime()
    batch = tokenizer.encode_batch([(QUERY_PREFIX if query else "") + t for t in texts])
    ids = np.asarray([x.ids for x in batch], dtype=np.int64)
    mask = np.asarray([x.attention_mask for x in batch], dtype=np.int64)
    available = {"input_ids": ids, "attention_mask": mask, "token_type_ids": np.zeros_like(ids)}
    hidden = session.run(None, {x.name: available[x.name] for x in session.get_inputs()})[0]
    vectors = hidden[:, 0, :]
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    if vectors.shape[1] != 384 or not np.isfinite(vectors).all() or np.any(norms <= 0):
        raise RuntimeError("Invalid BGE embedding")
    return (vectors / norms).astype(np.float32)
