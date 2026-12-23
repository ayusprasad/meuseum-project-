"""Rasterized page OCR benchmark using machine labels from the original PDF text layer.

Pass a read-only directory of text PDFs to this script inside the app image.
No pages or transcriptions are written. This does not measure real camera quality.
"""

import argparse
import json
import math
import resource
import time
from pathlib import Path

import pymupdf
from backend.app.knowledge import parse
from rapidfuzz.distance import Levenshtein


def reference(text):
    return " ".join(parse.clean_page(text)[0].split())


def evaluate(path, limit):
    times = []
    errors = chars = 0
    for doc in sorted(path.glob("*.pdf"))[:limit]:
        with pymupdf.open(doc) as original, pymupdf.open() as scan:
            source = original[0]
            label = reference(source.get_text())
            if not label:
                raise ValueError("Missing reference text on first page")
            page = scan.new_page(width=source.rect.width, height=source.rect.height)
            page.insert_image(page.rect, pixmap=source.get_pixmap(dpi=200))
            start = time.monotonic()
            (row,) = parse.extract(scan)
            times.append(time.monotonic() - start)
            if not row["ocr"]:
                raise ValueError("Expected OCR on rasterized page")
            delta = Levenshtein.distance(label, reference(row["text"]))
            errors += delta
            chars += len(label)
            print(
                json.dumps(
                    {
                        "doc": doc.name,
                        "page": 1,
                        "seconds": round(times[-1], 3),
                        "chars": len(label),
                        "edits": delta,
                        "quality": row.get("ocr_quality"),
                    }
                ),
                flush=True,
            )
    times.sort()
    print(
        json.dumps(
            {
                "pages": len(times),
                "reference_chars": chars,
                "edits": errors,
                "cer": errors / chars,
                "p50_s": times[math.ceil(len(times) * 0.5) - 1],
                "p95_s": times[math.ceil(len(times) * 0.95) - 1],
                "throughput_per_s": len(times) / sum(times),
                "peak_parser_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            }
        )
    )


def languages(font_path):
    """Synthetic readback with a single operator-supplied font that covers all five languages."""
    import tempfile

    from PIL import Image, ImageDraw, ImageFont

    font = ImageFont.truetype(str(font_path), 42)
    fixtures = {
        "en": "The silver vase is in the museum.\nThis object is from Warsaw.\nThe year was 1897.",
        "hi": "चाँदी का फूलदान संग्रहालय में है।\nयह वस्तु वारसॉ की है।\nवर्ष १८९७ था।",
        "mr": "चांदीची फुलदाणी संग्रहालयात आहे.\nही वस्तू वॉर्सा येथील आहे.\nते वर्ष १८९७ होते.",
        "bn": "রুপার ফুলদানিটি জাদুঘরে আছে।\nএই বস্তুটি ওয়ারশ শহরের।\nসালটি ছিল ১৮৯৭।",
        "es": "El jarrón de plata está en el museo.\nEste objeto es de Varsovia.\nEl año era 1897.",
    }
    with tempfile.TemporaryDirectory() as tmp:
        for lang, text in fixtures.items():
            image = Image.new("L", (1100, 350), 255)
            ImageDraw.Draw(image).multiline_text((60, 40), text, font=font, fill=0, spacing=25)
            path = Path(tmp) / f"{lang}.png"
            image.save(path)
            start = time.monotonic()
            (row,) = parse.extract_source(path)
            delta = Levenshtein.distance(reference(text), reference(row["text"]))
            print(
                json.dumps(
                    {
                        "language": lang,
                        "chars": len(reference(text)),
                        "edits": delta,
                        "cer": delta / len(reference(text)),
                        "quality": row["ocr_quality"],
                        "seconds": round(time.monotonic() - start, 3),
                    }
                ),
                flush=True,
            )


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("directory", type=Path, nargs="?")
    args.add_argument("--font", type=Path)
    args.add_argument("--limit", type=int, default=5)
    options = args.parse_args()
    if options.font:
        languages(options.font)
    if options.directory:
        evaluate(options.directory, options.limit)
    if not options.font and not options.directory:
        args.error("Provide a directory or --font")
