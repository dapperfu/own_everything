#!/usr/bin/env python3
"""bom_xlsx.py: the bill of materials as an Excel workbook (12 Dec), written with the standard library only (zipfile + SpreadsheetML): the
dashboard runs on macOS's own /usr/bin/python3, with nothing installed.

The model is what Manufacturing shows (bom_data.py keeps the last one the page posted): one row per BOM line, each with its section, method,
supplier, region, quantity, price (amount and currency), status and order dates. The workbook:
  Summary         the unit total, components, components to price, subtotals by section, method and region with their lines to price (COUNTIF,
                  COUNTIFS, SUMIF on All components),
                  the exchange rates (1 unit in the display currency: edit one and every total follows), how the file works
  All components  the master: one row per line, editable (quantity, price, currency, status, order dates, notes); title row with the total of
                  the rows shown (SUBTOTAL 109, so it follows the filters), a frozen header with filters, currency and number formats, lists
                  for Status and Currency, real hyperlinks
  one tab a section  a live view of that section: each cell =INDEX(All components, the row of its item), so sorting or editing All components
                  keeps it right; its own total; protected (edits go to All components)
Every formula carries its value as computed here, so a preview that does not calculate (Quick Look) shows the same numbers; Excel recalculates
on opening (fullCalcOnLoad). Nothing priced, one rule with the page (mfg-table.js): a total none of whose lines costs anything while some are still to
price reads "—", never a total of nothing; lines known to cost nothing (owned, in another line) and none to price: 0.00.

  python3 v10/work/bom_xlsx.py <model.json> <out.xlsx>      (a model as bom_data.normal() returns it)
"""
import datetime
import io
import json
import re
import sys
import zipfile
from xml.sax.saxutils import escape

STATUSES = ('Needed', 'Quoted', 'Ordered', 'Printing or making', 'Made or received', 'In stock', 'Fitted')
SYMBOL = {'EUR': '€', 'USD': '$', 'GBP': '£', 'JPY': '¥', 'CNY': 'CN¥', 'CHF': 'CHF ', 'CAD': 'CA$', 'AUD': 'A$', 'NZD': 'NZ$', 'HKD': 'HK$',
          'SGD': 'S$', 'INR': '₹', 'KRW': '₩', 'ILS': '₪', 'BRL': 'R$', 'MXN': 'MX$', 'ZAR': 'R ', 'TRY': 'TRY ', 'SEK': 'SEK ', 'NOK': 'NOK ',
          'DKK': 'DKK ', 'PLN': 'PLN ', 'CZK': 'CZK ', 'HUF': 'HUF ', 'RON': 'RON ', 'ISK': 'ISK ', 'THB': 'THB ', 'MYR': 'MYR ', 'IDR': 'IDR ',
          'PHP': 'PHP '}
# the master's columns: (key, header, width)
COLUMNS = (('item', 'Item', 6), ('section', 'Section', 20), ('name', 'Component', 40), ('spec', 'Part number / spec', 32), ('material', 'Material', 18),
           ('method', 'Method', 15), ('supplier', 'Supplier', 24), ('region', 'Region', 15), ('qty', 'Qty', 7), ('unit', 'Unit price', 11),
           ('currency', 'Currency', 9), ('unitD', 'Unit ({c})', 12), ('totalD', 'Line total ({c})', 14), ('basis', 'Price basis', 34),
           ('status', 'Status', 17), ('orderedFrom', 'Ordered from', 20), ('orderDate', 'Order date', 12), ('expected', 'Expected', 12),
           ('link', 'Link', 40), ('notes', 'Notes', 30), ('ids', 'CAD ids', 30))
COL = {key: i for i, (key, _, _) in enumerate(COLUMNS)}
FIRST = 3          # the first data row (row 1: the title and the total shown, row 2: the header)


def letter(index):
    """0 -> A, 25 -> Z, 26 -> AA"""
    out = ''
    index += 1
    while index:
        index, rest = divmod(index - 1, 26)
        out = chr(65 + rest) + out
    return out


def ref(col, row, absolute=False):
    d = '$' if absolute else ''
    return d + letter(col) + d + str(row)


def quote_sheet(name):
    return "'" + name.replace("'", "''") + "'"


