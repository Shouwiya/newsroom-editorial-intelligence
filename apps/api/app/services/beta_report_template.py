"""Preserve native template features Artifact Tool cannot faithfully round-trip.

Artifact Tool owns calculated cell content. This adapter transplants only that content
into the source package, retaining original dimensions, styles, print settings, charts,
and drawing anchors. It never modifies the reference file.
"""

from __future__ import annotations

import io
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as E
from xml.sax.saxutils import escape
from zipfile import ZIP_DEFLATED, ZipFile

from app.services.beta_report_layout import default_plans, expand_drawing, expand_sheet, remap_refs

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


def _insert_calculated_cell(
    source: str, address: str, value: tuple[str, str | None, str | None]
) -> str:
    """Sparse native rows can lack cells that acquire a value after expansion."""
    kind, text, formula = value
    attr = f' r="{address}"' + (f' t="{kind}"' if kind != "n" else "")
    replacement = f"<c{attr}>{_content(kind, text, formula)}</c>"
    row = int(_match(r"\d+", address)[0])
    match = _match(rf'<row\b(?=[^>]*\br="{row}")[^>]*>.*?</row>', source)

    def col_num(a: str) -> int:
        number = 0
        for char in _match(r"[A-Z]+", a)[0]:
            number = number * 26 + ord(char) - 64
        return number

    position = match.end() - len("</row>")
    for cell in re.finditer(r'<c\b[^>]*\br="([A-Z]+\d+)"', match[0]):
        if col_num(cell[1]) > col_num(address):
            position = match.start() + cell.start()
            break
    return source[:position] + replacement + source[position:]


def preserve_template(
    calculated: bytes,
    *,
    research: bool = False,
    video_links: dict[int, dict[str, str]] | None = None,
    sheet_layouts: dict[str, Any] | None = None,
) -> bytes:
    plans = sheet_layouts or default_plans()
    plan = plans["1"]
    with (
        ZipFile(ROOT / "reference/SM Analytics.xlsx") as template,
        ZipFile(io.BytesIO(calculated)) as generated,
    ):
        parts = {name: template.read(name) for name in template.namelist()}
        parts["xl/worksheets/sheet1.xml"] = expand_sheet(
            parts["xl/worksheets/sheet1.xml"].decode(), plan
        ).encode()
        if plan["inserts"]:
            parts["xl/drawings/drawing1.xml"] = expand_drawing(
                parts["xl/drawings/drawing1.xml"].decode(), plan
            ).encode()
            workbook_xml = parts["xl/workbook.xml"].decode()
            parts["xl/workbook.xml"] = re.sub(
                r'(<definedName\b[^>]*localSheetId="0"[^>]*>)(.*?)(</definedName>)',
                lambda m: m[1] + remap_refs(m[2], plan) + m[3],
                workbook_xml,
            ).encode()
        values = _cells(generated, "xl/worksheets/sheet1.xml")
        changed = {"I1"}
        for block in plan["blocks"]:
            first, full, total, result = (block[k] for k in ("first", "full", "total", "result"))
            changed.update(f"{col}{row}" for col in "BCDEF" for row in range(first, total + 1))
            changed.update(f"{chr(col)}{result}" for col in range(ord("J"), ord("X") + 1))
            if plan["inserts"]:
                changed.update(f"A{row}" for row in range(first, full))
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
            if plan["inserts"]:
                chart = re.sub(
                    r"(<c:f>)(.*?)(</c:f>)", lambda m: m[1] + remap_refs(m[2], plan) + m[3], chart
                )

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
        _append_custom_sheets(parts, generated, template, plans)
        if research:
            _research_evidence_styles(parts)
        if video_links:
            _add_video_hyperlinks(parts, video_links, plans)
        buffer = io.BytesIO()
        with ZipFile(buffer, "w", ZIP_DEFLATED) as output:
            for name, content in parts.items():
                output.writestr(name, content)
        return buffer.getvalue()


