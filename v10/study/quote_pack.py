"""quote_pack.py — the cut and bent parts of one board, sorted for getting a quote: one folder per material and thickness (the same settings for every part in it), plus quote_list.csv.
Every part has its STEP (PCBWay's instant quote only works with a 3D file) and its PDF drawing; flat parts also have their DXF. The files are copies; nothing is uploaded. FOR QUOTES ONLY until the page says CLEARED. The optional plain rear plates are left out: the standard pair is in.
Run after order_pack8.py:   python study/quote_pack.py <folder>"""
import os, sys, csv, json, shutil
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, '..'); DST = sys.argv[1]
ORDER = sys.argv[2] if len(sys.argv) > 2 else os.path.join(ROOT, 'ORDER')          # (9 Dec) or a review pack: python study/quote_pack.py <folder> ORDER/reviews/<design>
MAT = {'al6061': 'Aluminium 6061-T6', 'al5052': 'Aluminium 5052-H32', 'st235': 'Mild steel 1018'}; RETIRED = ('bar_shim', 'deck_clip', 'wheel_latch')          # parts of earlier lists that this script itself wrote here (bar_shim, deck_clip: until 1 Dec, then bought parts; wheel_latch: the latch underneath): their files may be removed
FIN = {'al6061': 'none, deburred', 'al5052': 'none, deburred', 'st235': 'zinc plated'}


def main():
    D = json.load(open(os.path.join(ROOT, 'out', 'drawings8.json'))); G = {}
    for f, d in D.items(): G.setdefault((0 if 'BEND' not in d['proc'] else 1, d['mat'], -d['t']), []).append(f)
    known = {f + e for f in list(D) + list(RETIRED) for e in ('.step', '.dxf', '.pdf')} | {'quote_list.csv', '.DS_Store'}; strange = [q for _, _, fs in os.walk(DST) for q in fs if q not in known]
    if strange: raise SystemExit('%s has files that are not from here: %s' % (DST, strange[:5]))
    os.makedirs(DST, exist_ok=True); rows, n, now = [], 0, set()
    for k, (key, fs) in enumerate(sorted(G.items()), 1):
        bent, mat, t = key[0], key[1], -key[2]; name = '%02d %s, %s, %g mm' % (k, 'bent' if bent else 'flat', MAT[mat], t); os.makedirs(os.path.join(DST, name), exist_ok=True); now.add(name)
        for f in sorted(fs):
            d = D[f]; src = os.path.join(ORDER, '2 PCBWay bent parts' if bent else '1 PCBWay flat parts'); files = [f + '.step', f + '.pdf'] + ([] if bent else [f + '.dxf'])
            sub = next((s_ for s_ in ('', 'cut in the panels (drawings only)', 'public kit only') if os.path.exists(os.path.join(src, s_, f + '.pdf'))), '')          # (11 Dec: order_pack8's subfolders)
            for q in files: shutil.copy2(os.path.join(ROOT, 'cad', 'step', q) if q.endswith('.step') else os.path.join(src, sub, q), os.path.join(DST, name)); n += 1
            ft = d['features']; rows.append([name, files[0], files[1], d['qty'], 10 * d['qty'], MAT[mat], '%g' % t, FIN[mat], ft.get('thread', 0), ft.get('countersink', 0), ft.get('pem', 0), 'yes' if bent else 'no'])
    with open(os.path.join(DST, 'quote_list.csv'), 'w', newline='', encoding='utf-8-sig') as fh:
        w = csv.writer(fh); w.writerow(['Folder', 'Upload this', 'Attach this drawing', 'Pieces for 1 board', 'Pieces for 10 boards', 'Material', 'Thickness (mm)', 'Finish', 'Threads per piece', 'Countersinks per piece', 'Pressed-in nuts per piece', 'Bent']); w.writerows(rows)
    for q in os.listdir(DST):                                      # a folder of an older list (every file in it is one of these parts': checked above)
        if os.path.isdir(os.path.join(DST, q)) and q not in now: shutil.rmtree(os.path.join(DST, q)); print('removed the old folder "%s"' % q)
    print('QUOTE PACK: %d folders, %d kinds, %d pieces for one board, %d files, in %s' % (len(G), len(rows), sum(r[3] for r in rows), n, DST))


if __name__ == '__main__': main()