def sheet_title(name, taken):
    """a valid, unique sheet name: at most 31 characters, none of []:*?/\\, not empty"""
    base = re.sub(r'[\[\]:*?/\\]', '-', name).strip().strip("'") or 'Section'
    if base.lower() == 'history':          # (Excel keeps that name for itself)
        base = 'History section'
    base = base[:31]
    title, n = base, 2
    while title.lower() in taken:
        tail = ' ' + str(n)
        title, n = base[:31 - len(tail)] + tail, n + 1
    taken.add(title.lower())
    return title


def serial(day):
    """an ISO date -> the Excel serial number (1900 system), else None"""
    try:
        d = datetime.date.fromisoformat(str(day)[:10])
    except (TypeError, ValueError):
        return None
    return (d - datetime.date(1899, 12, 30)).days


# ---------------- a small SpreadsheetML writer ----------------
class Styles:
    """the workbook's cell formats: fonts (Arial: installed everywhere, so no viewer warns of a missing font), fills, borders, number formats"""
    FONTS = ('<font><sz val="10"/><name val="Arial"/><family val="2"/></font>',
             '<font><b/><sz val="15"/><name val="Arial"/><family val="2"/></font>',
             '<font><b/><sz val="10"/><name val="Arial"/><family val="2"/></font>',
             '<font><sz val="10"/><color rgb="FF6A6E74"/><name val="Arial"/><family val="2"/></font>',
             '<font><u/><sz val="10"/><color rgb="FF1F5FD1"/><name val="Arial"/><family val="2"/></font>',
             '<font><b/><sz val="12"/><name val="Arial"/><family val="2"/></font>')
    FILLS = ('<fill><patternFill patternType="none"/></fill>', '<fill><patternFill patternType="gray125"/></fill>',
             '<fill><patternFill patternType="solid"><fgColor rgb="FFF1F2F4"/><bgColor indexed="64"/></patternFill></fill>')
    BORDERS = ('<border><left/><right/><top/><bottom/><diagonal/></border>',
               '<border><left/><right/><top/><bottom style="thin"><color rgb="FF121314"/></bottom><diagonal/></border>',
               '<border><left/><right/><top style="thin"><color rgb="FF121314"/></top><bottom/><diagonal/></border>')

    def __init__(self, currency):
        sym = SYMBOL.get(currency, currency + ' ').replace('"', '')
        self.formats = {164: '#,##0.00##', 165: '"' + sym + '"#,##0.00##', 166: '"' + sym + '"#,##0.00', 167: 'yyyy-mm-dd', 168: '0.0%',
                        169: '#,##0'}
        # name -> (numFmtId, font, fill, border, wrap, horizontal)
        self.named = dict(default=(0, 0, 0, 0, False, ''), title=(0, 1, 0, 0, False, ''), sub=(0, 3, 0, 0, False, ''),
                          head=(0, 2, 2, 1, True, ''), text=(0, 0, 0, 0, False, ''), wrap=(0, 0, 0, 0, True, ''), int=(169, 0, 0, 0, False, ''),
                          price=(164, 0, 0, 0, False, ''), money=(165, 0, 0, 0, False, 'right'), total=(166, 0, 0, 0, False, 'right'),
                          date=(167, 0, 0, 0, False, 'left'), pct=(168, 0, 0, 0, False, ''), label=(0, 2, 0, 2, False, ''),
                          moneyBold=(166, 2, 0, 2, False, 'right'), link=(0, 4, 0, 0, False, ''), bold=(0, 2, 0, 0, False, ''),          # (right: a "—" sits where the number would)
                          section=(0, 5, 0, 0, False, ''), intBold=(169, 2, 0, 2, False, ''), centre=(0, 0, 0, 0, False, 'center'),
                          headRight=(0, 2, 2, 1, True, 'right'))
        self.index = {name: i for i, name in enumerate(self.named)}

    def id(self, name):
        return self.index[name or 'default']

    def xml(self):
        fmts = ''.join('<numFmt numFmtId="%d" formatCode="%s"/>' % (k, escape(v, {'"': '&quot;'})) for k, v in self.formats.items())
        xfs = []
        for fmt, font, fill, border, wrap, horizontal in self.named.values():
            align = ''
            if wrap or horizontal:
                align = '<alignment vertical="top"%s%s/>' % (' wrapText="1"' if wrap else '', ' horizontal="%s"' % horizontal if horizontal else '')
            else:
                align = '<alignment vertical="top"/>'
            xfs.append('<xf numFmtId="%d" fontId="%d" fillId="%d" borderId="%d" xfId="0"%s%s%s applyAlignment="1">%s</xf>' % (
                fmt, font, fill, border, ' applyNumberFormat="1"' if fmt else '', ' applyFont="1"' if font else '',
                ' applyFill="1" applyBorder="1"' if fill or border else '', align))
        return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
                '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                '<numFmts count="%d">%s</numFmts>' % (len(self.formats), fmts) +
                '<fonts count="%d">%s</fonts>' % (len(self.FONTS), ''.join(self.FONTS)) +
                '<fills count="%d">%s</fills>' % (len(self.FILLS), ''.join(self.FILLS)) +
                '<borders count="%d">%s</borders>' % (len(self.BORDERS), ''.join(self.BORDERS)) +
                '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
                '<cellXfs count="%d">%s</cellXfs>' % (len(xfs), ''.join(xfs)) +
                '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>')


