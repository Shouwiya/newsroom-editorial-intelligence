"""Read-only verification of the downloaded daily/weekly XLSX hyperlink metadata."""

from __future__ import annotations

import io
import json
from datetime import date
from pathlib import Path
from xml.etree import ElementTree as E
from zipfile import ZipFile

from app.services.beta_classifier_review import load_results
from app.services.beta_report_template import S, _cells
from app.services.research_daily_report import available_days, daily_report

ROOT = Path(__file__).resolve().parents[1]
DIRECTORY = ROOT / "outputs/report-video-links-20261029"
REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"


def verify(content: bytes, report: dict) -> int:
    expected = {}
    for slot, first, full in zip(
        report["slots"], [2, 22, 40], [12, 32, 50], strict=True
    ):
        for col, column in zip("BCDEF", slot["columns"], strict=True):
            for i, row in enumerate(column["clips"]):
                expected[f"{col}{first + i}"] = row
            if column["full"]:
                expected[f"{col}{full}"] = column["full"][0]
    with ZipFile(io.BytesIO(content)) as archive:
        sheet = E.fromstring(archive.read("xl/worksheets/sheet1.xml"))
        container = sheet.find(S + "hyperlinks")
        actual = (
            {link.get("ref"): link for link in container}
            if container is not None
            else {}
        )
        assert set(actual) == set(expected), (
            "No missing links or links on blank/total cells"
        )
        relations = {
            r.get("Id"): r
            for r in E.fromstring(archive.read("xl/worksheets/_rels/sheet1.xml.rels"))
        }
        cells = {c.get("r"): c for c in sheet.iter(S + "c")}
        styles = E.fromstring(archive.read("xl/styles.xml"))
        fonts, formats = (
            list(styles.find(S + "fonts")),
            list(styles.find(S + "cellXfs")),
        )
        for address, row in expected.items():
            rel = relations[actual[address].get(REL + "id")]
            assert rel.get("Target") == f"https://www.youtube.com/watch?v={row['id']}"
            assert rel.get("TargetMode") == "External"
            assert rel.get("Type").endswith("/hyperlink")
            cell = cells[address]
            assert (
                cell.get("t", "n") == "n"
                and float(cell.findtext(S + "v")) == row["views"]
            )
            assert cell.findtext(S + "f").startswith("'Upload evidence'!H")
            fmt = formats[int(cell.get("s"))]
            font = fonts[int(fmt.get("fontId"))]
            assert font.find(S + "color").get("rgb") == "FF0563C1"
            assert font.find(S + "u").get("val") == "single"
        order = [n.tag for n in sheet]
        if container is not None:
            for tag in ["printOptions", "pageMargins", "pageSetup", "drawing"]:
                if S + tag in order:
                    assert order.index(S + "hyperlinks") < order.index(S + tag)
    return len(expected)


def main() -> None:
    report = load_results(ROOT / "data/private-classifier-demo")
    sample = DIRECTORY / "research-program-report-2026-10-27.xlsx"
    count = verify(sample.read_bytes(), daily_report(report, date(2026, 10, 27)))
    with ZipFile(DIRECTORY / "before.xlsx") as before, ZipFile(sample) as after:
        assert _cells(before, "xl/worksheets/sheet1.xml") == _cells(
            after, "xl/worksheets/sheet1.xml"
        )
        assert _cells(before, "xl/worksheets/sheet2.xml") == _cells(
            after, "xl/worksheets/sheet2.xml"
        )
        old = E.fromstring(before.read("xl/worksheets/sheet1.xml"))
        new = E.fromstring(after.read("xl/worksheets/sheet1.xml"))
        for tag in [
            "cols",
            "mergeCells",
            "sheetFormatPr",
            "sheetViews",
            "pageSetup",
            "pageMargins",
        ]:
            assert E.tostring(old.find(S + tag)) == E.tostring(new.find(S + tag))
        assert [r.attrib for r in old.iter(S + "row")] == [
            r.attrib for r in new.iter(S + "row")
        ]
        for name in before.namelist():
            if name.startswith(
                ("xl/charts/", "xl/drawings/", "xl/theme/", "xl/printerSettings/")
            ):
                assert before.read(name) == after.read(name), name
    verified = []
    with ZipFile(DIRECTORY / "week.zip") as week:
        assert len(week.namelist()) == 7
        for day in available_days(report):
            target = daily_report(report, date.fromisoformat(day))
            links = verify(week.read(f"research-program-report-{day}.xlsx"), target)
            verified.append({"day": day, "links": links})
    print(
        json.dumps(
            {
                "daily_links": count,
                "weekly": verified,
                "numeric_formulas_totals_layout_and_charts": "unchanged",
            }
        )
    )


if __name__ == "__main__":
    main()
