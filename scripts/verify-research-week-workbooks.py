"""Read-only native XLSX package checks for all seven research daily exports."""

from __future__ import annotations

import argparse
import io
import json
import re
from datetime import date
from pathlib import Path
from xml.etree import ElementTree as E
from zipfile import ZipFile

from app.services.beta_classifier_review import load_results
from app.services.beta_report_template import S, _cells
from app.services.research_daily_report import available_days, daily_report

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--archive",
        type=Path,
        default=ROOT
        / "outputs/research-week-20261029/research-daily-program-reports.zip",
    )
    parser.add_argument(
        "--basis", choices=("episode", "publication"), default="episode"
    )
    args = parser.parse_args()
    report = load_results(ROOT / "data/private-classifier-demo")
    days = available_days(report)
    verified = []
    with (
        ZipFile(ROOT / "reference/SM Analytics.xlsx") as reference,
        ZipFile(args.archive) as week,
    ):
        source = E.fromstring(reference.read("xl/worksheets/sheet1.xml"))
        prefix = (
            "research-published-uploads"
            if args.basis == "publication"
            else "research-program-report"
        )
        expected = [f"{prefix}-{day}.xlsx" for day in days]
        assert sorted(week.namelist()) == sorted(expected)
        for day, name in zip(days, expected, strict=True):
            target = daily_report(report, date.fromisoformat(day), basis=args.basis)
            with ZipFile(io.BytesIO(week.read(name))) as workbook:
                sheet = E.fromstring(workbook.read("xl/worksheets/sheet1.xml"))
                assert E.tostring(source.find(S + "cols")) == E.tostring(
                    sheet.find(S + "cols")
                )
                extra = [
                    max(0, max(len(c["clips"]) for c in slot["columns"]) - 10)
                    for slot in target["slots"]
                ]
                inserts = list(zip([12, 32, 50], extra, strict=True))

                def mapped(row):
                    return row + sum(
                        count for before, count in inserts if before <= row
                    )

                source_rows = {int(r.get("r")): r for r in source.iter(S + "row")}
                expected_rows = []
                for row in range(1, 55):
                    for before, count in inserts:
                        if row == before:
                            expected_rows.extend(
                                [source_rows[row - 1].get("ht")] * count
                            )
                    expected_rows.append(source_rows[row].get("ht"))
                assert [r.get("ht") for r in sheet.iter(S + "row")] == expected_rows
                expected_merges = {
                    re.sub(
                        r"([A-Z]+)(\d+)",
                        lambda m: f"{m[1]}{mapped(int(m[2]))}",
                        r.get("ref"),
                    )
                    for r in source.find(S + "mergeCells")
                }
                assert {
                    r.get("ref") for r in sheet.find(S + "mergeCells")
                } == expected_merges
                names = [
                    r.get("name")
                    for r in E.fromstring(workbook.read("xl/workbook.xml")).iter(
                        S + "sheet"
                    )
                ]
                assert names == ["M - Th", "Upload evidence"]
                assert (
                    sum(
                        n.startswith("xl/charts/chart") and n.endswith(".xml")
                        for n in workbook.namelist()
                    )
                    == 3
                )
                values = _cells(workbook, "xl/worksheets/sheet1.xml")
                assert (
                    "RESEARCH PREDICTIONS" in values["I1"][1] and day in values["I1"][1]
                )
                assert "SYNTHETIC" not in values["I1"][1]
                if args.basis == "publication":
                    assert "UPLOAD DATE (PKT)" in values["I1"][1]
                evidence = _cells(workbook, "xl/worksheets/sheet2.xml")
                assert "Real YouTube API metadata" in evidence["A1"][1]
                evidence_sheet = E.fromstring(workbook.read("xl/worksheets/sheet2.xml"))
                styles = E.fromstring(workbook.read("xl/styles.xml"))
                formats = list(styles.find(S + "cellXfs"))
                for cell in evidence_sheet.iter(S + "c"):
                    xf = formats[int(cell.get("s"))]
                    assert xf.find(S + "alignment").get("wrapText") == "1"
                    if cell.get("r")[:1] in {"F", "I"} and int(cell.get("r")[1:]) >= 5:
                        assert xf.get("numFmtId") == "22"
                        assert cell.get("t", "n") == "n"
                for slot, first, full, total in zip(
                    target["slots"],
                    [2, 22, 40],
                    [12, 32, 50],
                    [13, 33, 51],
                    strict=True,
                ):
                    first, full, total = (mapped(row) for row in (first, full, total))
                    for column, col in zip(slot["columns"], "BCDEF", strict=True):
                        checks = [
                            (f"{col}{first + i}", r["views"])
                            for i, r in enumerate(column["clips"])
                        ]
                        checks.extend(
                            [
                                (f"{col}{full}", column["full_views"]),
                                (f"{col}{total}", column["total_views"]),
                            ]
                        )
                        for address, expected_value in checks:
                            value = values.get(address, ("n", None, None))[1]
                            assert (
                                value in {None, ""}
                                if expected_value is None
                                else float(value) == expected_value
                            )
                verified.append(
                    {
                        "day": day,
                        "sheets": names,
                        "native_dimensions": True,
                        "native_charts": 3,
                    }
                )
    print(json.dumps({"verified": verified, "reference_file_modified": False}))


if __name__ == "__main__":
    main()
