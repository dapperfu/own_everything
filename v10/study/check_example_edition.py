"""The public example's edition (work/example_edition.py, 12 Dec): the published example is 'Universal Commuter'
by Own Everything with the public kit only (no kit switch, no part, guide, analysis profile or order line of another kit, on its page and in its
order list: study/order_pack8.py) and the plain rear plates first, while a checkout without v10/example.json (a development checkout) keeps both kits unchanged.
Stdlib only; a scratch data folder and a scratch edition file, never the repository's."""
import json
import os
import sys
import tempfile
from pathlib import Path

WORK = Path(__file__).resolve().parents[1] / 'work'
sys.path.insert(0, str(WORK))
import example_edition as E  # noqa: E402


def board_data():
    """a board page's data as page/build8.py makes it, small: both kits, both rear plates"""
    parts = [dict(id='rail_rl'), dict(id='battery', kit='mine'), dict(id='vesc', kit='mine'), dict(id='pub_pack_1', kit='public'),
             dict(id='left_plate', rear='frame'), dict(id='left_plate@plain', rear='plain')]
    lines = [dict(what='M5 screws'), dict(what='YOUR KIT ONLY (the public kit\'s CAD takes these parts out): Charge jack'), dict(what='Grip tape'),
             dict(what='PERSONAL KIT ONLY (the public tree\'s word for it): Display fuse')]
    pi = {'rail_rl': {'l': 0}, 'battery': {'l': 1}, 'vesc': {'l': 2}, 'pub_pack_1': {'p': 0}, 'left_plate': {'m': 'left_plate'}}
    variants = {k + '-' + r: [dict(title=k + ' ' + r)] for k in ('mine', 'public') for r in ('frame', 'plain')}
    return dict(parts=dict(qs=1, protos={}, parts=parts), kin={},
                review=dict(lines=lines, plines=[dict(what='4 packs')], pi=pi, made={'left_plate': {}},
                            loads=dict(analysis=dict(profiles={k: {} for k in variants}))),
                assembly=dict(variants=variants, labels={k: k for k in variants}, pdf={k: k + '.pdf' for k in variants},
                              story=dict(variants={k: [] for k in variants}, parts=['rail_rl'])))


def order_rows(marks):
    """order list rows as study/order_pack8.py writes them (shop, kind, part, quantity, material, what, files, links, price), small: a made part,
    a line of both kits and a line bought in its packs, a made part of the personal kit only (order_pack8.PERSONAL_PARTS, its What unmarked), a line
    of the personal kit only for each word that marks one (marks: order_pack8.PERSONAL; in capitals and in small letters), its owned equipment (one
    row without the word) and a line of the public kit"""
    row = lambda shop, kind, part, n, what, price: [shop, kind, part, n, '', what, '', '', price]
    words = [w for m in marks for w in (m, m.lower())]
    return ([row('PCBWay', 'bent', 'belly_pan', 1, 'Belly pan = battery hatch: Aluminium 5052-H32, laser cut and bent', 'quote on upload'),
             row('PCBWay', 'bent', 'bay_front_panel', 1, 'Battery bay front panel: Aluminium 5052-H32, laser cut and bent', 'quote on upload'),
             row('JLCMC', 'Screws, nuts, washers', 'washer M12', 12, 'Washer ISO 7089 M12 (with the 4 of line washerM12h, the same article: bought here)', '1.80 (read, with VAT)'),
             row('Wegertseder', 'Spacers and shims', 'washerM12h', 0, 'IN LINE washer M12 (the same article, bought in its packs: do not order it again): Washer M12',
                 '0.00 (bought in line washer M12)')]
            + [row('DigiKey', 'Wiring', 'fuse%d' % i, 1, w + ': Main fuse 50 A', '30.05 (read, with VAT)') for i, w in enumerate(words)]
            + [row('Owner', 'Owned equipment', 'personal:motor', 0, marks[-1] + ' · The motor Trampa 6376 160 KV (in the CAD: motor)', '0.00 (owned)'),
               row('Owner', 'Owned equipment', 'personal:charger', 0, 'The matching 42 V charger', '0.00 (owned)'),
               row('Trampa (UK)', 'public kit', 'public:motor', 1, 'Motor: Trampa 6376 160 KV with filters', '217.65 (read, 19 % VAT added)')])


