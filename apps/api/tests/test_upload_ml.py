from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np
import pytest
from pydantic import ValidationError
from sqlalchemy import select

from app import ai_beta_web
from app.db import Database
from app.models import Organization, Video, VideoUploadClassification
from app.services.beta_ml_classification import (
    DATASET,
    METHOD,
    import_metadata,
    refresh_predictions,
)
from app.services.beta_program_dataset import stored_program_report
from app.upload_ml.features import (
    VERSION,
    FeaturePipeline,
    Metadata,
    ProgramContext,
    prior,
    snapshot_hash,
)
from app.upload_ml.inference import Classifier


class Encoder:
    identity = "unit-encoder"

    def encode(self, texts):
        return np.array([[len(t) / 100, sum(map(ord, t)) % 97 / 97, 1.0] for t in texts])


def record(**changes):
    data = dict(
        title="Evening Desk: a difficult conversation",
        duration_seconds=1800,
        published_at=datetime(2026, 7, 5, 14, tzinfo=UTC),
        observed_at=datetime(2026, 7, 5, 14, 5, tzinfo=UTC),
        channel="station",
        programs=[ProgramContext(name="Evening Desk", aliases=["ED"], slot_minutes=1140)],
    )
    return Metadata(**(data | changes))


def test_allowlist_and_chronological_history():
    current = record()
    for forbidden in [
        "ground_truth",
        "classification",
        "scenario",
        "template_id",
        "episode_id",
        "id",
    ]:
        with pytest.raises(ValidationError):
            Metadata.model_validate(current.model_dump() | {forbidden: "full_program"})
    earlier = record(
        observed_at=current.observed_at - timedelta(hours=1),
        published_at=current.published_at - timedelta(hours=1),
    )
    late_discovered = record(
        published_at=current.published_at - timedelta(days=2),
        observed_at=current.observed_at + timedelta(hours=2),
    )
    future = record(observed_at=current.observed_at + timedelta(hours=1))
    assert prior(current, [earlier, current, late_discovered, future]) == [earlier]
    assert snapshot_hash(current, [earlier]) == snapshot_hash(
        current, [earlier, future, late_discovered]
    )
    features = FeaturePipeline(Encoder(), ["station"])
    assert np.array_equal(
        features.transform([current], [earlier]), features.transform([current], [earlier, future])
    )
    assert np.isfinite(features.transform([record(duration_seconds=None, programs=[])])).all()
    assert features.transform([record(channel="new")])[0, -1] == 1


@pytest.fixture
def artifact(tmp_path):
    joblib = pytest.importorskip("joblib")
    linear = pytest.importorskip("sklearn.linear_model")
    preprocessing = pytest.importorskip("sklearn.preprocessing")
    pipeline = pytest.importorskip("sklearn.pipeline")
    rows = [record(duration_seconds=100 + i * 100, title=f"Topic {i}") for i in range(30)]
    x = FeaturePipeline(Encoder(), ["station"]).transform(rows)
    y = np.array([0, 1, 2] * 10)
    model = pipeline.make_pipeline(
        preprocessing.StandardScaler(), linear.LogisticRegression(max_iter=300)
    )
    model.fit(x, y)
    # Test artifact only: separate synthetic calibration observations.
    calibration = [
        record(duration_seconds=75 + i * 90, title=f"Calibration {i}") for i in range(30)
    ]
    raw = model.predict_proba(FeaturePipeline(Encoder(), ["station"]).transform(calibration))
    calibrator = linear.LogisticRegression(max_iter=300).fit(np.log(np.clip(raw, 1e-8, 1)), y)
    joblib.dump({"model": model, "calibrator": calibrator}, tmp_path / "model.joblib")
    manifest = {
        "feature_version": VERSION,
        "encoder": Encoder.identity,
        "channels": ["station"],
        "mode": "combined",
        "threshold": 0.99,
        "model_sha256": hashlib.sha256((tmp_path / "model.joblib").read_bytes()).hexdigest(),
    }
    (tmp_path / "manifest.json").write_text(json.dumps(manifest))
    return tmp_path


