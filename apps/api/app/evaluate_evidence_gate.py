"""Separate calibration/test workflow. Annotations never enter passage embeddings."""

from __future__ import annotations

import argparse
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from app.services.evidence_gate import detection_metrics, gated_search, select_threshold
from app.services.synthetic_retrieval import LocalBGE, Retriever, digest

CHANNELS = [
    "Harbour Bulletin",
    "Civic Ledger",
    "Neighbourhood Desk",
    "Public Forum",
    "Evidence Review",
]


def load_cases(benchmark: Path, references: Path, retriever: Retriever) -> list[dict[str, Any]]:
    bench = json.loads(benchmark.read_text(encoding="utf-8"))
    refs = json.loads(references.read_text(encoding="utf-8"))
    validation, test = set(bench["validation_stories"]), set(bench["test_stories"])
    story_ids = [s["story"] for s in bench["stories"]]
    if (
        validation & test
        or validation | test != set(story_ids)
        or len(story_ids) != len(set(story_ids))
        or not validation
        or not test
    ):
        raise ValueError("Invalid or leaking story split")
    indexed = {c["transcript_id"]: c for c in retriever.manifest["chunks"]}
    for ref in refs:
        source = indexed.get(ref["transcript_id"])
        if (
            not source
            or ref["organization_id"] != retriever.organization_id
            or not ref["synthetic"]
            or source["content_hash"] != ref["content_hash"]
            or source["video_id"] != ref["video_id"]
            or source["channel"] != ref["channel"]
        ):
            raise ValueError("References mismatch indexed synthetic corpus")
    cases = []
    for story in bench["stories"]:
        for number, (question, category, channel, segments, answer) in enumerate(
            story["questions"]
        ):
            matched = [
                r
                for r in refs
                if r["story_id"] == f"story-{story['story']:02d}"
                and (channel is None or r["channel"] == f"SYNTHETIC {CHANNELS[channel]}")
            ]
            if not matched or (answer is not None and not segments):
                raise ValueError("Missing annotated source")
            sources = [{"transcript_id": r["transcript_id"], "segments": segments} for r in matched]
            if answer is not None and not any(
                hit["transcript_id"] == src["transcript_id"]
                and all(hit["segment_start"] <= n <= hit["segment_end"] for n in src["segments"])
                for src in sources
                for hit in retriever.manifest["chunks"]
            ):
                raise ValueError("Annotated segments not present in indexed chunks")
            cases.append(
                {
                    "id": f"story-{story['story']:02d}-q{number}",
                    "story": story["story"],
                    "split": "validation" if story["story"] in validation else "test",
                    "question": question,
                    "category": category,
                    "answer": answer,
                    "answerable": answer is not None,
                    "sources": sources,
                }
            )
    if len({c["question"] for c in cases}) != len(cases):
        raise ValueError("Duplicate benchmark question")
    return cases


def measure(retriever: Retriever, cases: list[dict[str, Any]], split: str) -> list[dict[str, Any]]:
    rows = []
    for case in cases:
        if case["split"] != split:
            continue
        hits = retriever.search(case["question"], 5)
        relevant = [
            case["answerable"]
            and any(
                hit["transcript_id"] == src["transcript_id"]
                and all(hit["segment_start"] <= n <= hit["segment_end"] for n in src["segments"])
                for src in case["sources"]
            )
            for hit in hits
        ]
        rows.append({**case, "score": hits[0]["similarity"], "top_5": hits, "relevant": relevant})
    return rows


def distribution(values: list[float]) -> dict[str, Any]:
    ordered = sorted(values)
    if not ordered:
        return {"count": 0}

    def percentile(p: float) -> float:
        pos = (len(ordered) - 1) * p
        lo, hi = int(pos), min(int(pos) + 1, len(ordered) - 1)
        return ordered[lo] + (ordered[hi] - ordered[lo]) * (pos - lo)

    return {
        "count": len(values),
        "min": ordered[0],
        "p25": percentile(0.25),
        "median": percentile(0.5),
        "p75": percentile(0.75),
        "max": ordered[-1],
        "mean": sum(values) / len(values),
        "sorted_scores": ordered,
    }


def summarize(rows: list[dict[str, Any]], threshold: float) -> dict[str, Any]:
    positives = [r for r in rows if r["answerable"]]
    accepted = [r for r in rows if r["score"] >= threshold]
    return {
        "questions": len(rows),
        "answerable": len(positives),
        "recall": {
            f"@{k}": sum(any(r["relevant"][:k]) for r in positives) / len(positives)
            if positives
            else None
            for k in (1, 3, 5)
        },
        "score_distributions": {
            "answerable": distribution([r["score"] for r in positives]),
            "unanswerable": distribution([r["score"] for r in rows if not r["answerable"]]),
        },
        "answerability_detection": detection_metrics(rows, threshold),
        "accepted_with_relevant_top5_precision": sum(any(r["relevant"]) for r in accepted)
        / len(accepted)
        if accepted
        else None,
        "end_to_end_relevant_evidence_recall": sum(
            r["score"] >= threshold and any(r["relevant"]) for r in positives
        )
        / len(positives),
    }


