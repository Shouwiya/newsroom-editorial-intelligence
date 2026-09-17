"""Copy only frozen model and allowlisted metadata into a marked synthetic beta."""

import argparse
import json
import shutil
from pathlib import Path

from app.upload_ml.features import Metadata


def deploy(source: Path, beta: Path) -> None:
    if not (beta / "BETA_ONLY").is_file():
        raise ValueError("Not a prepared synthetic beta")
    target = beta / "ml"
    target.mkdir(exist_ok=True)
    rows = json.loads((source / "metadata" / "test.json").read_text(encoding="utf-8"))
    clean = [
        {
            "id": r["id"],
            "metadata": Metadata.model_validate(r["metadata"]).model_dump(mode="json"),
        }
        for r in rows
    ]
    (target / "metadata.json").write_text(
        json.dumps(clean, ensure_ascii=False), encoding="utf-8"
    )
    (target / "artifact").mkdir(exist_ok=True)
    for filename in ["manifest.json", "model.joblib"]:
        shutil.copyfile(source / "artifact" / filename, target / "artifact" / filename)
    print(f"Deployed {len(clean)} sanitized records; no labels copied to {target}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("beta", type=Path)
    args = parser.parse_args()
    deploy(args.source, args.beta)
