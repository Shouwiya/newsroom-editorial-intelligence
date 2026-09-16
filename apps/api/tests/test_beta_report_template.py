import io
import re
from xml.etree import ElementTree as E
from zipfile import ZipFile

import pytest

from app.services.beta_report_template import ROOT, S, _cells, preserve_template


@pytest.mark.skipif(
    not (ROOT / "reference/SM Analytics.xlsx").exists(),
    reason="Local supplied Excel reference required",
)
@pytest.mark.parametrize("custom", [False, True])
def test_native_template_dimensions_styles_and_charts_are_preserved(custom):
    buffer = io.BytesIO()
    extra_sheet = '<sheet name="Slot 9.30AM"/>' if custom else ""
    with ZipFile(buffer, "w") as calculated:
        calculated.writestr(
            "xl/workbook.xml",
            f'<workbook xmlns="{S[1:-1]}"><sheets><sheet name="M - Th"/>'
            f'<sheet name="Upload evidence"/>{extra_sheet}</sheets></workbook>',
        )
        if custom:
            calculated.writestr(
                "xl/worksheets/sheet3.xml",
                f'''<worksheet xmlns="{S[1:-1]}"><sheetData>
              <row r="1"><c r="A1" t="inlineStr"><is><t>9:30AM</t></is></c>
              <c r="B1" t="inlineStr"><is><t>GNN Morning</t></is></c></row>
              <row r="2"><c r="B2"><v>321</v></c></row>
              <row r="13"><c r="B13"><f>SUM(B2:B12)</f><v>321</v></c></row>
              </sheetData></worksheet>''',
            )
        calculated.writestr(
            "xl/worksheets/sheet1.xml",
            f'''<worksheet xmlns="{S[1:-1]}">
          <sheetData><row r="1"><c r="I1" t="inlineStr"><is><t>SYNTHETIC</t></is></c></row>
          <row r="2"><c r="B2"><v>123</v></c></row>
          <row r="13"><c r="B13"><f>SUM(B2:B12)</f><v>123</v></c></row>
          </sheetData></worksheet>''',
        )
        calculated.writestr(
            "xl/worksheets/sheet2.xml",
            f'''<worksheet xmlns="{S[1:-1]}">
          <sheetData><row r="5"><c r="H5"><v>123</v></c></row></sheetData></worksheet>''',
        )
    result = preserve_template(buffer.getvalue())
    if custom:
        with ZipFile(io.BytesIO(result)) as exported:
            extra = E.fromstring(exported.read("xl/worksheets/sheet3.xml"))
            assert max(int(row.attrib["r"]) for row in extra.iter(S + "row")) == 18
            assert _cells(exported, "xl/worksheets/sheet3.xml")["B2"][1] == "321"
            assert _cells(exported, "xl/worksheets/sheet3.xml").get("C2", (None, None))[1] is None
            assert b"Slot 9.30AM" in exported.read("xl/charts/chart4.xml")
            assert b"321" in exported.read("xl/charts/chart4.xml")
            assert exported.read("xl/drawings/drawing3.xml").count(b"<xdr:twoCellAnchor>") == 1
            relationships = exported.read("xl/charts/_rels/chart4.xml.rels")
            assert b"style4.xml" in relationships and b"colors4.xml" in relationships
            assert b"style1.xml" not in relationships
            assert exported.read("xl/charts/style4.xml") == exported.read("xl/charts/style1.xml")
            assert exported.read("xl/charts/colors4.xml") == exported.read("xl/charts/colors1.xml")
    with (
        ZipFile(ROOT / "reference/SM Analytics.xlsx") as reference,
        ZipFile(io.BytesIO(result)) as output,
    ):
        before = E.fromstring(reference.read("xl/worksheets/sheet1.xml"))
        after = E.fromstring(output.read("xl/worksheets/sheet1.xml"))
        for tag in [
            "cols",
            "mergeCells",
            "sheetFormatPr",
            "sheetViews",
            "pageSetup",
            "pageMargins",
            "printOptions",
        ]:
            assert E.tostring(before.find(S + tag)) == E.tostring(after.find(S + tag))
        assert [r.attrib for r in before.find(S + "sheetData")] == [
            r.attrib for r in after.find(S + "sheetData")
        ]
        old_styles = {c.get("r"): c.get("s", "0") for c in before.iter(S + "c")}
        new_styles = {c.get("r"): c.get("s", "0") for c in after.iter(S + "c")}
        assert all(new_styles[a] == style for a, style in old_styles.items())
        for tag in ["fonts", "fills", "borders", "cellXfs", "numFmts"]:
            old = E.fromstring(reference.read("xl/styles.xml")).find(S + tag)
            new = E.fromstring(output.read("xl/styles.xml")).find(S + tag)
            assert [E.tostring(n) for n in old] == [E.tostring(n) for n in list(new)[: len(old)]]
        for name in reference.namelist():
            if name.startswith(("xl/drawings/", "xl/theme/", "xl/printerSettings/")):
                assert reference.read(name) == output.read(name)
        for i in range(1, 4):
            name = f"xl/charts/chart{i}.xml"

            def strip(b):
                return re.sub(
                    rb"<c:(?:strCache|numCache)>.*?</c:(?:strCache|numCache)>", b"", b, flags=re.S
                )

            assert strip(reference.read(name)) == strip(output.read(name))
        cells = _cells(output, "xl/worksheets/sheet1.xml")
        assert cells["B2"][1] == "123"
        assert cells["B13"][2] == "SUM(B2:B12)"
        assert cells["C2"][1] is None  # Original historical 5900 must not survive.
        assert cells["I1"][1] == "SYNTHETIC"
        assert output.read("xl/workbook.xml").count(b"'M - Th'!$I$1:$X$36") == 1
