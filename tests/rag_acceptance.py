"""Exercise the isolated Docker-share project. No production credentials or host data."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import math
from pathlib import Path
import re
import statistics
import time
from urllib.parse import urlencode
from urllib.request import urlopen, Request
from urllib.error import HTTPError

BASE = "http://127.0.0.1:19222"
LABELS = json.loads(Path(__file__).with_name("rag_labels.json").read_text(encoding="utf8"))
BOOK = "Long expedition RAG acceptance"
SCAN = LABELS["collection"]


def pct(numbers):
    if not numbers:
        return None
    return [round(statistics.median(numbers), 2), sorted(numbers)[math.ceil(.95*len(numbers))-1]]


def get(path):
    with urlopen(BASE + path, timeout=30) as response:
        return json.load(response)


def find(name):
    rows = get("/api/artifacts?" + urlencode({"search": name}))["items"]
    [row] = [r for r in rows if r["name"] == name]
    return row["folder_id"]


def ask(folder, question, history=None):
    payload = dict(folder_id=folder, question=question, history=history or [])
    request = Request(BASE + "/api/chat", data=json.dumps(payload).encode(),
                      headers={"Content-Type": "application/json"})
    start = time.perf_counter()
    def elapsed():
        return round((time.perf_counter() - start) * 1000, 2)
    events, tokens, first, kind = {}, [], None, None
    with urlopen(request, timeout=280) as response:
        rid = response.headers["X-Request-ID"]
        assert "text/event-stream" in response.headers["Content-Type"]
        for raw in response:
            line = raw.decode("utf8")
            if line.startswith("event: "):
                kind = line[7:].strip()
            elif line.startswith("data: "):
                obj = json.loads(line[6:])
                if kind == "token":
                    first = first or elapsed()
                    tokens.append(obj)
                else:
                    events[kind] = obj
    result = events.get("result", {})
    if result:
        assert result["answer"] == "".join(tokens)
        assert events["done"]["pipeline"]["citations"] == result["citations"]
        assert events["done"]["request_id"] == rid
    return result, {"id": rid, "first_ms": first, "total_ms": elapsed(),
                    "error": events.get("error") or (None if result else "incomplete stream")}


def evaluate(indices):
    scan, book = find(SCAN), find(BOOK)
    rows, replies = [], {}
    questions = LABELS["questions"] + [
        ["en", "What was the code name of the final expedition?", [606], "Cobalt Orchard"]
    ]
    for i, (language, question, expected, pattern, *previous) in enumerate(questions):
        if indices and i not in indices:
            continue
        folder = book if i == len(questions) - 1 else scan
        history = []
        if previous:
            history = [{"role": "user", "text": previous[0]}]
            if previous[0] in replies:
                history.append({"role": "assistant", "text": replies[previous[0]]})
        try:
            result, report = ask(folder, question, history)
            report.update(case=i, language=language, expected=expected)
            rows.append(report)
            if result:
                answer = result["answer"]
                replies[question] = answer
                pages = sorted(set(c["page"] for c in result["citations"]))
                for c in result["citations"]:
                    assert c["folder_id"] == folder
                    source = get(f"/api/folders/{folder}/documents/{c['doc_id']}/source?page={c['page']}")
                    assert c["text"] in source["text"] and source["title"] == c["doc_name"]
                report.update(pages=pages, answer=answer, correct_pages=pages == expected,
                              correct_key=bool(re.search(pattern, answer, re.I)) if expected else not pages)
        except (OSError, KeyError, ValueError, AssertionError) as exc:
            report = dict(case=i, error=type(exc).__name__)
            if rows and rows[-1].get("case") == i:
                rows.pop()
            rows.append(report)
        print(json.dumps(report, ensure_ascii=False), flush=True)
    total = sum(r.get("correct_pages", False) and r.get("correct_key", False) for r in rows)
    print(json.dumps({"n": len(rows), "page_and_key": total, "first_ms": pct([r["first_ms"] for r in rows if r.get("first_ms")]),
                      "total_ms": pct([r["total_ms"] for r in rows if r.get("total_ms")])}))
    if total != len(rows):
        raise SystemExit(1)


def load_test():
    folder = find(SCAN)
    def attempt(_):
        try:
            value, meta = ask(folder, LABELS["questions"][0][1])
            if meta["error"]:
                return meta["error"], meta["total_ms"]
            pages = {c["page"] for c in value["citations"] if c["folder_id"] == folder}
            return ("ok" if pages == {1} and "violet glass" in value["answer"] else "wrong"), meta["total_ms"]
        except HTTPError as err:
            return str(err.code), None
        except Exception as err:
            return type(err).__name__, None
    for users in (1, 2, 4, 8, 12, 16):
        start = time.perf_counter()
        with ThreadPoolExecutor(users) as pool:
            results = list(pool.map(attempt, range(users)))
        duration = time.perf_counter() - start
        ok = [ms for status, ms in results if status == "ok"]
        print(json.dumps({"users": users, "good":len(ok), "ms":pct(ok), "good_per_s":round(len(ok)/duration, 4),
                          "errors":[s for s, _ in results if s != "ok"]}), flush=True)
        if len(ok) < users:
            break


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--load", action="store_true")
    parser.add_argument("cases", nargs="*", type=int)
    args = parser.parse_args()
    if args.load:
        load_test()
    else:
        evaluate(args.cases)
