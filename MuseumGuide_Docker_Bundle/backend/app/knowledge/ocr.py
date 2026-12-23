"""Page OCR with optional local Paddle workers and an offline Tesseract fallback."""

import atexit
import importlib.util
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
from collections import defaultdict
from io import BytesIO
from pathlib import Path
from threading import Timer

import numpy as np
from PIL import Image

if __package__:
    from . import photo
else:  # parse.py is also launched as a standalone script under python -I.
    import photo


def _png(image):
    buf = BytesIO()
    image.save(buf, format="PNG", compress_level=1)
    return buf.getvalue()


def _tesseract(image, language, data, *options):
    return subprocess.run(
        ["tesseract", "stdin", "stdout", "--tessdata-dir", data, "-l", language, "--dpi", "225", *options],
        env={"PATH": os.defpath, "OMP_THREAD_LIMIT": "1"},
        timeout=60,
        check=True,
        input=_png(image),
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    ).stdout.decode("utf-8", "replace")


def orientation(image, data):
    try:
        small = image.copy()
        small.thumbnail((1400, 1400))
        result = _tesseract(small, "osd", data, "--psm", "0", "-c", "min_characters_to_try=12")
        fields = dict(line.split(": ", 1) for line in result.splitlines() if ": " in line)
        angle = int(fields.get("Rotate", 0)) if float(fields.get("Orientation confidence", 0)) >= 3 else 0
        return angle, fields.get("Script", "")
    except (ValueError, OSError, subprocess.SubprocessError):
        return 0, ""


def read_table(tsv):
    """Reconstitute Tesseract line order, wide column gaps and character-weighted confidence."""
    lines = defaultdict(list)
    scores = lengths = 0
    previous = None
    for row in tsv.splitlines():
        parts = row.split("\t", 11)
        if len(parts) != 12 or parts[0] != "5" or not parts[-1].strip():
            continue
        key = tuple(parts[1:5])
        left, _, width, height = map(int, parts[6:10])
        if lines[key] and previous is not None and left - previous > 2 * height:
            lines[key].append("|")
        lines[key].append(parts[-1].strip())
        previous = left + width
        scores += max(0.0, float(parts[-2])) * len(parts[-1])
        lengths += len(parts[-1])
    return "\n".join(" ".join(line) for line in lines.values()), round(scores / max(1, lengths), 2)


class Paddle:
    """Reuse model weights across this document. Isolate incompatible ML dependencies and native crashes."""

    def __init__(self):
        self.worker = None
        self.disabled = set()

    def close(self):
        if self.worker:
            self.worker.kill()
            self.worker.wait()
            try:
                self.worker.stdin.close()
            except BrokenPipeError:
                pass
            self.worker.stdout.close()
            self.worker = None

    def unavailable(self, lang, backoff):
        self.disabled.add(lang)
        try:
            backoff.touch(mode=0o600, exist_ok=True)
        except OSError:
            # Read-only storage should still allow Tesseract fallback.
            return

    def try_page(self, image, lang):
        if lang in self.disabled or not re.fullmatch("[a-zA-Z0-9_-]{1,24}", lang):
            return None
        python = os.getenv("KNOWLEDGE_PADDLE_PYTHON")
        ready = Path("/opt/paddle/ready")
        home = Path(os.getenv("STORAGE_DIR", "/state/storage")) / ".ocr-models"
        backoff = home / f".retry-{lang}"
        try:
            if not python and ready.is_file():
                if lang == "vl" and ready.read_text().strip() != "vl":
                    return None
                python = "/opt/paddle/bin/python"
            if not python and not importlib.util.find_spec("paddleocr"):
                return None
            if backoff.is_file() and 0 <= time.time() - backoff.stat().st_mtime < 300:
                self.disabled.add(lang)
                return None
            if not self.worker:
                home.mkdir(mode=0o700, parents=True, exist_ok=True)
                # No database, proxy, API or authentication secrets passed to the model worker.
                self.worker = subprocess.Popen(
                    [python or sys.executable, "-I", "-B", str(Path(__file__).with_name("paddle_worker.py"))],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                    env={
                        "HOME": str(home),
                        "PATH": os.defpath,
                        "LANG": "C.UTF-8",
                        "OMP_NUM_THREADS": "1",
                        "OPENBLAS_NUM_THREADS": "1",
                        "PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK": "True",
                    },
                )
            payload = _png(image)
            timeout = min(600, max(1, float(os.getenv("KNOWLEDGE_PADDLE_TIMEOUT", "90"))))
            deadline = Timer(timeout, self.worker.kill)
            deadline.start()
            try:
                self.worker.stdin.write(f"{lang} {len(payload)}\n".encode() + payload)
                self.worker.stdin.flush()
                result = json.loads(self.worker.stdout.readline(4 * 1024 * 1024))
            finally:
                deadline.cancel()
            if result.get("unavailable"):
                self.unavailable(lang, backoff)
                return None
            text, score = result["text"], result["confidence"]
            if not text.strip() or (score is not None and (not math.isfinite(score) or score < 60)):
                return None
            return text, score
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            self.unavailable(lang, backoff)
            self.close()
            return None


