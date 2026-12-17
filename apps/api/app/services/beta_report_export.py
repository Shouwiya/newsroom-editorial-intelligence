"""Local beta XLSX adapter; the production report export contract is unchanged."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from threading import Lock
from typing import Any

from fastapi import HTTPException

from app.services.beta_program_report import PROGRAMS
from app.services.beta_report_template import BLOCKS, preserve_template

_EXPORT_LOCK = Lock()


def _video_cell_links(
    report: dict[str, Any],
    sheet_layouts: dict[str, Any] | None = None,
) -> dict[int, dict[str, str]]:
    """Only real, included upload cells get real YouTube links. Never link totals."""
    if report.get("synthetic") is not False or report.get("research_only") is not True:
        return {}
    slots = report.get("slots", [])
    targets = [
        (1, next((s for s in slots if not s.get("custom") and s["label"] == label), None), block)
        for (label, _), block in zip(PROGRAMS, BLOCKS, strict=True)
    ]
    targets += [
        (i, slot, BLOCKS[0])
        for i, slot in enumerate((s for s in slots if s.get("custom")), start=3)
    ]
    links: dict[int, dict[str, str]] = {}
    for sheet, slot, (first, full, _, _) in targets:
        if not slot:
            continue
        if sheet_layouts:
            block = next(
                b for b in sheet_layouts[str(sheet)]["blocks"] if b["label"] == slot["label"]
            )
            first, full = block["first"], block["full"]
        for c, column in enumerate(slot["columns"]):
            candidates = [(first + i, row) for i, row in enumerate(column["clips"])]
            if len(column["full"]) == 1:
                candidates.append((full, column["full"][0]))
            for number, row in candidates:
                if not row.get("included") or row.get("views") is None:
                    continue
                identifier = row.get("id")
                if (
                    row.get("synthetic") is not False
                    or not isinstance(identifier, str)
                    or not re.fullmatch(r"[A-Za-z0-9_-]{11}", identifier)
                ):
                    raise HTTPException(
                        422, "A real source video ID is required for an Excel video link"
                    )
                links.setdefault(sheet, {})[f"{chr(66 + c)}{number}"] = identifier
    return links


def export_program_workbook(report: dict[str, Any]) -> bytes:
    if report.get("synthetic") is not True:
        raise ValueError("Only synthetic program reports may use the beta exporter")
    return _export_workbook(report)


def export_research_workbook(report: dict[str, Any]) -> bytes:
    if report.get("synthetic") is not False or report.get("research_only") is not True:
        raise ValueError("Only explicitly marked real-data research proposals are accepted")
    return _export_workbook(report)


def _export_workbook(report: dict[str, Any]) -> bytes:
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
                sheet_layouts = json.loads(Path(f"{output}.layout.json").read_text())
                video_links = _video_cell_links(report, sheet_layouts)
                return preserve_template(
                    output.read_bytes(),
                    research=report.get("research_only") is True,
                    video_links=video_links,
                    sheet_layouts=sheet_layouts,
                )
            except (subprocess.SubprocessError, OSError) as exc:
                raise HTTPException(
                    503, "Excel export failed. Check the local artifact runtime installation."
                ) from exc
    finally:
        _EXPORT_LOCK.release()
