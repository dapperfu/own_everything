"""mass8.py — the V8 board's weight, part by part, and its centre of gravity (riding), from the CAD. Writes ../out/mass8.json.
Parts with a known weight use it, the others volume x density; wires get a length x weight per metre. Stops with an error if the board is heavier than the stress runs assume
(design8's LOADS 'board')."""
import sys, os, json
from collections import defaultdict
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', 'model'))
import cad8, cad8_bay as BAY
from cad8_base import DES, W, XH

DENS = dict(al6063=2.70, al6061=2.70, al5052=2.68, st235=7.85, ss304=7.93, steel=7.85, pa12=1.01, pmma=1.19, rubber=1.1, dyneema=0.97)          # g/cm3
WIRE = {2.4: 10.0, 2.5: 10.0, 3.0: 22.0, 3.5: 20.0, 4.0: 38.0, 4.2: 41.0, 5.0: 62.0, 6.0: 99.0, 9.0: 120.0, 10.6: 190.0}   # (9 Dec) 6.0: the main fuse holder's 8 AWG UL1015 leads (Optifuse LPX-01B-8R): copper 8.37 mm² = 74 g/m, PVC wall to Ø6.0 about 25 g/m                    # g per metre, by outside diameter


def main():
    P = [p for p in cad8.build() if p.id != 'bayf'] + public_kit(); wl = {'w_' + w['id']: w['cut_mm'] / 1000.0 * WIRE[w['od_mm']] / 1000.0 for w in BAY.WIRES}; rows = []; unknown = []
    for p in P:
        m = wl.get(p.id, p.mass)
        if m is None: m = p.shape.Volume() * 1e-6 * DENS[p.mat] if p.mat in DENS else None
        if m is None: unknown.append(p.id); continue
        c = p.shape.Center(); rows.append((p, m, c))
    tot = sum(m for _, m, _ in rows); cg = [sum(m * getattr(c, k) for _, m, c in rows) / tot for k in 'xyz']
    g = defaultdict(float)
    kind = lambda p: 'the public kit (packs, controller, tray, its wires and parts)' if p.proc == 'PUBLIC' else 'bought whole (motor, wheels, receiver)' if p.proc == 'REUSE' else 'decks' if p.id.startswith('deck_') else 'rails' if p.id.startswith('rail_') else 'other cut or bent parts' if p.proc in ('LASER', 'LASER+BEND') else \
        'printed parts' if p.proc == 'PRINT' else 'wiring' if p.proc == 'HARNESS' else 'steering bearing and bars' if p.bom in ('RU85', 'bar20', 'pin20', 'pin16') else 'screws, nuts, washers' if p.proc is None or str(p.bom).startswith(('screws', 'washer', 'nyloc', 'fnut', 'hnut', 'tnut')) else 'other bought parts'
    for p, m, _ in rows: g[kind(p)] += m
    half = defaultdict(float)
    for p, m, c in rows: half['rear' if c.x < XH else 'front'] += m
    for k, v in sorted(g.items(), key=lambda kv: -kv[1]): print('%-46s %6.2f kg' % (k, v))
    print('total %.2f kg; centre of gravity x %.0f (hinge at %.0f, wheels at 0 and %.0f), y %.0f, z %+.1f; rear half %.1f kg, front half %.1f kg' % (tot, cg[0], XH, W, cg[1], cg[2], half['rear'], half['front']))
    if unknown: print('no weight known: %s' % unknown)
    for p, m, _ in sorted(rows, key=lambda r: -r[1])[:14]: print('   %-12s %5.0f g' % (p.id, m * 1000))
    lim = DES['LOADS']['board']; ok = tot <= lim and not unknown
    print('MASS: %.2f kg, the stress runs assume %.1f kg: %s' % (tot, lim, 'pass' if ok else 'FAIL'))
    bodies = defaultdict(float)
    for p, m, _ in rows: bodies[p.body] += m          # (springs10.py: the steering's stability with these masses)
    json.dump(dict(total_kg=round(tot, 3), cg=[round(v, 1) for v in cg], groups={k: round(v, 3) for k, v in g.items()}, rear_kg=round(half['rear'], 2), front_kg=round(half['front'], 2), assumed_kg=lim, unknown=unknown,
                   bodies={k: round(v, 3) for k, v in sorted(bodies.items())}),
              open(os.path.join(HERE, '..', 'out', 'mass8.json'), 'w'), indent=1); return 0 if ok else 1


# (the public board) the public kit's parts and wires, which the CAD keeps beside the board (model/cad8_public.py). A weight read on a listing where
# there is one (the packs: iFlight's 430 g); otherwise the part's volume times a density, estimated: EST
PUBLIC_DENS = dict(printed=1.01, foam=0.30, pad=2.0, vhb=1.0, rubber=1.1, steel=7.93, electronics=1.5, controller=2.0, al5052=2.68)          # g/cm3 (EST but printed PA12 and the sheet)


PUBLIC_KIND = (('pack_', None), ('tray', 'printed'), ('btnguard', 'printed'), ('carrierseal', 'rubber'), ('carrierclip', 'steel'), ('carrier', 'printed'), ('btngasket', 'rubber'),
               ('foam', 'foam'), ('pub_tpad', 'pad'), ('pad_', 'pad'), ('ctrl_vhb', 'vhb'), ('ctrl_leads', 'electronics'), ('ctrl', 'controller'))


PACK_KG = 0.430                                                      # iFlight Fullsend 6S 4000 mAh, its listing (cad8_public.PACK)


BUTTON_KG = 0.015                                                    # the Ubox's latching button with its lead, as the CAD's other metal Ø16 button (EST)


def public_kit():
    """the public kit's parts and wires as the parts this script weighs: [part-like objects with id, shape, mass (kg), proc 'PUBLIC', bom, body]"""
    from types import SimpleNamespace as NS
    import cad8_bay as BAY_, cad8_public as PK
    out = []
    def one(i, shape, kg, bom): out.append(NS(id=i, shape=shape, mass=kg, mat=None, proc='PUBLIC', bom=bom, body='rear', name=i))
    panel = BAY_.front_panel(public=True)
    one('bayf@public', panel.shape, panel.shape.Volume() * 1e-6 * PUBLIC_DENS['al5052'], 'bayfront')          # (the panel the board is built with)
    for k, s in PK.parts().items():
        if k.startswith('pack_'): kg = PACK_KG
        elif k == 'button': kg = BUTTON_KG
        else: kg = s.Volume() * 1e-6 * PUBLIC_DENS[next((d for p_, d in PUBLIC_KIND if k.startswith(p_)), None) or 'electronics']
        one('pub_' + k, s, kg, 'public_' + k.split('_')[0])
    for h in PK.harness():
        if h.get('group') == 'pack': continue                        # (a pack's own leads: in its weight)
        if h.get('cond_mm') is None: kg = h['shape'].Volume() * 1e-6 * PUBLIC_DENS['electronics']          # (an in-line item: a fuse holder, a splice)
        else: kg = h['cut_mm'] / 1000.0 * WIRE[min(WIRE, key=lambda d: abs(d - h['od_mm']))] / 1000.0          # (a wire: its cut length, by the nearest outside diameter)
        one('pub_' + h['id'], h['shape'], kg, 'wiring')
    return out


if __name__ == '__main__': sys.exit(main())
