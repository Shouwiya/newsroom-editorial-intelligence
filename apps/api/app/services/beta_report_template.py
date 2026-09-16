"""Preserve native template features Artifact Tool cannot faithfully round-trip.

Artifact Tool owns calculated cell content. This adapter transplants only that content
into the source package, retaining original dimensions, styles, print settings, charts,
and drawing anchors. It never modifies the reference file.
"""

from __future__ import annotations

import io
import re
from pathlib import Path
from xml.etree import ElementTree as E
from xml.sax.saxutils import escape
from zipfile import ZIP_DEFLATED, ZipFile

S = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
C = "{http://schemas.openxmlformats.org/drawingml/2006/chart}"
ROOT = Path(__file__).resolve().parents[4]
BLOCKS = [(2, 12, 13, 18), (22, 32, 33, 36), (40, 50, 51, 54)]


def _match(pattern: str, value: str) -> re.Match[str]:
    found = re.search(pattern, value, re.S)
    if found is None:
        raise ValueError(f"Unexpected template structure: {pattern}")
    return found


def _cells(archive: ZipFile, name: str) -> dict[str, tuple[str, str | None, str | None]]:
    strings = []
    if "xl/sharedStrings.xml" in archive.namelist():
        strings = [
            "".join(n.itertext()) for n in E.fromstring(archive.read("xl/sharedStrings.xml"))
        ]
    values = {}
    for cell in E.fromstring(archive.read(name)).iter(S + "c"):
        kind = cell.get("t", "n")
        value = cell.findtext(S + "v")
        if kind == "s":
            assert value is not None
            value, kind = strings[int(value)], "inlineStr"
        elif kind == "inlineStr":
            inline = cell.find(S + "is")
            assert inline is not None
            value = "".join(inline.itertext())
        values[cell.attrib["r"]] = (kind, value, cell.findtext(S + "f"))
    return values


def _content(kind: str, value: str | None, formula: str | None) -> str:
    if formula is not None:
        return f"<f>{escape(formula)}</f><v>{escape(value or '')}</v>"
    if value is None:
        return ""
    if kind == "inlineStr":
        return f'<is><t xml:space="preserve">{escape(value)}</t></is>'
    return f"<v>{escape(value)}</v>"


