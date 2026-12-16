#!/usr/bin/env python3
"""check_bom_xlsx.py: the bill of materials' Excel workbook (12 Dec: a button at the top of the page downloads the BOM as an Excel file, with
everything, a tab for each main section, to track it from there). Standard library only, as the
dashboard runs (macOS's /usr/bin/python3, nothing installed): the file is opened as the zip it is and every part is read as XML.

  python3 v10/study/check_bom_xlsx.py

X1 The package: every part Excel needs, each well-formed XML, the content types and relationships that bind them; the sheets in order: Summary,
   All components, then one tab per main section of the unit (a valid, unique name each).
X2 All components is the master: a title row with the total of the rows shown (SUBTOTAL 109, so it follows the filters), a frozen header, filters
   on the header, the columns a BOM reads (item, section, component, part number, material, method, supplier, region, quantity, unit price,
   currency, unit and line total in the display currency, price basis, status, ordered from, order and expected dates, link, notes, CAD ids);
   real formulas (the unit price converted through the rates on the Summary, the line total = quantity × unit), each carrying its value;
   currency, number and date formats; widths; a list for Status and Currency; the links as hyperlinks.
X3 Summary: the unit total (=SUM), the lines, those to price, subtotals by section, method and region (COUNTIF, SUMIF on All components) with their
   lines to price (COUNTIFS) and share; the rates (1 unit in the display currency, dated, editable); the values carried equal the master's arithmetic;
   the Currency list of All components offers the rates' currencies only (the checker of 12 Dec: it offered 'How this file works' and its sentences),
   how the file works under the subtotals.
X4 A section tab is a live view: each cell =INDEX(All components, the row of its item by MATCH), protected, its own total; its values equal the master's.
X5 bom_data: the page's model is checked (a price needs its currency; a bad currency, a non-number refused; text clipped, control characters
   dropped); kept in the project's local data and read back; the statuses, order dates and supplier are read from the progress records at download
   time (an owned line with no record: In stock); the file name names the project, revision and kit, one space between words (a dropped '·' left
   two); 'Exported' is the download's moment in local time with its zone (the checker of 12 Dec: it was the page's last post, in UTC, unlabelled).
X6 Nothing priced, the page's rule (the checker of 12 Dec: the kart's workbook read 0.00 with 19 lines to price): a total none of whose lines costs
   anything while some are to price reads "—" (the unit total, a group's subtotal, the rows shown); lines known to cost nothing and none to price: 0.
"""
import io
import os
import re
import sys
import tempfile
import unittest
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

os.environ.setdefault('BOARD_WORK_DATA', tempfile.mkdtemp(prefix='check-bom-xlsx-'))          # (never the live data folder: X5 writes a project's model)
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'work'))
import bom_xlsx
import bom_data

NS = {'m': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main', 'r': 'http://schemas.openxmlformats.org/officeDocument/2006/relationships',
      'rel': 'http://schemas.openxmlformats.org/package/2006/relationships', 'ct': 'http://schemas.openxmlformats.org/package/2006/content-types'}
RATES = dict(date='2026-12-11', source='https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml', perEUR={'EUR': 1, 'USD': 1.082, 'GBP': 0.83505})


def model():
    rows = [dict(section='Rear frame', name='Button head screw M5 × 25', spec='ISO 7380-1', material='steel', method='Bought', supplier='JLCMC (CN)', region='China',
                 qty=4, unit=0.0125, currency='EUR', basis='read on the shop\'s page', link='https://jlcmc.com/p?a=1&b=2', ids=['b1', 'b2', 'b3', 'b4']),
            dict(section='Rear frame', name='Left plate', spec='6061-T6 · 10 mm', material='6061-T6', method='Laser cutting', supplier='JLCCNC', region='China',
                 qty=1, unit=41.37, currency='USD', basis='PCBWay quote', ids=['rplt_l']),
            dict(section='Decks / top', name='Deck "rear" <5 mm> & clips', spec='5052-H32', method='Bending', supplier='Dynamic Parts', region='Germany',
                 qty=2, unit=73.91, currency='USD', basis='quote', ids=['deck_r', 'deck_r2']),
            dict(section='Decks / top', name='Grip', spec='PA12', method='3D printing', region='Region unknown', qty=1, ids=['grip']),
            dict(section='Decks / top', name='Brand label', method='Bought', supplier='UK shop', region='United Kingdom', qty=1, unit=3.5, currency='GBP', ids=['label']),
            dict(section='Equipment and supplies', name='Personal battery charger (10S)', method='Owned', region='Owned', qty=1, unit=0, currency='EUR', basis='Owned',
                 keys=['line:Personal battery charger (10S)'], status='stock'),
            dict(section='Equipment and supplies', name='Odd price', method='Bought', qty=2, unit=5, currency='JPY', basis='no rate in this table')]
    return bom_data.normal(dict(title='Test board', revision='12', kit='Personal kit', destination='Germany', currency='EUR', generated='2026-12-12 10:00', rows=rows))


