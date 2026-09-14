import copy
from pathlib import Path
from typing import Any

import pytest

from app.evaluate_reranker import calibrate, evaluate_test, measure
from app.services.synthetic_reranker import rerank, search_with_gate
from app.services.synthetic_retrieval import digest


class CandidateRetriever:
    organization_id = "synthetic-a"
    manifest = {"snapshot": "revision-1", "encoder": "fixture"}

    def __init__(self) -> None:
        self.queries: list[str] = []
        self.stale = False
        self.chunks = [
            {
                "chunk_id": str(i),
                "embedding_text": f"SYNTHETIC passage {i}",
                "transcript_id": str(i),
                "similarity": 0.9 - i / 100,
                "segment_start": 0,
                "segment_end": 2,
                "source_type": "synthetic",
            }
            for i in range(10)
        ]

    def check_fresh(self) -> None:
        if self.stale:
            raise ValueError("Stale index")

    def search(self, question: str, top_k: int = 5) -> list[dict[str, Any]]:
        self.check_fresh()
        assert top_k == 10
        self.queries.append(question)
        return copy.deepcopy(self.chunks)


class Scorer:
    identity = "fixture-cross-encoder-raw"

    def __init__(self) -> None:
        self.inputs: list[tuple[str, list[str]]] = []

    def score(self, question: str, passages: list[str]) -> list[float]:
        self.inputs.append((question, passages))
        return [float(i) - (20 if question == "no" else 0) for i in range(len(passages))]


def test_reranks_exact_top10_preserving_sources_and_caches(tmp_path: Path):
    retriever, scorer = CandidateRetriever(), Scorer()
    result = rerank(retriever, "yes", scorer, tmp_path)
    assert [c["chunk_id"] for c in result["reranked"]] == [str(i) for i in reversed(range(10))]
    assert result["reranked"][0]["faiss_rank"] == 10
    assert result["reranked"][0]["similarity"] == pytest.approx(0.81)
    assert rerank(retriever, "yes", scorer, tmp_path)["cache_hit"]
    assert len(scorer.inputs) == 1
    retriever.chunks[0]["embedding_text"] += " changed"
    assert not rerank(retriever, "yes", scorer, tmp_path)["cache_hit"]
    scorer.identity = "different-model"
    assert not rerank(retriever, "yes", scorer, tmp_path)["cache_hit"]
    retriever.organization_id = "synthetic-b"
    assert not rerank(retriever, "yes", scorer, tmp_path)["cache_hit"]
    retriever.stale = True
    with pytest.raises(ValueError, match="Stale"):
        rerank(retriever, "yes", scorer, tmp_path)


def cases() -> list[dict[str, Any]]:
    return [
        {
            "id": str(i),
            "question": question,
            "split": split,
            "story": story,
            "answerable": answerable,
            "answer": "NEVER_PASS_ANNOTATION",
            "sources": [{"transcript_id": "9", "segments": [1]}],
        }
        for i, (question, split, story, answerable) in enumerate(
            [
                ("yes", "validation", 0, True),
                ("no", "validation", 0, False),
                ("test", "test", 1, True),
                ("no", "test", 1, False),
            ]
        )
    ]


def baseline(annotations):
    return {
        "snapshot": "revision-1",
        "encoder": "fixture",
        "organization_id": "synthetic-a",
        "threshold": 0.78478834,
        "validation_cases_hash": digest([c for c in annotations if c["split"] == "validation"]),
    }


def test_calibration_validation_only_and_annotations_never_scored(tmp_path: Path):
    retriever, scorer = CandidateRetriever(), Scorer()
    annotations = cases()
    policy = calibrate(retriever, scorer, annotations, tmp_path, baseline(annotations))
    assert retriever.queries == ["yes", "no"]
    assert policy["threshold"] == -1  # Midpoint between raw logits -11 and 9, not cosine.
    assert "NEVER_PASS_ANNOTATION" not in str(scorer.inputs)
    modified = copy.deepcopy(annotations)
    modified[2]["answerable"] = False
    modified[2]["question"] = "changed held-out case"
    second = calibrate(CandidateRetriever(), Scorer(), modified, tmp_path, baseline(modified))
    assert second["threshold"] == policy["threshold"]
    assert second["candidates"] == policy["candidates"]


def test_measure_top5_does_not_count_rank10_as_relevant(tmp_path: Path):
    dense, cross, _ = measure(CandidateRetriever(), Scorer(), cases(), "validation", tmp_path)
    assert not any(dense[0]["relevant"])
    assert dense[0]["relevant_top10"][9]
    assert cross[0]["relevant"][0]


def test_frozen_policy_gate_and_comparison(tmp_path: Path):
    retriever, scorer = CandidateRetriever(), Scorer()
    annotations = cases()
    policy = calibrate(retriever, scorer, annotations, tmp_path, baseline(annotations))
    report = evaluate_test(retriever, scorer, annotations, tmp_path, policy)
    assert report["improvements"][0]["old_rank"] == 10
    assert report["improvements"][0]["new_rank"] == 1
    assert search_with_gate(retriever, "no", scorer, tmp_path, policy)["evidence"] == []
    assert (
        search_with_gate(retriever, "yes", scorer, tmp_path, policy)["status"]
        == "evidence_candidates"
    )
    for key in ("snapshot", "organization_id", "encoder", "reranker"):
        wrong = {**policy, key: "wrong"}
        with pytest.raises(ValueError, match="mismatch"):
            evaluate_test(retriever, scorer, annotations, tmp_path, wrong)
        with pytest.raises(ValueError, match="mismatch"):
            search_with_gate(retriever, "yes", scorer, tmp_path, wrong)


def test_invalid_scores_fail_closed(tmp_path: Path):
    class Invalid(Scorer):
        def score(self, question: str, passages: list[str]) -> list[float]:
            return [float("nan")] * 10

    with pytest.raises(ValueError, match="Invalid reranker"):
        rerank(CandidateRetriever(), "yes", Invalid(), tmp_path)
    assert not list(tmp_path.glob("*.json"))
