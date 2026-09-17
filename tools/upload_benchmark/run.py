"""Reproducible offline train/freeze/test experiment; annotations never enter X."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import joblib
import numpy as np
from app.services.synthetic_retrieval import LocalBGE
from app.upload_ml.features import (
    CLASSES,
    VERSION,
    FeaturePipeline,
    Metadata,
    normalize,
)
from lightgbm import LGBMClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    log_loss,
)
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from tools.upload_benchmark import corpus, rules


class CachedEncoder:
    def __init__(self, encoder, path):
        self.encoder, self.identity, self.path = encoder, encoder.identity, path
        self.values = json.loads(path.read_text()) if path.exists() else {}

    def encode(self, texts):
        missing = list(dict.fromkeys(t for t in texts if t not in self.values))
        if missing:
            for t, vector in zip(missing, self.encoder.encode(missing), strict=True):
                self.values[t] = vector.tolist()
            self.path.write_text(json.dumps(self.values))
        return np.array([self.values[t] for t in texts])


def leakage_check(splits, annotations):
    inventories = {}
    for split, rows in splits.items():
        inventories[split] = {
            "channel": {r.channel for r in rows},
            "program": {
                normalize(a)
                for r in rows
                for p in r.programs
                for a in [p.name, *p.aliases]
            },
            "title": {normalize(r.title) for r in rows},
            "group": {a["group"] for a in annotations[split]},
        }
    for i, left in enumerate(inventories):
        for right in list(inventories)[i + 1 :]:
            for field in inventories[left]:
                if inventories[left][field] & inventories[right][field]:
                    raise ValueError(f"Cross-split {field} leakage: {left}/{right}")
    # Word-shingle near-duplicates, including punctuation/capitalization changes.
    seen = {}
    for split, rows in splits.items():
        for r in rows:
            words = normalize(r.title).split()
            for i in range(max(0, len(words) - 6)):
                signature = tuple(words[i : i + 7])
                if signature in seen and seen[signature] != split:
                    raise ValueError(f"Cross-split seven-word template: {signature}")
                seen[signature] = split
    return {
        k: {name: len(v) for name, v in inv.items()} for k, inv in inventories.items()
    }


def decisions(probabilities, threshold):
    indices = probabilities.argmax(axis=1)
    abstained = (probabilities.max(axis=1) < threshold) & (indices != 2)
    return np.where(abstained, 2, indices), abstained


def metrics(y, probabilities, threshold):
    predicted, abstained = decisions(probabilities, threshold)
    accepted = predicted != 2
    calibration = []
    confidence = probabilities.max(axis=1)
    correct = probabilities.argmax(axis=1) == y
    ece = 0.0
    for low in np.arange(0, 1, 0.1):
        mask = (confidence >= low) & (confidence < low + 0.1000001)
        if mask.any():
            ece += mask.mean() * abs(confidence[mask].mean() - correct[mask].mean())
            calibration.append(
                {
                    "bin": round(float(low), 1),
                    "count": int(mask.sum()),
                    "confidence": float(confidence[mask].mean()),
                    "accuracy": float(correct[mask].mean()),
                }
            )
    report = classification_report(
        y,
        predicted,
        labels=[0, 1, 2],
        target_names=CLASSES,
        output_dict=True,
        zero_division=0,
    )
    return {
        "n": len(y),
        "accuracy": accuracy_score(y, predicted),
        "classification": report,
        "confusion_matrix": confusion_matrix(y, predicted, labels=[0, 1, 2]).tolist(),
        "abstention_rate": float(abstained.mean()),
        "coverage": float(accepted.mean()),
        "accepted_accuracy": float((predicted[accepted] == y[accepted]).mean())
        if accepted.any()
        else None,
        "accepted_error": float((predicted[accepted] != y[accepted]).mean())
        if accepted.any()
        else None,
        "clips_as_full": int(((y == 0) & (predicted == 1)).sum()),
        "brier": float(np.mean(np.sum((probabilities - np.eye(3)[y]) ** 2, axis=1))),
        "log_loss": float(log_loss(y, probabilities, labels=[0, 1, 2])),
        "ece": float(ece),
        "reliability": calibration,
        "confidence_quantiles": {
            c: np.quantile(confidence[y == i], [0, 0.1, 0.5, 0.9, 1]).tolist()
            if (y == i).any()
            else []
            for i, c in enumerate(CLASSES)
        },
    }


def run(root: Path, resume: bool = False):
    if not root.exists():
        corpus.write(root)
    if (root / "artifact").exists() and not resume:
        raise ValueError(
            "Frozen artifact exists: do not retune this version against test results"
        )
    rows = {
        s: json.loads((root / "metadata" / f"{s}.json").read_text(encoding="utf-8"))
        for s in ["train", "validation", "test", "adversarial"]
    }
    annotations = {
        s: json.loads(
            (root / "evaluation-private" / f"{s}.json").read_text(encoding="utf-8")
        )
        for s in rows
    }
    records = {
        s: [Metadata.model_validate(r["metadata"]) for r in rs]
        for s, rs in rows.items()
    }
    for s, split_rows in rows.items():
        assert [r["id"] for r in split_rows] == [a["id"] for a in annotations[s]]
    audit = leakage_check(records, annotations)
    # Freeze source files before any training. Test labels are not used until final scoring.
    hashes = {
        str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
        for folder in ["metadata", "evaluation-private"]
        for p in (root / folder).glob("*.json")
        if p.stem in rows
    }
    if resume:
        assert (
            json.loads((root / "split-manifest.json").read_text())["hashes"] == hashes
        ), "Frozen corpus changed"
    else:
        (root / "split-manifest.json").write_text(
            json.dumps({"hashes": hashes, "leakage": audit}, indent=2)
        )
    encoder = CachedEncoder(
        LocalBGE(Path("data/synthetic-retrieval-model")), root / "embeddings.json"
    )
    channels = sorted({r.channel for r in records["train"]})
    labels = {
        s: np.array([CLASSES.index(a["truth"]) for a in annotations[s]])
        for s in ["train", "validation"]
    }
    group_bucket = np.array(
        [
            int(hashlib.sha256(a["group"].encode()).hexdigest()[:8], 16) % 3
            for a in annotations["validation"]
        ]
    )
    select, calibrate, gate = [group_bucket == i for i in range(3)]
    candidates = []
    matrices = {}
    for mode in ["combined", "title", "structured", "without_channel"]:
        features = FeaturePipeline(encoder, channels, mode)
        train, val = [features.transform(records[s]) for s in ["train", "validation"]]
        matrices[mode] = (train, val)
        for family, model in [
            (
                "logistic",
                make_pipeline(
                    StandardScaler(),
                    LogisticRegression(C=0.3, max_iter=1000, random_state=41),
                ),
            ),
            (
                "lightgbm",
                LGBMClassifier(
                    n_estimators=140,
                    num_leaves=15,
                    learning_rate=0.04,
                    min_child_samples=45,
                    verbosity=-1,
                    n_jobs=4,
                    random_state=41,
                ),
            ),
        ]:
            model.fit(train, labels["train"])
            score = f1_score(
                labels["validation"][select],
                model.predict(val[select]),
                average="macro",
            )
            candidates.append(
                {
                    "mode": mode,
                    "family": family,
                    "model": model,
                    "validation_macro_f1": float(score),
                }
            )
            print(mode, family, score, flush=True)
    # Architecture requires embeddings + structured; ablations diagnose shortcuts, not silently remove either.
    winner = max(
        (c for c in candidates if c["mode"] == "combined"),
        key=lambda c: c["validation_macro_f1"],
    )
    val = matrices[winner["mode"]][1]
    raw = winner["model"].predict_proba(val)
    calibrator = LogisticRegression(C=1.0, max_iter=1000, random_state=41)
    calibrator.fit(
        np.log(np.clip(raw[calibrate], 1e-8, 1)), labels["validation"][calibrate]
    )
    probs = calibrator.predict_proba(np.log(np.clip(raw[gate], 1e-8, 1)))
    y = labels["validation"][gate]
    thresholds = np.unique(np.r_[0.0, probs.max(axis=1), 1.0])

    # Predeclared cost-sensitive macro-F1: explicitly penalize clip -> full mistakes.
    def utility(t):
        pred, _ = decisions(probs, t)
        return f1_score(y, pred, average="macro") - 0.25 * np.mean(
            (y == 0) & (pred == 1)
        )

    threshold = float(max(thresholds, key=lambda t: (utility(t), -t)))
    artifact = root / "artifact"
    artifact.mkdir(exist_ok=resume)
    if not resume:
        joblib.dump(
            {"model": winner["model"], "calibrator": calibrator},
            artifact / "model.joblib",
        )
    manifest = {
        "feature_version": VERSION,
        "encoder": encoder.identity,
        "channels": channels,
        "mode": winner["mode"],
        "family": winner["family"],
        "threshold": threshold,
        "model_sha256": hashlib.sha256(
            (artifact / "model.joblib").read_bytes()
        ).hexdigest(),
        "validation_partition_counts": [
            int(m.sum()) for m in [select, calibrate, gate]
        ],
        "selection_metric": "validation macro-F1; combined features required; threshold macro-F1 minus .25 clip-to-full rate",
    }
    if resume:
        frozen = json.loads((artifact / "manifest.json").read_text())
        assert frozen == manifest, "Frozen selection changed"
        bundle = joblib.load(artifact / "model.joblib")
        winner["model"], calibrator = bundle["model"], bundle["calibrator"]
    else:
        (artifact / "manifest.json").write_text(json.dumps(manifest, indent=2))
    # Everything above is frozen before held-out scoring.
    results = {
        "manifest": manifest,
        "sizes": {s: len(r) for s, r in rows.items()},
        "validation_candidates": [
            {k: v for k, v in c.items() if k != "model"} for c in candidates
        ],
        "sets": {},
        "llm": "Not implemented: optional experiment deferred until ML acceptance.",
    }
    difficulties = []
    for split in ["test", "adversarial"]:
        y = np.array([CLASSES.index(a["truth"]) for a in annotations[split]])
        features = FeaturePipeline(encoder, channels, winner["mode"])
        raw = winner["model"].predict_proba(features.transform(records[split]))
        probabilities = calibrator.predict_proba(np.log(np.clip(raw, 1e-8, 1)))
        scores = metrics(y, probabilities, threshold)
        scores["languages"] = {}
        for language in ["english", "roman_urdu", "urdu"]:
            mask = np.array([a["language"] == language for a in annotations[split]])
            scores["languages"][language] = (
                metrics(y[mask], probabilities[mask], threshold)
                if mask.any()
                else {"n": 0}
            )
        scores["unseen_channels"] = {
            "n": len(y),
            "all_unseen": True,
            "accuracy": scores["accuracy"],
        }
        scores["unseen_programs"] = {
            "n": len(y),
            "all_unseen": True,
            "accuracy": scores["accuracy"],
        }
        rp = rules.predict(records[split])
        scores["rules_only"] = {
            "classification": classification_report(
                y,
                [CLASSES.index(p) for p in rp],
                labels=[0, 1, 2],
                target_names=CLASSES,
                output_dict=True,
                zero_division=0,
            ),
            "confusion_matrix": confusion_matrix(
                y, [CLASSES.index(p) for p in rp], labels=[0, 1, 2]
            ).tolist(),
        }
        scores["ablations"] = {}
        for candidate in candidates:
            x = FeaturePipeline(encoder, channels, candidate["mode"]).transform(
                records[split]
            )
            pred = candidate["model"].predict(x)
            scores["ablations"][f"{candidate['mode']}/{candidate['family']}"] = {
                "accuracy": accuracy_score(y, pred),
                "macro_f1": f1_score(y, pred, average="macro"),
                "note": "ungated, uncalibrated diagnostic",
            }
        pred, abstained = decisions(probabilities, threshold)
        for i in range(len(y)):
            if pred[i] != y[i] or abstained[i] or split == "adversarial":
                difficulties.append(
                    {
                        "split": split,
                        **rows[split][i],
                        **annotations[split][i],
                        "prediction": CLASSES[pred[i]],
                        "probabilities": dict(
                            zip(CLASSES, probabilities[i].tolist(), strict=True)
                        ),
                        "abstained": bool(abstained[i]),
                    }
                )
        results["sets"][split] = scores
        print(
            split, scores["accuracy"], scores["classification"]["macro avg"], flush=True
        )
    private = root / "evaluation-private"
    (private / "results.json").write_text(
        json.dumps(results, indent=2), encoding="utf-8"
    )
    (private / "difficult-cases.json").write_text(
        json.dumps(difficulties, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("FROZEN", artifact, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument(
        "--resume",
        action="store_true",
        help="Resume failed evaluation using unchanged frozen artifacts and corpus",
    )
    args = parser.parse_args()
    run(args.root, args.resume)
