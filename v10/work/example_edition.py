"""example_edition.py — which example this checkout shows: v10/example.json, written into the public tree when it is built.
Without the file (a development checkout) nothing changes: the example is the folding board with both kits. With it, the example is the
edition it names: {"name": "Universal Commuter", "maker": "Own Everything", "kits": ["public"], "rear": "plain", "brief": "..."}.
  kits  the kits the example offers, the first one shown; one kit means no kit switch anywhere and no other kit's parts, guides or lines
  rear  the rear plates shown first (the switch between the plain and the kickstand frame plates stays)
The dashboard names the example's project from it (projects.py), the page build keeps only its kits (page/build8.py, page/assembly8.py)
and the page reads it from its data (DATA.edition: review8.js, workshop.js). Stdlib only."""
import json
import os

PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'example.json')
KITS = ('mine', 'public')                      # (the board's two kits: the personal one and the public one)
REARS = ('frame', 'plain')


def load(path=None):
    """the edition, or None: a dict with a name, its kits among KITS (at least one) and its rear plates among REARS"""
    try:
        with open(path or PATH, encoding='utf-8') as f: d = json.load(f)
    except (OSError, ValueError):
        return None
    if not isinstance(d, dict) or not isinstance(d.get('name'), str) or not d['name'].strip(): return None
    kits = [k for k in (d.get('kits') or KITS) if k in KITS]
    return dict(d, kits=kits or list(KITS), rear=d.get('rear') if d.get('rear') in REARS else 'frame')


def name(default, path=None):
    d = load(path)
    return d['name'] if d else default


def kits(default=KITS, path=None):
    d = load(path)
    return tuple(d['kits']) if d else tuple(default)


def _drop_kits(x, gone):
    """a copy of x without the dict entries of the kits that are gone: a key that is the kit ('mine') or one of its variants ('mine-frame')"""
    if isinstance(x, dict):
        return {k: _drop_kits(v, gone) for k, v in x.items() if not (isinstance(k, str) and (k in gone or k.split('-')[0] in gone))}
    if isinstance(x, list):
        return [_drop_kits(v, gone) for v in x]
    return x


def page_data(data, path=None):
    """the board page's data (page/build8.py's DATA2) for the edition: the parts of its kits only (with one kit, no part carries a kit tag,
    so the page shows no kit switch), no guide, analysis profile or wiring of another kit, no order line of another kit only, and the edition
    itself (DATA.edition: its name, kits and first rear plates). Unchanged without an edition."""
    d = load(path)
    if not d: return data
    gone = [k for k in KITS if k not in d['kits']]
    out = _drop_kits(data, gone) if gone else dict(data)
    parts = out.get('parts') or {}
    keep = [p for p in parts.get('parts', []) if p.get('kit') in (None, *d['kits'])]
    if len(d['kits']) == 1:
        keep = [{k: v for k, v in p.items() if k != 'kit'} for p in keep]
    ids = {p['id'] for p in keep}
    out['parts'] = dict(parts, parts=keep)
    R = out.get('review')
    if isinstance(R, dict) and 'mine' in gone and isinstance(R.get('lines'), list):
        old = R['lines']; new, where = [], {}
        for i, line in enumerate(old):
            if isinstance(line, dict) and str(line.get('what', '')).upper().startswith(('YOUR KIT ONLY', 'PERSONAL KIT ONLY')): continue          # (the public tree's sourcing8 says PERSONAL)
            where[i] = len(new); new.append(line)
        pi = {}
        for pid, ref in (R.get('pi') or {}).items():
            if pid not in ids: continue
            ref = dict(ref)
            if 'l' in ref:
                if ref['l'] not in where: ref.pop('l')
                else: ref['l'] = where[ref['l']]
            if ref: pi[pid] = ref
        out['review'] = dict(R, lines=new, pi=pi)
    out['edition'] = dict(name=d['name'], maker=d.get('maker', ''), kits=d['kits'], rear=d['rear'])
    return out


if __name__ == '__main__':
    print(json.dumps(load() or {'edition': None, 'file': PATH}, indent=1))