class Sheet:
    def __init__(self, book, name):
        self.book, self.name = book, name
        self.cells = {}          # (row, col) -> (value, formula, style)
        self.widths, self.hidden_cols = {}, set()
        self.freeze = None       # (rows, cols)
        self.filter = None       # 'A2:U40'
        self.merges, self.links, self.validations = [], [], []
        self.protect = False
        self.landscape = False

    def set(self, row, col, value=None, formula=None, style=''):
        self.cells[(row, col)] = (value, formula, style)

    def xml(self):
        S, strings = self.book.styles, self.book.strings
        rows = {}
        for (r, c), cell in self.cells.items():
            rows.setdefault(r, {})[c] = cell
        out = []
        for r in sorted(rows):
            cells = []
            for c in sorted(rows[r]):
                value, formula, style = rows[r][c]
                at = ' r="%s" s="%d"' % (ref(c, r), S.id(style))
                if formula is not None:
                    f = '<f>%s</f>' % escape(formula)
                    if value is None or value == '':
                        cells.append('<c%s t="str">%s<v></v></c>' % (at, f))
                    elif isinstance(value, bool):
                        cells.append('<c%s t="b">%s<v>%d</v></c>' % (at, f, value))
                    elif isinstance(value, (int, float)):
                        cells.append('<c%s>%s<v>%s</v></c>' % (at, f, number(value)))
                    else:
                        cells.append('<c%s t="str">%s<v>%s</v></c>' % (at, f, escape(str(value))))
                elif value is None or value == '':
                    cells.append('<c%s/>' % at)
                elif isinstance(value, bool):
                    cells.append('<c%s t="b"><v>%d</v></c>' % (at, value))
                elif isinstance(value, (int, float)):
                    cells.append('<c%s><v>%s</v></c>' % (at, number(value)))
                else:
                    cells.append('<c%s t="s"><v>%d</v></c>' % (at, strings.add(str(value))))
            out.append('<row r="%d">%s</row>' % (r, ''.join(cells)))
        last_row = max(rows) if rows else 1
        last_col = max((c for (_, c) in self.cells), default=0)
        view = '<sheetView workbookViewId="0"%s>' % (' tabSelected="1"' if self.book.sheets[0] is self else '')
        if self.freeze:
            fr, fc = self.freeze
            corner = ref(fc, fr + 1)
            pane = 'bottomRight' if fc else 'bottomLeft'
            view += '<pane%s%s topLeftCell="%s" activePane="%s" state="frozen"/><selection pane="%s" activeCell="%s" sqref="%s"/>' % (
                ' xSplit="%d"' % fc if fc else '', ' ySplit="%d"' % fr if fr else '', corner, pane, pane, corner, corner)
        view += '</sheetView>'
        cols = ''.join('<col min="%d" max="%d" width="%s" customWidth="1"%s/>' % (c + 1, c + 1, w, ' hidden="1"' if c in self.hidden_cols else '')
                       for c, w in sorted(self.widths.items()))
        parts = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n',
                 '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">',
                 '<sheetPr><pageSetUpPr fitToPage="1"/></sheetPr>' if self.landscape else '',
                 '<dimension ref="A1:%s"/>' % ref(max(last_col, 0), last_row),
                 '<sheetViews>%s</sheetViews>' % view, '<sheetFormatPr defaultRowHeight="13"/>',
                 '<cols>%s</cols>' % cols if cols else '', '<sheetData>%s</sheetData>' % ''.join(out)]
        if self.protect:          # (formulas safe from a stray edit; columns can still be resized; no password)
            parts.append('<sheetProtection sheet="1" objects="1" scenarios="1" formatColumns="0" formatRows="0" autoFilter="0"/>')
        if self.filter:
            parts.append('<autoFilter ref="%s"/>' % self.filter)
        if self.merges:
            parts.append('<mergeCells count="%d">%s</mergeCells>' % (len(self.merges), ''.join('<mergeCell ref="%s"/>' % m for m in self.merges)))
        if self.validations:
            parts.append('<dataValidations count="%d">%s</dataValidations>' % (len(self.validations), ''.join(
                '<dataValidation type="list" allowBlank="1" showInputMessage="1" showErrorMessage="1" sqref="%s"><formula1>%s</formula1></dataValidation>'
                % (sq, escape(f)) for sq, f in self.validations)))
        if self.links:
            parts.append('<hyperlinks>%s</hyperlinks>' % ''.join('<hyperlink ref="%s" r:id="rIdL%d"/>' % (at, i + 1) for i, (at, _) in enumerate(self.links)))
        parts.append('<pageMargins left="0.5" right="0.5" top="0.6" bottom="0.6" header="0.3" footer="0.3"/>')
        if self.landscape:
            parts.append('<pageSetup orientation="landscape" fitToWidth="1" fitToHeight="0"/>')
        parts.append('</worksheet>')
        return ''.join(parts)

    def rels(self):
        if not self.links:
            return None
        return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
                '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' +
                ''.join('<Relationship Id="rIdL%d" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink" '
                        'Target="%s" TargetMode="External"/>' % (i + 1, escape(url, {'"': '&quot;'})) for i, (_, url) in enumerate(self.links)) +
                '</Relationships>')