_paddle = Paddle()
atexit.register(_paddle.close)


def _complex(image):
    """Detect a ruled table using contiguous strokes. Dense Indic letters are not table borders."""
    mask = np.asarray(image) < 160

    def lines(pixels):
        for row in pixels[pixels.mean(axis=1) > 0.4]:
            if np.diff(np.r_[-1, np.flatnonzero(~row), len(row)]).max() > 0.4 * len(row):
                return True
        return False

    return lines(mask) and lines(mask.T)


def _recognize(image, script, data, language):
    vl = os.getenv("KNOWLEDGE_PADDLE_VL", "off").lower()
    if vl == "always" or (vl == "auto" and _complex(image)):
        result = _paddle.try_page(image, "vl")
        if result:
            return *result, "paddleocr-vl"
    lang = os.getenv("KNOWLEDGE_PADDLE_LANG") or {"Devanagari": "hi", "Bengali": "bn"}.get(script, "es")
    result = _paddle.try_page(image, lang)
    if result:
        return *result, "paddleocr"
    # The leading language influences Tesseract's script selection. Keep all requested models.
    priority = {"Devanagari": ["hin", "mar"], "Bengali": ["ben", "hin", "mar"], "Latin": ["spa", "eng"]}
    short = image.width > image.height * 1.8 and not _complex(image)
    if script in priority and (script != "Latin" or short):
        options = language.split("+")
        primary = [code for code in priority[script] if code in options]
        language = "+".join(dict.fromkeys(primary + options))
    mode = ("--psm", "6") if short else ()
    text, score = read_table(_tesseract(image, language, data, *mode, "tsv"))
    return text, score, "tesseract"


def recognize(page, dpi, data, language):
    import pymupdf

    if not any((Path(data) / f"{code}.traineddata").is_file() for code in language.split("+")):
        raise ValueError("invalid OCR data directory")
    if not shutil.which("tesseract") and not os.getenv("KNOWLEDGE_PADDLE_PYTHON"):
        # Compatibility with images which ship only MuPDF's built-in Tesseract.
        tp = page.get_textpage_ocr(full=True, dpi=dpi, language=language, tessdata=data)
        text = page.get_text("text", textpage=tp)
        return text, {
            "engine": "mupdf",
            "confidence": None,
            "blur": False,
            "retake": not text.strip(),
            "split": False,
        }
    pix = page.get_pixmap(dpi=dpi, colorspace=pymupdf.csGRAY, alpha=False)
    image = Image.frombytes("L", (pix.width, pix.height), pix.samples)
    del pix
    angle, script = orientation(image, data)
    results, engines, scores = [], [], []
    blurred = False
    sheets = photo.prepare(image, angle)
    for sheet in sheets:
        blurred |= photo.blurry(sheet)
        text, score, engine = _recognize(sheet, script, data, language)
        # OSD may need more text than a caption contains. Retry an uncertain orientation.
        if engine == "tesseract" and score < 55 and not angle and not blurred:
            for rotation in (90, 270, 180):
                alt, confidence = read_table(
                    _tesseract(sheet.rotate(rotation, expand=True), language, data, "tsv")
                )
                if confidence > score + 10 and len(re.sub(r"\W", "", alt)) >= 5:
                    text, score = alt, confidence
                if score >= 80:
                    break
        results.append(text)
        engines.append(engine)
        if score is not None:
            scores.append(score)
    confidence = min(scores) if len(scores) == len(results) else None
    retake = blurred or not all(t.strip() for t in results) or any(s < 65 for s in scores)
    return "\n\n".join(results), {
        "engine": "+".join(dict.fromkeys(engines)),
        "confidence": confidence,
        "blur": blurred,
        "retake": retake,
        "split": len(results) > 1,
    }
