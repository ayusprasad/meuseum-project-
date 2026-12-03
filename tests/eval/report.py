"""Calculate baseline metrics from recorded responses and explicit human reviews."""
import collections
import json
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent

def read_jsonl(path):
    return [json.loads(s) for s in path.read_text(encoding="utf-8").splitlines() if s.strip()]

cases = read_jsonl(OUT / "cases.jsonl")
results = {r["case_id"]: r for r in read_jsonl(OUT / "baseline_results.jsonl")}
retrieval = {r["case_id"]: r for r in read_jsonl(OUT / "retrieval_baseline.jsonl")}
reviews = {r["case_id"]: r for r in read_jsonl(OUT / "manual_reviews.jsonl")}
expected = {c["id"] for c in cases}
if set(results) != expected or set(retrieval) != expected or set(reviews) != expected:
    raise SystemExit("Cases, responses, retrieval and manual reviews must all contain the same case IDs.")

answerable = [c for c in cases if c["answerable"]]
unanswerable = [c for c in cases if not c["answerable"]]
initial_hits = sum(
    bool(set(c["expected_source_ids"]) & {r["chunk_id"] for r in retrieval[c["id"]]["initial_top6"]})
    for c in answerable
)
correct_answers = sum(reviews[c["id"]]["outcome"] == "correct_answer" for c in answerable)
correct_refusals = sum(reviews[c["id"]]["outcome"] == "correct_refusal" for c in unanswerable)
outcomes = collections.Counter(v["outcome"] for v in reviews.values())
answered = [c for c in cases if results[c["id"]].get("answer")]
citation_ok = sum(reviews[c["id"]].get("citation_correct") is True for c in answered)
all_cited = [s for result in results.values() for s in result.get("sources", [])]
provenance = json.loads((OUT / "source_provenance.json").read_text(encoding="utf-8"))
if len(provenance) != len(all_cited):
    raise SystemExit("Run check_source_provenance.py on the complete results before reporting.")
cross_citations = sum(
    not s.get("chunk_id", "").startswith(result["exhibit_id"] + ":")
    for result in results.values() for s in result.get("sources", [])
)
cross_retrieval = sum(
    not row["chunk_id"].startswith(value["exhibit_id"] + ":")
    for value in retrieval.values() for row in value["initial_top6"]
)
latencies = [r["latency_seconds"] for r in results.values()]
causes = collections.defaultdict(list)
for c in cases:
    review = reviews[c["id"]]
    if review["outcome"] not in {"correct_answer", "correct_refusal"}:
        causes[review["cause"]].append(c["id"])
summary = {
    "case_count": len(cases),
    "answerable_count": len(answerable),
    "unanswerable_count": len(unanswerable),
    "initial_top6_annotated_source_hits": initial_hits,
    "initial_top6_annotated_source_hit_rate": round(initial_hits / len(answerable), 4),
    "correct_answer_count": correct_answers,
    "answerable_accuracy": round(correct_answers / len(answerable), 4),
    "correct_refusal_count": correct_refusals,
    "refusal_rate": round(correct_refusals / len(unanswerable), 4),
    "outcomes": dict(outcomes),
    "answers_with_supporting_citation": citation_ok,
    "generated_answer_count": len(answered),
    "citation_accuracy": round(citation_ok / len(answered), 4) if answered else None,
    "total_cited_passages": len(all_cited),
    "citations_matching_snapshot": sum(x["snapshot_match"] for x in provenance),
    "citations_found_on_pdf_page": sum(x["passage_text_on_pdf_page"] or x.get("fact_value_on_pdf_page", False) for x in provenance),
    "cross_exhibit_citations": cross_citations,
    "cross_exhibit_initial_results": cross_retrieval,
    "median_api_latency_seconds": round(statistics.median(latencies), 3),
    "worst_api_latency_seconds": max(latencies),
    "worst_latency_case_ids": [r["case_id"] for r in results.values() if r["latency_seconds"] == max(latencies)],
    "failure_causes": dict(causes),
    "latency_scope": "local loopback API; excludes browser and HTTPS tunnel",
    "retrieval_metric": "initial top-6 includes the case's explicitly annotated source ID; corrective re-search is not exposed by the API",
    "citation_metric": "manual review: complete correct answers supported by at least one relevant cited PDF page / all generated answers; page existence alone is reported separately",
}
(OUT / "baseline_summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
print(json.dumps(summary, indent=2))