class Strings:
    def __init__(self):
        self.items, self.index = [], {}

    def add(self, text):
        text = clean(text)
        if text not in self.index:
            self.index[text] = len(self.items)
            self.items.append(text)
        return self.index[text]

    def xml(self):
        body = ''.join('<si><t xml:space="preserve">%s</t></si>' % escape(t) for t in self.items)
        return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                'count="%d" uniqueCount="%d">%s</sst>' % (len(self.items), len(self.items), body))


def clean(text):
    """XML 1.0 has no control characters (a tab and a line break stay)"""
    return re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f￾￿]', '', str(text))


def number(v):
    if isinstance(v, bool):
        return '1' if v else '0'
    if isinstance(v, int):
        return str(v)
    return repr(round(float(v), 10)) if float(v) != int(v) else str(int(v))


class Book:
    def __init__(self, currency, title):
        self.styles, self.strings, self.sheets, self.names, self.title = Styles(currency), Strings(), [], [], title

    def sheet(self, name):
        s = Sheet(self, name)
        self.sheets.append(s)
        return s

    def bytes(self):
        now = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
        files = {}
        sheets = ''.join('<sheet name="%s" sheetId="%d" r:id="rId%d"/>' % (escape(s.name, {'"': '&quot;'}), i + 1, i + 1) for i, s in enumerate(self.sheets))
        names = ''.join('<definedName name="%s" localSheetId="%d" hidden="1">%s</definedName>' % (n, i, escape(v)) for n, i, v in self.names)
        files['xl/workbook.xml'] = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
                                    '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                                    'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
                                    '<bookViews><workbookView activeTab="0"/></bookViews><sheets>%s</sheets>%s'
                                    '<calcPr calcId="191029" fullCalcOnLoad="1"/></workbook>' % (sheets, '<definedNames>%s</definedNames>' % names if names else ''))
        rels = ''.join('<Relationship Id="rId%d" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
                       'Target="worksheets/sheet%d.xml"/>' % (i + 1, i + 1) for i in range(len(self.sheets)))
        n = len(self.sheets)
        rels += ('<Relationship Id="rId%d" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
                 '<Relationship Id="rId%d" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/sharedStrings" Target="sharedStrings.xml"/>'
                 % (n + 1, n + 2))
        files['xl/_rels/workbook.xml.rels'] = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
                                               '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">%s</Relationships>' % rels)
        for i, s in enumerate(self.sheets):
            files['xl/worksheets/sheet%d.xml' % (i + 1)] = s.xml()
            r = s.rels()
            if r:
                files['xl/worksheets/_rels/sheet%d.xml.rels' % (i + 1)] = r
        files['xl/styles.xml'] = self.styles.xml()
        files['xl/sharedStrings.xml'] = self.strings.xml()          # (after the sheets: they fill it)
        files['docProps/core.xml'] = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
                                      '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
                                      'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
                                      'xmlns:dcmitype="http://purl.org/dc/dcmitype/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
                                      '<dc:title>%s</dc:title><dc:creator>Own Everything</dc:creator>'
                                      '<dcterms:created xsi:type="dcterms:W3CDTF">%s</dcterms:created>'
                                      '<dcterms:modified xsi:type="dcterms:W3CDTF">%s</dcterms:modified></cp:coreProperties>'
                                      % (escape(clean(self.title)), now, now))
        files['docProps/app.xml'] = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
                                     '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties" '
                                     'xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes"><Application>Own Everything</Application>'
                                     '</Properties>')
        over = ''.join('<Override PartName="/xl/worksheets/sheet%d.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
                       % (i + 1) for i in range(n))
        files['[Content_Types].xml'] = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
                                        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                                        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                                        '<Default Extension="xml" ContentType="application/xml"/>'
                                        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
                                        '%s<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
                                        '<Override PartName="/xl/sharedStrings.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sharedStrings+xml"/>'
                                        '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>'
                                        '<Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>'
                                        '</Types>' % over)
        files['_rels/.rels'] = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
                                '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                                '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
                                '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>'
                                '<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties" Target="docProps/app.xml"/>'
                                '</Relationships>')
        order = ['[Content_Types].xml', '_rels/.rels', 'docProps/core.xml', 'docProps/app.xml', 'xl/workbook.xml', 'xl/_rels/workbook.xml.rels',
                 'xl/styles.xml', 'xl/sharedStrings.xml'] + sorted(k for k in files if k.startswith('xl/worksheets/'))
        data = io.BytesIO()
        with zipfile.ZipFile(data, 'w', zipfile.ZIP_DEFLATED) as z:
            for name in order:
                info = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                z.writestr(info, files[name].encode('utf-8'))
        return data.getvalue()


