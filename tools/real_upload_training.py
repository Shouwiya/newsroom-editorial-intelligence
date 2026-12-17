"""Offline real-metadata supervision/training. Never imports the synthetic generator.

Preparation is blind to existing predictions. Reviewed labels remain outside the
feature schema. Training never deploys or replaces the beta/production model.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib
import json
from collections import Counter, defaultdict, deque
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Literal
from zoneinfo import ZoneInfo

from app.upload_ml.features import (
    CLASSES,
    VERSION,
    FeaturePipeline,
    Metadata,
    normalize,
)
from pydantic import BaseModel, ConfigDict, Field, model_validator

from tools.private_classifier_demo import feature_records, load_intake

FORMAT = "real-upload-supervision-v1"
PARTS = ("train", "selection", "calibration", "gate", "test")
MINIMUM = {"train": 20, "selection": 5, "calibration": 5, "gate": 5, "test": 5}


def digest(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()


class Review(BaseModel):
    model_config = ConfigDict(extra="forbid")
    video_id: str = Field(pattern=r"^[A-Za-z0-9_-]{11}$")
    metadata_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    label: Literal["clip", "full_program", "unknown"] | None = None
    label_source: Literal["source_review", "publisher_inventory"] | None = None
    reviewer: str = ""
    evidence: str = ""
    leakage_group: str = ""
    reviewed_at: datetime | None = None

    @model_validator(mode="after")
    def reviewed(self) -> Review:
        if self.label is not None and (
            self.label_source is None
            or not self.reviewer.strip()
            or not self.evidence.strip()
            or not self.leakage_group.strip()
            or self.reviewed_at is None
        ):
            raise ValueError(
                "A label requires independent reviewer, evidence and leakage group"
            )
        if self.reviewed_at is not None and (
            self.reviewed_at.tzinfo is None or self.reviewed_at > datetime.now(UTC)
        ):
            raise ValueError(
                "Review timestamp must be timezone-aware and not in the future"
            )
        return self


def prepare(intake: Path, output: Path, size: int = 300) -> dict[str, Any]:
    if not 1 <= size <= 10000:
        raise ValueError("Review size must be between 1 and 10,000")
    if output.exists():
        raise ValueError(
            "Choose a new supervision directory; existing work is never overwritten"
        )
    rows = load_intake(intake, datetime.now(UTC))
    # Channel/duration coverage, not model confidence or labels, determines sampling.
    buckets: dict[tuple[str, int], list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        duration = row["duration_seconds"]
        band = -1 if duration is None else sum(duration > x for x in (300, 1200, 3600))
        buckets[row["channel"], band].append(row)
    queues = [
        deque(sorted(items, key=lambda r: digest(r["video_id"])))
        for _, items in sorted(buckets.items())
    ]
    selected: list[dict[str, Any]] = []
    while any(queues) and len(selected) < size:
        for queue in queues:
            if queue and len(selected) < size:
                selected.append(queue.popleft())
    records = feature_records(selected)
    metadata, sources, reviews = [], [], []
    for row, record in zip(selected, records, strict=True):
        snapshot = record.model_dump(mode="json")
        metadata.append({"video_id": row["video_id"], "metadata": snapshot})
        sources.append(
            {
                "video_id": row["video_id"],
                "channel": row["channel"],
                "channel_id": row["channel_id"],
                "source_url": f"https://www.youtube.com/watch?v={row['video_id']}",
                "record_hash": row["record_hash"],
            }
        )
        local_day = record.published_at.astimezone(ZoneInfo("Asia/Karachi")).date()
        reviews.append(
            Review(
                video_id=row["video_id"],
                metadata_sha256=digest(snapshot),
                leakage_group=f"{record.channel}:{local_day}",
            ).model_dump()
        )
    holdout = next((s["channel_id"] for s in sources if s["channel"] == "Dunya"), None)
    if holdout is None:
        raise ValueError(
            "Sample must include Dunya for the declared held-out channel test"
        )
    manifest = {
        "format": FORMAT,
        "synthetic": False,
        "source": "youtube_api",
        "prepared_at": datetime.now(UTC).isoformat(),
        "intake_total": len(rows),
        "sample_total": len(selected),
        "metadata_sha256": digest(metadata),
        "sources_sha256": digest(sources),
        "holdout_channel": holdout,
        "sampling": "deterministic channel/duration round-robin; no model predictions",
        "minimum_per_class": MINIMUM,
        "reviewed_at_preparation": 0,
    }
    output.mkdir(parents=True, exist_ok=False)
    private = output / "evaluation-private"
    private.mkdir()
    for name, payload in [
        ("manifest.json", manifest),
        ("metadata.json", metadata),
        ("sources.json", sources),
    ]:
        (output / name).write_text(
            json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8"
        )
    (private / "reviews.json").write_text(
        json.dumps(reviews, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return manifest


def load_supervision(
    root: Path,
) -> tuple[dict[str, Any], dict[str, Metadata], dict[str, Review]]:
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    rows = json.loads((root / "metadata.json").read_text(encoding="utf-8"))
    sources = json.loads((root / "sources.json").read_text(encoding="utf-8"))
    if (
        manifest.get("format") != FORMAT
        or manifest.get("synthetic") is not False
        or manifest.get("source") != "youtube_api"
        or digest(rows) != manifest["metadata_sha256"]
        or digest(sources) != manifest["sources_sha256"]
    ):
        raise ValueError("Real metadata snapshot/provenance changed")
    records = {}
    for row in rows:
        if set(row) != {"video_id", "metadata"} or row["video_id"] in records:
            raise ValueError("Duplicate IDs or forbidden metadata keys")
        records[row["video_id"]] = Metadata.model_validate(row["metadata"])
    if len(records) != manifest["sample_total"] or {
        s["video_id"] for s in sources
    } != set(records):
        raise ValueError("Source inventory does not reconcile")
    now = datetime.now(UTC)
    if any(
        r.observed_at > now
        or r.published_at > r.observed_at
        or r.observed_at + timedelta(days=30) <= now
        for r in records.values()
    ):
        raise ValueError(
            "Expired or inconsistent real observations; labels do not refresh retention"
        )
    raw = json.loads(
        (root / "evaluation-private/reviews.json").read_text(encoding="utf-8")
    )
    reviews = {}
    for value in raw:
        review = Review.model_validate(value)
        if review.video_id not in records or review.video_id in reviews:
            raise ValueError("Duplicate or unknown reviewed ID")
        if review.metadata_sha256 != digest(
            records[review.video_id].model_dump(mode="json")
        ):
            raise ValueError("Review belongs to a different metadata snapshot")
        reviews[review.video_id] = review
    if set(reviews) != set(records):
        raise ValueError(
            "Missing review rows; leave unreviewed labels null rather than deleting rows"
        )
    return manifest, records, reviews


def partitions(
    records: dict[str, Metadata], reviews: dict[str, Review], holdout: str
) -> dict[str, list[str]]:
    reviewed = {key: r for key, r in reviews.items() if r.label is not None}
    parents = {key: key for key in reviewed}

    def find(key: str) -> str:
        while parents[key] != key:
            parents[key] = parents[parents[key]]
            key = parents[key]
        return key

    seen: dict[tuple[str, str], str] = {}
    for key, review in reviewed.items():
        # Reviewed episode/repost groups AND exact normalized-title duplicates stay together.
        for fingerprint in [
            ("group", review.leakage_group),
            ("title", normalize(records[key].title)),
        ]:
            if fingerprint in seen:
                parents[find(key)] = find(seen[fingerprint])
            else:
                seen[fingerprint] = key
    components: dict[str, list[str]] = defaultdict(list)
    for key in reviewed:
        components[find(key)].append(key)
    result: dict[str, list[str]] = {part: [] for part in PARTS}
    for keys in components.values():
        signature = sorted({reviews[key].leakage_group for key in keys})
        bucket = int(digest(signature)[:8], 16) % 10
        part = (
            "test"
            if any(records[key].channel == holdout for key in keys)
            else (
                "train"
                if bucket < 6
                else "selection"
                if bucket == 6
                else "calibration"
                if bucket == 7
                else "gate"
            )
        )
        result[part].extend(sorted(keys))
    return result


def readiness(root: Path) -> dict[str, Any]:
    manifest, records, reviews = load_supervision(root)
    splits = partitions(records, reviews, manifest["holdout_channel"])
    counts = {
        part: dict(Counter(CLASSES[label_index(reviews[key])] for key in keys))
        for part, keys in splits.items()
    }
    missing = [
        f"{part}/{label}: {counts[part].get(label, 0)} < {minimum}"
        for part, minimum in MINIMUM.items()
        for label in CLASSES
        if counts[part].get(label, 0) < minimum
    ]
    return {
        "ready": not missing,
        "reviewed": sum(r.label is not None for r in reviews.values()),
        "pending": sum(r.label is None for r in reviews.values()),
        "counts": counts,
        "blocking_requirements": missing,
    }


def label_index(review: Review) -> int:
    if review.label is None:
        raise ValueError(
            "Unreviewed records cannot enter supervised fitting or scoring"
        )
    return CLASSES.index(review.label)


def scores(y: Any, probabilities: Any, threshold: float) -> dict[str, Any]:
    np = importlib.import_module("numpy")
    metrics = importlib.import_module("sklearn.metrics")
    prediction = probabilities.argmax(axis=1)
    prediction = np.where(probabilities.max(axis=1) < threshold, 2, prediction)
    accepted = prediction != 2
    return {
        "n": len(y),
        "accuracy": float(metrics.accuracy_score(y, prediction)),
        "classification": metrics.classification_report(
            y,
            prediction,
            labels=[0, 1, 2],
            target_names=CLASSES,
            output_dict=True,
            zero_division=0,
        ),
        "confusion_matrix": metrics.confusion_matrix(
            y, prediction, labels=[0, 1, 2]
        ).tolist(),
        "coverage": float(accepted.mean()),
        "accepted_accuracy": float((prediction[accepted] == y[accepted]).mean())
        if accepted.any()
        else None,
        "clips_as_full": int(((y == 0) & (prediction == 1)).sum()),
        "confidence_quantiles": {
            label: np.quantile(
                probabilities.max(axis=1)[y == i], [0, 0.1, 0.5, 0.9, 1]
            ).tolist()
            for i, label in enumerate(CLASSES)
        },
    }


def train(root: Path, output: Path, encoder: Any) -> dict[str, Any]:
    if output.exists():
        raise ValueError(
            "Use a new training run; frozen artifacts/test results are never overwritten"
        )
    status = readiness(root)
    if not status["ready"]:
        raise ValueError(
            f"Training blocked: {status['reviewed']} reviewed real examples. "
            "Independent labels with class/group coverage are required; run status for details."
        )
    manifest, records, reviews = load_supervision(root)
    splits = partitions(records, reviews, manifest["holdout_channel"])
    np = importlib.import_module("numpy")
    linear = importlib.import_module("sklearn.linear_model")
    pipelines = importlib.import_module("sklearn.pipeline")
    preprocessing = importlib.import_module("sklearn.preprocessing")
    metrics = importlib.import_module("sklearn.metrics")
    lightgbm = importlib.import_module("lightgbm")
    joblib = importlib.import_module("joblib")
    channels = sorted({records[key].channel for key in splits["train"]})
    pipeline = FeaturePipeline(encoder, channels)
    # No one-off capture order is passed off as historical channel behavior.
    x = {
        part: pipeline.transform([records[key] for key in keys], history=[])
        for part, keys in splits.items()
        if part != "test"
    }
    y = {
        part: np.array([label_index(reviews[key]) for key in keys])
        for part, keys in splits.items()
        if part != "test"
    }
    candidates = {
        "logistic": pipelines.make_pipeline(
            preprocessing.StandardScaler(),
            linear.LogisticRegression(C=0.3, max_iter=1000, random_state=41),
        ),
        "lightgbm": lightgbm.LGBMClassifier(
            n_estimators=140,
            num_leaves=15,
            learning_rate=0.04,
            min_child_samples=20,
            n_jobs=2,
            verbosity=-1,
            random_state=41,
        ),
    }
    selection = {}
    for family, model in candidates.items():
        model.fit(x["train"], y["train"])
        selection[family] = float(
            metrics.f1_score(
                y["selection"],
                model.predict(x["selection"]),
                labels=[0, 1, 2],
                average="macro",
                zero_division=0,
            )
        )
    family = max(selection, key=lambda name: (selection[name], name == "logistic"))
    model = candidates[family]
    calibrator = linear.LogisticRegression(max_iter=1000, random_state=41)
    calibrator.fit(
        np.log(np.clip(model.predict_proba(x["calibration"]), 1e-8, 1)),
        y["calibration"],
    )
    gate = calibrator.predict_proba(
        np.log(np.clip(model.predict_proba(x["gate"]), 1e-8, 1))
    )

    def utility(threshold: float) -> float:
        result = scores(y["gate"], gate, threshold)
        return float(
            result["classification"]["macro avg"]["f1-score"]
            - 0.25 * result["clips_as_full"] / len(y["gate"])
        )

    threshold = float(
        max(
            np.unique(np.r_[0.0, gate.max(axis=1), 1.0]),
            key=lambda t: (utility(float(t)), -t),
        )
    )
    output.mkdir(parents=True, exist_ok=False)
    artifact = output / "artifact"
    artifact.mkdir()
    joblib.dump({"model": model, "calibrator": calibrator}, artifact / "model.joblib")
    frozen = {
        "feature_version": VERSION,
        "encoder": encoder.identity,
        "channels": channels,
        "mode": "combined",
        "family": family,
        "threshold": threshold,
        "model_sha256": hashlib.sha256(
            (artifact / "model.joblib").read_bytes()
        ).hexdigest(),
        "training_source": "reviewed_real_youtube_metadata",
        "research_only": True,
        "corpus_sha256": manifest["metadata_sha256"],
        "reviews_sha256": digest(
            {key: r.model_dump(mode="json") for key, r in reviews.items()}
        ),
        "splits": splits,
        "validation_candidates": selection,
        "test_channel_held_out": manifest["holdout_channel"],
        "selection_metric": "selection macro-F1; gate macro-F1 minus .25 clip-to-full rate",
    }
    (artifact / "manifest.json").write_text(
        json.dumps(frozen, indent=2), encoding="utf-8"
    )
    # Held-out model scoring starts only after model and gate are frozen. Readiness
    # inspects label support, but test performance never selects/calibrates/tunes a model.
    test_keys = splits["test"]
    test_x = pipeline.transform([records[key] for key in test_keys], history=[])
    test_y = np.array([label_index(reviews[key]) for key in test_keys])
    probability = calibrator.predict_proba(
        np.log(np.clip(model.predict_proba(test_x), 1e-8, 1))
    )
    result = scores(test_y, probability, threshold)
    result["candidates_ungated"] = {
        name: scores(test_y, candidate.predict_proba(test_x), 0.0)
        for name, candidate in candidates.items()
    }
    result["limitations"] = [
        "One collected week; labels require independent evidence checks.",
        "Minimum support is a safety floor, not proof of production quality.",
        "Default date/channel leakage groups need review for delayed episodes/reposts.",
        "No transcript features, historical views, program-grouping model or deployment.",
    ]
    private = output / "evaluation-private"
    private.mkdir()
    (private / "test-results.json").write_text(
        json.dumps(result, indent=2), encoding="utf-8"
    )
    predicted = np.where(
        probability.max(axis=1) < threshold, 2, probability.argmax(axis=1)
    )
    cases = [
        {
            "video_id": key,
            "title": records[key].title,
            "truth": reviews[key].label,
            "prediction": CLASSES[int(predicted[i])],
            "probabilities": dict(zip(CLASSES, probability[i].tolist(), strict=True)),
        }
        for i, key in enumerate(test_keys)
        if CLASSES[int(predicted[i])] != reviews[key].label or predicted[i] == 2
    ]
    (private / "difficult-cases.json").write_text(
        json.dumps(cases, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prep = commands.add_parser("prepare")
    prep.add_argument("--intake", type=Path, required=True)
    prep.add_argument("--output", type=Path, required=True)
    prep.add_argument("--size", type=int, default=300)
    status = commands.add_parser("status")
    status.add_argument("--dataset", type=Path, required=True)
    fit = commands.add_parser("train")
    fit.add_argument("--dataset", type=Path, required=True)
    fit.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.command == "prepare":
            result = prepare(args.intake, args.output, args.size)
        elif args.command == "status":
            result = readiness(args.dataset)
        else:
            status_result = readiness(args.dataset)
            if not status_result["ready"]:
                raise ValueError(
                    f"Training blocked: {status_result['reviewed']} independently reviewed labels; "
                    f"{status_result['pending']} pending. No model was trained or replaced."
                )
            from app.services.synthetic_retrieval import LocalBGE

            result = train(
                args.dataset,
                args.output,
                LocalBGE(Path("data/synthetic-retrieval-model")),
            )
        print(json.dumps(result, indent=2))
    except (ValueError, OSError, KeyError) as error:
        parser.exit(2, f"{error}\n")


if __name__ == "__main__":
    main()
