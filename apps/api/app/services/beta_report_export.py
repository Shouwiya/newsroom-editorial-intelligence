"""Local beta XLSX adapter; the production report export contract is unchanged."""

from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
from pathlib import Path
from threading import Lock
from typing import Any

from fastapi import HTTPException

from app.services.beta_report_template import preserve_template

_EXPORT_LOCK = Lock()


def export_program_workbook(report: dict[str, Any]) -> bytes:
    if report.get("synthetic") is not True:
        raise ValueError("Only synthetic program reports may use the beta exporter")
    if any(len(c["clips"]) > 10 for s in report.get("slots", []) for c in s["columns"]):
        raise HTTPException(
            422, "The exact reference has ten chunk rows. Export would omit uploads."
        )
    if not _EXPORT_LOCK.acquire(blocking=False):
        raise HTTPException(429, "An Excel export is already running. Try again shortly.")
    try:
        node = shutil.which("node")
        if node is None:
            raise HTTPException(503, "Node.js is required for the local Excel exporter")
        script = Path(__file__).resolve().parents[4] / "scripts" / "export-program-report.mjs"
        with tempfile.TemporaryDirectory(prefix="newsroom-beta-export-") as directory:
            output = Path(directory) / "report.xlsx"
            try:
                subprocess.run(
                    [node, str(script), str(output)],
                    input=json.dumps(report),
                    text=True,
                    encoding="utf-8",
                    capture_output=True,
                    timeout=90,
                    check=True,
                )
                return preserve_template(output.read_bytes())
            except (subprocess.SubprocessError, OSError) as exc:
                raise HTTPException(
                    503, "Excel export failed. Check the local artifact runtime installation."
                ) from exc
    finally:
        _EXPORT_LOCK.release()
