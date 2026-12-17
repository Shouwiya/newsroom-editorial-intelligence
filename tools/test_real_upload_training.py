"""Disposable plumbing fixtures only, never evidence of real classifier accuracy."""

import json
import sqlite3
from datetime import UTC, datetime, timedelta

import numpy as np
import pytest
from app.upload_ml.features import CLASSES, Metadata
from app.upload_ml.inference import Classifier
from pydantic import ValidationError

from tools import real_upload_training as training


class TestEncoder:
    identity = "unit-test-only-not-a-real-data-benchmark"

    def encode(self, texts):
        assert all("PRIVATE REVIEW BASIS" not in text for text in texts)
        return np.array(
            [[len(t) / 100, sum(map(ord, t)) % 97 / 97, 1.0] for t in texts]
        )


@pytest.fixture
def dataset(tmp_path, monkeypatch):
    now = datetime.now(UTC)
    rows = []
    for c, name in enumerate(["GNN", "Geo", "ARY", "Samaa", "Dunya"]):
        for i in range(60):
            rows.append(
                {
                    "video_id": f"v{c * 60 + i:010d}",
                    "channel": name,
                    "channel_id": f"UC{c:022d}",
                    "title": f"Unique discussion number {c * 60 + i}",
                    "duration_seconds": [90, 900, 2700, 6000][i % 4],
                    "published_at": (now - timedelta(days=i % 7 + 1)).isoformat(),
                    "observed_at": (now - timedelta(hours=1)).isoformat(),
                    "record_hash": str(c * 60 + i),
                    "classification": {"prediction": "full_program"},
                    "ground_truth": "clip",  # Must be ignored, not copied into supervision.
                }
            )
    monkeypatch.setattr(training, "load_intake", lambda *_: rows)
    monkeypatch.setattr(
        sqlite3, "connect", lambda *_: pytest.fail("No database may be opened")
    )
    root = tmp_path / "supervision"
    training.prepare(tmp_path / "input", root, 300)
    return root


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def save_json(path, value):
    path.write_text(json.dumps(value), encoding="utf-8")


def test_blind_preparation_has_real_metadata_but_no_imported_predictions_or_labels(
    dataset,
):
    records = load_json(dataset / "metadata.json")
    reviews = load_json(dataset / "evaluation-private/reviews.json")
    assert len(records) == len(reviews) == 300
    assert all(set(row) == {"video_id", "metadata"} for row in records)
    assert all(
        "classification" not in row["metadata"]
        and "ground_truth" not in row["metadata"]
        for row in records
    )
    assert all(row["label"] is None and row["label_source"] is None for row in reviews)
    assert all(row["metadata"]["playlist"] == "missing" for row in records)
    assert len({row["metadata"]["channel"] for row in records}) == 5
    assert training.readiness(dataset)["pending"] == 300
    assert not training.readiness(dataset)["ready"]
    assert not (dataset / "artifact").exists()


def test_existing_supervision_and_insufficient_labels_cannot_be_overwritten(
    dataset, tmp_path
):
    before = (dataset / "metadata.json").read_bytes()
    with pytest.raises(ValueError, match="never overwritten"):
        training.prepare(tmp_path / "input", dataset)
    with pytest.raises(ValueError, match="Training blocked"):
        training.train(dataset, tmp_path / "model", object())
    assert not (tmp_path / "model").exists()
    assert (dataset / "metadata.json").read_bytes() == before


@pytest.mark.parametrize(
    "change",
    [
        {"label": "full_program"},
        {"label": "clip", "label_source": "model_prediction"},
        {"prediction": "clip"},
        {
            "label": "clip",
            "label_source": "source_review",
            "reviewer": "tester",
            "evidence": "checked",
            "reviewed_at": "2026-10-01T12:00:00",
        },
    ],
)
def test_unverified_model_and_incomplete_labels_are_rejected(dataset, change):
    path = dataset / "evaluation-private/reviews.json"
    values = load_json(path)
    values[0].update(change)
    save_json(path, values)
    with pytest.raises(ValidationError):
        training.readiness(dataset)


def test_snapshot_mismatch_and_duplicate_review_ids_are_rejected(dataset):
    path = dataset / "evaluation-private/reviews.json"
    values = load_json(path)
    original = values[0]["metadata_sha256"]
    values[0]["metadata_sha256"] = "0" * 64
    save_json(path, values)
    with pytest.raises(ValueError, match="different metadata snapshot"):
        training.readiness(dataset)
    values[0]["metadata_sha256"] = original
    values.append(values[0])
    save_json(path, values)
    with pytest.raises(ValueError, match="Duplicate"):
        training.readiness(dataset)


