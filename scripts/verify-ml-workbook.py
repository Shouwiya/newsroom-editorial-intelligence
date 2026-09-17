"""Read-only OOXML reconciliation against the exact API response used by browser QA."""
import json
from pathlib import Path
from xml.etree import ElementTree as E
from zipfile import ZipFile

from app.services.beta_report_template import S, _cells

root=Path('outputs/ml-program-report')
report=json.loads((root/'report.json').read_text(encoding='utf-8'))
with ZipFile(root/'program-report.xlsx') as book, ZipFile('reference/SM Analytics.xlsx') as reference:
    cells=_cells(book,'xl/worksheets/sheet1.xml')
    for slot,total_row,first,full_row in zip(report['slots'],[13,33,51],[2,22,40],[12,32,50],strict=True):
        for col,column in zip('BCDEF',slot['columns'],strict=True):
            def numeric(address):
                value=cells.get(address,('n',None,None))[1]
                return float(value) if value is not None and value!='' else None
            assert numeric(f'{col}{total_row}')==column['total_views'], (slot['label'],col)
            assert numeric(f'{col}{full_row}')==column['full_views']
            for i,row in enumerate(column['clips']):
                assert numeric(f'{col}{first+i}')==row['views']
    before=E.fromstring(reference.read('xl/worksheets/sheet1.xml'))
    after=E.fromstring(book.read('xl/worksheets/sheet1.xml'))
    for tag in ['cols','mergeCells','pageMargins','pageSetup','printOptions']:
        a,b=before.find(S+tag),after.find(S+tag)
        assert (E.tostring(a) if a is not None else None)==(E.tostring(b) if b is not None else None),tag
    assert [(r.get('r'),r.get('ht')) for r in before.iter(S+'row')]==[(r.get('r'),r.get('ht')) for r in after.iter(S+'row')]
    old_styles={c.get('r'):c.get('s','0') for c in before.iter(S+'c')}
    new_styles={c.get('r'):c.get('s','0') for c in after.iter(S+'c')}
    assert all(new_styles[a]==style for a,style in old_styles.items())
    for tag in ['fonts','fills','borders','cellXfs','numFmts']:
        old=E.fromstring(reference.read('xl/styles.xml')).find(S+tag)
        new=E.fromstring(book.read('xl/styles.xml')).find(S+tag)
        assert [E.tostring(n) for n in old]==[E.tostring(n) for n in list(new)[:len(old)]],tag
    assert book.read('xl/drawings/drawing1.xml')==reference.read('xl/drawings/drawing1.xml')
    evidence=_cells(book,'xl/worksheets/sheet2.xml')
    assert evidence['M4'][1]=='Maximum class probability'
    assert evidence['O5'][1]
    assert evidence['Q5'][1]
    assert not any(c.get('t')=='e' for name in book.namelist() if name.startswith('xl/worksheets/sheet') and name.endswith('.xml') for c in E.fromstring(book.read(name)).iter(S+'c'))
print('PASS: website/Excel totals and source rows reconcile; reference dimensions, styles, merges, drawing positions and print settings retained; ML provenance exported.')