def test_inference_without_labels_and_invariance(artifact, tmp_path):
    labels = tmp_path / "evaluation-private"
    labels.mkdir()
    (labels / "truth.json").write_text('{"truth":"clip"}')
    classifier = Classifier(artifact, Encoder())
    one = classifier.predict([record()])[0]
    (labels / "truth.json").write_text('{"truth":"full_program"}')
    two = classifier.predict([record()])[0]
    labels.rename(tmp_path / "labels-unavailable")
    three = Classifier(artifact, Encoder()).predict([record()])[0]
    for field in ["prediction", "confidence", "probabilities", "decision_type", "feature_hash"]:
        assert one[field] == two[field] == three[field]
    assert sum(one["probabilities"].values()) == pytest.approx(1)
    assert one["prediction"] == "unknown"
    assert one["decision_type"] in {"predicted", "abstained"}
    assert "truth" not in json.dumps(one)


def test_model_integrity_rejected(artifact):
    (artifact / "model.joblib").write_bytes(b"not a model")
    with pytest.raises(ValueError, match="checksum"):
        Classifier(artifact, Encoder())


def test_predictions_persist_and_reports_use_only_ml(tmp_path):
    root = tmp_path / "beta"
    ai_beta_web.prepare(root)
    database = Database(ai_beta_web.beta_settings(root).database_url)
    public = tmp_path / "public.json"
    public.write_text(
        json.dumps([{"id": "opaque-record", "metadata": record().model_dump(mode="json")}])
    )

    class Predictor:
        manifest = {"model_sha256": "test-model"}

        def predict(self, records, history):
            return [
                {
                    "prediction": "clip",
                    "confidence": 0.8,
                    "decision_type": "predicted",
                    "probabilities": {"clip": 0.8, "full_program": 0.1, "unknown": 0.1},
                    "model_version": "test-model",
                    "feature_version": VERSION,
                    "feature_hash": snapshot_hash(r, history),
                    "predicted_at": datetime.now(UTC).isoformat(),
                }
                for r in records
            ]

    try:
        with database.session() as db, db.begin():
            organization = db.scalars(select(Organization)).one()
            import_metadata(db, organization.id, public)
            video = db.scalar(
                select(Video).where(Video.youtube_video_id == "ML_BETA_opaque-record")
            )
            assert video.source_audit["dataset"] == DATASET
            assert refresh_predictions(db, organization.id, Predictor()) == 1
            prediction = db.scalar(
                select(VideoUploadClassification).where(
                    VideoUploadClassification.video_id == video.id
                )
            )
            assert prediction.method == METHOD
            assert prediction.evidence["probabilities"]["clip"] == 0.8
            assert refresh_predictions(db, organization.id, Predictor()) == 0
            report = stored_program_report(db, organization.id, ml_only=True)
            evidence = [
                r
                for s in report["slots"]
                for c in s["columns"]
                for k in ["clips", "full", "review"]
                for r in c[k]
            ]
            assert len(evidence) == 1
            assert evidence[0]["classification"] == "clip"
            assert evidence[0]["prediction_details"]["model_version"] == "test-model"
            prediction.classification = "full_program"
            db.flush()
            changed = stored_program_report(db, organization.id, ml_only=True)
            assert "full_program" in json.dumps(changed)
            # Legacy labels cannot silently re-enter the ML report.
            prediction.method = "title_contains"
            db.flush()
            excluded = stored_program_report(db, organization.id, ml_only=True)
            assert all(
                not c["clips"] and not c["full"] and not c["review"]
                for s in excluded["slots"]
                for c in s["columns"]
            )
    finally:
        database.engine.dispose()


def test_runtime_has_no_annotation_imports():
    root = Path(__file__).resolve().parents[1] / "app"
    for file in [
        root / "upload_ml/inference.py",
        root / "upload_ml/features.py",
        root / "services/beta_ml_classification.py",
        root / "services/beta_program_dataset.py",
        root / "services/beta_report_export.py",
    ]:
        source = file.read_text()
        assert "tools.upload_benchmark" not in source
        assert "evaluation-private" not in source
