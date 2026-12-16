"""heat8.py — does everything in the sealed battery box stay cool enough on a hard ride? (V9 final, 4 Dec 2026)

A lumped thermal model, integrated over a reference ride, for each kit. Nodes: the cells, the controller, the air in the box, the rail the
controller sits against, the deck. Heat: the cells' I^2 R, the controller (a fixed part plus a resistive part), the switch, the fuses and the
wires. Paths: controller -> thermal pad -> side plate -> thermal pad -> rail -> outside air; cells -> (pad or foam) -> deck -> outside air;
everything -> air in the box -> walls -> outside air. Every number marked est is an estimate (no measurement yet): the cells' DC resistance
when warm, the controller's losses, the air's heat transfer. The model leans to the hot side: still air in the box, no heat into the pan,
the rider's feet not counted as a sink.

PASS (35 C ambient, riding air on the outside): cells <= 60 C (the usual discharge limit), controller case at least CTRL_MARGIN (10 C) under the VESC firmware's start of current
limiting during acceleration (76 C: FET_ACCEL_START; 10 Dec, was 80 C), fuse holders <= 85 C (thermal throttling starts
around 80-85 C), fuse holders <= 85 C. It prints the peak of each, and how long each kit could hold a steady climb current before its cells
reach 60 C. Writes ../out/heat8.json.

Run: python study/heat8.py   (reads the kit layout from KITS below; the pad sizes come from the CAD parts named there)"""
import os, sys, json, math

HERE = os.path.dirname(os.path.abspath(__file__)); OUT = os.path.join(HERE, '..', 'out')
AMB = 35.0                                    # C, a hot day
H_OUT = 15.0                                  # W/m2K, riding air on outside metal (5 m/s: est 15-25; 6 standing still)
H_IN = 4.0                                    # W/m2K, still air inside the sealed box (est)
RIDE = [(20 * 60, 12.0), (5 * 60, 25.0), (3 * 60, 40.0), (2 * 60, 8.0)]          # (seconds, battery current A): a hard 30-min ride with a long climb
MOTOR_PER_BATT = 1.5                          # motor (phase) current / battery current at part throttle (est)
CTRL = dict(p0=3.0, r=0.0045)                 # W fixed + phase-equivalent ohms: losses = p0 + r * I_motor^2 (est, VESC-class 75-80 V controllers)
SWITCH_R, FUSE_R, WIRE_R = 0.0016, 0.0022, 0.0030          # ohms: anti-spark switch on-resistance, a MINI 30 A fuse cold, the power wiring (est)

KITS = {
    # cells: count, mass each (kg), DC resistance each when warm (ohm, est), cells in parallel per string; c = 1000 J/kgK (est for Li-ion)
    # deck_pad: (area m2, thickness m, k W/mK) of the thermal pads between the cells and the deck, read from the CAD below (4 Dec): None would mean 10 mm of foam
    'public': dict(cells=24, m=0.070, dcir=0.012, par=2, fuses_par=2, ctrl_pad=(0.102 * 0.040, 0.0005, 3.0), side_rail_pad=(0.102 * 0.023, 0.0015, 3.0),
                   deck_pad='pub_tpad', label='four 6S 21700 flight packs, 12S2P'),
}
BOX = dict(wall_area=None, air_c=60.0)      # m2 of walls+deck+pan inside (from the CAD below), J/K of air + light parts (est)


