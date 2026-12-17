import io
from xml.etree import ElementTree as E
from zipfile import ZipFile

import pytest

from app.services.beta_report_template import (
    ROOT,
    S,
    _add_video_hyperlinks,
    _cells,
    preserve_template,
)

R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
pytestmark = pytest.mark.skipif(
    not (ROOT / "reference/SM Analytics.xlsx").exists(), reason="Local Excel reference required"
)


def calculated():
    buffer = io.BytesIO()
    with ZipFile(buffer, "w") as archive:
        archive.writestr(
            "xl/workbook.xml",
            f'<workbook xmlns="{S[1:-1]}"><sheets><sheet name="M - Th"/>'
            '<sheet name="Upload evidence"/><sheet name="Slot 9.30AM"/></sheets></workbook>',
        )
        for number in [1, 3]:
            archive.writestr(
                f"xl/worksheets/sheet{number}.xml",
                f'''<worksheet xmlns="{S[1:-1]}"><sheetData>
              <row r="2"><c r="B2"><f>'Upload evidence'!H5</f><v>0</v></c></row>
              <row r="12"><c r="B12"><f>'Upload evidence'!H6</f><v>10</v></c></row>
              <row r="13"><c r="B13"><f>SUM(B2:B12)</f><v>10</v></c></row>
              </sheetData></worksheet>''',
            )
        archive.writestr(
            "xl/worksheets/sheet2.xml",
            f'<worksheet xmlns="{S[1:-1]}"><sheetData>'
            '<row r="5"><c r="H5"><v>0</v></c></row>'
            '<row r="6"><c r="H6"><v>10</v></c></row></sheetData></worksheet>',
        )
    return buffer.getvalue()


def test_native_links_are_blue_clickable_numeric_and_preserve_reference_and_custom_sheets():
    source = calculated()
    plain = preserve_template(source)
    links = {
        1: {"B2": "abcdefghij0", "B12": "abcdefghij1"},
        3: {"B2": "abcdefghij2", "B12": "abcdefghij3"},
    }
    linked = preserve_template(source, video_links=links)
    with ZipFile(io.BytesIO(plain)) as before, ZipFile(io.BytesIO(linked)) as after:
        old_styles = E.fromstring(before.read("xl/styles.xml"))
        styles = E.fromstring(after.read("xl/styles.xml"))
        for tag in ["fonts", "cellXfs", "fills", "borders", "numFmts"]:
            original = list(old_styles.find(S + tag))
            assert [E.tostring(n) for n in original] == [
                E.tostring(n) for n in list(styles.find(S + tag))[: len(original)]
            ]
        fonts, formats = list(styles.find(S + "fonts")), list(styles.find(S + "cellXfs"))
        for number, expected in links.items():
            name = f"xl/worksheets/sheet{number}.xml"
            old_sheet, sheet = E.fromstring(before.read(name)), E.fromstring(after.read(name))
            assert _cells(before, name) == _cells(
                after, name
            )  # Includes cached 0 and numeric formulas.
            for tag in [
                "cols",
                "mergeCells",
                "sheetFormatPr",
                "pageSetup",
                "pageMargins",
                "drawing",
            ]:
                assert E.tostring(old_sheet.find(S + tag)) == E.tostring(sheet.find(S + tag))
            assert [r.attrib for r in old_sheet.iter(S + "row")] == [
                r.attrib for r in sheet.iter(S + "row")
            ]
            relationships = {
                r.attrib["Id"]: r.attrib
                for r in E.fromstring(after.read(f"xl/worksheets/_rels/sheet{number}.xml.rels"))
            }
            assert "rId1" in relationships  # Original drawing remains reachable.
            actual = list(sheet.find(S + "hyperlinks"))
            assert {h.get("ref") for h in actual} == set(expected)
            for link in actual:
                rel = relationships[link.get(R + "id")]
                assert (
                    rel["Target"] == f"https://www.youtube.com/watch?v={expected[link.get('ref')]}"
                )
                assert rel["TargetMode"] == "External" and rel["Type"].endswith("/hyperlink")
            cells = {c.get("r"): c for c in sheet.iter(S + "c")}
            old_cells = {c.get("r"): c for c in old_sheet.iter(S + "c")}
            for address in expected:
                new_format = formats[int(cells[address].get("s"))]
                old_format = old_styles.find(S + "cellXfs")[int(old_cells[address].get("s", "0"))]
                font = fonts[int(new_format.get("fontId"))]
                assert font.find(S + "color").get("rgb") == "FF0563C1"
                assert font.find(S + "u").get("val") == "single"
                assert {
                    k: v for k, v in new_format.attrib.items() if k not in {"fontId", "applyFont"}
                } == {
                    k: v for k, v in old_format.attrib.items() if k not in {"fontId", "applyFont"}
                }
            assert cells["B13"].attrib == old_cells["B13"].attrib
        for name in before.namelist():
            if name.startswith(("xl/drawings/", "xl/charts/", "xl/theme/", "xl/printerSettings/")):
                assert before.read(name) == after.read(name)


def test_hyperlinks_preserve_unrelated_existing_links_and_avoid_relationship_id_collisions():
    with ZipFile(io.BytesIO(preserve_template(calculated()))) as archive:
        parts = {n: archive.read(n) for n in archive.namelist()}
    sheet = parts["xl/worksheets/sheet1.xml"].decode()
    sheet = sheet.replace(
        "<pageMargins",
        '<hyperlinks><hyperlink ref="I1" r:id="rIdVideo1"/></hyperlinks><pageMargins',
        1,
    )
    parts["xl/worksheets/sheet1.xml"] = sheet.encode()
    relpath = "xl/worksheets/_rels/sheet1.xml.rels"
    parts[relpath] = parts[relpath].replace(
        b"</Relationships>",
        b'<Relationship Id="rIdVideo1" Type="http://schemas.openxmlformats.org/'
        b'officeDocument/2006/relationships/hyperlink" Target="https://example.test/" '
        b'TargetMode="External"/></Relationships>',
    )
    _add_video_hyperlinks(parts, {1: {"B2": "abcdefghij0"}})
    links = E.fromstring(parts["xl/worksheets/sheet1.xml"]).find(S + "hyperlinks")
    assert {h.get("ref") for h in links} == {"I1", "B2"}
    rels = list(E.fromstring(parts[relpath]))
    assert len({r.get("Id") for r in rels}) == len(rels)
    assert any(r.get("Target") == "https://example.test/" for r in rels)


@pytest.mark.parametrize(
    "address,identifier",
    [
        ("B13", "abcdefghij0"),
        ("A2", "abcdefghij0"),
        ("C2", "abcdefghij0"),
        ("B2", "https://bad.test/"),
    ],
)
def test_invalid_totals_blank_cells_and_untrusted_links_fail_closed(address, identifier):
    with ZipFile(io.BytesIO(preserve_template(calculated()))) as archive:
        parts = {n: archive.read(n) for n in archive.namelist()}
    with pytest.raises(ValueError):
        _add_video_hyperlinks(parts, {1: {address: identifier}})
