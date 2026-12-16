"""Detect price-scope drift even when a part's quantity, stock and outer dimensions match."""
from pathlib import Path
import tempfile

import cadquery as cq
from shapely.geometry import box

from quote_scope import compare, fabrication_scope, read_reference


def main():
    quotes = Path(__file__).resolve().parents[1] / 'out/quotes'
    archive = read_reference(quotes / 'pcbway_2026-12-05_geometry.json', quotes / 'pcbway_2026-12-05.json')
    assert len(archive) == 29
    from panels8 import own_file
    assert own_file(dict(proc='LASER', name='Carrier', features={'precision_bore':2}))
    blank = cq.Workplane('XY').box(22, 18, 3)
    stock = dict(mat='al5052', t=3, qty=4, proc='LASER', name='Test plate', features={'hole': 1})
    profile = box(0, 0, 22, 18)
    with tempfile.TemporaryDirectory() as folder:
        master = Path(folder) / 'plate.step'
        cq.exporters.export(blank.val(), str(master))
        scope = fabrication_scope(stock, profile, master)
        basis = {'scope': scope}
        quote = dict(threads='No', inserts='No')
        assert not compare(scope, basis, quote)
        assert 'quantity' in compare(dict(scope, quantity=5), basis, quote)
        assert 'insert installation excluded' in compare(dict(scope, needsInsert=True), basis, quote)
        assert 'profile' in compare(fabrication_scope(stock, profile.difference(box(5, 5, 6, 6)), master), basis, quote)
        # A blind recess changes the solid while keeping the envelope and through-cut profile.
        cq.exporters.export(blank.faces('>Z').workplane().hole(4, 1).val(), str(master))
        assert compare(fabrication_scope(stock, profile, master), basis, quote) == ['solid']
    print('Historical CAD basis, quantity, unpriced inserts, cut profile and blind-feature changes verified.')


if __name__ == '__main__':
    main()