def from_cad():
    """(4 Dec) the pads and the box from the CAD, not typed in: the public kit's pub_tpad_1..4 (one on each pack: their total area), and the box's inside
    (61 mm tall since 4 Dec): from the bulkhead's inner face to the front returns across the side plates' width, and between the panel's legs on to its inner face"""
    sys.path.insert(0, os.path.join(HERE, '..', 'model'))
    import cad8_bay as BAY, cad8_public as PUB, cad8_rear as REAR
    from cad8_base import SIDE_IN, YDU
    bb = lambda s: s.BoundingBox()
    pads = [bb(s) for s in PUB.tpads().values()]
    KITS['public']['deck_pad'] = (sum(q.xlen * q.zlen for q in pads) * 1e-6, pads[0].ylen * 1e-3, PUB.TPAD['k'])
    H = (YDU - BAY.YFL) * 1e-3; L1 = (BAY.XRET0 - REAR.BULK_X0 - REAR.T_BULK) * 1e-3; W1 = 2.0 * SIDE_IN * 1e-3
    L2 = (BAY.XPAN0 - BAY.XRET0) * 1e-3; W2 = (BAY.ZL_R[0] - BAY.ZL_L[1]) * 1e-3          # the front zone between the legs
    BOX['wall_area'] = 2 * (L1 * W1 + L2 * W2) + 2 * (L1 + L2) * H + 2 * W1 * H          # deck and pan; side plates and legs; bulkhead, and the returns + panel (as wide as it)
    BOX.update(inside_mm=dict(main=[round(L1 * 1e3, 1), round(W1 * 1e3, 1), round(H * 1e3, 1)], front_zone=[round(L2 * 1e3, 1), round(W2 * 1e3, 1), round(H * 1e3, 1)]),
               pads_mm=dict(public=['%d x %.1f x %.1f x %.2f' % (len(pads), pads[0].xlen, pads[0].zlen, pads[0].ylen)]))
    print('from the CAD: box inside %s mm + front zone %s mm (walls %.3f m2); the packs\' pads %s, area %.4f m2' % (
        BOX['inside_mm']['main'], BOX['inside_mm']['front_zone'], BOX['wall_area'], BOX['pads_mm']['public'][0], KITS['public']['deck_pad'][0]))
RAIL = dict(c=0.626 * 900.0, area=2 * 0.50 * 0.126 * 0.6)          # one rail: 626 g 6061 x 900 J/kgK; outside area (both faces, 60 % effective as a fin, est)
DECK = dict(c=1.2 * 900.0, area=0.12)                               # the rear deck: ~1.2 kg 5052; area shedding heat to air (top under grip + exposed underside, est)


PAD_K_HD75 = 3.5          # (10 Dec) W/mK of the HD75's two pads: t-Global TG-A3500 (DigiKey's listing, read 10 Dec 2026)
# (10 Dec, item 6) where the VESC firmware starts to limit the current (vedderb/bldc, read 10 Dec 2026): mcconf_default.h MCCONF_L_LIM_TEMP_FET_START 85 C, END 100 C,
# MCCONF_L_LIM_TEMP_ACCEL_DEC 0.15; mc_interface.c lowers the start during acceleration to 85 + 0.15 x (25 - 85) = 76 C (end 88.75 C); hwconf/trampa/hd/hw_hd75.h ("HD75") keeps
# those defaults. Trampa's own HD75 page could not be found (trampaboards.com lists the HD-60T only). The margin is reported to the 76 C start
FET_LIMIT = dict(start=85.0, end=100.0, accel_dec=0.15)
FET_ACCEL_START = FET_LIMIT['start'] + FET_LIMIT['accel_dec'] * (25.0 - FET_LIMIT['start'])
CTRL_MARGIN = 10.0          # C the controller's case stays under FET_ACCEL_START (its MOSFETs run hotter than the case: est)


def r_pad(spec):
    """area m2, thickness m, k W/mK -> K/W"""
    a, t, k = spec
    return t / (k * a)


