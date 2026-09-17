"""Frozen inference. Only trusted locally trained artifacts; never load user-uploaded pickle."""

from __future__ import annotations

import hashlib
import importlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.upload_ml.features import CLASSES, VERSION, FeaturePipeline, Metadata, snapshot_hash


class Classifier:
    def __init__(self, artifact: Path, encoder: Any):
        joblib = importlib.import_module("joblib")

        self.manifest = json.loads((artifact / "manifest.json").read_text())
        binary = (artifact / "model.joblib").read_bytes()
        if hashlib.sha256(binary).hexdigest() != self.manifest["model_sha256"]:
            raise ValueError("Classifier artifact checksum mismatch")
        if (
            self.manifest["feature_version"] != VERSION
            or self.manifest["encoder"] != encoder.identity
        ):
            raise ValueError("Classifier feature/encoder version mismatch")
        self.bundle = joblib.load(artifact / "model.joblib")
        self.features = FeaturePipeline(encoder, self.manifest["channels"], self.manifest["mode"])

    def predict(
        self, records: list[Metadata], history: list[Metadata] | None = None
    ) -> list[dict[str, Any]]:
        import numpy as np

        values = self.features.transform(records, history)
        raw = self.bundle["model"].predict_proba(values)
        probabilities = self.bundle["calibrator"].predict_proba(np.log(np.clip(raw, 1e-8, 1)))
        result = []
        for r, probs in zip(records, probabilities, strict=True):
            index = int(np.argmax(probs))
            abstained = (
                CLASSES[index] != "unknown" and float(probs[index]) < self.manifest["threshold"]
            )
            result.append(
                {
                    "prediction": "unknown" if abstained else CLASSES[index],
                    "confidence": float(probs[index]),
                    "probabilities": dict(zip(CLASSES, map(float, probs), strict=True)),
                    "decision_type": "abstained" if abstained else "predicted",
                    "model_version": self.manifest["model_sha256"][:16],
                    "feature_version": VERSION,
                    "feature_hash": snapshot_hash(r, records if history is None else history),
                    "predicted_at": datetime.now(UTC).isoformat(),
                }
            )
        return result
