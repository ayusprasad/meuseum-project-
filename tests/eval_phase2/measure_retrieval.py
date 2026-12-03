"""Measure the application's initial BGE/pgvector retrieval without changing data."""
import getpass
import hashlib
import json
import os
import sys
import time
from pathlib import Path

import psycopg.conninfo

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import streamlit_rag as rag


def main():
    cases = [json.loads(x) for x in (OUT / "cases.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    snapshot = ROOT / "datasets" / "museum_qr_guide_dataset" / "rag_passages.jsonl"
    if hashlib.sha256(snapshot.read_bytes()).hexdigest() != (OUT / "dataset_snapshot.sha256").read_text(encoding="ascii").strip():
        raise RuntimeError("Passage snapshot differs from the frozen evaluation.")
    password = getpass.getpass("PostgreSQL postgres password (not saved): ")
    os.environ["MUSEUM_DATABASE_URL"] = psycopg.conninfo.make_conninfo(
        host="127.0.0.1", port="5432", user="postgres", password=password,
        dbname="museum_guide", connect_timeout="5"
    )
    os.environ["LLM_PROVIDER"] = "ollama"
    try:
        index = rag.load_index()
        destination = OUT / "retrieval_baseline.jsonl"
        if destination.exists():
            raise RuntimeError("retrieval_baseline.jsonl already exists; move it before rerunning.")
        with destination.open("x", encoding="utf-8", newline="\n") as result:
            for case in cases:
                title = str(index["exhibits"][case["exhibit_id"]].get("title") or case["exhibit_id"]).strip()[:200]
                query = f"Regarding the exhibit titled {title}: {case['question']}"
                started = time.perf_counter()
                rows = rag.retrieve(case["exhibit_id"], query, limit=6)
                record = {
                    "case_id": case["id"],
                    "exhibit_id": case["exhibit_id"],
                    "initial_top6": [{"chunk_id": row["chunk_id"], "page": row["page"], "similarity": round(row["similarity"], 6)} for row in rows],
                    "retrieval_seconds": round(time.perf_counter() - started, 3),
                }
                result.write(json.dumps(record, ensure_ascii=False) + "\n")
                result.flush()
                print("Retrieved", case["id"], flush=True)
        print(f"Saved {len(cases)} retrieval results to {destination}")
    finally:
        os.environ.pop("MUSEUM_DATABASE_URL", None)
        os.environ.pop("LLM_PROVIDER", None)
        password = None


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print("Retrieval audit failed:", type(exc).__name__, file=sys.stderr)
        raise SystemExit(1)