def unzip(data):
    z = zipfile.ZipFile(io.BytesIO(data))
    return z, {n: ET.fromstring(z.read(n)) for n in z.namelist()}


def cells(xml, strings):
    """{ref: (value, formula, style)} of a worksheet"""
    out = {}
    for c in xml.iter('{%s}c' % NS['m']):
        v, f, t = c.find('m:v', NS), c.find('m:f', NS), c.get('t')
        value = None if v is None else v.text
        if t == 's' and value is not None:
            value = strings[int(value)]
        elif t in (None, 'n') and value not in (None, ''):
            value = float(value)
        out[c.get('r')] = (value, None if f is None else f.text, int(c.get('s', 0)))
    return out


class BookTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = model()
        for r in cls.model['rows']:
            r.update(status=bom_data.STATUS_LABEL[r['status'] or 'needed'], orderedFrom='', orderDate='', expected='')
        cls.model['rows'][1].update(status='Ordered', orderedFrom='JLCCNC', orderDate='2026-12-10', expected='2026-12-20')
        cls.data = bom_xlsx.workbook(cls.model, RATES)
        cls.zip, cls.parts = unzip(cls.data)
        sst = cls.parts['xl/sharedStrings.xml']
        cls.strings = [''.join(si.itertext()) for si in sst.findall('m:si', NS)]
        book = cls.parts['xl/workbook.xml']
        rels = {r.get('Id'): r.get('Target') for r in cls.parts['xl/_rels/workbook.xml.rels']}
        cls.sheets = [(s.get('name'), 'xl/' + rels[s.get('{%s}id' % NS['r'])]) for s in book.find('m:sheets', NS)]
        cls.cell = {name: cells(cls.parts[path], cls.strings) for name, path in cls.sheets}

    def test_x1_package(self):
        names = set(self.zip.namelist())
        for need in ('[Content_Types].xml', '_rels/.rels', 'xl/workbook.xml', 'xl/_rels/workbook.xml.rels', 'xl/styles.xml', 'xl/sharedStrings.xml',
                     'docProps/core.xml', 'docProps/app.xml'):
            self.assertIn(need, names)
        self.assertIsNone(self.zip.testzip(), 'every part reads back')
        types = {o.get('PartName') for o in self.parts['[Content_Types].xml'].findall('ct:Override', NS)}
        for _, path in self.sheets:
            self.assertIn('/' + path, types, 'each sheet has its content type')
        self.assertEqual([n for n, _ in self.sheets], ['Summary', 'All components', 'Rear frame', 'Decks - top', 'Equipment and supplies'],
                         'Summary, All components, then a tab per section (a name without / and unique)')
        for n, _ in self.sheets:
            self.assertTrue(len(n) <= 31 and not re.search(r'[\[\]:*?/\\]', n), n)
        taken = {'summary', 'all components'}
        names = [bom_xlsx.sheet_title(n, taken) for n in ('History', 'A' * 40, 'A' * 40, "'Quoted'", 'Summary')]
        self.assertEqual(names, ['History section', 'A' * 31, 'A' * 29 + ' 2', 'Quoted', 'Summary 2'],
                         'a name Excel keeps for itself (History), too long, twice, quoted or taken still makes a valid, unique tab')
        self.assertEqual(self.parts['xl/workbook.xml'].find('m:calcPr', NS).get('fullCalcOnLoad'), '1', 'Excel recalculates on opening')

    def test_x2_master(self):
        c, n = self.cell['All components'], len(self.model['rows'])
        head = [c[bom_xlsx.letter(i) + '2'][0] for i in range(len(bom_xlsx.COLUMNS))]
        self.assertEqual(head, ['Item', 'Section', 'Component', 'Part number / spec', 'Material', 'Method', 'Supplier', 'Region', 'Qty', 'Unit price',
                                'Currency', 'Unit (EUR)', 'Line total (EUR)', 'Price basis', 'Status', 'Ordered from', 'Order date', 'Expected', 'Link',
                                'Notes', 'CAD ids'])
        sheet = self.parts[dict(self.sheets)['All components']]
        pane = sheet.find('m:sheetViews/m:sheetView/m:pane', NS)
        self.assertEqual((pane.get('state'), pane.get('ySplit'), pane.get('xSplit'), pane.get('topLeftCell')), ('frozen', '2', '3', 'D3'), 'title and header frozen, and the names')
        self.assertEqual(sheet.find('m:autoFilter', NS).get('ref'), 'A2:U%d' % (2 + n), 'filters on the header')
        self.assertTrue(c['M1'][1].startswith('IF(AND(SUBTOTAL(109,M3:M') and c['M1'][1].endswith(',SUBTOTAL(109,M3:M%d))' % max(2000, 3 + n - 1 + 500)),
                        'the total of the rows shown (SUBTOTAL 109), "—" when none of them is priced: ' + c['M1'][1])
        rate = {'EUR': 1, 'USD': round(1 / 1.082, 8), 'GBP': round(1 / 0.83505, 8)}
        total = 0
        for i, r in enumerate(self.model['rows']):
            y = 3 + i
            self.assertEqual(c['A%d' % y][0], i + 1)
            self.assertEqual(c['C%d' % y][0], r['name'])
            self.assertEqual(c['L%d' % y][1], 'IF(J{0}="","",IFERROR(J{0}*VLOOKUP(K{0},Summary!$G$6:$H$40,2,FALSE),""))'.format(y)
                             .replace('$H$40', '$H$' + re.search(r'\$H\$(\d+)', c['L%d' % y][1]).group(1)), 'the unit converted through the rates')
            self.assertEqual(c['M%d' % y][1], 'IF(L{0}="","",I{0}*L{0})'.format(y), 'the line total')
            want = None if r['unit'] is None or r['currency'] not in rate else r['qty'] * r['unit'] * rate[r['currency']]
            got = c['M%d' % y][0]
            if want is None:
                self.assertIn(got, (None, ''), r['name'] + ': no price, no total (JPY has no rate here)')
            else:
                self.assertAlmostEqual(got, want, places=6, msg=r['name'])
                total += want
        self.assertAlmostEqual(c['M1'][0], total, places=6, msg='the title row\'s total carries its value')
        dv = {d.get('sqref'): d.find('m:formula1', NS).text for d in sheet.find('m:dataValidations', NS)}
        self.assertIn('"Needed,Quoted,Ordered,Printing or making,Made or received,In stock,Fitted"', dv.values(), 'a list for Status')
        self.assertTrue(any(v.startswith('Summary!$G$') for v in dv.values()), 'a list for Currency: the rates\' currencies')
        rels = {r.get('Id'): r for r in ET.fromstring(self.zip.read('xl/worksheets/_rels/sheet2.xml.rels'))}
        links = {h.get('ref'): rels[h.get('{%s}id' % NS['r'])] for h in sheet.find('m:hyperlinks', NS)}
        self.assertEqual(links['S3'].get('Target'), 'https://jlcmc.com/p?a=1&b=2')
        self.assertEqual(links['S3'].get('TargetMode'), 'External')
        widths = {int(col.get('min')): float(col.get('width')) for col in sheet.find('m:cols', NS)}
        self.assertTrue(widths[3] >= 30 and widths[1] <= 8, 'sensible widths: ' + str(widths))
        self.assertEqual(c['O4'][0], 'Ordered')
        self.assertEqual(c['Q4'][0], 46366.0, 'a date is a date (2026-12-10)')
        styles = self.parts['xl/styles.xml']
        fmts = {f.get('numFmtId'): f.get('formatCode') for f in styles.find('m:numFmts', NS)}
        xfs = styles.find('m:cellXfs', NS).findall('m:xf', NS)
        fmt_of = lambda ref: fmts.get(xfs[c[ref][2]].get('numFmtId'), xfs[c[ref][2]].get('numFmtId'))
        self.assertEqual(fmt_of('M3'), '"€"#,##0.00', 'line totals in euros')
        self.assertEqual(fmt_of('L3'), '"€"#,##0.00##', 'unit prices in euros, small ones to 4 decimals')
        self.assertEqual(fmt_of('J3'), '#,##0.00##', 'the original price')
        self.assertEqual(fmt_of('Q4'), 'yyyy-mm-dd')
        fonts = [f.find('m:name', NS).get('val') for f in styles.find('m:fonts', NS)]
        self.assertEqual(set(fonts), {'Arial'}, 'a font every viewer has')

    def test_x3_summary(self):
        s, c = self.cell['Summary'], self.cell['All components']
        self.assertIn('BILL OF MATERIALS', s['A1'][0])
        self.assertTrue(s['B4'][1].startswith("IF(AND(SUM('All components'!$M$3:$M$") and ",SUM('All components'!$M$3:$M$" in s['B4'][1], 'the unit total: ' + s['B4'][1])
        self.assertAlmostEqual(s['B4'][0], c['M1'][0], places=6)
        self.assertEqual(s['B5'][0], len(self.model['rows']))
        self.assertEqual(s['B6'][0], 2, 'to price: the printed grip and the JPY line (no rate)')
        labels = [v[0] for k, v in sorted(s.items(), key=lambda kv: (int(re.sub(r'\D', '', kv[0])), kv[0])) if k.startswith('A') and v[0]]
        for head in ('Section', 'Method', 'Region'):
            self.assertIn(head, labels)
        self.assertEqual([s[k + '9'][0] for k in 'ABCDE'], ['Section', 'Lines', 'To price', 'Subtotal (EUR)', 'Share'], 'each group: its lines, those to price, its subtotal, its share')
        sections = {s['A%d' % y][0]: y for y in range(10, 40) if ('A%d' % y) in s and s['A%d' % y][0] in ('Rear frame', 'Decks / top')}
        self.assertEqual(len(sections), 2)
        for name, y in sections.items():
            self.assertTrue(s['D%d' % y][1].startswith("IF(AND(SUMIF('All components'!$B$3:$B$") and s['D%d' % y][1].endswith('"—",' + s['D%d' % y][1][7:s['D%d' % y][1].index('=0,')] + ')'), name + ': ' + s['D%d' % y][1])
            want = sum(c['M%d' % (3 + i)][0] or 0 for i, r in enumerate(self.model['rows']) if r['section'] == name and isinstance(c['M%d' % (3 + i)][0], float))
            self.assertAlmostEqual(s['D%d' % y][0], want, places=6, msg=name + ' subtotal')
            self.assertTrue(s['C%d' % y][1].startswith("COUNTIFS('All components'!$B$3:$B$") and s['C%d' % y][1].endswith('"")'), name + ': its lines to price')
            self.assertEqual(s['C%d' % y][0], {'Rear frame': 0, 'Decks / top': 1}[name], name + ': lines to price (Decks: the printed grip has no price)')
            self.assertTrue(s['E%d' % y][1] == 'IF(N($B$4)=0,0,N(D%d)/$B$4)' % y, name + ': its share of the unit')
        rates = {s['G%d' % y][0]: s['H%d' % y][0] for y in range(6, 12) if ('H%d' % y) in s and s['G%d' % y][0]}
        self.assertEqual(rates.get('EUR'), 1.0)
        self.assertAlmostEqual(rates['USD'], 1 / 1.082, places=7)
        self.assertNotIn('JPY', rates, 'a currency with no rate is not invented')
        # (12 Dec, the checker: the Currency list offered 'How this file works' and its sentences, written in the rates' column inside the list's range)
        # the Currency list of All components holds the rates' currencies and room for more, nothing else; how the file works sits under the subtotals
        sheet = self.parts[dict(self.sheets)['All components']]
        ref = next(d.find('m:formula1', NS).text for d in sheet.find('m:dataValidations', NS) if d.find('m:formula1', NS).text.startswith('Summary!$G$'))
        first, last = map(int, re.fullmatch(r'Summary!\$G\$(\d+):\$G\$(\d+)', ref).groups())
        listed = [s['G%d' % y][0] for y in range(first, last + 1) if ('G%d' % y) in s and s['G%d' % y][0] not in (None, '')]
        self.assertEqual(listed, sorted(rates), 'the Currency list: ' + ', '.join(map(str, listed)))
        notes = [y for y in range(1, 80) if ('A%d' % y) in s and s['A%d' % y][0] == 'How this file works']
        self.assertEqual(len(notes), 1, 'how the file works: once, in the first column')
        self.assertGreater(notes[0], max(y for y in range(10, 80) if ('D%d' % y) in s and s['D%d' % y][1]), 'under the subtotals')

    def test_x4_views(self):
        v, c = self.cell['Rear frame'], self.cell['All components']
        self.assertTrue(v['V3'][1].startswith("IFERROR(MATCH($A3,'All components'!$A$3:$A$"), 'the row of its item')
        self.assertTrue(v['C3'][1].startswith("IF($V3=\"\",\"\",IF(INDEX('All components'!C$3:C$"), 'a live view')
        self.assertEqual(v['C3'][0], c['C3'][0])
        self.assertAlmostEqual(v['M4'][0], c['M4'][0], places=6)
        sheet = self.parts[dict(self.sheets)['Rear frame']]
        self.assertEqual(sheet.find('m:sheetProtection', NS).get('sheet'), '1', 'protected: edits go to All components')
        self.assertTrue(v['M1'][1].startswith('IF(AND(SUBTOTAL(109,M3:M4)=0,SUBTOTAL(103,C3:C4)>SUBTOTAL(102,L3:L4)),"—",SUBTOTAL(109,M3:M4))'), 'its own total: ' + v['M1'][1])
        self.assertEqual(sheet.find('m:autoFilter', NS).get('ref'), 'A2:U4', 'filters on its header (the checker of 12 Dec: the section tabs had none)')
        names = {(d.get('name'), d.get('localSheetId')): d.text for d in self.parts['xl/workbook.xml'].find('m:definedNames', NS)}
        self.assertEqual(names.get(('_xlnm._FilterDatabase', '2')), "'Rear frame'!$A$2:$U$4", 'its filter range named for Excel')
        self.assertTrue(any(col.get('hidden') == '1' for col in sheet.find('m:cols', NS)), 'the helper column hidden')

    def test_x5_model_and_store(self):
        with self.assertRaisesRegex(ValueError, 'currency'):
            bom_data.normal(dict(rows=[dict(name='x', unit=3)]))
        with self.assertRaisesRegex(ValueError, 'three-letter'):
            bom_data.normal(dict(rows=[dict(name='x', unit=3, currency='EURO')]))
        with self.assertRaisesRegex(ValueError, 'number'):
            bom_data.normal(dict(rows=[dict(name='x', qty='4')]))
        with self.assertRaisesRegex(ValueError, '3000'):
            bom_data.normal(dict(rows=[dict(name='x')] * 3001))
        m = bom_data.normal(dict(rows=[dict(name='a\x07b' + 'c' * 1100, link='javascript:alert(1)')]))
        self.assertEqual(m['rows'][0]['name'], 'a b' + 'c' * 997, 'clipped at 1000 characters, control characters dropped')
        self.assertEqual(m['rows'][0]['link'], '', 'only an https link is kept')
        import projects as P
        import component_progress
        with tempfile.TemporaryDirectory() as tmp:
            self.addCleanup(setattr, P, 'ROOT', P.ROOT)
            P.ROOT = Path(tmp)
            P.initialize()
            with P.database() as db:
                raw = dict(title='Test board', revision='12', kit='Personal kit', rows=[
                    dict(section='Frame', name='Plate', ids=['plate'], qty=1, unit=10, currency='EUR'),
                    dict(section='Equipment and supplies', name='Personal battery charger (10S)', ids=[], keys=['line:Personal battery charger (10S)'],
                         qty=1, unit=0, currency='EUR', method='Owned', status='stock')])
                self.assertEqual(bom_data.save_model(db, P.BOARD, 'mine', raw)['rows'], 2)
                component_progress.set_status(db, P.BOARD, ['plate'], 'ordered', supplier='JLCCNC', orderDate='2026-12-10', expected='2026-12-20')
                data, name = bom_data.workbook(db, P.BOARD, 'mine')
                self.assertEqual(name, 'Test board - BOM - r12 - Personal kit.xlsx')
                z, parts = unzip(data)
                strings = [''.join(si.itertext()) for si in parts['xl/sharedStrings.xml'].findall('m:si', NS)]
                stamp = cells(parts['xl/worksheets/sheet1.xml'], strings)['A2'][0]
                self.assertRegex(stamp, r'Exported \d{4}-\d\d-\d\d \d\d:\d\d (\S+ )?\(UTC[+-]\d\d:\d\d\)$', 'the download\'s moment, local time and its zone')
                c = cells(parts['xl/worksheets/sheet2.xml'], strings)
                self.assertEqual([c['O3'][0], c['P3'][0], c['Q3'][0]], ['Ordered', 'JLCCNC', 46366.0], 'the status and order as recorded at download time')
                self.assertEqual(c['O4'][0], 'In stock', 'an owned line with no record: In stock')
                with self.assertRaises(LookupError):
                    bom_data.load_model(P.BOARD, 'public')
                # (12 Dec, the checker: a dropped '·' left two spaces in the name) one space each, whatever the title holds
                bom_data.save_model(db, P.BOARD, 'public', dict(raw, title='Six-vial desk tray · Builder trial', kit='Public kit'))
                self.assertEqual(bom_data.workbook(db, P.BOARD, 'public')[1], 'Six-vial desk tray Builder trial - BOM - r12 - Public kit.xlsx')


