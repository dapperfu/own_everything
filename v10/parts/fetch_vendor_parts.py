#!/usr/bin/env python3
"""fetch_vendor_parts.py — downloads the vendor CAD files the folding board example needs but may not ship, straight from their makers,
and checks each one is the exact file the board was designed with (SHA-256). Stdlib only.
  python3 v10/parts/fetch_vendor_parts.py          fetch what is missing (a file already here and correct is left alone)
  python3 v10/parts/fetch_vendor_parts.py --check  only say what is missing or different (exit 1 then)
Each file keeps its maker's terms: it is for building this example, not for passing on."""
import hashlib, io, os, sys, urllib.request, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
PARTS = [
    dict(file='Motedis_ALUBR20.step', what='Motedis ALUBR20 aluminium angle (the deck brackets)', page='https://www.motedis.com/part/ALUBR20',
         url='https://www.motedis.com/shop/products_files/Motedis_ALUBR20.zip', member='Motedis_ALUBR20.stp',
         sha256='fea4d2cbb051ed0eb809cc24492df3dfb6c7690200708ef4784780a4d0d669c7'),
]


def sha(b): return hashlib.sha256(b).hexdigest()


def current(p):
    f = os.path.join(HERE, p['file'])
    try:
        with open(f, 'rb') as h: return sha(h.read()) == p['sha256']
    except OSError: return False


def fetch(p):
    req = urllib.request.Request(p['url'], headers={'User-Agent': 'own-everything-fetch/1'})
    with urllib.request.urlopen(req, timeout=60) as r: blob = r.read(20 * 1024 * 1024)
    with zipfile.ZipFile(io.BytesIO(blob)) as z: data = z.read(p['member'])
    if sha(data) != p['sha256']:
        raise ValueError('%s: the maker\'s file has changed since the board was designed (SHA-256 %s, expected %s). Compare it with %s before using it.'
                         % (p['file'], sha(data)[:16], p['sha256'][:16], p['page']))
    tmp = os.path.join(HERE, p['file'] + '.tmp')
    with open(tmp, 'wb') as h: h.write(data)
    os.replace(tmp, os.path.join(HERE, p['file']))


def main():
    check = '--check' in sys.argv[1:]; bad = 0
    for p in PARTS:
        if current(p): print('ok       %s' % p['file']); continue
        if check: print('missing  %s (%s): python3 v10/parts/fetch_vendor_parts.py' % (p['file'], p['what'])); bad += 1; continue
        try: fetch(p); print('fetched  %s from %s' % (p['file'], p['url']))
        except (OSError, ValueError, KeyError, zipfile.BadZipFile) as e: print('FAILED   %s: %s' % (p['file'], e)); bad += 1
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