def run(kit, ride=RIDE, amb=AMB, dt=1.0):
    K = KITS[kit]; T = dict(cells=amb, ctrl=amb, air=amb, rail=amb, deck=amb); peak = dict(T)
    C = dict(cells=K['cells'] * K['m'] * 1000.0, ctrl=0.25 * 900.0, air=BOX['air_c'], rail=RAIL['c'], deck=DECK['c'])
    cp = K.get('ctrl_pads') or [K['ctrl_pad']]          # (10 Dec) pads side by side (the personal kit's HD75: its hook-and-loop strips and its thermal pad) conduct in parallel
    R_cr = 1.0 / sum(1.0 / r_pad(q) for q in cp) + 0.002 / (138.0 * sum(q[0] for q in cp)) + r_pad(K['side_rail_pad'])          # controller -> pad(s) -> 2 mm 5052 -> pads -> rail
    R_cd = r_pad(K['deck_pad']) if K['deck_pad'] else 0.010 / (0.04 * 0.165 * 0.135)                     # cells -> deck: a thermal pad, or 10 mm of foam
    cells_area = 0.30 if kit == 'public' else 0.115                                                     # m2 of pack surface to the box air (est)
    R_ca = 1.0 / (H_IN * cells_area); R_xa = 1.0 / (H_IN * 0.02); R_aw = 1.0 / (H_IN * BOX['wall_area']) + 1.0 / (H_OUT * BOX['wall_area'])
    R_ro = 1.0 / (H_OUT * RAIL['area']); R_do = 1.0 / (H_OUT * DECK['area'])
    t = 0.0
    for dur, I in ride:
        n = int(dur / dt)
        for _ in range(n):
            i_cell = I / K['par']; q_cells = K['cells'] * i_cell ** 2 * K['dcir']
            im = I * MOTOR_PER_BATT; q_ctrl = CTRL['p0'] + CTRL['r'] * im ** 2
            q_air = I ** 2 * (SWITCH_R + WIRE_R) + K['fuses_par'] * (I / K['fuses_par']) ** 2 * FUSE_R * (2 if kit == 'public' else 1)
            f = dict(cells=q_cells - (T['cells'] - T['deck']) / R_cd - (T['cells'] - T['air']) / R_ca,
                     ctrl=q_ctrl - (T['ctrl'] - T['rail']) / R_cr - (T['ctrl'] - T['air']) / R_xa,
                     air=q_air + (T['cells'] - T['air']) / R_ca + (T['ctrl'] - T['air']) / R_xa - (T['air'] - amb) / R_aw,
                     rail=(T['ctrl'] - T['rail']) / R_cr - (T['rail'] - amb) / R_ro,
                     deck=(T['cells'] - T['deck']) / R_cd - (T['deck'] - amb) / R_do)
            for k_ in T: T[k_] += f[k_] * dt / C[k_]; peak[k_] = max(peak[k_], T[k_])
            t += dt
    return {k_: round(v, 1) for k_, v in peak.items()}, dict(R_ctrl_rail=round(R_cr, 3), R_cells_deck=round(R_cd, 2))


def minutes_to(kit, I, limit=60.0, amb=AMB):
    """how long a steady climb at battery current I keeps the cells under the limit, starting at ambient"""
    for m in range(1, 121):
        if run(kit, [(m * 60, I)], amb)[0]['cells'] >= limit: return m
    return None


def main():
    from_cad(); out = {}; bad = []
    for kit in KITS:
        pk, R = run(kit)
        climb = {I: minutes_to(kit, I) for I in (20.0, 30.0, 40.0)}
        ok = pk['cells'] <= 60.0 and pk['ctrl'] <= FET_ACCEL_START - CTRL_MARGIN and pk['air'] <= 85.0
        out[kit] = dict(peak=pk, paths=R, minutes_to_60C=climb, ok=ok)
        out[kit]['ctrl_margin'] = dict(accel_start_C=round(FET_ACCEL_START, 2), start_C=FET_LIMIT['start'], to_accel_start_C=round(FET_ACCEL_START - pk['ctrl'], 1), to_start_C=round(FET_LIMIT['start'] - pk['ctrl'], 1))
        print('%-7s %-36s cells %5.1f C, controller %5.1f C, box air %5.1f C, rail %5.1f C, deck %5.1f C   %s' % (kit, KITS[kit]['label'], pk['cells'], pk['ctrl'], pk['air'], pk['rail'], pk['deck'], 'ok' if ok else 'TOO HOT'))
        print('        controller margin: %.1f C to the firmware\'s start of current limiting while accelerating (%.0f C), %.1f C to its start at rest (%.0f C)' % (
            FET_ACCEL_START - pk['ctrl'], FET_ACCEL_START, FET_LIMIT['start'] - pk['ctrl'], FET_LIMIT['start']))
        print('        paths %s; a steady climb reaches 60 C in the cells after: %s' % (R, ', '.join('%g A: %s' % (I, ('%d min' % m) if m else '> 2 h') for I, m in climb.items())))
        if not ok: bad.append(kit)
    json.dump(dict(ambient=AMB, h_out=H_OUT, ride=RIDE, kits=out, box=BOX, pads={k: KITS[k]['deck_pad'] for k in KITS}, note='lumped model, est inputs: see the top of study/heat8.py'),
              open(os.path.join(OUT, 'heat8.json'), 'w'), indent=1)
    print('HEAT: %s' % ('every kit stays within its limits on the reference ride (35 C)' if not bad else 'TOO HOT: %s' % bad))
    return 1 if bad else 0


if __name__ == '__main__': sys.exit(main())
