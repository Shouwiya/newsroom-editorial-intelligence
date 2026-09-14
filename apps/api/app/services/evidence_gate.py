"""Validation-calibrated experimental score gate; not a factual verifier."""

from __future__ import annotations

import math
from typing import Any

from app.services.synthetic_retrieval import Retriever


def detection_metrics(rows: list[dict[str, Any]], threshold: float) -> dict[str, Any]:
    tp = sum(r["answerable"] and r["score"] >= threshold for r in rows)
    fp = sum(not r["answerable"] and r["score"] >= threshold for r in rows)
    fn = sum(r["answerable"] and r["score"] < threshold for r in rows)
    tn = sum(not r["answerable"] and r["score"] < threshold for r in rows)
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    specificity = tn / (tn + fp) if tn + fp else 0.0
    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "precision": precision,
        "recall": recall,
        "specificity": specificity,
        "balanced_accuracy": (recall + specificity) / 2,
        "f1": 2 * precision * recall / (precision + recall) if precision + recall else 0.0,
        "abstention_rate": (tn + fn) / len(rows) if rows else 0.0,
        "precision_denominator": tp + fp,
    }


def select_threshold(validation_rows: list[dict[str, Any]]) -> dict[str, Any]:
    if not validation_rows or any(r["split"] != "validation" for r in validation_rows):
        raise ValueError("Calibration accepts validation rows only")
    if {r["answerable"] for r in validation_rows} != {True, False}:
        raise ValueError("Calibration requires both answerability classes")
    scores = sorted({float(r["score"]) for r in validation_rows})
    if not all(math.isfinite(score) for score in scores):
        raise ValueError("Nonfinite calibration score")
    # Midpoints enumerate every distinct decision boundary, including accept/reject all.
    candidates = [
        scores[0],
        *(a + (b - a) / 2 for a, b in zip(scores, scores[1:], strict=False)),
        math.nextafter(scores[-1], math.inf),
    ]
    scored = [{"threshold": t, **detection_metrics(validation_rows, t)} for t in candidates]
    winner = max(scored, key=lambda r: (r["balanced_accuracy"], r["precision"], r["threshold"]))
    return {
        "threshold": winner["threshold"],
        "validation_metrics": winner,
        "selection_rule": "Maximize balanced accuracy on validation only; ties: higher precision, "
        "then higher threshold. Accept iff top-1 cosine >= threshold. No test-driven adjustment.",
        "candidates": scored,
    }


def gated_search(
    retriever: Retriever, question: str, policy: dict[str, Any], top_k: int = 5
) -> dict[str, Any]:
    if (
        policy.get("format") != "synthetic-evidence-gate-v1"
        or policy.get("encoder") != retriever.manifest["encoder"]
        or policy.get("snapshot") != retriever.manifest["snapshot"]
        or policy.get("organization_id") != retriever.organization_id
    ):
        raise ValueError("Gate does not match tenant/model/index; recalibrate")
    threshold = float(policy["threshold"])
    if not math.isfinite(threshold):
        raise ValueError("Invalid calibrated threshold")
    candidates = retriever.search(question, top_k)
    accepted = bool(candidates) and candidates[0]["similarity"] >= threshold
    return {
        "status": "evidence_candidates" if accepted else "insufficient_evidence",
        "evidence": candidates if accepted else [],
        "top_score": candidates[0]["similarity"] if candidates else None,
        "threshold": threshold,
        "notice": "Experimental synthetic-only similarity gate, not proof of answer sufficiency. "
        "No answer generated. A passing candidate may still be the wrong channel or fact.",
    }