def calibrate(retriever: Retriever, cases: list[dict[str, Any]]) -> dict[str, Any]:
    rows = measure(retriever, cases, "validation")
    selected = select_threshold(rows)
    return {
        "format": "synthetic-evidence-gate-v1",
        "organization_id": retriever.organization_id,
        "encoder": retriever.manifest["encoder"],
        "snapshot": retriever.manifest["snapshot"],
        "validation_cases_hash": digest([c for c in cases if c["split"] == "validation"]),
        "validation_stories": sorted({r["story"] for r in rows}),
        **selected,
        "validation_summary": summarize(rows, selected["threshold"]),
        "rows": rows,
    }


def test_policy(
    retriever: Retriever, cases: list[dict[str, Any]], policy: dict[str, Any]
) -> dict[str, Any]:
    if (
        policy["validation_cases_hash"] != digest([c for c in cases if c["split"] == "validation"])
        or policy["snapshot"] != retriever.manifest["snapshot"]
        or policy["encoder"] != retriever.manifest["encoder"]
        or policy["organization_id"] != retriever.organization_id
    ):
        raise ValueError("Policy/corpus/calibration mismatch; do not retune on test")
    if set(policy["validation_stories"]) & {c["story"] for c in cases if c["split"] == "test"}:
        raise ValueError("Story leakage")
    rows = measure(retriever, cases, "test")
    threshold = policy["threshold"]
    examples: dict[str, Any] = {}
    predicates: dict[str, Callable[[dict[str, Any]], bool]] = {
        "correct_retrieval": lambda r: r["answerable"] and r["relevant"][0],
        "wrong_retrieval": lambda r: r["answerable"] and not r["relevant"][0],
        "correct_abstention": lambda r: not r["answerable"] and r["score"] < threshold,
        "false_abstention": lambda r: r["answerable"] and r["score"] < threshold,
        "failure_to_abstain": lambda r: not r["answerable"] and r["score"] >= threshold,
    }
    for name, predicate in predicates.items():
        examples[name] = next((r for r in rows if predicate(r)), None)
    return {
        "threshold": threshold,
        "test_cases_hash": digest([c for c in cases if c["split"] == "test"]),
        "summary": summarize(rows, threshold),
        "examples": examples,
        "rows": rows,
        "notice": "Held-out synthetic story split, not real-world accuracy. Wrong retrieval "
        "means top-1 misses the annotated channel/video/segments. A null example means none "
        "occurred; do not fabricate one. Score gating does not verify factual sufficiency.",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["calibrate", "test", "search"])
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--organization-id", required=True)
    parser.add_argument("--index", type=Path, required=True)
    parser.add_argument(
        "--benchmark", type=Path, default=Path("apps/api/evaluation/retrieval-hard-v1.json")
    )
    parser.add_argument("--references", type=Path)
    parser.add_argument("--policy", type=Path)
    parser.add_argument("--question")
    parser.add_argument(
        "--output", type=Path, required=True, help="New JSON artifact; never overwritten"
    )
    args = parser.parse_args()
    if args.command != "search" and not args.references:
        parser.error("Evaluation requires --references")
    if args.command in ("test", "search") and not args.policy:
        parser.error("A frozen --policy is required")
    if args.command == "search" and not args.question:
        parser.error("--question is required")
    if args.command == "search" and args.references:
        parser.error("Search must not receive reference annotations")
    retriever = Retriever(
        args.database,
        args.organization_id,
        args.index,
        LocalBGE(Path("data/synthetic-retrieval-model")),
    )
    if args.command == "search":
        policy = json.loads(args.policy.read_text(encoding="utf-8"))
        result = gated_search(retriever, args.question, policy)
    else:
        cases = load_cases(args.benchmark, args.references, retriever)
        if args.command == "calibrate":
            result = calibrate(retriever, cases)
        else:
            result = test_policy(
                retriever, cases, json.loads(args.policy.read_text(encoding="utf-8"))
            )
    with args.output.open("x", encoding="utf-8") as output:
        json.dump(result, output, indent=2, ensure_ascii=False)
    print(
        json.dumps(
            {
                k: v
                for k, v in result.items()
                if k not in ("rows", "candidates", "examples", "evidence")
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
