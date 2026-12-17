"""Actual Artifact Tool/native-package round trips. No application database used."""

import io
from xml.etree import ElementTree as E
from zipfile import ZipFile

import pytest

from app.services.beta_report_export import export_research_workbook
from app.services.beta_report_template import ROOT, C, S, _cells

R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
D = "{http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing}"


def report_fixture(counts, *, custom=False):
    slots = []
    for s, (label, count) in enumerate(zip(["7PM", "8PM", "10PM", "9:30AM"], counts, strict=False)):

        def row(i, kind, s=s):
            return {
                "id": f"{s}{i:010d}",
                "synthetic": False,
                "included": True,
                "title": f"Test source {s}/{i}",
                "views": i,
                "classification": kind,
                "published_at": "2026-10-27T14:00:00Z",
                "observed_at": "2026-10-29T05:00:00Z",
                "duration_seconds": 300,
                "reason": "Unverified test fixture",
            }

        columns = []
        for c in range(5):
            clips = [row(i, "clip") for i in range(count)] if c == 4 else []
            full = [row(1000, "full_program")] if c == 4 else []
            views = sum(r["views"] for r in clips) if clips else None
            columns.append(
                {
                    "channel": f"Source {c}",
                    "program": "Example show",
                    "clips": clips,
                    "full": full,
                    "review": [],
                    "clip_views": views,
                    "full_views": 1000 if full else None,
                    "total_views": (views or 0) + 1000 if full else None,
                }
            )
        slots.append({"label": label, "columns": columns, "custom": custom and s == 3})
    return {"synthetic": False, "research_only": True, "report_date": "2026-10-27", "slots": slots}


def number(values, cell):
    return float(values[cell][1])


@pytest.mark.parametrize("count", [0, 10, 11, 25, 100])
def test_all_clips_export_once_with_formulas_links_charts_and_reference_dimensions(count):
    report = report_fixture([count, 0, 0])
    output = export_research_workbook(report)
    extra = max(0, count - 10)
    full, total, result = 12 + extra, 13 + extra, 18 + extra
    with (
        ZipFile(ROOT / "reference/SM Analytics.xlsx") as reference,
        ZipFile(io.BytesIO(output)) as book,
    ):
        values = _cells(book, "xl/worksheets/sheet1.xml")
        assert number(values, f"F{full}") == 1000
        assert number(values, f"F{total}") == 1000 + sum(range(count))
        assert number(values, f"V{result}") == count
        assert values[f"F{total}"][2] == f'IF(COUNT(F2:F{full})=0,"",SUM(F2:F{full}))'
        assert values[f"V{result}"][2] == f"COUNT(F2:F{full - 1})"
        assert values[f"B{full}"][1] in (None, "")  # Missing is not zero.
        for i in range(count):
            assert number(values, f"F{i + 2}") == i
            assert values[f"A{i + 2}"][1] == f"Chunk {i + 1}"
        sheet = E.fromstring(book.read("xl/worksheets/sheet1.xml"))
        source = E.fromstring(reference.read("xl/worksheets/sheet1.xml"))
        assert E.tostring(sheet.find(S + "cols")) == E.tostring(source.find(S + "cols"))
        rows = list(sheet.iter(S + "row"))
        assert len(rows) == 54 + extra
        assert len({r.get("r") for r in rows}) == len(rows)
        source_rows = {int(r.get("r")): r for r in source.iter(S + "row")}
        for index, row in enumerate(rows, start=1):
            original = index if index < 12 else 11 if index < full else index - extra
            assert {k: v for k, v in row.attrib.items() if k != "r"} == {
                k: v for k, v in source_rows[original].attrib.items() if k != "r"
            }
        rels = {
            r.get("Id"): r for r in E.fromstring(book.read("xl/worksheets/_rels/sheet1.xml.rels"))
        }
        links = {
            h.get("ref"): rels[h.get(R + "id")].get("Target") for h in sheet.find(S + "hyperlinks")
        }
        for i in range(count):
            assert links[f"F{i + 2}"] == f"https://www.youtube.com/watch?v=0{i:010d}"
        assert f"F{total}" not in links and len(links) == count + 3
        for chart, row in enumerate([total, 33 + extra, 51 + extra], start=1):
            xml = E.fromstring(book.read(f"xl/charts/chart{chart}.xml"))
            assert f"'M - Th'!$B${row}:$F${row}" in [f.text for f in xml.iter(C + "f")]
        if extra:
            setup = sheet.find(S + "pageSetup")
            assert setup.get("orientation") == "landscape"
            assert setup.get("fitToWidth") == "1" and setup.get("fitToHeight") == "0"
        else:
            for tag in ["mergeCells", "pageSetup", "pageMargins"]:
                assert E.tostring(sheet.find(S + tag)) == E.tostring(source.find(S + tag))
            assert reference.read("xl/drawings/drawing1.xml") == book.read(
                "xl/drawings/drawing1.xml"
            )


def test_multiple_overflow_blocks_and_custom_slot_keep_independent_layouts():
    output = export_research_workbook(report_fixture([11, 25, 100, 25], custom=True))
    with ZipFile(io.BytesIO(output)) as book:
        values = _cells(book, "xl/worksheets/sheet1.xml")
        for first, full, result, count in [(2, 13, 19, 11), (23, 48, 52, 25), (56, 156, 160, 100)]:
            assert number(values, f"F{full - 1}") == count - 1
            assert number(values, f"F{full}") == 1000
            assert number(values, f"V{result}") == count
            assert values[f"V{result}"][2] == f"COUNT(F{first}:F{full - 1})"
        custom = _cells(book, "xl/worksheets/sheet3.xml")
        assert custom["A26"][1] == "Chunk 25"
        assert number(custom, "F27") == 1000
        assert number(custom, "F28") == 1300
        assert number(custom, "V33") == 25
        assert "Slot 9.30AM" in book.read("xl/charts/chart4.xml").decode()
        assert "'Slot 9.30AM'!$B$28:$F$28" in book.read("xl/charts/chart4.xml").decode()
        assert "'Slot 9.30AM'!$A$1:$X$33" in book.read("xl/workbook.xml").decode()
        assert len(list(E.fromstring(book.read("xl/worksheets/sheet3.xml")).iter(S + "row"))) == 33
