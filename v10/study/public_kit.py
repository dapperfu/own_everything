"""public_kit.py — The second kit (V8, kept in V9): the same frame with parts anyone can buy, in the battery bay where the personal kit's battery, controller and switch go.
1. Builds the public kit's parts and its printed tray in the bay, in the rear half's frame (model/cad8_public.py: the layout and its reasons).
2. Checks them against every part that stays (the personal kit's parts are taken out): no overlap parked, at least MIN_GAP from anything that moves while folding; no overlap with each other.
3. The foam by force: each pad squeezed 12 to 40 %, 25 N or less a pad, 20 to 30 N on each pack, 130 N or less in all (the pan's seal: the pan carries it), the sensor's finger at least
   1 N (the soft pad grade, taken as linear: cad8_public.FOAM_K). The temperature sensor touches all four packs (0.1 mm or less, no overlap). Every part that stands proud of the front
   panel, in both kits (4 Dec: the display's bezel, the charge port with its cap, the button, the jack, the pan's front edge, the foam strip on the panel's top edge; until 4 Dec the port only)
   keeps 36.5 mm from the grip's axis: a 20 mm finger wrapped round the 33 mm grip.
4. (4 Dec) The packs' heat path: each pack's top on its thermal pad against the deck (pub_tpad_1..4: their size for study/heat8.py). Each pack's own leads reach their plugs: each route (less
   what is drawn inside the plug) is no longer than the shortest length listed for that lead (cad8_public.LEAD, BALD).
5. Writes the printed parts as STL (cad/stl/public_*.stl) and ../out/public_kit.json (the checks, for the page). Exits 1 if anything overlaps or comes too close.

Where everything sits (4 Dec, the box 61 mm inside): see cad8_public's docstring. The packs lie against the deck on their pads, pressed up by foam on the printed tray, which stands on the pan and
carries the charging and fuse parts under them; their plugs hang at their ends; the controller (VHB and a thermal pad) is fixed on the left side plate (9 Dec, option 1: no switch;
the Ubox's latching button recessed in its printed guard on the panel)."""
import sys, os, json, math
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, '..'); sys.path.insert(0, os.path.join(ROOT, 'model'))
import numpy as np, cadquery as cq
import cad8, kin8, cad8_mid as M, cad8_front as FR, cad8_bay as BAY, cad8_latch as LATCH, cad8_public as PUB
from cad8_base import box, cyl, YDU, ZR0, ZR1, SIDE_IN, SIDE, SEAL, Y_HK, TAPE_T
from cad8_public import PACK, PX, PZ, PY0, PACKS, CTRL, parts, mine          # (V9: the parts live in model/cad8_public.py, so the viewer can show them)

MIN_GAP = 1.0                                                        # mm to anything that moves
FOAM_LIM = dict(squeeze=(0.12, 0.40), pad=25.0, pack=(20.0, 30.0), total=130.0, finger=1.0)          # (4 Dec, fit review I1: the pan's seal was checked with these loads, at rest and at 7 g)
FINGER = 16.5 + 20.0                                                 # the grip's radius plus a 20 mm finger round it: what the port must keep clear of, from the grip's axis
TOUCH, TOUCH_CAD = PUB.TOUCH, PUB.TOUCH_CAD          # (4 Dec: the public parts that may touch: in cad8_public)
SKIP = set()          # (until 9 Dec: the switch's front 5 mm on the corner's butyl tape, and the fuse shelf's leg on the panel flange's tape; option 1 has neither)


