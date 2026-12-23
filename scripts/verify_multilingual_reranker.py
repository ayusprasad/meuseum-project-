"""Smoke-test the offline cross-encoder on the five configured answer languages."""

from __future__ import annotations

import math
import os
import statistics
import time

from sentence_transformers import CrossEncoder


def main() -> None:
    model_name = os.getenv("RERANK_MODEL", "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1")
    max_length = max(64, min(512, int(os.getenv("RERANK_MAX_LENGTH", "256"))))
    candidate_limit = max(8, min(64, int(os.getenv("RERANK_CANDIDATE_LIMIT", "20"))))
    model = CrossEncoder(model_name, local_files_only=True, max_length=max_length)
    cases = (
        ("en", "What is the capital of France?", "Paris is the capital of France.", "Berlin is the capital of Germany."),
        ("hi", "फ्रांस की राजधानी क्या है?", "पेरिस फ्रांस की राजधानी है।", "बर्लिन जर्मनी की राजधानी है।"),
        ("mr", "फ्रान्सची राजधानी कोणती?", "पॅरिस ही फ्रान्सची राजधानी आहे.", "बर्लिन ही जर्मनीची राजधानी आहे."),
        ("bn", "ফ্রান্সের রাজধানী কী?", "প্যারিস ফ্রান্সের রাজধানী।", "বার্লিন জার্মানির রাজধানী।"),
        ("es", "¿Cuál es la capital de Francia?", "París es la capital de Francia.", "Berlín es la capital de Alemania."),
    )
    started = time.perf_counter()
    pairs = [(question, passage) for _, question, relevant, distractor in cases for passage in (relevant, distractor)]
    scores = model.predict(pairs, batch_size=4, show_progress_bar=False)
    elapsed_ms = (time.perf_counter() - started) * 1000
    failures = []
    for index, (language, *_case) in enumerate(cases):
        relevant, distractor = float(scores[index * 2]), float(scores[index * 2 + 1])
        passed = relevant > distractor
        print(f"{language}: relevant={relevant:.4f} distractor={distractor:.4f} passed={passed}")
        if not passed:
            failures.append(language)
    print(f"model={model_name} pairs={len(pairs)} inference_ms={elapsed_ms:.1f}")
    padding = "This passage describes a museum collection and its historical records. " * 24
    stress_pairs = [
        (cases[0][1], cases[index % len(cases)][2] + padding)
        for index in range(candidate_limit)
    ]
    for _ in range(5):
        model.predict(stress_pairs, batch_size=32, show_progress_bar=False)
    samples = []
    for _ in range(30):
        started = time.perf_counter()
        model.predict(stress_pairs, batch_size=32, show_progress_bar=False)
        samples.append((time.perf_counter() - started) * 1000)
    ordered = sorted(samples)
    p95 = ordered[math.ceil(0.95 * len(ordered)) - 1]
    print(
        f"candidate_count={candidate_limit} passages=about_300_tokens p50_ms={statistics.median(samples):.1f} "
        f"p95_ms={p95:.1f}"
    )
    if failures:
        raise SystemExit("Expected ranking failed for: " + ", ".join(failures))


if __name__ == "__main__":
    main()
