"""Evaluation-only human report. Output contains labels: keep it out of deployment/Git."""

import argparse
import json
from pathlib import Path


def write(root: Path) -> Path:
    private = root / "evaluation-private"
    results = json.loads((private / "results.json").read_text(encoding="utf-8"))
    cases = json.loads((private / "difficult-cases.json").read_text(encoding="utf-8"))
    lines = [
        "# Frozen synthetic upload benchmark",
        "",
        "Synthetic-only results; not evidence of production accuracy. No test-driven retuning.",
        "",
    ]
    for name, scores in results["sets"].items():
        lines += [
            f"## {name}",
            "",
            (
                f"N={scores['n']}; accuracy={scores['accuracy']:.4f}; "
                f"macro F1={scores['classification']['macro avg']['f1-score']:.4f}; "
                f"coverage={scores['coverage']:.4f}; abstention={scores['abstention_rate']:.4f}; "
                f"accepted error={scores['accepted_error']:.4f}; clip→full={scores['clips_as_full']}."
            ),
            "",
            "| Class | Precision | Recall | F1 |",
            "|---|---:|---:|---:|",
        ]
        for label in ["clip", "full_program", "unknown", "macro avg"]:
            m = scores["classification"][label]
            lines += [
                f"| {label} | {m['precision']:.4f} | {m['recall']:.4f} | {m['f1-score']:.4f} |"
            ]
        lines += [
            "",
            "Confusion matrix (rows true, columns predicted; clip/full/unknown):",
            "```json",
            json.dumps(scores["confusion_matrix"]),
            "```",
            "",
            f"ECE={scores['ece']:.4f}; Brier={scores['brier']:.4f}; log loss={scores['log_loss']:.4f}.",
            "",
            "Confidence quantiles [min, p10, p50, p90, max] by actual class:",
            "```json",
            json.dumps(scores["confidence_quantiles"], indent=2),
            "```",
            "",
            "All channels and configured program families are unseen relative to training.",
            "",
        ]
        for lang, m in scores["languages"].items():
            lines += [
                (
                    f"- {lang}: n={m['n']}, accuracy={m.get('accuracy', 0):.4f}, "
                    f"macro F1={m.get('classification', {}).get('macro avg', {}).get('f1-score', 0):.4f}"
                )
            ]
        lines += [
            "",
            "Rules-only and uncalibrated ablation diagnostics:",
            "```json",
            json.dumps({k: scores[k] for k in ["rules_only", "ablations"]}, indent=2),
            "```",
            "",
        ]
    lines += [
        "## At least 20 difficult cases",
        "",
        "Selection is for error inspection, never for training or threshold tuning.",
        "",
    ]
    categories = {
        "False clip": lambda c: c["prediction"] == "clip" and c["truth"] != "clip",
        "False full program": lambda c: (
            c["prediction"] == "full_program" and c["truth"] != "full_program"
        ),
        "Incorrect unknown": lambda c: (
            c["prediction"] == "unknown" and c["truth"] != "unknown"
        ),
        "Correct rejection by abstention": lambda c: (
            c["abstained"] and c["truth"] == "unknown"
        ),
        "Incorrect abstention": lambda c: c["abstained"] and c["truth"] != "unknown",
    }
    selected = []
    seen = set()
    for category, predicate in categories.items():
        matching = [c for c in cases if predicate(c) and c["id"] not in seen][:4]
        if not matching:
            lines += [f"No observed case for **{category}**; do not fabricate one.", ""]
        for c in matching:
            selected.append((category, c))
            seen.add(c["id"])
    for c in cases:
        if len(selected) >= 20:
            break
        if c["id"] not in seen:
            selected.append(("Additional difficult/adversarial case", c))
            seen.add(c["id"])
    for i, (category, c) in enumerate(selected, 1):
        m = c["metadata"]
        lines += [
            f"### {i}. {category}",
            "",
            m["title"],
            "",
            f"Split: {c['split']}; duration: {m['duration_seconds']} seconds; publication: {m['published_at']}.",
            f"Channel: {m['channel']}; playlist: {m['playlist']}.",
            f"Program context: {json.dumps(m['programs'], ensure_ascii=False)}",
            "",
            f"Evaluation truth: **{c['truth']}**; prediction: **{c['prediction']}**; abstained: **{c['abstained']}**.",
            f"Probabilities: {json.dumps(c['probabilities'])}",
            "",
            c["reason"],
            "",
        ]
    target = private / "report.md"
    target.write_text("\n".join(lines), encoding="utf-8")
    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    print(write(parser.parse_args().root))