def _add_video_hyperlinks(
    parts: dict[str, bytes],
    links: dict[int, dict[str, str]],
    plans: dict[str, Any] | None = None,
) -> None:
    """Native cell links: preserve numeric formulas, cached values and template layout.

    Artifact Tool currently exposes HYPERLINK formulas, not a documented numeric-
    cell hyperlink setter. Keep that unsupported metadata in the existing native
    preservation layer, without replacing any formula with a text result.
    """
    styles = parts["xl/styles.xml"].decode()
    fonts = re.findall(
        r"<font\b[^>]*?(?:/>|>.*?</font>)", _match(r"<fonts\b[^>]*>(.*?)</fonts>", styles)[1], re.S
    )
    formats = re.findall(
        r"<xf\b[^>]*?(?:/>|>.*?</xf>)", _match(r"<cellXfs\b[^>]*>(.*?)</cellXfs>", styles)[1], re.S
    )
    new_fonts: list[str] = []
    new_formats: list[str] = []
    font_ids: dict[int, int] = {}
    format_ids: dict[int, int] = {}

    def attribute(fragment: str, name: str, value: int) -> str:
        pattern = rf'\b{name}="[^"]*"'
        if re.search(pattern, fragment.split(">")[0]):
            return re.sub(pattern, f'{name}="{value}"', fragment, count=1)
        return re.sub(r"^<([A-Za-z]+)\b", lambda m: f'<{m[1]} {name}="{value}"', fragment, count=1)

    def link_style(old: int) -> int:
        if old in format_ids:
            return format_ids[old]
        original = formats[old]
        font_match = re.search(r'\bfontId="(\d+)"', original)
        old_font = int(font_match[1]) if font_match else 0
        if old_font not in font_ids:
            font = fonts[old_font]
            if font.endswith("/>"):
                font = font[:-2] + "></font>"
            font = re.sub(r"<(?:color|u)\b[^>]*?(?:/>|>.*?</(?:color|u)>)", "", font, flags=re.S)
            font = font.replace("</font>", '<color rgb="FF0563C1"/><u val="single"/></font>')
            font_ids[old_font] = len(fonts) + len(new_fonts)
            new_fonts.append(font)
        updated = attribute(original, "fontId", font_ids[old_font])
        updated = attribute(updated, "applyFont", 1)
        format_ids[old] = len(formats) + len(new_formats)
        new_formats.append(updated)
        return format_ids[old]

    rel_namespace = "http://schemas.openxmlformats.org/package/2006/relationships"
    office_rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    for number, cells in links.items():
        if not cells:
            continue
        if number < 1 or number == 2:
            raise ValueError("Video links belong only on report worksheets")
        sheet_path = f"xl/worksheets/sheet{number}.xml"
        source = parts[sheet_path].decode()
        rel_path = f"xl/worksheets/_rels/sheet{number}.xml.rels"
        rels = parts.get(
            rel_path, f'<Relationships xmlns="{rel_namespace}"></Relationships>'.encode()
        ).decode()
        existing_ids = {r.attrib["Id"] for r in E.fromstring(rels)}
        relationships: list[str] = []
        hyperlinks: list[str] = []
        blocks = (plans or default_plans()).get(str(number), {}).get("blocks")
        if blocks is None:
            blocks = [dict(first=b[0], full=b[1]) for b in BLOCKS[:1]]
        allowed_rows = {r for block in blocks for r in range(block["first"], block["full"] + 1)}
        for address, identifier in cells.items():
            if (
                not re.fullmatch(r"[B-F]\d+", address)
                or int(address[1:]) not in allowed_rows
                or not re.fullmatch(r"[A-Za-z0-9_-]{11}", identifier)
            ):
                raise ValueError("Invalid report video link")
            match = _match(rf'<c\b(?=[^>]*\br="{address}")[^>]*?(?:/>|>.*?</c>)', source)
            cell = E.fromstring(match[0])
            value = cell.find("v")
            if cell.get("t", "n") != "n" or value is None or not value.text:
                raise ValueError("Cannot link a blank or non-numeric report cell")
            updated = attribute(match[0], "s", link_style(int(cell.get("s", "0"))))
            source = source[: match.start()] + updated + source[match.end() :]
            index = len(relationships) + 1
            while f"rIdVideo{index}" in existing_ids:
                index += 1
            relationship = f"rIdVideo{index}"
            existing_ids.add(relationship)
            relationships.append(
                f'<Relationship Id="{relationship}" Type="{office_rel}/hyperlink" '
                f'Target="https://www.youtube.com/watch?v={identifier}" TargetMode="External"/>'
            )
            hyperlinks.append(
                f'<hyperlink ref="{address}" r:id="{relationship}" '
                'tooltip="Open source YouTube video"/>'
            )
        existing = re.search(r"<hyperlinks\b[^>]*>.*?</hyperlinks>", source, re.S)
        if existing:
            kept = existing[0]
            for address in cells:
                kept = re.sub(rf'<hyperlink\b(?=[^>]*\bref="{address}")[^>]*/>', "", kept)
            source = (
                source[: existing.start()]
                + kept.replace("</hyperlinks>", "".join(hyperlinks) + "</hyperlinks>")
                + source[existing.end() :]
            )
        else:
            # Worksheet schema: hyperlinks follow merges/validations, precede print/drawing nodes.
            position = _match(
                r"<(?:printOptions|pageMargins|pageSetup|headerFooter|drawing)\b", source
            ).start()
            source = (
                source[:position]
                + "<hyperlinks>"
                + "".join(hyperlinks)
                + "</hyperlinks>"
                + source[position:]
            )
        if (
            "xmlns:r=" not in source.split(">")[0]
            and "xmlns:r=" not in _match(r"<worksheet\b[^>]*>", source)[0]
        ):
            source = source.replace("<worksheet", f'<worksheet xmlns:r="{office_rel}"', 1)
        parts[sheet_path] = source.encode()
        parts[rel_path] = rels.replace(
            "</Relationships>", "".join(relationships) + "</Relationships>"
        ).encode()
    for tag, records in [("fonts", new_fonts), ("cellXfs", new_formats)]:
        count = int(_match(rf'<{tag}\b[^>]*count="(\d+)"', styles)[1])
        styles = re.sub(
            rf'(<{tag}\b[^>]*count=")\d+("[^>]*>)',
            rf"\g<1>{count + len(records)}\g<2>",
            styles,
            count=1,
        )
        styles = styles.replace(f"</{tag}>", "".join(records) + f"</{tag}>")
    parts["xl/styles.xml"] = styles.encode()


