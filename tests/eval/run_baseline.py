"""Run the frozen questions against the existing local HTTP API, sequentially."""
import argparse
import hashlib
import json
import os
import platform
import statistics
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
CASES = OUT / "cases.jsonl"
RESULTS = OUT / "baseline_results.jsonl"
API = "http://127.0.0.1:8766"


def request(token, path, data=None, timeout=240):
    body = json.dumps(data).encode("utf-8") if data is not None else None
    req = Request(API + path, data=body, method="POST" if body is not None else "GET",
                  headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"})
    with urlopen(req, timeout=timeout) as response:
        return json.load(response)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--resume", action="store_true", help="Continue a previously interrupted baseline.")
    args = parser.parse_args()
    token = os.environ.pop("MUSEUM_EVAL_TOKEN", "")
    if not token:
        raise SystemExit("MUSEUM_EVAL_TOKEN was not supplied to the process.")
    case_bytes = CASES.read_bytes()
    cases = [json.loads(x) for x in case_bytes.decode("utf-8").splitlines() if x.strip()]
    snapshot_hash = (OUT / "dataset_snapshot.sha256").read_text(encoding="ascii").strip()
    current_snapshot = ROOT / "datasets" / "museum_qr_guide_dataset" / "rag_passages.jsonl"
    if hashlib.sha256(current_snapshot.read_bytes()).hexdigest() != snapshot_hash:
        raise SystemExit("Passage snapshot differs from the frozen evaluation; investigate before comparing.")
    expected_ids = {case["id"] for case in cases}
    if len(expected_ids) != len(cases):
        raise SystemExit("Duplicate case IDs.")
    health = request(token, "/health", timeout=10)
    if health.get("status") != "ready" or health.get("database") != "postgresql/pgvector" or health.get("embedding") != "BAAI/bge-small-en-v1.5" or health.get("model") != "qwen3.5:2b" or health.get("passages") != 2370:
        raise SystemExit("The live API does not match the intended baseline stack.")
    config_path = OUT / "baseline_run.json"
    fingerprint = hashlib.sha256(case_bytes).hexdigest()
    if RESULTS.exists() and not args.resume:
        raise SystemExit("Baseline already exists; pass --resume only to continue an interrupted run.")
    if args.resume:
        config = json.loads(config_path.read_text(encoding="utf-8"))
        if config.get("cases_sha256") != fingerprint:
            raise SystemExit("Cases changed since the baseline started.")
        previous = [json.loads(line) for line in RESULTS.read_text(encoding="utf-8").splitlines() if line.strip()] if RESULTS.exists() else []
    else:
        config = {
            "cases_sha256": fingerprint,
            "dataset_snapshot_sha256": snapshot_hash,
            "api_mode": "authenticated loopback HTTP, same FastAPI backend used by cloud",
            "latency_definition": "wall-clock API request time, including retries and waiting; excludes browser and tunnel",
            "model": health["model"], "embedding": health["embedding"],
            "database": health["database"], "passage_count": health["passages"],
            "started_local_time": time.strftime("%Y-%m-%d %H:%M:%S %z"),
            "python": platform.python_version(),
        }
        config_path.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
        previous = []
    done = {r["case_id"] for r in previous}
    if len(done) != len(previous) or not done.issubset(expected_ids):
        raise SystemExit("The existing results do not match the cases.")
    with RESULTS.open("a" if args.resume else "x", encoding="utf-8", newline="\n") as out:
        for case in cases:
            if case["id"] in done:
                continue
            start = time.perf_counter()
            response, error, attempts = None, None, 0
            for attempt in range(3):
                attempts += 1
                try:
                    response = request(token, "/chat", {"exhibit_id": case["exhibit_id"], "question": case["question"]})
                    break
                except HTTPError as exc:
                    error = f"http_{exc.code}"
                    if exc.code != 503 or attempt == 2:
                        break
                    time.sleep(5)
                except (URLError, OSError, TimeoutError, ValueError) as exc:
                    error = type(exc).__name__
                    break
            elapsed = time.perf_counter() - start
            record = {
                "case_id": case["id"], "exhibit_id": case["exhibit_id"],
                "status": response.get("status") if isinstance(response, dict) else "request_error",
                "answer": response.get("answer") if isinstance(response, dict) else None,
                "sources": response.get("sources", []) if isinstance(response, dict) else [],
                "error": error if response is None else None, "attempts": attempts,
                "latency_seconds": round(elapsed, 3),
            }
            out.write(json.dumps(record, ensure_ascii=False) + "\n")
            out.flush()
            print(f"{case['id']} {record['status']} {record['latency_seconds']}s", flush=True)
    print("Evaluation responses saved:", RESULTS, flush=True)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print("Evaluation failed:", type(exc).__name__, flush=True)
        raise SystemExit(1)
