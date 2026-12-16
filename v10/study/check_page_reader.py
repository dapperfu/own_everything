"""The project agent's read_page renders a page as a browser does: text and tables written by the page's own script (9 Dec).

The clip project's agent could not confirm a listing for a common ISO 2341 B pin: the shops it found render with JavaScript or
turn away plain fetches. read_page uses headless Chrome with a fresh profile. Offline check: a local page whose product table
only exists after its script runs comes back as text and table rows; a non-https address is refused."""
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'work'))
import page_reader as R  # noqa: E402

with tempfile.TemporaryDirectory() as folder:
    page = Path(folder) / 'listing.html'
    page.write_text('<!doctype html><title>Pin listing</title><body><h1>Bolzen mit Kopf</h1><script>'
                    "document.body.insertAdjacentHTML('beforeend','<table><tr><th>d</th><th>l</th><th>Material</th></tr>"
                    "<tr><td>4</td><td>30</td><td>1.4305</td></tr></table><p>ISO 2341 B 4 x 30</p><a href=\"/item/4x30\">4 x 30 A2</a>')"
                    '</script></body>')
    html = R.render(page.as_uri())
    view = R.Visible('https://shop.example/')
    view.feed(html)
    assert view.title == 'Pin listing', view.title
    assert 'ISO 2341 B 4 x 30' in view.text(), view.text()
    assert view.tables and view.tables[0] == [['d', 'l', 'Material'], ['4', '30', '1.4305']], view.tables
    assert ('4 x 30 A2', 'https://shop.example/item/4x30') in view.links, view.links
try:
    R.read('http://shop.example/item')
except ValueError:
    pass
else:
    raise AssertionError('read_page accepted a plain http address')
# (12 Dec) a PDF datasheet: the browser shows it in its viewer, a page with no text (every PETG datasheet of a real turn read empty); its text comes back
viewer = '<!DOCTYPE html><html><head></head><body style="background-color:rgb(40,40,40);"></body></html>'
render, document = R.render, R.document
try:
    R.render = lambda url, timeout=45: viewer
    R.document = lambda url, timeout=45: 'Tensile Yield Strength for Filament [MPa] 39.4 ISO 527'
    pdf = R.read('https://maker.example/files/petg-tds.pdf', 'Tensile')
    assert pdf['note'] == 'PDF document' and pdf['text'].startswith('Tensile Yield Strength') and pdf['title'] == 'petg-tds.pdf', pdf
    R.document = lambda url, timeout=45: None
    empty = R.read('https://shop.example/blank')
    assert empty['text'] == '' and not empty['note'], 'an empty page that is no PDF comes back as it is: %s' % empty
finally:
    R.render, R.document = render, document
# (12 Dec) a real PDF through pdftotext with the PATH a launchd job has (/usr/bin:/bin:/usr/sbin:/sbin, no Homebrew): the live dashboard runs so,
# and every PDF read empty there. Skipped where Poppler is not installed at all.
def mini_pdf(text):
    objs = [b'<< /Type /Catalog /Pages 2 0 R >>', b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
            b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 144] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>',
            None, b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>']
    s = ('BT /F1 18 Tf 20 60 Td (%s) Tj ET' % text).encode()
    objs[3] = b'<< /Length %d >>\nstream\n' % len(s) + s + b'\nendstream'
    out, offs = b'%PDF-1.4\n', []
    for i, o in enumerate(objs, 1):
        offs.append(len(out)); out += b'%d 0 obj\n' % i + o + b'\nendobj\n'
    x = len(out)
    out += b'xref\n0 %d\n0000000000 65535 f \n' % (len(objs) + 1) + b''.join(b'%010d 00000 n \n' % o for o in offs)
    return out + b'trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n' % (len(objs) + 1, x)
import os as _os, tempfile as _tf  # noqa: E402
from pathlib import Path as _P  # noqa: E402
if R.pdftotext():
    saved = _os.environ.get('PATH', '')
    with _tf.TemporaryDirectory() as d:
        f = _P(d) / 'tds.pdf'; f.write_bytes(mini_pdf('Tensile Yield 39.4 MPa'))
        _os.environ['PATH'] = '/usr/bin:/bin:/usr/sbin:/sbin'
        try:
            got = R.document(f.as_uri())
        finally:
            _os.environ['PATH'] = saved
    assert got and 'Tensile Yield 39.4 MPa' in got, 'a real PDF under launchd\'s PATH: %r' % (got,)
else:
    print('(no pdftotext on this computer: the real PDF case is skipped)')
print('page reader: script-written text, tables and links come back as a browser shows them; a PDF in the browser\'s viewer comes back as its text; only https')
