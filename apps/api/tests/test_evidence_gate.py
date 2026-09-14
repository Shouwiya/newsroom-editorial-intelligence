import copy
import json
from pathlib import Path
from typing import Any

import pytest

from app.evaluate_evidence_gate import calibrate, load_cases, measure, summarize
from app.services.evidence_gate import detection_metrics, gated_search, select_threshold
from app.services.synthetic_retrieval import Retriever, build_index

from .test_synthetic_retrieval import corpus as corpus
from .test_synthetic_retrieval import encoder as encoder


def row(score: float, positive: bool, split: str = "validation") -> dict[str, Any]:
    return {"score": score, "answerable": positive, "split": split}


def test_threshold_is_derived_and_decisions_are_inclusive() -> None:
    rows = [row(0.9, True), row(0.8, True), row(0.7, False), row(0.6, False)]
    selected = select_threshold(rows)
    assert selected["threshold"] == pytest.approx(0.75)
    assert selected["validation_metrics"]["balanced_accuracy"] == 1
    metrics = detection_metrics([row(0.75, True), row(0.74, False)], 0.75)
    assert metrics["tp"] == metrics["tn"] == 1
    assert metrics["fp"] == metrics["fn"] == 0


def test_threshold_rejects_test_rows_degenerate_and_nonfinite_data() -> None:
    for rows in [
        [],
        [row(0.8, True)],
        [row(0.8, True), row(0.7, False, "test")],
        [row(float("nan"), True), row(0.4, False)],
    ]:
        with pytest.raises(ValueError):
            select_threshold(rows)


class StubRetriever:
    organization_id = "org-a"
    manifest = {"encoder": "fixture", "snapshot": "fixed"}

    def __init__(self) -> None:
        self.questions: list[str] = []

    def search(self, question: str, top_k: int = 5) -> list[dict[str, Any]]:
        self.questions.append(question)
        score = {"yes": 0.9, "no": 0.4, "held-out": 0.99}.get(question, 0.8)
        return [
            {
                "similarity": score,
                "transcript_id": "source",
                "segment_start": 0,
                "segment_end": 2,
                "text": "Synthetic evidence",
            }
        ]


def cases() -> list[dict[str, Any]]:
    return [
        {
            "id": q,
            "question": q,
            "split": split,
            "story": story,
            "answerable": answerable,
            "sources": [{"transcript_id": "source", "segments": [1]}],
        }
        for q, split, story, answerable in [
            ("yes", "validation", 0, True),
            ("no", "validation", 0, False),
            ("held-out", "test", 1, True),
        ]
    ]


def test_calibration_never_searches_or_uses_test_questions() -> None:
    retriever = StubRetriever()
    first = calibrate(retriever, cases())
    assert retriever.questions == ["yes", "no"]
    altered = cases()
    altered[-1]["question"] = "a completely different question"
    altered[-1]["answerable"] = False
    second = calibrate(StubRetriever(), altered)
    assert first == second


def test_gate_returns_no_evidence_on_abstention_and_rejects_foreign_policy() -> None:
    retriever = StubRetriever()
    policy = calibrate(retriever, cases())
    assert gated_search(retriever, "no", policy)["evidence"] == []
    assert gated_search(retriever, "no", policy)["status"] == "insufficient_evidence"
    assert gated_search(retriever, "yes", policy)["status"] == "evidence_candidates"
    for key in ("organization_id", "encoder", "snapshot", "format"):
        wrong = {**policy, key: "wrong"}
        with pytest.raises(ValueError, match="recalibrate"):
            gated_search(retriever, "yes", wrong)


def test_related_but_wrong_channel_is_a_retrieval_miss() -> None:
    annotated = cases()
    annotated[0]["sources"][0]["transcript_id"] = "different-channel-video"
    rows = measure(StubRetriever(), annotated, "validation")
    assert not rows[0]["relevant"][0]
    summary = summarize(rows, 0.5)
    assert summary["recall"]["@1"] == 0
    # A positive answerability decision alone is not evidence precision.
    assert summary["answerability_detection"]["tp"] == 1
    assert summary["accepted_with_relevant_top5_precision"] == 0


def test_hard_benchmark_integrity_and_annotation_separation(corpus, encoder, tmp_path: Path):
    path, _, _, refs = corpus
    index = tmp_path / "index"
    org = refs[0]["organization_id"]
    build_index(path, org, index, encoder)
    retriever = Retriever(path, org, index, encoder)
    references = tmp_path / "references.json"
    references.write_text(json.dumps(refs), encoding="utf-8")
    benchmark = Path(__file__).parents[1] / "evaluation" / "retrieval-hard-v1.json"
    annotated = load_cases(benchmark, references, retriever)
    assert len(annotated) == len({c["question"] for c in annotated}) == 80
    validation = [c for c in annotated if c["split"] == "validation"]
    test = [c for c in annotated if c["split"] == "test"]
    assert len(validation) == len(test) == 40
    assert not {c["story"] for c in validation} & {c["story"] for c in test}
    assert sum(c["answerable"] for c in validation) == sum(c["answerable"] for c in test) == 20
    # Questions/answers are external metadata, never passed to passage embedding.
    assert not any(c["question"] in encoder.inputs for c in annotated)
    payload = json.loads(benchmark.read_text())
    payload["test_stories"].append(payload["validation_stories"][0])
    leaking = tmp_path / "leaking.json"
    leaking.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError, match="leaking"):
        load_cases(leaking, references, retriever)
    # Even an otherwise valid frozen policy cannot cross tenant ownership.
    from app.evaluate_evidence_gate import test_policy as evaluate_test

    policy = calibrate(retriever, annotated)
    wrong = copy.deepcopy(policy)
    wrong["organization_id"] = "other"
    with pytest.raises(ValueError, match="mismatch"):
        evaluate_test(retriever, annotated, wrong)