def _research_evidence_styles(parts: dict[str, bytes]) -> None:
    """Readable new research evidence only; original reference cell styles stay intact."""
    styles = parts["xl/styles.xml"].decode()

    def append(tag: str, fragments: list[str]) -> int:
        nonlocal styles
        count = int(_match(rf'<{tag}\b[^>]*count="(\d+)"', styles)[1])
        styles = re.sub(
            rf'(<{tag}\b[^>]*count=")\d+("[^>]*>)',
            lambda m: f"{m[1]}{count + len(fragments)}{m[2]}",
            styles,
            count=1,
        )
        styles = styles.replace(f"</{tag}>", "".join(fragments) + f"</{tag}>")
        return count

    font = append(
        "fonts",
        [
            '<font><sz val="10"/><color rgb="FF172C3A"/><name val="Arial"/></font>',
            '<font><b/><sz val="10"/><color rgb="FF172C3A"/><name val="Arial"/></font>',
        ],
    )
    fill = append(
        "fills",
        [
            '<fill><patternFill patternType="solid"><fgColor rgb="FFFFFFFF"/>'
            '<bgColor indexed="64"/></patternFill></fill>',
            '<fill><patternFill patternType="solid"><fgColor rgb="FFD9E2E8"/>'
            '<bgColor indexed="64"/></patternFill></fill>',
        ],
    )
    formats = []
    for number_format, bold, header in [
        (0, False, False),
        (0, True, True),
        (22, False, False),
        (10, False, False),
    ]:
        alignment = ' horizontal="center"' if header else ""
        formats.append(
            f'<xf numFmtId="{number_format}" fontId="{font + int(bold)}" '
            f'fillId="{fill + int(header)}" borderId="0" xfId="0" '
            'applyFont="1" applyFill="1" applyAlignment="1" applyNumberFormat="1">'
            f'<alignment vertical="center" wrapText="1"{alignment}/></xf>'
        )
    base = append("cellXfs", formats)
    # Artifact Tool can emit either default or explicitly prefixed spreadsheet
    # namespaces. Parse the new evidence sheet rather than matching XML prefixes.
    evidence = E.fromstring(parts["xl/worksheets/sheet2.xml"])
    for cell in evidence.iter(S + "c"):
        address = cell.attrib["r"]
        row = int(_match(r"\d+", address)[0])
        column = _match(r"[A-Z]+", address)[0]
        style = base + (
            1
            if row == 4
            else 2
            if row >= 5 and column in {"F", "I", "R"}
            else 3
            if row >= 5 and column == "M"
            else 0
        )
        cell.set("s", str(style))
        if cell.get("t") == "d":
            value = cell.find(S + "v")
            if value is not None and value.text:
                # The authoring step already expresses dates as timezone-less PKT.
                # Keep that clock value, using native Excel serials for compatibility.
                date = datetime.fromisoformat(value.text.replace("Z", "+00:00"))
                date = date.replace(tzinfo=UTC) if date.tzinfo is None else date
                value.text = str(
                    (date - datetime(1899, 12, 30, tzinfo=UTC)).total_seconds() / 86400
                )
                cell.set("t", "n")
    for sheet_row in evidence.iter(S + "row"):
        sheet_row.set("ht", str(90 if int(sheet_row.attrib["r"]) >= 5 else 34))
        sheet_row.set("customHeight", "1")
    parts["xl/styles.xml"] = styles.encode()
    parts["xl/worksheets/sheet2.xml"] = E.tostring(evidence, encoding="utf-8")


