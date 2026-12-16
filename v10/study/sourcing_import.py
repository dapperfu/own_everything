"""sourcing_import.py — turns the order-line research (3 Dec 2026, one agent per group of lines, results in a workflow journal) into model/sourcing_exact.json,
which sourcing8.py reads: for each order line its exact item (shop, direct link, what to select), the pack you must buy, the pack price read on the shop's page.
Lines are matched by their number in ORDER/order_list.csv (the agents were given those numbers).
    python sourcing_import.py <journal.jsonl> [more journals]"""
import os, sys, json, csv
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, '..')
rows = list(csv.DictReader(open(os.path.join(ROOT, 'ORDER', 'order_list.csv'), encoding='utf-8-sig')))
key_of, k_pub = {}, 0
for n, r in enumerate(rows):
    if r['Shop'].startswith('PCBWay'): continue
    if r['Kind'] == 'public kit': key_of[n] = 'public:%d' % k_pub; k_pub += 1
    elif r['Part']: key_of[n] = r['Part']
out = {}; shops = {}
for jf in sys.argv[1:]:
    for l in open(jf):
        d = json.loads(l)
        if d.get('type') != 'result' or not isinstance(d.get('result'), dict) or 'items' not in d['result']: continue
        res = d['result']; ns = sorted(int(it['n']) for it in res['items'] if str(it.get('n', '')).isdigit())
        group = res.get('group') or ('order lines %d-%d' % (ns[0], ns[-1]) if ns else 'group %d' % (len(shops) + 1))          # (12 Dec: keyed by its group, never by the agent's id)
        shops[group] = res.get('shop_choice', '')
        for it in res['items']:
            k = key_of.get(int(it['n']))
            if k is None or it.get('status') == 'not_found' or not it.get('url'): continue
            pp = it.get('price_eur_per_pack')
            if pp is None: continue
            out[k] = dict(shop=it['shop'], url=it['url'], variant=it.get('variant_to_select', ''), pack=int(it.get('pack_size') or 1), pack_price=round(float(pp), 2), how=it.get('how', 'search'),
                          status=it.get('status'), note=it.get('note', ''), title=it.get('product_title', ''), vat_included=it.get('vat_included'), ships_to_eu=it.get('ships_to_eu'))
dst = os.path.join(ROOT, 'model', 'sourcing_exact.json')
json.dump(dict(date='2026-12-03', note='exact items found by reading the shops\' pages (study/sourcing_import.py)', shops=shops, lines=out), open(dst, 'w'), indent=1, ensure_ascii=False)
print('%d lines with an exact item; %d order lines in all' % (len(out), len(key_of)))
miss = [k for k in key_of.values() if k not in out]; print('still without one: %s' % miss)
