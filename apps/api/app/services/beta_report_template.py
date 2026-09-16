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
            pattern = rf'<c\b(?=[^>]*\br="{address}")[^>]*(?:/>|>.*?</c>)'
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

        evidence = re.sub(r"<c\b[^>]*(?:/>|>.*?</c>)", evidence_cell, evidence, flags=re.S)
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
        buffer = io.BytesIO()
        with ZipFile(buffer, "w", ZIP_DEFLATED) as output:
            for name, content in parts.items():
                output.writestr(name, content)
        return buffer.getvalue()
