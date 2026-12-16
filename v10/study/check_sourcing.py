"""Shops for bought parts follow the delivery country (9 Dec 2026).

An audit of the builder's test projects found a German clip project with UK hardware (the delivery country was unknown and
the catalog held mostly UK and US fastener shops), a configurator pin that was made to order and not returnable, a laser
shop's EUR 95 minimum order seen only after choosing it, and kart washers linked to eBay. These cases check the shop
catalog and its selection: every recorded policy quotes the shop's own site, shops are chosen for the destination and
buyer, flags reach the agent before it chooses, one shop takes many lines, a marketplace or an import never replaces a
local maker or distributor, and an unknown destination asks for the country first."""
import asyncio
import json
import os
from pathlib import Path
import re
import sys
import tempfile
from unittest.mock import patch
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'work'))


def shop(sid, items, origin, ships, **extra):
    """A synthetic catalog shop whose recorded policies each carry an own-site quote."""
    record = dict(id=sid, name=sid.title(), kind=extra.pop('kind', 'distributor'), url='https://www.'+sid+'.example/',
                  items=items, shipsFrom=[origin], shipsTo=ships, buyers=extra.pop('buyers', ['individual', 'business']), **extra)
    fields = {'items', 'shipsFrom', 'shipsTo', 'buyers', *(k for k in ('minimumOrder', 'smallOrderFee', 'importCharges', 'leadTime', 'returns') if k in record)}
    if record.get('madeToOrder') in ('some', 'always'):
        fields.add('madeToOrder')
    record['evidence'] = [dict(field=f, url=record['url']+'terms', quote='Quoted terms for '+f, reviewed='2026-12-09') for f in sorted(fields)]
    return record


