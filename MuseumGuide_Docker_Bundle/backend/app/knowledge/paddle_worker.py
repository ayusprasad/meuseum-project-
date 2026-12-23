"""Local PaddleOCR process. One image per request. No network-facing API."""

import json
import os
import sys
from functools import lru_cache
from io import BytesIO


@lru_cache(maxsize=1)
def load(lang):
    if lang == "vl":
        from paddleocr import PaddleOCRVL

        return PaddleOCRVL(device="cpu", cpu_threads=1)
    from paddleocr import PaddleOCR

    # PaddleOCR ignores lang when given an explicit detector. Select both models.
    script = {"en": "en", "es": "latin", "mr": "devanagari", "hi": "devanagari"}.get(lang)
    if not script:
        # PaddleOCR 3.8 has no Bengali mobile recognizer. Let the caller use Tesseract.
        raise ValueError("unsupported mobile recognition language")
    return PaddleOCR(
        device="cpu",
        cpu_threads=1,
        text_detection_model_name="PP-OCRv5_mobile_det",
        text_recognition_model_name=f"{script}_PP-OCRv5_mobile_rec",
        use_doc_orientation_classify=False,
        use_doc_unwarping=False,
        use_textline_orientation=False,
    )


def predict(lang, payload):
    import numpy as np
    from PIL import Image

    with Image.open(BytesIO(payload)) as image:
        bgr = np.asarray(image.convert("RGB"))[:, :, ::-1].copy()
    result = next(iter(load(lang).predict(bgr)))
    if lang == "vl":
        return {"text": result.markdown["markdown_texts"], "confidence": None}
    texts, scores = result["rec_texts"], result["rec_scores"]
    score = sum(float(s) * len(t) for s, t in zip(scores, texts)) / max(1, sum(map(len, texts)))
    return {"text": "\n".join(texts), "confidence": round(100 * score, 2)}


if __name__ == "__main__":
    # Keep native library output off the protocol even when it bypasses Python's stdout.
    protocol = os.fdopen(os.dup(sys.stdout.fileno()), "w", encoding="utf8")
    os.dup2(sys.stderr.fileno(), sys.stdout.fileno())
    while header := sys.stdin.buffer.readline(128):
        lang, length = header.decode("ascii").split()
        if not 0 < int(length) < 64 * 1024 * 1024:
            sys.exit(1)
        payload = sys.stdin.buffer.read(int(length))
        try:
            reply = predict(lang, payload)
        except (OSError, RuntimeError, ValueError, AttributeError, KeyError, TypeError, ImportError):
            reply = {"unavailable": True}
        print(json.dumps(reply, ensure_ascii=False), flush=True, file=protocol)
