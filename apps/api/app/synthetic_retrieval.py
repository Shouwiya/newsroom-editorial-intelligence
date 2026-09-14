"""CLI for isolated synthetic retrieval; reference answers are evaluation-only."""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any

from app.services.synthetic_retrieval import LocalBGE, Retriever, build_index


def evaluate(retriever: Retriever, references: Path) -> dict[str, Any]:
    """Deduplicate questions; all equivalent annotated channel sources are valid."""
    entries = json.loads(references.read_text(encoding="utf-8"))
    questions: dict[str, dict[str, Any]] = {}
    hashes = {c["transcript_id"]: c["content_hash"] for c in retriever.manifest["chunks"]}
    for entry in entries:
        if (
            entry["organization_id"] != retriever.organization_id
            or not entry["synthetic"]
            or hashes.get(entry["transcript_id"]) != entry["content_hash"]
        ):
            raise ValueError("Reference manifest does not match indexed tenant/revisions")
        for item in entry["questions"]:
            question = questions.setdefault(
                item["question"],
                {
                    "question": item["question"],
                    "answer": item["answer"],
                    "sources": [],
                },
            )
            if question["answer"] != item["answer"]:
                raise ValueError("Conflicting reference answers")
            if item["answer"] is not None:
                question["sources"].append(
                    {
                        "transcript_id": entry["transcript_id"],
                        "segment_sequence": item["segment_sequence"],
                    }
                )
    answerable: list[dict[str, Any]] = []
    unanswerable: list[dict[str, Any]] = []
    for question in questions.values():
        started = time.perf_counter()
        # ONLY the natural-language question reaches retrieval, never reference answers.
        hits = retriever.search(question["question"], 5)
        relevant = [
            any(
                hit["transcript_id"] == source["transcript_id"]
                and hit["segment_start"] <= source["segment_sequence"] <= hit["segment_end"]
                for source in question["sources"]
            )
            for hit in hits
        ]
        row = {
            **question,
            "top_5": hits,
            "relevant": relevant,
            "latency_ms": round((time.perf_counter() - started) * 1000, 2),
        }
        (unanswerable if question["answer"] is None else answerable).append(row)
    if not answerable:
        raise ValueError("No answerable reference questions")
    return {
        "synthetic_only": True,
        "encoder": retriever.manifest["encoder"],
        "index_snapshot": retriever.manifest["snapshot"],
        "metric_definition": "Source-hit Recall@k: fraction of unique answerable questions with "
        "at least one top-k chunk containing an annotated source segment. Equivalent channel "
        "sources are accepted; not the fraction of all relevant documents retrieved.",
        "reference_entries": len(entries),
        "answerable_questions": len(answerable),
        "unanswerable_questions": len(unanswerable),
        "recall": {
            f"@{k}": sum(any(row["relevant"][:k]) for row in answerable) / len(answerable)
            for k in (1, 3, 5)
        },
        "unanswerable_returned_candidates": sum(bool(row["top_5"]) for row in unanswerable),
        "abstention_implemented": False,
        "limitations": "Small authored template benchmark, not a held-out real-news evaluation. "
        "Similarity is not answer confidence. No answer is generated.",
        "answerable": answerable,
        "unanswerable": unanswerable,
        "answerable_failures_at_5": [r for r in answerable if not any(r["relevant"])],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["build", "search", "evaluate"])
    parser.add_argument(
        "--database", type=Path, required=True, help="Isolated synthetic SQLite only"
    )
    parser.add_argument("--organization-id", required=True)
    parser.add_argument("--index", type=Path, required=True)
    parser.add_argument("--model-cache", type=Path, default=Path("data/synthetic-retrieval-model"))
    parser.add_argument("--question")
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--references", type=Path, help="Evaluation only; never indexing input")
    parser.add_argument("--output", type=Path, help="Optional NEW JSON result file")
    args = parser.parse_args()
    if args.references and args.command != "evaluate":
        parser.error("Reference manifest is evaluation-only")
    if args.command == "evaluate" and not args.references:
        parser.error("evaluate requires --references")
    if args.command == "search" and not args.question:
        parser.error("search requires --question")
    encoder = LocalBGE(args.model_cache)
    result: Any
    if args.command == "build":
        result = build_index(args.database, args.organization_id, args.index, encoder)
    else:
        retriever = Retriever(args.database, args.organization_id, args.index, encoder)
        result = (
            evaluate(retriever, args.references)
            if args.command == "evaluate"
            else retriever.search(args.question, args.top_k)
        )
    payload = json.dumps(result, indent=2, ensure_ascii=False)
    if args.output:
        with args.output.open("x", encoding="utf-8") as output:
            output.write(payload)
        print(f"Saved {args.output}")
        if args.command == "evaluate":
            print(
                json.dumps(
                    {
                        k: v
                        for k, v in result.items()
                        if k not in ("answerable", "unanswerable", "answerable_failures_at_5")
                    },
                    indent=2,
                )
            )
    else:
        print(payload)


if __name__ == "__main__":
    main()