def preserve_template(calculated: bytes) -> bytes:
    with (
        ZipFile(ROOT / "reference/SM Analytics.xlsx") as template,
        ZipFile(io.BytesIO(calculated)) as generated,
    ):
        parts = {name: template.read(name) for name in template.namelist()}
        values = _cells(generated, "xl/worksheets/sheet1.xml")
        changed = {"I1"}
        for first, _full, total, result in BLOCKS:
            changed.update(f"{col}{row}" for col in "BCDEF" for row in range(first, total + 1))
            changed.update(f"{chr(col)}{result}" for col in range(ord("J"), ord("X") + 1))
        source = parts["xl/worksheets/sheet1.xml"].decode()
        for address in sorted(changed, key=lambda a: (int(_match(r"\d+", a)[0]), a)):
            kind, value, formula = values.get(address, ("n", None, None))
            pattern = rf'<c\b(?=[^>]*\br="{address}")[^>]*?(?:/>|>.*?</c>)'
            existing = re.search(pattern, source, re.S)
            attrs = (
                existing[0].split(">")[0].removeprefix("<c").rstrip("/")
                if existing
                else f' r="{address}"'
            )
            attrs = re.sub(r'\s+t="[^"]*"', "", attrs)
            if kind != "n":
                attrs += f' t="{kind}"'
            replacement = f"<c{attrs}>{_content(kind, value, formula)}</c>"
            if existing:
                source = source[: existing.start()] + replacement + source[existing.end() :]
            else:
                row = int(_match(r"\d+", address)[0])
                row_match = _match(rf'<row\b(?=[^>]*\br="{row}")[^>]*>.*?</row>', source)

                # Insert in column order; all requested rows already exist in the template.
                def col_num(a: str) -> int:
                    result = 0
                    for char in _match(r"[A-Z]+", a)[0]:
                        result = result * 26 + ord(char) - 64
                    return result

                insert_at = row_match.end() - len("</row>")
                for cell in re.finditer(r'<c\b[^>]*\br="([A-Z]+\d+)"', row_match[0]):
                    if col_num(cell[1]) > col_num(address):
                        insert_at = row_match.start() + cell.start()
                        break
                source = source[:insert_at] + replacement + source[insert_at:]
        parts["xl/worksheets/sheet1.xml"] = source.encode()

        # Keep each native chart's styling, references and anchoring; refresh only data caches.
        for index in range(1, 4):
            name = f"xl/charts/chart{index}.xml"
            chart = parts[name].decode()

            def refresh(match: re.Match[str]) -> str:
                fragment = match[0]
                ref = _match(r"<c:f>(.*?)</c:f>", fragment)[1].split("!")[-1].replace("$", "")
                endpoints = ref.split(":")
                addresses = [endpoints[0]]
                if len(endpoints) == 2:
                    first, last = endpoints
                    row = _match(r"\d+", first)[0]
                    addresses = [f"{chr(c)}{row}" for c in range(ord(first[0]), ord(last[0]) + 1)]
                numeric = "numRef" in fragment
                cache = "numCache" if numeric else "strCache"
                old_cache = _match(rf"<c:{cache}>.*?</c:{cache}>", fragment)[0]
                fmt = re.search(r"<c:formatCode>.*?</c:formatCode>", old_cache, re.S)
                points = []
                for i, address in enumerate(addresses):
                    value = values.get(address, ("n", None, None))[1]
                    if value is not None and value != "":
                        points.append(f'<c:pt idx="{i}"><c:v>{escape(value)}</c:v></c:pt>')
                new_cache = (
                    f"<c:{cache}>{fmt[0] if fmt else ''}"
                    f'<c:ptCount val="{len(addresses)}"/>{"".join(points)}</c:{cache}>'
                )
                return fragment.replace(old_cache, new_cache)

            chart = re.sub(
                r"<c:(?:strRef|numRef)>.*?</c:(?:strRef|numRef)>", refresh, chart, flags=re.S
            )
            parts[name] = chart.encode()

        # Extra evidence sheet remains outside the original A1:X54 layout/print area.
        evidence = generated.read("xl/worksheets/sheet2.xml").decode()
        evidence_values = _cells(generated, "xl/worksheets/sheet2.xml")

        def evidence_cell(match: re.Match[str]) -> str:
            address = _match(r'\br="([^"]+)"', match[0])[1]
            kind, value, formula = evidence_values[address]
            row = int(_match(r"\d+", address)[0])
            style = (
                21
                if row == 4
                else 25
                if row >= 5 and address[0] in "FI"
                else 1
                if address[0] in "EL"
                else 0
            )
            attr = f' r="{address}" s="{style}"' + (f' t="{kind}"' if kind != "n" else "")
            return f"<c{attr}>{_content(kind, value, formula)}</c>"

        evidence = re.sub(r"<c\b[^>]*?(?:/>|>.*?</c>)", evidence_cell, evidence, flags=re.S)
        parts["xl/worksheets/sheet2.xml"] = evidence.encode()
        # One appended date style; every original style entry remains untouched.
        styles = (
            parts["xl/styles.xml"].decode().replace('<numFmts count="2">', '<numFmts count="3">')
        )
        styles = styles.replace(
            "</numFmts>", '<numFmt numFmtId="166" formatCode="dd mmm yyyy hh:mm"/></numFmts>'
        )
        styles = styles.replace('<cellXfs count="25">', '<cellXfs count="26">').replace(
            "</cellXfs>",
            '<xf numFmtId="166" fontId="0" fillId="0" borderId="0" '
            'xfId="0" applyNumberFormat="1"/></cellXfs>',
        )
        parts["xl/styles.xml"] = styles.encode()
        workbook = (
            parts["xl/workbook.xml"]
            .decode()
            .replace(
                "</sheets>",
                '<sheet name="Upload evidence" sheetId="2" r:id="rIdEvidence"/></sheets>',
            )
        )
        parts["xl/workbook.xml"] = workbook.encode()
        rels = parts["xl/_rels/workbook.xml.rels"].decode()
        rels = re.sub(r'<Relationship\b[^>]*Type="[^"]*/calcChain"[^>]*/>', "", rels)
        parts["xl/_rels/workbook.xml.rels"] = rels.replace(
            "</Relationships>",
            '<Relationship Id="rIdEvidence" Type="http://schemas.openxmlformats.org/'
            'officeDocument/2006/relationships/worksheet" '
            'Target="worksheets/sheet2.xml"/></Relationships>',
        ).encode()
        types = parts["[Content_Types].xml"].decode()
        types = re.sub(r'<Override\b[^>]*PartName="/xl/calcChain.xml"[^>]*/>', "", types)
        parts["[Content_Types].xml"] = types.replace(
            "</Types>",
            '<Override PartName="/xl/worksheets/sheet2.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.'
            'spreadsheetml.worksheet+xml"/></Types>',
        ).encode()
        parts.pop("xl/calcChain.xml", None)
        _append_custom_sheets(parts, generated, template)
        buffer = io.BytesIO()
        with ZipFile(buffer, "w", ZIP_DEFLATED) as output:
            for name, content in parts.items():
                output.writestr(name, content)
        return buffer.getvalue()


