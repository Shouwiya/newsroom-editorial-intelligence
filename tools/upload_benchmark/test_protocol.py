from datetime import timedelta

import numpy as np
import pytest
from app.upload_ml.features import Metadata

from tools.upload_benchmark.adversarial import generate_adversarial
from tools.upload_benchmark.corpus import generate
from tools.upload_benchmark.run import decisions, leakage_check, metrics


def test_independent_corpora_and_group_boundaries():
    datasets = {s: generate(s, 120) for s in ["train", "validation", "test"]}
    datasets["adversarial"] = generate_adversarial()
    rows = {
        s: [Metadata.model_validate(r["metadata"]) for r in pair[0]]
        for s, pair in datasets.items()
    }
    labels = {s: pair[1] for s, pair in datasets.items()}
    leakage_check(rows, labels)
    for split, (_, annotations) in datasets.items():
        assert len(rows[split]) == len(annotations)
        assert all(set(a) & {"truth", "group", "style"} for a in annotations)
        assert all(
            not (set(r.model_dump()) & {"truth", "group", "style"}) for r in rows[split]
        )
    # Deliberate cross-split copy is rejected, not silently filtered out.
    rows["test"].append(rows["train"][0])
    with pytest.raises(ValueError, match="leakage"):
        leakage_check(rows, labels)


def test_no_all_unknown_accuracy_shortcut():
    probabilities = np.array([[0.45, 0.35, 0.2], [0.3, 0.5, 0.2], [0.2, 0.2, 0.6]])
    predictions, abstained = decisions(probabilities, 0.8)
    assert predictions.tolist() == [2, 2, 2]
    assert abstained.tolist() == [True, True, False]
    report = metrics(np.array([0, 1, 2]), probabilities, 0.8)
    assert report["coverage"] == 0
    assert report["accepted_accuracy"] is None
    assert report["abstention_rate"] == pytest.approx(2 / 3)
    assert report["accuracy"] == pytest.approx(1 / 3)
    assert report["brier"] > 0


def test_duplicate_reposts_remain_in_episode_group():
    rows, labels = generate("train", 600)
    duplicates = 0
    for i in range(5, len(rows), 6):
        here = Metadata.model_validate(rows[i]["metadata"])
        previous = Metadata.model_validate(rows[i - 1]["metadata"])
        if (
            here.title == previous.title
            and here.published_at == previous.published_at + timedelta(minutes=31)
        ):
            duplicates += 1
            assert labels[i]["group"] == labels[i - 1]["group"]
            assert labels[i]["truth"] == labels[i - 1]["truth"]
    assert duplicates > 0