def test_changed_or_label_contaminated_metadata_fails_closed(dataset):
    path = dataset / "metadata.json"
    rows = load_json(path)
    rows[0]["metadata"]["ground_truth"] = "clip"
    save_json(path, rows)
    with pytest.raises(ValueError, match="snapshot/provenance"):
        training.load_supervision(dataset)
    manifest_path = dataset / "manifest.json"
    manifest = load_json(manifest_path)
    manifest["metadata_sha256"] = training.digest(rows)
    save_json(manifest_path, manifest)
    with pytest.raises(ValidationError):
        training.load_supervision(dataset)


def test_expired_observations_do_not_become_fresh_by_preparing_or_labeling(dataset):
    path = dataset / "metadata.json"
    rows = load_json(path)
    old = datetime.now(UTC) - timedelta(days=31)
    rows[0]["metadata"].update(
        observed_at=old.isoformat(), published_at=(old - timedelta(days=1)).isoformat()
    )
    save_json(path, rows)
    manifest_path = dataset / "manifest.json"
    manifest = load_json(manifest_path)
    manifest["metadata_sha256"] = training.digest(rows)
    save_json(manifest_path, manifest)
    with pytest.raises(ValueError, match="Expired"):
        training.load_supervision(dataset)


def mark_reviewed(root):
    manifest, records, _ = training.load_supervision(root)
    path = root / "evaluation-private/reviews.json"
    values = load_json(path)
    counters = {"test": 0, "other": 0}
    for value in values:
        heldout = records[value["video_id"]].channel == manifest["holdout_channel"]
        role = "test" if heldout else "other"
        n = counters[role]
        counters[role] += 1
        part = (
            "test" if heldout else ["train", "selection", "calibration", "gate"][n % 4]
        )
        label = CLASSES[n % 3] if heldout else CLASSES[(n // 4) % 3]
        attempt = 0
        while True:
            group = f"{value['video_id']}-{attempt}"
            bucket = int(training.digest([group])[:8], 16) % 10
            actual = (
                "train"
                if bucket < 6
                else "selection"
                if bucket == 6
                else "calibration"
                if bucket == 7
                else "gate"
            )
            if heldout or actual == part:
                break
            attempt += 1
        value.update(
            label=label,
            label_source="source_review",
            reviewer="unit fixture",
            evidence="PRIVATE REVIEW BASIS; test fixture, not checked real video",
            leakage_group=group,
            reviewed_at=(datetime.now(UTC) - timedelta(minutes=1)).isoformat(),
        )
    save_json(path, values)


def test_groups_duplicates_and_unseen_channel_cannot_cross_splits(dataset):
    mark_reviewed(dataset)
    manifest, records, reviews = training.load_supervision(dataset)
    keys = list(records)
    heldout = next(
        key for key in keys if records[key].channel == manifest["holdout_channel"]
    )
    other = next(
        key for key in keys if records[key].channel != manifest["holdout_channel"]
    )
    third = next(key for key in keys if key not in {heldout, other})
    # Duplicate-title connection followed by an episode/repost-group connection.
    records[other] = Metadata.model_validate(
        records[other].model_dump() | {"title": records[heldout].title.upper()}
    )
    reviews[third].leakage_group = reviews[other].leakage_group
    splits = training.partitions(records, reviews, manifest["holdout_channel"])
    assert {heldout, other, third} <= set(splits["test"])
    assert len([key for ids in splits.values() for key in ids]) == len(records)
    assert all(
        records[key].channel != manifest["holdout_channel"]
        for part, ids in splits.items()
        if part != "test"
        for key in ids
    )


def test_two_models_calibration_frozen_inference_and_test_scoring_in_disposable_fixture(
    dataset, tmp_path
):
    mark_reviewed(dataset)
    assert training.readiness(dataset)["ready"]
    before = (dataset / "metadata.json").read_bytes()
    output = tmp_path / "unit-model-never-deployed"
    result = training.train(dataset, output, TestEncoder())
    manifest = load_json(output / "artifact/manifest.json")
    assert set(manifest["validation_candidates"]) == {"logistic", "lightgbm"}
    assert result["n"] == 60 and len(result["confusion_matrix"]) == 3
    assert result["classification"]["macro avg"]["support"] == 60
    assert manifest["training_source"] == "reviewed_real_youtube_metadata"
    assert manifest["research_only"] is True
    assert manifest["test_channel_held_out"] not in manifest["channels"]
    assert "truth" not in manifest and "reviews" not in manifest
    assert (dataset / "metadata.json").read_bytes() == before
    assert (output / "evaluation-private/test-results.json").exists()
    _, records, _ = training.load_supervision(dataset)
    classifier = Classifier(output / "artifact", TestEncoder())
    predictions = classifier.predict([next(iter(records.values()))], history=[])
    assert predictions[0]["prediction"] in CLASSES
    assert sum(predictions[0]["probabilities"].values()) == pytest.approx(1.0)
    with pytest.raises(ValueError, match="never overwritten"):
        training.train(dataset, output, TestEncoder())