def _append_custom_sheets(parts: dict[str, bytes], generated: ZipFile, template: ZipFile) -> None:
    """Reuse the first reference block for each user-added slot; original sheets stay intact."""
    sheets = E.fromstring(generated.read("xl/workbook.xml")).find(S + "sheets")
    assert sheets is not None
    for number, sheet in enumerate(list(sheets)[2:], start=3):
        name = sheet.attrib["name"]
        if not re.fullmatch(r"Slot \d{1,2}(?:\.\d{2})?(?:AM|PM)", name):
            raise ValueError("Unexpected extra export sheet")
        values = _cells(generated, f"xl/worksheets/sheet{number}.xml")
        source = template.read("xl/worksheets/sheet1.xml").decode()
        source = re.sub(
            r'<row\b[^>]*\br="(\d+)"[^>]*?(?:/>|>.*?</row>)',
            lambda m: m[0] if int(m[1]) <= 18 else "",
            source,
            flags=re.S,
        )

        def cell_content(
            match: re.Match[str],
            values: dict[str, tuple[str, str | None, str | None]] = values,
        ) -> str:
            address = _match(r'\br="([^"]+)"', match[0])[1]
            kind, value, formula = values.get(address, ("n", None, None))
            attrs = match[0].split(">")[0].removeprefix("<c").rstrip("/")
            attrs = re.sub(r'\s+t="[^"]*"', "", attrs)
            if kind != "n":
                attrs += f' t="{kind}"'
            return f"<c{attrs}>{_content(kind, value, formula)}</c>"

        source = re.sub(r"<c\b[^>]*?(?:/>|>.*?</c>)", cell_content, source, flags=re.S)
        merges = [
            m[0]
            for m in re.finditer(r'<mergeCell ref="[^"]*?(\d+)"\s*/>', source)
            if int(m[1]) <= 18
        ]
        source = re.sub(
            r"<mergeCells\b.*?</mergeCells>",
            f'<mergeCells count="{len(merges)}">{"".join(merges)}</mergeCells>',
            source,
            flags=re.S,
        )
        source = re.sub(r'<dimension ref="[^"]*"/>', '<dimension ref="A1:X18"/>', source)
        parts[f"xl/worksheets/sheet{number}.xml"] = source.encode()
        parts[f"xl/worksheets/_rels/sheet{number}.xml.rels"] = template.read(
            "xl/worksheets/_rels/sheet1.xml.rels"
        ).replace(b"drawing1.xml", f"drawing{number}.xml".encode())
        drawing = template.read("xl/drawings/drawing1.xml").decode()
        first_anchor = _match(r"<xdr:twoCellAnchor>.*?</xdr:twoCellAnchor>", drawing)[0]

        def keep_anchor(_: re.Match[str], anchor: str = first_anchor) -> str:
            return anchor

        drawing = re.sub(
            r"<xdr:twoCellAnchor>.*</xdr:twoCellAnchor>",
            keep_anchor,
            drawing,
            flags=re.S,
        )
        parts[f"xl/drawings/drawing{number}.xml"] = drawing.encode()
        chart_number = number + 1
        rels = template.read("xl/drawings/_rels/drawing1.xml.rels").decode()
        rels = re.sub(r'<Relationship\b[^>]*Id="rId[23]"[^>]*/>', "", rels)
        parts[f"xl/drawings/_rels/drawing{number}.xml.rels"] = rels.replace(
            "chart1.xml", f"chart{chart_number}.xml"
        ).encode()
        chart = template.read("xl/charts/chart1.xml").decode().replace("'M - Th'!", f"'{name}'!")
        chart = chart.replace("Khabar Hai", escape(f"{name} included upload views"))
        # Retain the reference chart's outer dimensions, but reserve title/label
        # clearance for the longer custom-slot heading inside that rectangle.
        chart = chart.replace('c:y val="0.10224009575490182"', 'c:y val="0.23"')
        chart = chart.replace('c:h val="0.67549224191499024"', 'c:h val="0.547732337669892"')

        def cache(
            match: re.Match[str],
            values: dict[str, tuple[str, str | None, str | None]] = values,
        ) -> str:
            fragment = match[0]
            ref = _match(r"<c:f>(.*?)</c:f>", fragment)[1].split("!")[-1].replace("$", "")
            first, last = (ref.split(":") + [ref])[:2]
            row = _match(r"\d+", first)[0]
            addresses = [f"{chr(c)}{row}" for c in range(ord(first[0]), ord(last[0]) + 1)]
            tag = "numCache" if "numRef" in fragment else "strCache"
            points = "".join(
                f'<c:pt idx="{i}"><c:v>{escape(values[address][1] or "")}</c:v></c:pt>'
                for i, address in enumerate(addresses)
                if address in values and values[address][1] not in (None, "")
            )
            return re.sub(
                rf"<c:{tag}>.*?</c:{tag}>",
                lambda _: f'<c:{tag}><c:ptCount val="{len(addresses)}"/>{points}</c:{tag}>',
                fragment,
                flags=re.S,
            )

        chart = re.sub(r"<c:(?:strRef|numRef)>.*?</c:(?:strRef|numRef)>", cache, chart, flags=re.S)
        parts[f"xl/charts/chart{chart_number}.xml"] = chart.encode()
        # Excel requires chart-owned style/color parts rather than sharing these
        # relationships with the reference chart (well-formed XML alone is insufficient).
        parts[f"xl/charts/_rels/chart{chart_number}.xml.rels"] = (
            template.read("xl/charts/_rels/chart1.xml.rels")
            .replace(b"style1.xml", f"style{chart_number}.xml".encode())
            .replace(b"colors1.xml", f"colors{chart_number}.xml".encode())
        )
        for prefix, content_type in [("style", "chartstyle"), ("colors", "chartcolorstyle")]:
            parts[f"xl/charts/{prefix}{chart_number}.xml"] = template.read(
                f"xl/charts/{prefix}1.xml"
            )
            parts["[Content_Types].xml"] = parts["[Content_Types].xml"].replace(
                b"</Types>",
                (
                    f'<Override PartName="/xl/charts/{prefix}{chart_number}.xml" '
                    f'ContentType="application/vnd.ms-office.{content_type}+xml"/></Types>'
                ).encode(),
            )
        for part, end, addition in [
            (
                "xl/workbook.xml",
                "</sheets>",
                f'<sheet name="{name}" sheetId="{number}" r:id="rIdSlot{number}"/>',
            ),
            (
                "xl/_rels/workbook.xml.rels",
                "</Relationships>",
                f'<Relationship Id="rIdSlot{number}" Type="http://schemas.openxmlformats.org/'
                'officeDocument/2006/relationships/worksheet" '
                f'Target="worksheets/sheet{number}.xml"/>',
            ),
        ]:
            parts[part] = parts[part].decode().replace(end, addition + end).encode()
        for part, content_type in [
            (f"worksheets/sheet{number}", "spreadsheetml.worksheet"),
            (f"drawings/drawing{number}", "drawing"),
            (f"charts/chart{chart_number}", "drawingml.chart"),
        ]:
            types = parts["[Content_Types].xml"].decode()
            parts["[Content_Types].xml"] = types.replace(
                "</Types>",
                f'<Override PartName="/xl/{part}.xml" '
                f'ContentType="application/vnd.openxmlformats-officedocument.{content_type}'
                '+xml"/></Types>',
            ).encode()
        workbook = parts["xl/workbook.xml"].decode()
        parts["xl/workbook.xml"] = workbook.replace(
            "</definedNames>",
            f'<definedName name="_xlnm.Print_Area" localSheetId="{number - 1}">'
            f"'{name}'!$A$1:$X$18</definedName></definedNames>",
        ).encode()
