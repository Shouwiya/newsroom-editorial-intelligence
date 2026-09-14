"""Frozen validation/test comparison of FAISS top-10 with local MiniLM reranking."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from app.evaluate_evidence_gate import distribution, load_cases, summarize
from app.services.evidence_gate import select_threshold
from app.services.synthetic_reranker import MiniLMScorer, PairScorer, rerank
from app.services.synthetic_retrieval import LocalBGE, Retriever, digest


def measure(
    retriever: Retriever, scorer: PairScorer, cases: list[dict[str, Any]], split: str, cache: Path
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    dense: list[dict[str, Any]] = []
    cross: list[dict[str, Any]] = []
    timings: list[dict[str, Any]] = []
    for case in cases:
        if case["split"] != split:
            continue
        result = rerank(retriever, case["question"], scorer, cache)
        for key, destination, score_key in (
            ("faiss", dense, "similarity"),
            ("reranked", cross, "reranker_score"),
        ):
            hits = result[key]
            relevant = [
                case["answerable"]
                and any(
                    hit["transcript_id"] == src["transcript_id"]
                    and all(
                        hit["segment_start"] <= n <= hit["segment_end"] for n in src["segments"]
                    )
                    for src in case["sources"]
                )
                for hit in hits
            ]
            destination.append(
                {
                    **case,
                    "top_5": hits[:5],
                    "top_10": hits,
                    "relevant": relevant[:5],
                    "relevant_top10": relevant,
                    "score": hits[0][score_key],
                }
            )
        timings.append(
            {
                "id": case["id"],
                **{k: result[k] for k in ("cache_hit", "retrieval_ms", "reranking_ms")},
            }
        )
    return dense, cross, timings


def validate_baseline(
    retriever: Retriever, cases: list[dict[str, Any]], baseline: dict[str, Any]
) -> None:
    if (
        baseline["snapshot"] != retriever.manifest["snapshot"]
        or baseline["encoder"] != retriever.manifest["encoder"]
        or baseline["organization_id"] != retriever.organization_id
        or baseline["validation_cases_hash"]
        != digest([c for c in cases if c["split"] == "validation"])
    ):
        raise ValueError("Frozen similarity baseline mismatch")


def calibrate(
    retriever: Retriever,
    scorer: PairScorer,
    cases: list[dict[str, Any]],
    cache: Path,
    baseline: dict[str, Any],
) -> dict[str, Any]:
    validate_baseline(retriever, cases, baseline)
    dense, cross, timings = measure(retriever, scorer, cases, "validation", cache)
    selection = select_threshold(cross)
    selection["selection_rule"] = selection["selection_rule"].replace(
        "top-1 cosine", "top reranker raw logit"
    )
    return {
        "format": "synthetic-reranker-gate-v1",
        "snapshot": retriever.manifest["snapshot"],
        "organization_id": retriever.organization_id,
        "encoder": retriever.manifest["encoder"],
        "reranker": scorer.identity,
        "candidate_count": 10,
        "benchmark_hash": digest(cases),
        "baseline_threshold": baseline["threshold"],
        **selection,
        "validation_stories": sorted({c["story"] for c in cases if c["split"] == "validation"}),
        "faiss_summary": summarize(dense, baseline["threshold"]),
        "reranker_summary": summarize(cross, selection["threshold"]),
        "faiss_rows": dense,
        "reranker_rows": cross,
        "timings": timings,
    }


def evaluate_test(
    retriever: Retriever,
    scorer: PairScorer,
    cases: list[dict[str, Any]],
    cache: Path,
    policy: dict[str, Any],
) -> dict[str, Any]:
    if (
        policy["format"] != "synthetic-reranker-gate-v1"
        or policy["snapshot"] != retriever.manifest["snapshot"]
        or policy["organization_id"] != retriever.organization_id
        or policy["encoder"] != retriever.manifest["encoder"]
        or policy["reranker"] != scorer.identity
        or policy["candidate_count"] != 10
        or policy["benchmark_hash"] != digest(cases)
        or set(policy["validation_stories"]) & {c["story"] for c in cases if c["split"] == "test"}
    ):
        raise ValueError("Frozen reranker policy mismatch")
    dense, cross, timings = measure(retriever, scorer, cases, "test", cache)
    improvements, damages = [], []
    for before, after in zip(dense, cross, strict=True):
        if not before["answerable"]:
            continue
        old_rank = next(
            (i + 1 for i, correct in enumerate(before["relevant_top10"]) if correct), 11
        )
        new_rank = next((i + 1 for i, correct in enumerate(after["relevant_top10"]) if correct), 11)
        change = {
            "question": before["question"],
            "id": before["id"],
            "old_rank": old_rank,
            "new_rank": new_rank,
            "before": before["top_5"][0],
            "after": after["top_5"][0],
        }
        if new_rank < old_rank:
            improvements.append(change)
        if new_rank > old_rank:
            damages.append(change)
    threshold = policy["threshold"]
    return {
        "threshold": threshold,
        "baseline_threshold": policy["baseline_threshold"],
        "policy_hash": digest(policy),
        "faiss_summary": summarize(dense, policy["baseline_threshold"]),
        "reranker_summary": summarize(cross, threshold),
        "improvements": improvements,
        "damages": damages,
        "false_abstentions": [r for r in cross if r["answerable"] and r["score"] < threshold],
        "failures_to_abstain": [
            r for r in cross if not r["answerable"] and r["score"] >= threshold
        ],
        "timing_summary": {
            k: distribution([t[k] for t in timings]) for k in ("retrieval_ms", "reranking_ms")
        },
        "cache_hits": sum(t["cache_hit"] for t in timings),
        "timings": timings,
        "faiss_rows": dense,
        "reranker_rows": cross,
        "limitations": "Same previously examined story test split, now reused for a predeclared "
        "reranker experiment. No test threshold tuning. Synthetic template corpus; not a fresh "
        "independent benchmark. Raw logits are relevance scores, not answerability probabilities.",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["calibrate", "test"])
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--organization-id", required=True)
    parser.add_argument("--index", type=Path, required=True)
    parser.add_argument("--references", type=Path, required=True)
    parser.add_argument(
        "--benchmark", type=Path, default=Path("apps/api/evaluation/retrieval-hard-v1.json")
    )
    parser.add_argument(
        "--policy",
        type=Path,
        required=True,
        help="Prior cosine policy for calibrate; frozen reranker policy for test",
    )
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Output exists; refusing to overwrite a measured experiment")
    retriever = Retriever(
        args.database,
        args.organization_id,
        args.index,
        LocalBGE(Path("data/synthetic-retrieval-model")),
    )
    scorer = MiniLMScorer(Path("data/synthetic-reranker-model"))
    cases = load_cases(args.benchmark, args.references, retriever)
    policy = json.loads(args.policy.read_text(encoding="utf-8"))
    cache = Path("data/synthetic-reranker-results")
    result = (
        calibrate(retriever, scorer, cases, cache, policy)
        if args.command == "calibrate"
        else evaluate_test(retriever, scorer, cases, cache, policy)
    )
    with args.output.open("x", encoding="utf-8") as output:
        json.dump(result, output, indent=2, ensure_ascii=False)
    print(
        json.dumps(
            {
                k: result[k]
                for k in ("threshold", "baseline_threshold", "faiss_summary", "reranker_summary")
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