def run():
    import manufacturers as m
    real = m.catalog()
    by = {s['id']: s for s in real}

    # The catalog: every shop validated (own-site quotes for each recorded policy) and none tuned to a test part.
    assert len(real) >= 60, len(real)
    raw = ''.join(p.read_text() for p in m.CATALOG.glob('*/shop.json'))          # (11 Dec: the shops moved to suppliers/<id>/shop.json)
    assert '4x30' not in raw and 'ISO 2341 B' not in raw and 'MTMSKW08FBK' not in raw
    for s in real:
        # A lookup hint says how to search a shop; a standard with a size (ISO 2341 B 4x30, M5x20) belongs to one project.
        assert not re.search(r'\b(?:ISO|DIN|EN)\s*\d+[^.;]*?\d\s*[x×]\s*\d|\bM\d+\s*[x×]\s*\d', s.get('lookup', '')), (s['id'], s['lookup'])
        for proof in s.get('evidence', []):
            assert m.registrable(urlsplit(proof['url']).hostname) in m.shop_domains(s), (s['id'], proof['url'])
    for bad, reason in [
            (dict(shop('a', ['screws'], 'DE', ['DE']), minimumOrder=dict(amount=50, currency='EUR')), 'without a quote'),
            (dict(shop('a', ['screws'], 'DE', ['DE']), evidence=[dict(field='items', url='https://reviews.example.org/a', quote='x', reviewed='2026-12-09')]), 'own site'),
            (shop('a', ['bolts'], 'DE', ['DE']), 'unknown item'),
            (shop('a', ['screws'], 'DE', ['DE'], refuses=['individual']), 'never both'),
            (shop('a', ['screws'], 'DE', ['XX']), 'country codes'),
            (shop('a', ['screws', 'timber'], 'DE', ['DE'], madeToOrder='always', madeToOrderItems=['timber']), 'madeToOrderItems'),
            (dict(shop('a', ['screws'], 'DE', ['DE']), kind='shop'), 'kind')]:
        try:
            m.validate_shop(bad)
        except ValueError as exc:
            assert reason in str(exc), (reason, exc)
        else:
            raise AssertionError('Accepted a shop with '+reason)

    def choose(country, need, buyer='unspecified', wider=False):
        return m.catalog_choices(m.destination(dict(country=country, buyerType=buyer)), need, wider)

    # Region coverage on the real catalog: Germany and the EU first, then the UK, the US and an international fallback.
    local = lambda r: [s for s in r['shops'] if s['reach'] in ('domestic', 'single-market') and s['buyer']['status'] == 'eligible']
    for country, needs in [('DE', 'fasteners, machine-elements, electronics, materials, print, sheet-metal, diy, timber, cut-to-size, pins'),
                           ('AT', 'fasteners, extrusions, electronics, sheet-panels'),
                           ('GB', 'fasteners, electronics, materials, diy, ball-bearings'),
                           ('US', 'fasteners, electronics, laser-cutting')]:
        for need in needs.split(', '):
            assert local(choose(country, need, 'individual')), (country, need)
    abroad = choose('JP', 'components, fdm')
    assert abroad['plan'] and not abroad['uncovered']
    assert all({'import', 'dispatch-unverified'} & {f['code'] for f in s['flags']} for s in abroad['shops'])

    # No UK or US shop for a German destination when an EU shop sells the item; wider lists them, flagged.
    lines = 'screws, nuts, washers, pins, components, connectors, ball-bearings'
    german = choose('DE', lines)
    eu_lines = {t for s in local(german) for t in s['offers']}
    assert set(german['need']) == eu_lines and not german['uncovered']
    outside = [s for s in german['shops'] if s['reach'] == 'import' or s['shipsFrom'] and not set(s['shipsFrom']) & m.EU]
    assert not [(s['id'], s['offers']) for s in outside if set(s['offers']) & eu_lines], outside
    assert german['hiddenOutsideCustomsArea'] >= 2
    assert all(by[p['shop']]['shipsFrom'] and set(by[p['shop']]['shipsFrom']) <= m.EU for p in german['plan'])
    assert not {'westfield-fasteners', 'accu', 'mcmaster-carr'} & {s['id'] for s in german['shops']}
    wide = choose('DE', lines, wider=True)
    imported = [s for s in wide['shops'] if s['id'] in ('westfield-fasteners', 'accu')]
    assert imported and all('import' in {f['code'] for f in s['flags']} for s in imported)
    assert {p['shop'] for p in wide['plan']} == {p['shop'] for p in german['plan']}
    british = choose('GB', 'screws, washers')
    assert {'westfield-fasteners', 'screwfix'} <= {s['id'] for s in british['shops']}
    assert all(s['reach'] != 'import' for s in british['shops'] if 'screws' in s['offers'])

    # Synthetic catalog: destination tiers, one shop for many lines, flags and the marketplace rule.
    shops = [
        shop('eu-all', ['screws', 'nuts', 'washers'], 'NL', ['EU']),
        shop('de-screws', ['screws'], 'DE', ['DE']),
        shop('uk-fast', ['screws', 'standoffs'], 'GB', ['WORLD'], importCharges='buyer-pays'),
        shop('laser-min', ['laser-cutting'], 'DE', ['DE'], kind='service', madeToOrder='always', returnsCustom='excluded',
             minimumOrder=dict(amount=95, currency='EUR', basis='net order value'), prices='quote'),
        shop('trade-only', ['pins'], 'DE', ['DE'], buyers=['business'], refuses=['individual'], prices='blocked'),
        shop('diy', ['screws', 'timber'], 'DE', ['DE'], kind='diy-store', madeToOrder='some', madeToOrderItems=['timber'],
             returnsCustom='excluded', smallOrderFee=[dict(amount=15, currency='EUR', below=75)]),
        shop('bazaar', ['washers', 'magnets'], 'CN', ['WORLD'], kind='marketplace'),
    ]
    with patch.object(m, 'catalog', return_value=[m.validate_shop(s) for s in shops]):
        result = choose('DE', 'screws, nuts, washers, standoffs, magnets')
        ids = [s['id'] for s in result['shops']]
        assert ids[0] == 'eu-all' and 'de-screws' in ids
        assert [(p['shop'], p['lines']) for p in result['plan']] == [
            ('eu-all', ['screws', 'nuts', 'washers']), ('uk-fast', ['standoffs']), ('bazaar', ['magnets'])], result['plan']
        uk = next(s for s in result['shops'] if s['id'] == 'uk-fast')
        assert uk['offers'] == ['standoffs'] and uk['reach'] == 'import'
        assert 'charged to you on delivery' in next(f['text'] for f in uk['flags'] if f['code'] == 'import')
        bazaar = next(s for s in result['shops'] if s['id'] == 'bazaar')
        assert bazaar['offers'] == ['magnets'] and 'marketplace' in {f['code'] for f in bazaar['flags']}
        assert result['hiddenOutsideCustomsArea'] == 0
        laser = choose('DE', 'laser cutting')['shops'][0]
        codes = {f['code']: f['text'] for f in laser['flags']}
        assert 'EUR 95' in codes['minimum-order'] and {'made-to-order', 'non-returnable', 'quote-only'} <= set(codes)
        unsure = choose('DE', 'pins')
        trade = unsure['shops'][0]
        assert trade['buyer']['status'] == 'needs-buyer' and {'business-only', 'bot-blocked'} <= {f['code'] for f in trade['flags']}
        individual = choose('DE', 'pins', 'individual')
        assert not individual['shops'] and individual['excluded'][0]['id'] == 'trade-only' and individual['uncovered'] == ['pins']
        assert choose('DE', 'pins', 'business')['shops'][0]['buyer']['status'] == 'eligible'
        store = {s['id']: s for s in choose('DE', 'screws, timber')['shops']}['diy']
        assert {'made-to-order', 'non-returnable', 'small-order-fee'} <= {f['code'] for f in store['flags']}
        screws_only = {s['id']: s for s in choose('DE', 'screws')['shops']}['diy']
        assert not {'made-to-order', 'non-returnable'} & {f['code'] for f in screws_only['flags']}
        assert 'EUR 15 below EUR 75' in next(f['text'] for f in screws_only['flags'] if f['code'] == 'small-order-fee')
        assert not choose('FR', 'timber')['shops']

    # Real terms the audit tripped over now reach the agent before it chooses.
    dest_de = m.destination(dict(country='DE'))
    laser_min = m.provider_flags(next(p for p in m.directory() if p['id'] == 'laserteile4you'), dest_de, dict(status='eligible', label='Individuals and businesses'))
    assert any(f['code'] == 'minimum-order' and 'EUR 95' in f['text'] for f in laser_min)
    mbo = {s['id']: s for s in choose('DE', 'pins')['shops']}['mbo-osswald']
    assert {'made-to-order', 'non-returnable'} <= {f['code'] for f in mbo['flags']}
    assert by['misumi']['refuses'] == ['individual'] and 'misumi' in {x['id'] for x in choose('DE', 'linear-motion', 'individual')['excluded']}
    blocked = {s['id']: s for s in choose('DE', 'components')['shops']}
    assert 'bot-blocked' in {f['code'] for f in blocked['rs-de']['flags']}
    assert {'home-depot', 'lowes'} <= {s['id'] for s in choose('US', 'timber')['unreadable']}
    # A shop whose range could not be read is mentioned only for requests in its announced category.
    assert 'mouser' in {s['id'] for s in choose('DE', 'components')['unreadable']}
    assert not {s['id'] for s in choose('DE', 'timber')['unreadable']} & {'mouser', 'tme', 'kugellager-express'}

    # Item words, plurals and categories; an unknown word lists the vocabulary.
    assert m.need_items('Bolts, dowel pins; plywood, PLA, fasteners, DIY') == ['screws', 'pins', 'sheet-panels', 'fdm', 'fasteners', 'diy']
    try:
        m.need_items('flux capacitor')
    except ValueError as exc:
        assert 'retaining-rings' in str(exc)
    else:
        raise AssertionError('Accepted an unknown item kind')

    # Unknown destination: a clear signal and no shop list (the German clip project drifted to UK shops here).
    unknown = choose('', 'screws, washers')
    assert unknown['destinationNeeded']['field'] == 'country' and unknown['destinationNeeded']['tool'] == 'destination'
    assert not unknown['shops'] and not unknown['plan'] and unknown['uncovered'] == ['screws', 'washers']
    assert m.catalog_summary(unknown).startswith('Delivery country needed')
    assert m.destination_needed(dest_de) is None

    # BOM: marketplace links, shops that do not deliver, imports with local alternatives and terms to read first.
    parts = {
        'washer': dict(name='Kart washer', manufacturing=dict(orderSource=dict(kind='part', label='eBay', url='https://www.ebay.de/itm/1'))),
        'washer2': dict(name='Kart washer (copy)', manufacturing=dict(orderSource=dict(kind='part', label='eBay', url='https://www.ebay.de/itm/1'))),
        'spacer': dict(name='Spacer', manufacturing=dict(orderSource=dict(kind='part', label='Westfield', url='https://www.westfieldfasteners.co.uk/x.html'))),
        'screw': dict(name='Screw', manufacturing=dict(orderSource=dict(kind='part', label='Screwfix', url='https://www.screwfix.com/p/x'))),
        'plate': dict(name='Plate', manufacturing=dict(process='Laser cutting', supplier='laserteile4you')),
        'pin': dict(name='Clip pin', manufacturing=dict(purchase=dict(manufacturer='mbo', mpn='x', catalog='https://www.mbo-osswald.de/shop/x'))),
    }
    rows = {row[0]: row for row in m.sourcing_actions(parts, dest_de)}
    market = [row for key, row in rows.items() if key.startswith('shop-marketplace-')]
    assert len(market) == 1 and market[0][1] == 'Kart washer' and 'marketplace' in market[0][3]
    assert 'cad-shop-delivery-screwfix' in rows and 'cad-destination' not in rows
    assert 'charged to you on delivery' in rows['shop-terms-westfield-fasteners'][3] and 'Shops in the EU' in rows['shop-terms-westfield-fasteners'][3]
    assert 'EUR 95' in rows['shop-terms-laserteile4you'][3]
    assert 'cannot be returned' in rows['shop-terms-mbo-osswald'][3]
    nowhere = {row[0] for row in m.sourcing_actions(parts, m.destination({}))}
    assert 'cad-destination' in nowhere and any(k.startswith('shop-marketplace-') for k in nowhere)
    assert not m.sourcing_actions({}, m.destination({}))

    # The saved project: the BOM, the panel's catalog list and the agent's sourcing tool use the same signal.
    import cad_history as cad
    import projects as p
    import workshop as w
    import bom_tasks
    import project_chat as chat
    p.initialize()
    with p.database() as db:
        pid = p.create(db, 'Clip with bought pin')
        w.schema(db)
        pin = dict(name='Clip pin', features=[dict(id='body', type='cylinder', args=dict(diameter=4, height=30))], tip=1,
                   manufacturing=dict(process='Purchased', purchase=dict(manufacturer='Example', mpn='Pin 4 x 30',
                                                                          catalog='https://www.ebay.de/itm/1')))
        rid = cad.commit(db, pid, dict(base=0, component='pin', message='Bought pin', definition=pin), 'Test')
        keys = lambda: {a['key'] for a in bom_tasks.get(db, pid, rid, 'mine')['items']}
        assert 'cad-destination' in keys() and any(k.startswith('shop-marketplace-') for k in keys())
        assert m.context(db, pid)['destinationNeeded']['field'] == 'country'
        state = m.stores(db, pid, rid, 'mine', 'frame', 'laser')
        assert state['destinationNeeded'] and not state['catalogs'] and not state['providers']
        db.commit()
        tools = {t.name: t for t in chat.project_tools(pid, 0, 'claude')}
        async def call(**args):
            reply = await tools['sourcing'].handler(dict(dict(process='catalog', component='', provider=''), **args))
            return json.loads(reply['content'][0]['text'])
        first = asyncio.run(call(need='pins, washers'))
        assert first['destinationNeeded'] and not first['shops'] and first['version'] == 0
        laser = asyncio.run(call(process='laser'))
        assert laser['destinationNeeded'] and not laser['shops']
        m.save_destination(db, pid, dict(version=first['version'], country='DE', buyerType='individual'))
        db.commit()
        assert 'cad-destination' not in keys() and m.context(db, pid)['destinationNeeded'] is None
        found = asyncio.run(call(need='pins, washers'))
        assert not found['destinationNeeded'] and found['plan'] and not found['uncovered']
        assert all(set(s['shipsFrom']) <= m.EU or s['reach'] == 'unknown' for s in found['shops'])
        assert all(isinstance(f['text'], str) for s in found['shops'] for f in s['flags'])
        laser = asyncio.run(call(process='laser'))
        assert laser['shops'] and all('flags' in s for s in laser['shops']) and not laser['conflicts']
        assert any(f['code'] == 'minimum-order' for s in laser['shops'] if s['id'] == 'laserteile4you' for f in s['flags'])
        # (14 Dec) a method switched off for the project (its card's switch, or the agent): the agent's sourcing tool names it in its conflicts
        m.save_method(db, pid, dict(version=m.methods(db, pid)['version'], off='laser'))
        assert asyncio.run(call(process='laser'))['conflicts'] == ['This project excludes laser cutting (its switch in Manufacturing is off).']
        m.save_method(db, pid, dict(version=m.methods(db, pid)['version'], on='laser'))
        assert not asyncio.run(call(process='laser'))['conflicts']
        panel = m.stores(db, pid, rid, 'mine', 'frame', 'laser')
        assert panel['catalogs'] and all('flags' in s and s['name'] and s['url'] for s in panel['catalogs'])
    print('PASS sourcing: catalog evidence, destination-first selection, flags, one shop for many lines, no import or '
          'marketplace over a local seller, destination needed, BOM shop checks.')


if __name__ == '__main__':
    import catalog_copy          # (12 Dec, NEXT 2.4) the suppliers repository's whole catalog in a throw-away folder, never the small fallback alone
    with tempfile.TemporaryDirectory() as tmp:
        os.environ['BOARD_WORK_DATA'] = tmp
        catalog_copy.use()
        run()