# ---------------- the BOM workbook ----------------
NONE = '—'


def nothing(total, to_price, lines):
    """the page's rule: none of these lines costs anything and some are still to price (or there are none): "—", never a total of nothing"""
    return not total and (to_price > 0 or lines == 0)


def shown_total(first, last):
    """the line total of the rows a filter shows (SUBTOTAL 109), "—" when none of them costs anything and some are still to price"""
    m, l, c = (letter(COL[k]) for k in ('totalD', 'unitD', 'name'))
    span = lambda col: '%s%d:%s%d' % (col, first, col, last)
    return 'IF(AND(SUBTOTAL(109,{m})=0,SUBTOTAL(103,{c})>SUBTOTAL(102,{l})),"{none}",SUBTOTAL(109,{m}))'.format(m=span(m), l=span(l), c=span(c), none=NONE)


def rate_to(currency, display, rates):
    """1 unit of currency in the display currency (the ECB rates: units per 1 EUR), None when either is unknown"""
    per = rates.get('perEUR', {})
    if currency not in per or display not in per:
        return None
    return per[display] / per[currency]


def workbook(model, rates):
    """model: bom_data.normal()'s {title, revision, kit, destination, currency, generated, rows: [...]} -> the .xlsx bytes"""
    display = model['currency']
    rows = model['rows']
    book = Book(display, model['title'] + ' · bill of materials')
    used = sorted({r['currency'] for r in rows if r.get('currency')} | {display})
    rate_rows = [(c, rate_to(c, display, rates)) for c in used]
    rate_rows = [(c, round(v, 8)) for c, v in rate_rows if v is not None]          # (the rate as the cell holds it: the totals below use it too)
    n = len(rows)
    last = max(FIRST + n - 1 + 500, 2000)          # (the ranges reach far below the data: a line added at the bottom is counted)
    allname = 'All components'
    A = quote_sheet(allname)
    rng = lambda key: '%s!$%s$%d:$%s$%d' % (A, letter(COL[key]), FIRST, letter(COL[key]), last)

    # the values every formula carries (the same arithmetic as the formulas)
    rate_of = dict(rate_rows)
    for r in rows:
        u = r.get('unit')
        r['unitD'] = None if u is None or r.get('currency') not in rate_of else u * rate_of[r['currency']]
        r['totalD'] = None if r['unitD'] is None else (r.get('qty') or 0) * r['unitD']
    total = sum(r['totalD'] or 0 for r in rows)

    summary = book.sheet('Summary')
    master = book.sheet(allname)
    taken = {'summary', allname.lower()}
    sections = []
    for r in rows:
        if r['section'] not in sections:
            sections.append(r['section'])
    views = [(s, book.sheet(sheet_title(s, taken))) for s in sections]

    # ---- Summary ----
    summary.set(1, 0, model['title'].upper() + ' · BILL OF MATERIALS', style='title')
    summary.set(2, 0, ' · '.join(x for x in (('Revision ' + str(model['revision'])) if model.get('revision') not in (None, '') else '', model.get('kit') or '',
                                              ('Delivery: ' + model['destination']) if model.get('destination') else '', 'Exported ' + model['generated']) if x), style='sub')
    rate_first = 6
    rate_last = rate_first + max(len(rate_rows), 1) + 30          # (room for a currency added later)
    rates_ref = 'Summary!$G$%d:$H$%d' % (rate_first, rate_last)
    unpriced = sum(1 for r in rows if r.get('unit') is None or r.get('currency') not in rate_of)
    summary.set(4, 0, 'Total · one unit', style='label')
    summary.set(4, 1, NONE if nothing(total, unpriced, n) else total, 'IF(AND(SUM({0})=0,OR($B$6>0,$B$5=0)),"{1}",SUM({0}))'.format(rng('totalD'), NONE),
                style='moneyBold')
    summary.set(5, 0, 'Components (lines)')
    summary.set(5, 1, n, 'COUNTA(%s)' % rng('name'), style='int')
    summary.set(6, 0, 'To price')
    summary.set(6, 1, unpriced, 'SUMPRODUCT((%s<>"")*(%s=""))' % (rng('name'), rng('unitD')), style='int')
    summary.set(7, 0, 'Currency')
    summary.set(7, 1, display)
    row = 9
    for key, head in (('section', 'Section'), ('method', 'Method'), ('region', 'Region')):          # (each with its lines to price: a subtotal of nothing priced is not a cost of 0)
        names = []
        for r in rows:
            if r[key] not in names:
                names.append(r[key])
        if key != 'section':          # (the unit's sections in its order; methods and regions as the page groups them: the largest first, the unknown last)
            sub_of = lambda n: sum(r['totalD'] or 0 for r in rows if r[key] == n)
            names.sort(key=lambda n: (n in ('Region unknown', 'Not set'), -sub_of(n), n))
        summary.set(row, 0, head, style='head')
        summary.set(row, 1, 'Lines', style='headRight')
        summary.set(row, 2, 'To price', style='headRight')
        summary.set(row, 3, 'Subtotal (%s)' % display, style='headRight')
        summary.set(row, 4, 'Share', style='headRight')
        row += 1
        for name in names:
            mine = [r for r in rows if r[key] == name]
            sub = sum(r['totalD'] or 0 for r in mine)
            summary.set(row, 0, name)
            summary.set(row, 1, len(mine), 'COUNTIF(%s,%s)' % (rng(key), ref(0, row, True)), style='int')
            summary.set(row, 2, sum(1 for r in mine if r['unitD'] is None), 'COUNTIFS(%s,%s,%s,"")' % (rng(key), ref(0, row, True), rng('unitD')), style='int')
            to_price = sum(1 for r in mine if r['unitD'] is None)
            sumif = 'SUMIF(%s,%s,%s)' % (rng(key), ref(0, row, True), rng('totalD'))
            summary.set(row, 3, NONE if nothing(sub, to_price, len(mine)) else sub, 'IF(AND({0}=0,{1}>0),"{2}",{0})'.format(sumif, ref(2, row), NONE), style='total')
            summary.set(row, 4, (sub / total) if total else 0, 'IF(N($B$4)=0,0,N(%s)/$B$4)' % ref(3, row), style='pct')
            row += 1
        row += 1
    summary.set(4, 6, 'Rates', style='bold')
    summary.set(5, 6, 'Currency', style='head')
    summary.set(5, 7, '1 unit in ' + display, style='headRight')
    summary.set(5, 8, 'Source', style='head')
    for i, (c, v) in enumerate(rate_rows):
        summary.set(rate_first + i, 6, c)
        summary.set(rate_first + i, 7, v, style='price')
        summary.set(rate_first + i, 8, 'ECB reference rate, ' + rates.get('date', '') if c != display else 'display currency', style='sub')
    # how the file works: under the subtotals, never in the rates' column (12 Dec, the checker: column G down to the rates' last row is the Currency
    # list of All components, so these sentences were offered as currencies)
    note_row = row
    for i, line in enumerate((
            'How this file works',
            'Edit quantities, prices, currencies, statuses and dates in All components: these totals and the section tabs follow.',
            'Each section tab is a read-only view of All components (Review > Unprotect Sheet to change it there).',
            'Change a rate in Rates and every converted price follows. Rates: ' + rates.get('source', ''),
            'A price with no rate for its currency is left out of the totals and counted as to price.')):
        summary.set(note_row + i, 0, line, style='bold' if i == 0 else 'sub')
    summary.widths.update({0: 34, 1: 8, 2: 9, 3: 16, 4: 9, 5: 3, 6: 14, 7: 14, 8: 34})
    summary.merges.append('A1:I1')
    book.names.append(('_xlnm.Print_Area', 0, 'Summary!$A$1:$I$%d' % max(note_row + 5, rate_first + len(rate_rows))))

    # ---- All components (the master) ----
    head = [h.format(c=display) for _, h, _ in COLUMNS]
    def write_header(sheet):
        for c, h in enumerate(head):
            sheet.set(2, c, h, style='headRight' if COLUMNS[c][0] in ('qty', 'unit', 'unitD', 'totalD') else 'head')
            sheet.widths[c] = COLUMNS[c][2]
    master.set(1, 0, 'All components · ' + str(n) + ' lines · edit here', style='section')
    master.set(1, COL['unitD'], 'Shown', style='label')
    master.set(1, COL['totalD'], NONE if nothing(total, unpriced, n) else total, shown_total(FIRST, last), style='moneyBold')
    write_header(master)
    for i, r in enumerate(rows):
        y = FIRST + i
        r['item'] = i + 1
        put = lambda key, value, style='text': master.set(y, COL[key], value, style=style)
        put('item', i + 1, 'int')
        for key in ('section', 'name', 'spec', 'material', 'method', 'supplier', 'region', 'basis', 'status', 'orderedFrom', 'notes'):
            put(key, r.get(key) or '')
        put('qty', r.get('qty') if r.get('qty') is not None else '', 'int')
        put('unit', r['unit'] if r.get('unit') is not None else '', 'price')
        put('currency', r.get('currency') or '')
        J, K, I, L = ref(COL['unit'], y), ref(COL['currency'], y), ref(COL['qty'], y), ref(COL['unitD'], y)
        master.set(y, COL['unitD'], r['unitD'] if r['unitD'] is not None else '',
                   'IF(%s="","",IFERROR(%s*VLOOKUP(%s,%s,2,FALSE),""))' % (J, J, K, rates_ref), style='money')
        master.set(y, COL['totalD'], r['totalD'] if r['totalD'] is not None else '', 'IF(%s="","",%s*%s)' % (L, I, L), style='total')
        for key in ('orderDate', 'expected'):
            s = serial(r.get(key))
            put(key, s if s is not None else '', 'date')
        put('ids', ', '.join(r.get('ids') or []), 'text')
        if r.get('link'):
            put('link', r['link'], 'link')
            master.links.append((ref(COL['link'], y), r['link']))
    master.freeze = (2, 3)
    end = FIRST + max(n, 1) - 1
    master.filter = '%s:%s' % (ref(0, 2), ref(len(COLUMNS) - 1, end))
    book.names.append(('_xlnm._FilterDatabase', 1, '%s!$A$2:$%s$%d' % (A, letter(len(COLUMNS) - 1), end)))
    master.validations.append(('%s:%s' % (ref(COL['status'], FIRST), ref(COL['status'], last)), '"' + ','.join(STATUSES) + '"'))
    master.validations.append(('%s:%s' % (ref(COL['currency'], FIRST), ref(COL['currency'], last)), rates_ref.replace(':$H$', ':$G$')))
    master.landscape = True

    # ---- a tab per section: live views of the master ----
    helper = len(COLUMNS)          # (a hidden column: the row of the item in All components)
    for name, view in views:
        mine = [r for r in rows if r['section'] == name]
        sub = sum(r['totalD'] or 0 for r in mine)
        view.set(1, 0, name.upper() + ' · ' + str(len(mine)) + ' lines · a view of All components', style='section')
        view.set(1, COL['unitD'], 'Shown', style='label')
        write_header(view)
        for i, r in enumerate(mine):
            y = FIRST + i
            src = rows.index(r) + 1          # (its position in the master's data)
            view.set(y, 0, r['item'], style='int')
            view.set(y, helper, src, 'IFERROR(MATCH($A%d,%s!$A$%d:$A$%d,0),"")' % (y, A, FIRST, last), style='int')
            H = '$' + letter(helper) + str(y)
            for key, _, _ in COLUMNS[1:]:
                c = COL[key]
                col = '%s!%s$%d:%s$%d' % (A, letter(c), FIRST, letter(c), last)
                look = 'INDEX(%s,%s)' % (col, H)
                value = r.get(key)
                style = {'qty': 'int', 'unit': 'price', 'unitD': 'money', 'totalD': 'total', 'orderDate': 'date', 'expected': 'date',
                         'link': 'link' if r.get('link') else 'text'}.get(key, 'text')
                if key in ('orderDate', 'expected'):
                    value = serial(value)
                elif key == 'ids':
                    value = ', '.join(r.get('ids') or [])
                shown = 'HYPERLINK(%s)' % look if key == 'link' else look          # (a link stays a link in the view)
                view.set(y, c, '' if value is None else value, 'IF(%s="","",IF(%s="","",%s))' % (H, look, shown), style=style)
        end_v = FIRST + max(len(mine), 1) - 1
        view.set(1, COL['totalD'], NONE if nothing(sub, sum(1 for r in mine if r['unitD'] is None), len(mine)) else sub, shown_total(FIRST, end_v), style='moneyBold')
        view.filter = '%s:%s' % (ref(0, 2), ref(len(COLUMNS) - 1, end_v))          # (filters on its header too: its protection lets them work)
        book.names.append(('_xlnm._FilterDatabase', book.sheets.index(view), '%s!$A$2:$%s$%d' % (quote_sheet(view.name), letter(len(COLUMNS) - 1), end_v)))
        view.widths[helper] = 6
        view.hidden_cols.add(helper)
        view.freeze = (2, 3)
        view.protect = True
        view.landscape = True
    return book.bytes()


def run():
    if len(sys.argv) != 3:
        print(__doc__.strip().splitlines()[-1].strip())
        sys.exit(2)
    sys.path.insert(0, str(__import__('pathlib').Path(__file__).resolve().parent))
    import bom_data
    model = bom_data.normal(json.loads(open(sys.argv[1]).read()))
    model['generated'] = bom_data.now_text()          # (the file's own moment, local time with its zone, as a download's)
    open(sys.argv[2], 'wb').write(workbook(model, bom_data.rates()))
    print(sys.argv[2])


if __name__ == '__main__':
    run()