def _append_custom_sheets(
    parts: dict[str, bytes],
    generated: ZipFile,
    template: ZipFile,
    plans: dict[str, Any],
) -> None:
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
        plan = plans.get(str(number), {"inserts": [], "blocks": []})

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
        # Expand before transplanting calculated cells, so new clip rows and the
        # displaced full/total/summary rows receive the same styles as the preview.
        if plan["inserts"]:
            source = expand_sheet(source, plan)
            source = re.sub(r"<c\b[^>]*?(?:/>|>.*?</c>)", cell_content, source, flags=re.S)
        existing_addresses = set(re.findall(r'<c\b[^>]*\br="([A-Z]+\d+)"', source))
        for address, value in values.items():
            if address not in existing_addresses and value[1] not in (None, ""):
                source = _insert_calculated_cell(source, address, value)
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
        drawing = expand_drawing(drawing, plan)
        parts[f"xl/drawings/drawing{number}.xml"] = drawing.encode()
        chart_number = number + 1
        rels = template.read("xl/drawings/_rels/drawing1.xml.rels").decode()
        rels = re.sub(r'<Relationship\b[^>]*Id="rId[23]"[^>]*/>', "", rels)
        parts[f"xl/drawings/_rels/drawing{number}.xml.rels"] = rels.replace(
            "chart1.xml", f"chart{chart_number}.xml"
        ).encode()
        chart = template.read("xl/charts/chart1.xml").decode().replace("'M - Th'!", f"'{name}'!")
        chart = chart.replace("Khabar Hai", escape(f"{name} included upload views"))
        if plan["inserts"]:

            def chart_formula(match: re.Match[str], plan: dict[str, Any] = plan) -> str:
                return match[1] + remap_refs(match[2], plan) + match[3]

            chart = re.sub(r"(<c:f>)(.*?)(</c:f>)", chart_formula, chart)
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
            f"'{name}'!$A$1:$X${len(plan.get('rowSources', [])) or 18}"
            "</definedName></definedNames>",
        ).encode()