def main():
    from OCP.BRepExtrema import BRepExtrema_DistShapeShape
    from OCP.gp import gp_Trsf
    A = cad8.build(); kin8.set_lock(M.LOCK_A, M.LK['rel'], M.LOCK_TWIST); kin8.set_latch(LATCH.LT['travel'], LATCH.LT['moves'])
    P = parts(); out = [p.id for p in A if mine(p)]
    PB = {k: (box(*[getattr(v.BoundingBox(), q) for q in ('xmin', 'xmax', 'ymin', 'ymax', 'zmin', 'zmax')]) if k.startswith('pack_') else v) for k, v in P.items()}          # (distances: each pack as its box, which encloses the rounded pack: on the safe side, and fast)
    public_panel=BAY.front_panel(public=True); public_panel.id='bayf'
    keep = [p for p in A if not mine(p)] + [public_panel]; bad = []

    def mv(sh, T):
        R = T[:3, :3]
        if np.allclose(R @ R.T, np.eye(3), atol=1e-9):
            t = gp_Trsf(); t.SetValues(*[float(T[i, j]) for i in range(3) for j in range(4)]); return sh.moved(cq.Location(t))
        # (9 Dec) a pose that stretches: the push-out spring's band (kin8 'ribbon': it coils up as the wheel moves out) and the latch springs. gp_Trsf
        # cannot hold a scale (it orthogonalises the matrix) and drew the band inside the bay's nose at 176-180 degrees of fold, where it never is
        # (folded it lies at x 239, y 52..68); collide8 moves meshes by the whole matrix. The same here, exactly:
        from OCP.gp import gp_GTrsf, gp_Mat, gp_XYZ
        from OCP.BRepBuilderAPI import BRepBuilderAPI_GTransform
        g = gp_GTrsf(); g.SetVectorialPart(gp_Mat(*[float(R[i, j]) for i in range(3) for j in range(3)])); g.SetTranslationPart(gp_XYZ(*[float(T[i, 3]) for i in range(3)]))
        return cq.Shape.cast(BRepBuilderAPI_GTransform(sh.wrapped, g, True).Shape())

    def gap_bbs(a, b): return max(a.xmin - b.xmax, b.xmin - a.xmax, a.ymin - b.ymax, b.ymin - a.ymax, a.zmin - b.zmax, b.zmin - a.zmax)

    def gap_bb(a, b): return gap_bbs(a.BoundingBox(), b.BoundingBox())

    def dist(a, b): d = BRepExtrema_DistShapeShape(a.wrapped, b.wrapped); d.Perform(); return float(d.Value())

    print('the stress model\'s front panel, replaced by the public panel: %s' % ', '.join(out))
    # 1. parked: each public part against each other and against everything that stays
    ids = sorted(P); near = []
    for i, a in enumerate(ids):
        for b in ids[i + 1:]:
            if gap_bb(P[a], P[b]) > 2.0: continue
            contact=P[a].intersect(P[b])
            # Smooth catalogue screw and nut solids overlap only inside the engaged M5 thread.
            if a.startswith('sidefix_nut_') and b==a.replace('_nut_','_screw_'):
                station=int(a.rsplit('_',1)[1])-1;x,y=BAY.VESC_SCREWS[station]
                bearing=-ZR1-BAY.L.DIN125[5][2]
                thread=cyl(2.501,(x,y,bearing+0.001),(x,y,bearing-BAY.L.DIN985[5][1]-0.001))
                contact=contact.cut(thread)
            v = contact.Volume()
            if v > 0.05: bad.append('%s overlaps %s by %.2f mm3' % (a, b, v))
            elif frozenset((a, b)) not in TOUCH: near.append((round(dist(P[a], P[b]), 2), a, b))
    T0 = kin8.poses({}); PBB = {k: v.BoundingBox() for k, v in P.items()}          # (4 Dec: every box computed once, not once per pair: the same numbers, an hour faster)
    K0 = [(p, mv(p.shape, T0[p.body])) for p in keep]; K0 = [(p, s, s.BoundingBox()) for p, s in K0]
    for a in ids:
        for p, s, sb in K0:
            if gap_bbs(PBB[a], sb) > 3.0 or (a, p.id) in SKIP: continue
            if (a, p.id) == ('tray', 'pan'):
                if P[a].intersect(s).Volume() > 0.05: bad.append('the tray overlaps the pan')
                continue
            v = P[a].intersect(s).Volume()
            if v > 0.05: bad.append('%s overlaps %s by %.2f mm3' % (a, p.id, v))
            else:
                d = dist(PB[a], s); near.append((round(d, 2), a, p.id))
                if d < 0.295 and (a, p.id) not in TOUCH_CAD: bad.append('%s is %.2f mm from %s (needs 0.3)' % (a, d, p.id))
    near.sort(key=lambda q: q[0]); print('nearest, parked: %s' % ', '.join('%s-%s %.2f mm' % (b, c, a) for a, b, c in near[:10]))
    # 2. while the board folds, the front half and the head come past the bay
    lo = {}
    for f in list(range(0, 181, 10)) + [165, 172, 176, 178]:
        T = kin8.poses(dict(fold=float(f), hlock=1.0, wheel=1.0))
        for p in keep:
            if p.body in ('rear', 'rwheel', 'grip', 'hookl', 'hookr'): continue
            s = mv(p.shape, T[p.body]); sb = s.BoundingBox()
            for a in ids:
                if gap_bbs(PBB[a], sb) > MIN_GAP + 1.0: continue
                d = dist(PB[a], s)
                if d < lo.get((a, p.id), (99.0, 0))[0]: lo[(a, p.id)] = (d, f)
    for (a, i), (d, f) in lo.items():
        if d < MIN_GAP: bad.append('%s comes within %.2f mm of %s at %d degrees of fold (needs %.1f)' % (a, d, i, f, MIN_GAP))
    print('nearest to moving parts: %s' % (', '.join('%s-%s %.1f mm at %d°' % (a, i, d, f) for (a, i), (d, f) in sorted(lo.items(), key=lambda q: q[1][0])[:5]) or 'nothing comes within %.0f mm' % (MIN_GAP + 1.0)))
    # 3. the foam: each piece squeezed to 60 to 88 % of its sheet (the 25 mm blocks' 15 to 22 mm until 4 Dec, when the packs went 6 mm lower and the foam went under the BMS, the hub and the
    # switch); the printed tray as STL
    air = YDU - (PY0 + PACK[2]); pads = {k: [round(v, 1) for v in (b.xlen, b.zlen, b.ylen)] for k, b in ((k, P[k].BoundingBox()) for k in sorted(P) if k.startswith('pub_tpad'))}
    print('the packs\' thermal pads (%.1f mm under the deck): %s' % (air, ', '.join('%s %.0f x %.0f x %.1f' % (k, *v) for k, v in pads.items())))
    if any(abs(v[2] - air) > 0.01 for v in pads.values()) or len(pads) != 4: bad.append('the packs\' thermal pads do not fill the %.1f mm between the packs and the deck' % air)
    sq = PUB.foam_squeeze(); L = FOAM_LIM; per = {}
    for nm, t, g, F, pk in sq:
        print('  %s: %.0f mm foam drawn squeezed to %.1f mm (%.0f %% squeeze): %.1f N' % (nm, t, g, 100.0 * (1.0 - g / t), F))
        if not L['squeeze'][0] - 1e-6 <= 1.0 - g / t <= L['squeeze'][1] + 1e-6: bad.append('%s: %.0f mm foam squeezed to %.1f: it needs %.0f to %.0f %% squeeze' % (nm, t, g, 100 * L['squeeze'][0], 100 * L['squeeze'][1]))
        if F > L['pad'] + 1e-6: bad.append('%s presses with %.1f N (%.0f N or less a pad)' % (nm, F, L['pad']))
        if nm in PUB.FOAM_PACK: per[PUB.FOAM_PACK[nm]] = per.get(PUB.FOAM_PACK[nm], 0.0) + F
    F_c = 0.0; F_all = sum(q[3] for q in sq)          # (4 Dec: no foam on the controller: it is on VHB)
    print('  foam on each pack: %s; in all %.0f N (on the pan, with the tray\'s weight)' % (', '.join('pack %d %.1f N' % kv for kv in sorted(per.items())), F_all))
    for k in (1, 2, 3, 4):
        if not L['pack'][0] - 1e-6 <= per.get(k, 0.0) <= L['pack'][1] + 1e-6: bad.append('pack %d is held down by %.1f N of foam (needs %.0f to %.0f N)' % (k, per.get(k, 0.0), *L['pack']))
    if F_all > L['total'] + 1e-6: bad.append('the foam presses with %.0f N in all (%.0f N or less: the pan\'s seal)' % (F_all, L['total']))
    if dict((q[0], q[3]) for q in sq).get('foam_n', 0.0) < L['finger']: bad.append('the sensor\'s finger presses with less than %.1f N' % L['finger'])
    # 4. the temperature sensor touches the four packs (4 Dec, electrical review: it lay 3.5 mm above them)
    ntc = {('pack_%d' % k): (round(dist(P['ntc'], P['pack_%d' % k]), 3), P['ntc'].intersect(P['pack_%d' % k]).Volume()) for k in (1, 2, 3, 4)}
    print('  the sensor to the packs: %s' % ', '.join('%s %.2f mm' % (k, v[0]) for k, v in sorted(ntc.items())))
    for k, (d, v) in ntc.items():
        if d > 0.1 or v > 1e-3: bad.append('the temperature sensor is %s %s (it must touch it: 0.1 mm or less, no overlap)' % ('%.2f mm from' % d if v <= 1e-3 else 'inside', k))
    # 5. the hand hole (4 Dec, fit review I3; extended 4 Dec to every part that stands proud of the front panel, in both kits): what is in front of the panel's outer face, inside the
    #    box's front outline (the pan's underside to the deck, the panel's width), keeps a finger's room from the grip's axis
    from cad8_base import XH, Y0, YKB
    axis = cq.Edge.makeLine(cq.Vector(XH, Y0, -70.0), cq.Vector(XH, Y0, 70.0)); x1 = BAY.XPAN1

    def proud(sh):
        b = sh.BoundingBox()
        return b.xmax > x1 + 0.05 and b.xmin < x1 + 1.0 and b.ymax > YKB and b.ymin < YDU - 0.01 and b.zmax > BAY.ZL_L[0] and b.zmin < BAY.ZL_R[1]
    grip = {'%s (board)' % p.id: round(dist(p.shape, axis), 2) for p in A if p.body == 'rear' and p.id != 'bayf' and proud(p.shape)}
    grip.update({'%s (public)' % k: round(dist(s, axis), 2) for k, s in P.items() if proud(s)})
    print('  in front of the front panel, to the grip\'s axis: %s (needs %.1f)' % (', '.join('%s %.2f mm' % kv for kv in sorted(grip.items(), key=lambda q: q[1])), FINGER))
    for k, d in grip.items():
        if d < FINGER: bad.append('%s is %.2f mm from the grip\'s axis: a hand round the grip needs %.1f' % (k, d, FINGER))
    if not any(k.startswith('carrier') for k in grip): bad.append('the finger check found no charge carrier in front of the panel')
    # (the public board) the stress runs model the front panel with one cut-out more and a shorter bottom flange ('bayf', never made): every stress
    # result holds for the public panel only if that panel lies inside it (no material of the stress model's panel outside the public one)
    fe_out = BAY.front_panel(public=False).shape.cut(public_panel.shape).Volume()
    print('  the stress model\'s front panel outside the public panel: %.3f mm3' % fe_out)
    if fe_out > 0.5: bad.append('the stress model\'s front panel has %.1f mm3 outside the public panel: the stress runs do not hold for it' % fe_out)
    # Charging on the stationary, open board. Sweep a conservative 18 mm diameter plug
    # (46 mm molded length plus approach). The installed port and cap are removed from the sweep.
    probe=BAY.connector_cylinder(9,BAY.CHARGE_SEAT+10,BAY.CHARGE_SEAT+90)
    checked={p.id:s for p,s,_ in K0}
    checked.update({k:s for k,s in P.items() if k!='gx12'})
    approach={k:round(dist(probe,s),3) for k,s in checked.items() if gap_bb(probe,s)<3}
    if not approach or min(approach.values())<0.5:bad.append('Check straight charger insertion: '+str(approach))
    print('  straight plug insertion, closest parts:',approach)
    # 6. (4 Dec) each pack's own leads reach their plugs: each route, less what is drawn inside the plug, is no longer than the shortest length listed for it (XT60 lead 100 mm, balance 40)
    reachL = {}
    for h in PUB.harness():
        if h.get('lead_L'):
            need = h['route_mm'] - h['into']; reachL[h['id']] = (round(need, 1), h['lead_L'])
            if need > h['lead_L'] - 1e-6: bad.append('%s needs %.1f mm of lead to reach its plug: the shortest listed is %.0f' % (h['id'], need, h['lead_L']))
    print('  the packs\' leads to their plugs (mm used / shortest listed): %s' % ', '.join('%s %.1f/%.0f' % (k, *v) for k, v in sorted(reachL.items())))
    os.makedirs(os.path.join(ROOT, 'cad', 'stl'), exist_ok=True)
    for f in ('public_controller_clamp.stl',):
        if os.path.exists(os.path.join(ROOT, 'cad', 'stl', f)): os.remove(os.path.join(ROOT, 'cad', 'stl', f))          # (V9 final: no clamps)
    cq.exporters.export(cq.Workplane('XY').newObject([P['tray']]), os.path.join(ROOT, 'cad', 'stl', 'public_pack_tray.stl'), tolerance=0.05, angularTolerance=0.1)
    mass = {'tray': round(P['tray'].Volume() * 1.0e-3 * 1.01)}                  # PA12: 1.01 g/cm3
    res = dict(ok=not bad, problems=bad, taken_out=out, nearest=near[:6], pad_mm=round(air, 1), pads=pads, foam=[[nm, t, round(g, 1), round(F, 1)] for nm, t, g, F, pk in sq], foam_per_pack={k: round(v, 1) for k, v in per.items()}, foam_ctrl_N=round(F_c, 1), foam_total_N=round(F_all, 1),
               ntc_mm={k: v[0] for k, v in ntc.items()}, plug_approach_mm=approach,cap_to_grip_mm=round(dist(P['gx12'],axis),2),port_to_grip_mm=grip, proud_to_grip_mm=grip, finger_mm=FINGER, leads_mm=reachL, tray_g=mass['tray'], pack=dict(size=PACK, name='iFlight Fullsend 6S 4000 mAh', wh=88.8, g=430, leads_min_mm=dict(xt60=PUB.LEAD['L'], balance=PUB.BALD['L'])),
               moving=[[a, i, round(d, 2), f] for (a, i), (d, f) in sorted(lo.items(), key=lambda q: q[1][0])[:6]])
    json.dump(res, open(os.path.join(ROOT, 'out', 'public_kit.json'), 'w'), indent=1)
    for q in bad: print('FAIL: ' + q)
    print('PUBLIC KIT: %s (tray %d g)' % ('pass' if not bad else 'FAIL, %d problems' % len(bad), mass['tray'])); return 1 if bad else 0


if __name__ == '__main__': sys.exit(main())