class NothingPricedTest(unittest.TestCase):
    def test_x6_nothing_priced(self):
        rows = [dict(section='Frame', name='Plate', method='Laser cutting', qty=2, ids=['p1', 'p2']),
                dict(section='Frame', name='Rail', method='Laser cutting', qty=1, unit=0, currency='EUR', basis='Cut from its material', ids=['r1']),
                dict(section='Owned', name='Charger', method='Owned', qty=1, unit=0, currency='EUR', basis='Owned', keys=['line:Charger'], status='stock'),
                dict(section='Frame', name='Washer', method='Bought', qty=6, unit=0, currency='EUR', basis='Bought with another order line', ids=['w1'])]
        m = bom_data.normal(dict(title='Kart', rows=rows))
        for r in m['rows']:
            r.update(status='Needed', orderedFrom='', orderDate='', expected='')
        z, parts = unzip(bom_xlsx.workbook(m, RATES))
        strings = [''.join(si.itertext()) for si in parts['xl/sharedStrings.xml'].findall('m:si', NS)]
        s, c = cells(parts['xl/worksheets/sheet1.xml'], strings), cells(parts['xl/worksheets/sheet2.xml'], strings)
        self.assertEqual(s['B4'][0], '—', 'nothing costs anything and a line is to price: the unit total reads "—", never 0.00')
        self.assertEqual(s['B6'][0], 1)
        self.assertEqual(c['M1'][0], '—', 'the rows shown: "—" too')
        subtotal = {s['A%d' % y][0]: s['D%d' % y][0] for y in range(10, 40) if ('A%d' % y) in s and ('D%d' % y) in s}
        self.assertEqual(subtotal['Frame'], '—', 'a group with a line to price and nothing costing: "—"')
        self.assertEqual(subtotal['Owned'], 0, 'a group known to cost nothing, none to price: 0')
        self.assertEqual(s['E10'][1], 'IF(N($B$4)=0,0,N(D10)/$B$4)', 'the share reads a "—" as nothing')


if __name__ == '__main__':
    result = unittest.main(exit=False, verbosity=1).result
    print('PASS check_bom_xlsx' if result.wasSuccessful() else 'FAIL check_bom_xlsx')
    sys.exit(0 if result.wasSuccessful() else 1)
