"""Extract the supplied workbook's layout; generated JSON is not hand-styled."""
import json
from pathlib import Path
from zipfile import ZipFile
from xml.etree import ElementTree as E

ROOT = Path(__file__).resolve().parents[1]
S = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
A = '{http://schemas.openxmlformats.org/drawingml/2006/main}'
D = '{http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing}'


def extract():
    with ZipFile(ROOT / 'reference/SM Analytics.xlsx') as archive:
        sheet = E.fromstring(archive.read('xl/worksheets/sheet1.xml'))
        styles = E.fromstring(archive.read('xl/styles.xml'))
        strings = [''.join(n.itertext()) for n in E.fromstring(archive.read('xl/sharedStrings.xml'))]
        theme = E.fromstring(archive.read('xl/theme/theme1.xml')).find(f'{A}themeElements/{A}clrScheme')
        colors = {c.tag.split('}')[-1]: list(c)[0].get('val', list(c)[0].get('lastClr')) for c in theme}
        themes = [colors[k] for k in ['lt1', 'dk1', 'lt2', 'dk2', 'accent1', 'accent2', 'accent3', 'accent4', 'accent5', 'accent6', 'hlink', 'folHlink']]
        # system colors use lastClr, not window/windowText.
        themes[0:2] = ['FFFFFF', '000000']
        def color(c, default='000000'):
            if c is None: return '#' + default
            value = c.get('rgb', themes[int(c.get('theme', '1'))])[-6:]
            tint = float(c.get('tint', 0))
            if tint:
                value = ''.join(f'{round(int(value[i:i+2],16)*(1+tint) if tint<0 else int(value[i:i+2],16)*(1-tint)+255*tint):02X}' for i in [0,2,4])
            return '#' + value
        formats = []
        for xf in styles.find(S+'cellXfs'):
            font = styles.find(S+'fonts')[int(xf.get('fontId'))]
            fill = styles.find(S+'fills')[int(xf.get('fillId'))].find(S+'patternFill')
            border = styles.find(S+'borders')[int(xf.get('borderId'))]
            alignment = xf.find(S+'alignment')
            formats.append(dict(font=font.find(S+'name').get('val'), size=float(font.find(S+'sz').get('val')),
                bold=font.find(S+'b') is not None, color=color(font.find(S+'color')),
                fill=color(fill.find(S+'fgColor'), 'FFFFFF') if fill.get('patternType')=='solid' else '#FFFFFF',
                alignment=alignment.attrib if alignment is not None else {},
                numberFormat=xf.get('numFmtId'), borders={side: node.get('style') for side in ['left','right','top','bottom'] if (node:=border.find(S+side)) is not None and node.get('style')}))
        rows, cells = [], []
        default = float(sheet.find(S+'sheetFormatPr').get('defaultRowHeight'))
        for r in sheet.find(S+'sheetData'):
            rows.append({'row':int(r.get('r')), 'height':float(r.get('ht',default))})
            for c in r:
                v = c.find(S+'v'); f = c.find(S+'f')
                value = v.text if v is not None else None
                if c.get('t')=='s': value=strings[int(value)]
                elif value is not None: value=float(value)
                cells.append({'address':c.get('r'), 'style':int(c.get('s',0)), 'value':value, 'formula':f.text if f is not None else None})
        columns = [8.43]*24
        for c in sheet.find(S+'cols'):
            for i in range(int(c.get('min'))-1,int(c.get('max'))): columns[i]=float(c.get('width'))
        charts=[]
        for i,anchor in enumerate(E.fromstring(archive.read('xl/drawings/drawing1.xml'))):
            coords={}
            for side in ['from','to']:
                coords[side]={n.tag.split('}')[-1]:int(n.text) for n in anchor.find(D+side)}
            charts.append(coords)
        native = json.loads((ROOT / 'apps/web/src/lib/sm-analytics-native.json').read_text())
        return dict(sheet='M - Th', columns=columns, rows=rows, cells=cells, styles=formats, native=native,
            merges=[c.get('ref') for c in sheet.find(S+'mergeCells')], charts=charts,
            zoom=90, printArea='I1:X36', pageSetup=sheet.find(S+'pageSetup').attrib,
            blocks=[dict(label='7PM',header=1,first=2,full=12,total=13,summary=15,result=18),
                    dict(label='8PM',header=21,first=22,full=32,total=33,summary=33,result=36),
                    dict(label='10PM',header=39,first=40,full=50,total=51,summary=51,result=54)])


if __name__ == '__main__':
    # Mechanical extraction: source XML is the single authority for the generated layout.
    destination = ROOT / 'apps/web/src/lib/sm-analytics-layout.json'
    destination.write_text(json.dumps(extract(), indent=2), encoding='utf-8')
    print(destination)
