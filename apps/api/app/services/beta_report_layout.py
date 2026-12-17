"""Apply the shared JS row plan to native features unsupported by Artifact Tool.

No layout is independently resolved here. The browser/exporter resolver supplies
the exact row sources, block addresses and chart geometry. No source file is edited.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

REFERENCE = json.loads(
    (Path(__file__).resolve().parents[4] / "apps/web/src/lib/sm-analytics-layout.json").read_text()
)


def remap_refs(text: str, plan: dict[str, Any]) -> str:
    mapping = plan["rowMap"]
    return re.sub(
        r"(\$?[A-Z]{1,3}\$?)(\d+)",
        lambda m: f"{m[1]}{mapping.get(str(int(m[2])), int(m[2]))}",
        text,
    )


def expand_sheet(source: str, plan: dict[str, Any]) -> str:
    if not plan["inserts"]:
        return source
    row_matches = {
        int(m[1]): m[0]
        for m in re.finditer(r'<row\b[^>]*\br="(\d+)"[^>]*?(?:/>|>.*?</row>)', source, re.S)
    }
    rows = []
    for number, original in enumerate(plan["rowSources"], start=1):
        row = row_matches[original]
        row = re.sub(r'(<row\b[^>]*\br=")\d+', rf"\g<1>{number}", row, count=1)
        row = re.sub(r'(<c\b[^>]*\br="[A-Z]+)\d+', rf"\g<1>{number}", row)

        def formula(match: re.Match[str]) -> str:
            return match[1] + remap_refs(match[2], plan) + match[3]

        row = re.sub(r"(<f\b[^>]*>)(.*?)(</f>)", formula, row)
        rows.append(row)
    source = re.sub(
        r"(<sheetData\b[^>]*>).*?(</sheetData>)",
        lambda m: m[1] + "".join(rows) + m[2],
        source,
        flags=re.S,
    )
    # Merges, dimension, selection, validations and existing cell links.
    source = re.sub(
        r'\b(ref|sqref|activeCell|topLeftCell)="([^"]*)"',
        lambda m: f'{m[1]}="{remap_refs(m[2], plan)}"',
        source,
    )
    source = re.sub(
        r"<pageSetup\b[^>]*/>",
        lambda m: (
            re.sub(r'\s+(?:fitToWidth|fitToHeight|orientation|scale)="[^"]*"', "", m[0])[:-2]
            + ' orientation="landscape" fitToWidth="1" fitToHeight="0"/>'
        ),
        source,
    )
    if "<sheetPr" in source:
        source = re.sub(r"<pageSetUpPr\b[^>]*/>", '<pageSetUpPr fitToPage="1"/>', source)
    else:
        source = source.replace(
            "<dimension", '<sheetPr><pageSetUpPr fitToPage="1"/></sheetPr><dimension', 1
        )
    return source


def expand_drawing(source: str, plan: dict[str, Any]) -> str:
    """Move charts vertically while retaining their original pixel extents."""
    if not plan["inserts"]:
        return source
    heights = [round(height * 9525) for height in plan["rows"]]
    index = 0

    def anchor(match: re.Match[str]) -> str:
        nonlocal index
        chart = plan["charts"][index]
        index += 1
        fragment = match[0]
        for marker, target in [("from", chart["top"]), ("to", chart["top"] + chart["height"])]:
            remaining = round(target * 9525)
            row = 0
            while row < len(heights) - 1 and remaining >= heights[row]:
                remaining -= heights[row]
                row += 1

            def update(m: re.Match[str], row: int = row, offset: int = remaining) -> str:
                value = re.sub(r"(<xdr:row>)\d+", rf"\g<1>{row}", m[0])
                return re.sub(r"(<xdr:rowOff>)\d+", rf"\g<1>{offset}", value)

            fragment = re.sub(rf"<xdr:{marker}>.*?</xdr:{marker}>", update, fragment, flags=re.S)
        return fragment

    return re.sub(r"<xdr:twoCellAnchor\b[^>]*>.*?</xdr:twoCellAnchor>", anchor, source, flags=re.S)


def default_plans() -> dict[str, dict[str, Any]]:
    """Compatibility for callers with an unexpanded calculated template."""
    return {"1": {"blocks": REFERENCE["blocks"], "inserts": []}}