def main():
    with tempfile.TemporaryDirectory() as tmp:
        none = os.path.join(tmp, 'none.json')
        data = board_data()
        assert E.load(none) is None and E.page_data(data, none) is data, 'without an edition the page data is unchanged'
        assert E.name('Folding Board V9', none) == 'Folding Board V9' and E.kits(path=none) == ('mine', 'public'), 'without an edition: both kits'
        ed = os.path.join(tmp, 'example.json')
        with open(ed, 'w') as f:
            json.dump(dict(name='Universal Commuter', maker='Own Everything', kits=['public'], rear='plain', brief='The example.'), f)
        out = E.page_data(board_data(), ed)
        ids = [p['id'] for p in out['parts']['parts']]
        assert ids == ['rail_rl', 'pub_pack_1', 'left_plate', 'left_plate@plain'], 'only the shared and the public kit\'s parts: %s' % ids
        assert not any('kit' in p for p in out['parts']['parts']), 'one kit: no part carries a kit tag (the page shows no kit switch)'
        assert all(p.get('rear') for p in out['parts']['parts'] if p['id'].startswith('left_plate')), 'both rear plates stay'
        assert sorted(out['assembly']['variants']) == ['public-frame', 'public-plain'], 'only the public kit\'s guides'
        for k in ('labels', 'pdf'): assert sorted(out['assembly'][k]) == ['public-frame', 'public-plain'], k
        assert sorted(out['assembly']['story']['variants']) == ['public-frame', 'public-plain'], 'the story too'
        assert sorted(out['review']['loads']['analysis']['profiles']) == ['public-frame', 'public-plain'], 'only its analysis profiles'
        lines = out['review']['lines']
        assert [l['what'] for l in lines] == ['M5 screws', 'Grip tape'], 'no order line of the other kit only'
        pi = out['review']['pi']
        assert 'battery' not in pi and 'vesc' not in pi, 'no line reference of a part that is gone'
        assert lines[pi['rail_rl']['l']]['what'] == 'M5 screws' and pi['pub_pack_1'] == {'p': 0} and pi['left_plate'] == {'m': 'left_plate'}, 'the references follow the lines'
        assert out['edition'] == dict(name='Universal Commuter', maker='Own Everything', kits=['public'], rear='plain'), out['edition']
        assert E.name('x', ed) == 'Universal Commuter' and E.kits(path=ed) == ('public',)
        bad = os.path.join(tmp, 'bad.json')
        with open(bad, 'w') as f: json.dump(dict(name='X', kits=['nobody'], rear='sideways'), f)
        assert E.load(bad)['kits'] == ['mine', 'public'] and E.load(bad)['rear'] == 'frame', 'an edition never names a kit or rear plates the board has not'
        # the dashboard names the example's project from it, on a fresh data folder
        os.environ['BOARD_WORK_DATA'] = os.path.join(tmp, 'data'); os.environ['BOARD_WORK_EVENTS'] = os.path.join(tmp, 'events.jsonl')
        E.PATH = ed
        import projects as P
        P.initialize()
        with P.database() as db:
            row = db.execute('SELECT name FROM project WHERE id=?', (P.BOARD,)).fetchone()
            brief = db.execute("SELECT content FROM entry WHERE id='board-brief'").fetchone()
        assert row['name'] == 'Universal Commuter' and brief['content'] == 'The example.', 'the example\'s project: %s' % dict(row)
        import approvals
        assert approvals.project_name(P.BOARD) == 'Universal Commuter'
        # the order list Manufacturing reads (study/order_pack8.py): the lines the page leaves out, and the owned equipment
        import order_pack8 as O
        assert 'PERSONAL KIT ONLY' in O.PERSONAL, 'the public tree\'s word marks a line of the personal kit only: %s' % (O.PERSONAL,)
        assert 'bay_front_panel' in O.PERSONAL_PARTS, 'the personal kit\'s own made parts: %s' % (O.PERSONAL_PARTS,)
        rows = order_rows(O.PERSONAL)
        assert O.edition_rows(rows, E.kits(path=none)) is rows, 'without an edition the order list is unchanged'
        kept = O.edition_rows(rows, E.kits(path=ed))
        assert [r[2] for r in kept] == ['belly_pan', 'washer M12', 'washerM12h', 'public:motor'], 'no row of the personal kit, the rest in order: %s' % [r[2] for r in kept]
        assert all(any(k is r for r in rows) for k in kept), 'the rows kept are the same lists (their arrival checks are keyed by them)'
        stray = rows + [['JLCMC', 'Screws, nuts, washers', 'washer M5', 0, '', 'IN LINE fuse0 (the same article, bought in its packs: do not order it again): Washer M5',
                         '', '', '0.00 (bought in line fuse0)']]
        assert O.edition_rows(stray, E.kits(path=none)) is stray, 'without an edition nothing is left out, so nothing stops'
        try:
            O.edition_rows(stray, E.kits(path=ed))
        except SystemExit as e:
            assert 'washer M5' in str(e) and 'fuse0' in str(e), str(e)
        else:
            raise AssertionError('a line kept but bought in the packs of a line left out stops the order list')
    print('example edition: without it both kits and the page unchanged; with it the public kit only (parts, guides, profiles, lines and their '
          'references; the order list without the personal kit\'s rows), the plain rear plates first, the project and its approvals named Universal Commuter')
    return 0


if __name__ == '__main__':
    sys.exit(main())
