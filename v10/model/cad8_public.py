"""cad8_public.py — the public kit's parts and wires, in the battery bay where the personal kit's battery, controller and switch go (moved here from study/public_kit.py in V9, so the viewer can show them).

9 Dec, DECIDED (the coordinator's call, option 1 of the E1 question; Spintend's FAQ read 9 Dec 2026: the Ubox's button only switches its internal 12 V
supply, Spintend dropped its own anti-spark circuit for an Amass XT90-S): no Flipsky anti-spark switch. The Ubox's own latching button (its accessory
pack) is the power button, in the panel's Ø16 hole on its O-ring, RECESSED in a printed guard (btnguard: a U round it, open to the deck above, its rim
4 mm over the button's cap, a 1 mm EPDM ring under it), so a knock, a foot or a fall cannot press it. The XT90-S is the only spark guard: it comes
apart FIRST when the packs come out, is plugged LAST when they are all back in, and stays apart for storage (Spintend publishes no off-state current).
No separate main fuse: there is no legal place for the 50 A MAXI holder (Optifuse LPX-01B-8R, 79.5 x 12 x 53 with its cap on) once the packs take the switch's room
(study/wiring8.py mainfuse), and each pack's own 30 A fuse (F1-F4, 58 V, 1 kA) is in series with every path from the packs to the Ubox: two in
parallel per block, 2 x 30 A. With the switch gone the four packs move 13.85 mm to the right (2 mm from the right side plate's M5 heads), so the Ubox's
three factory phase leads, which leave its lid, have the 14.35 mm they need to turn (12.3: 2 mm straight, a 5.5 mm bend, the lead's 2.75 mm radius,
2 mm to the packs that slide out). The tray, its parts and the packs' plugs stay; the tray gets two stops that place the packs across the board (the
controller's lid and the switch did), a post under the temperature sensor, and its left ribs follow the packs. The board's wires (the Ubox's own
battery leads to the XT90-S, its phase leads, the sensor, COMM and button leads) and the packs' own leads are the wiring solver's
(model/wiring/public_4pack_none.json, study/wiring8.py public 4pack none).
Nothing here is part of the board's own CAD: cad8.build() does not call it. study/public_kit.py checks the parts, study/cables8.py the wires, study/hatch8.py that the plugs can be reached
and that the tray and the packs come out, export8.py puts both in the viewer.

4 Dec, the box 10 mm shallower (61 mm inside, y 89 to 150) and the packs' heat: re-laid out round its contents (x along the board from the rear axle, y up, z to the right; the box is between
the bulkhead's inner face, x 304, and the front panel's returns, x 483.5, the side plates' inner faces at z -84.9 and 84.9):
- 4 packs iFlight Fullsend 6S 4000 mAh (4 Dec, read on iFlight's pages: 77 x 64 x 43 on its EU shop and its own dimensioned picture, 43*63*74 on its US shop, 'both versions are shipped
  randomly': drawn at the larger, 88.8 Wh, 430 g), end to end along the board and 0.5 mm apart across it (9 Dec: 14.35 mm from the controller's lid, 2 mm from the right plate's M5 heads), their tops on a 2 mm soft
  thermal pad each (pub_tpad_1..4) against the 5 mm deck, which takes their heat (study/heat8.py). Each pack stands on two 4 mm foam pads, one under each end, on a part or a boss of the tray.
- Their leads (iFlight's photos): all leave one end face along its edge with a narrow side face; the two main wires near the two big faces (one near the deck, one near the tray), the balance
  lead between them. Drawn: each main wire on its own (12 AWG, 4.2 mm), 5 mm from the big face and 3 mm from the side face, the balance lead at mid-height; lengths at the short end of
  what is listed (100 mm XT60 lead, 40 mm balance lead; iFlight lists 130 +/- 8 and 45: both versions ship): study/public_kit.py checks each route against them.
- THE TRAY (printed PA12) stands on the pan inside its seal. It is the public kit's 'battery': it places the packs, carries their foam, and under the packs the charging and fuse parts: the
  BMS, the 13 sense splices, the fuses F1, F2 and F5, the mid bus M1. It joins the board where the personal kit's battery does: at the XT90-S (its battery half is on the tray's W9/W10), and at a 2-pin charge plug.
- Each pack's own XT60 and balance plug hang at its end, in the gap between the packs and the bulkhead (rear packs) or the front returns (front packs), where nothing covers them from the pan's
  side: with the pan off they are reached and pulled. Their tray halves (the XT60 males; the balance sockets, each with its five PTCs in one heat shrink right under it) are on the tray's wires.
  (4 Dec, packs 77 long) The rear gap is 9 mm: the rear packs' leads leave at the middle (pack 1 at its right side, pack 2 at its left side), their plugs hang beside them: pack 1's to the left,
  pack 2's to the right, each balance socket next to its lead. The front gap (16.5 mm, as before) the same way round: the front packs' leads at the middle, behind and above the XT90-S's end,
  then left to right: pack 3's balance socket, pack 4's, pack 3's XT60, pack 4's XT60. (Until 9 Dec its right end was kept free for the switch's wires.) F3 and F4 lie under
  pack 4, M2 joins them.
- Fixed on the board: the controller (Spintend Ubox, 102 x 57 x 21) on its edge on the left side plate (two strips of the project's VHB and a 1.5 mm thermal pad squeezed to 1.1 between them:
  its heat goes through the plate and three pad layers into the rail), its front end at the front gap; its leads and their bullets as the wiring solver routed them; the port diode D1 on
  the deck in the nose; the M12 charge port (Tensility 54-00181) in the front panel; the Ubox's latching button in its guard on the panel.
- Travelling (study/hatch8.py checks it): board upside down, pan off. Pull the XT90-S apart FIRST (10 Dec: a flying pair on edge in the lane beside the Ubox, at the pan: hatch8 lifts
  it out of the box on its leads and checks the grip outside, its leads' length and its distance to the pack leads), then the charge plug, the four packs' XT60s and balance plugs
  at their ends; lift the tray off (the XT90-S's female half with it); lift the packs out by their pull tabs. Back: the packs on their pads (labels 1 to 4), the tray (its ribs and
  stops place them), the XT60s and balance plugs, the charge plug, the XT90-S LAST (plugged in the hand outside the box, its anti-spark contact takes the Ubox's inrush once, with
  every pack in; then laid back in the lane), the pan.
- (10 Dec) Re-laid round the packs' option-1 place: the tray's main part under the packs, a strip left of them only as far forward as x 412.5 (the splices, the XT90-S's battery leads);
  the plugs at their true widths (cad8_public.jst_xh_width), each gap left to right: the left pack's XT60, its balance pair, the right pack's balance pair, its XT60 (the charge plug at the
  front gap's right end); the fuse holders at the Optifuse LPM-01's size on printed seats; the foam under the packs' middles.
Electrical design as reviewed on 4 Dec (layout A), kept: two 6S blocks in series, blocks by side (the lower block = the left packs 1 and 3, the upper block = the right packs 2 and 4), a 30 A fuse
in each pack's own loop close to its plug (F1 in pack 1's -, F2 in 2's +, F3 in 3's +, F4 in 4's -), the mid bus M1 - bridge W8 - M2, a 12S BMS (JBD-SP14S004) wired for charging only, the
taps joined level by level with a PTC RXEF110 in every tap wire at its socket and in the bus sense wires, the charge port (4 Dec: an M12 4-pin socket, was a GX12-2) with D1 at the port, F5 at the + splice.
4 Dec, cost set (the options chosen): E6: no balance-hub PCB and no 13-pin plug: the BMS's own sense harness is joined to the tap wires by 13 hand solder splices (L0 to L12), each in heat shrink,
laid in two rows where the hub was; the BMS's sense plug at the BMS is the one pulled first. The public front panel carries only its installed equipment."""
from cad8_base import *
import os
import cad8_bay as BAY

PACK = (77.0, 64.0, 43.0)                                            # one pack: iFlight Fullsend 6S 4000 mAh (EVE 40P/40PL 21700 cells, 6S1P as 3 x 2), 88.8 Wh, 430 g. (4 Dec: iFlight's
#   EU shop and its dimensioned picture say 43 x 64 x 77, its US shop 43*63*74, and 'both versions are shipped randomly': drawn at the larger; until 4 Dec 74 x 63 x 43)
PACK_R = 9.0                                                         # its shrink wrap round the outer cells: the four long edges rounded
GPX, GPZ = 0.0, 0.5                                                  # (4 Dec) room between the packs: along the board end to end (their leads leave at the outer ends), across 0.5
GP = GPZ                                                             # (the old name, across the board)
XF = 467.0                                                           # the front packs' front faces (as before 4 Dec: the front gap and all in it keep their places)
TPAD = dict(t=2.0, k=1.5, flat=8.0, inset=1.0)                       # (4 Dec) each pack's thermal pad: 2 mm soft gap pad, 1.5 W/mK or better, on its flat top (its long edges are round R9)
PADC = 1.2                                                           # the controller 1.2 mm off its side plate: two VHB strips (the project's 5952F, 1.1) and a 1.5 mm pad squeezed between; its front end on the corner's butyl tape (1.2)
CTRL = dict(x=(364.35, 466.35), y=(92.5, 149.5), z0=-SIDE_IN + PADC, T=21.0)          # Spintend Ubox single 80V 100A (VESC-based), 102 x 57 x 21: 0.5 mm over the seal, 0.5 under the deck
#   (9 Dec: 0.35 mm further forward, so that it keeps 0.33 mm from the left plate's M5 heads behind it and from the front panel ear's pressed-in nuts in front of it:
#    0.66 mm of play in all, so its length, 102 by its listing, is measured on arrival)
PX, PZ = XF - 2 * PACK[0] - GPX, CTRL['z0'] + CTRL['T'] + 0.5        # the block's corner (313: the rear gap is 9 mm; 0.5 mm right of the controller's lid)
PY0 = YDU - TPAD['t'] - PACK[2]                                      # the packs' underside (105): their tops on their pads against the deck
# (9 Dec, DECIDED: option 1, no Flipsky switch) the Ubox's three factory phase leads leave its lid (UBOX_EXITS) and need 12.3 mm before anything that
# moves; with no switch on the right side plate (until 9 Dec: z 66.8 .. 83.8) the four packs move 13.85 mm right, to 2 mm from that plate's M5 heads
# (x 331 and 359): 14.35 mm from the lid. The tray, its parts and the packs' plugs stay where they were (PZ stays the tray's corner)
OPTION1 = True
PZP = (SIDE_IN - 2.75 - 2.0) - 2 * PACK[1] - GPZ                     # -48.35: the packs' block corner across the board
PACKS = [(PX + i * (PACK[0] + GPX), PY0, PZP + k * (PACK[1] + GPZ)) for i in (0, 1) for k in (0, 1)]          # pack_1 rear left, pack_2 rear right, pack_3 front left, pack_4 front right
#   (pack 4's right side at z 80.15: 2 mm from the right plate's M5 heads)
FOAM_K = BAY.FOAM_K                                                  # the soft pad grade: 25 N to squeeze 30 x 15 by 30 %, taken as linear
TR = dict(x=(PX, 468.4), z=(PZP, 76.5), t=1.0, strip=dict(x=(PX, 412.5), z=(PZ, PZP)))          # the tray's base on the pan, inside its seal (4 Dec: its rear edge at the rear packs' ends: the rear plugs hang 0.5 behind it)
#   (10 Dec) its main part under the packs (its left edge flush with the left packs' faces, z -48.35; its right edge 5.65 mm inside the right plate's M5 heads), and a strip
#   left of them, z -62.2..-48.35, from its rear edge to x 412.5 only: the splices and the XT90-S's battery leads lie there. In front of x 412.5 the strip is gone: the lane between the
#   Ubox's lid and the packs is open down to the pan, and the XT90-S pair lies in it (XTP), pulled straight out of the box to be taken apart (study/hatch8.py)
RIB_L = (-24.0, -14.0)                                               # (10 Dec) the left ribs' z range (front and rear): on the left packs' flat end faces (their long edges are R9), clear of the plugs
RIB_R = ((-40.0, -30.0), (69.0, 73.0))                               # (10 Dec) the two rear ribs' z ranges: on tongues of the base in the rear gap, where no plug hangs and no tray wire runs
RIB_F = (RIB_L, (62.0, 70.0))                                        # (10 Dec) the two front ribs' z ranges
#   (until 9 Dec the left one was at z -52..-42; with the packs 13.85 mm further right it only grazed pack 1's rounded corner)
RIB_X0 = BAY.REAR.BULK_X0 + 0.3 + SEAL['w'] + 0.4                    #   their rear face: 0.4 mm inside the pan's seal (its inner edge, x 310.3), so they are 2 mm thick
YT = BAY.YFL + TR['t']                                               # its top (90): the parts on it stand there, 12 tall at most
FH = (40.5, 24.6, 11.0)                                              # (10 Dec) the in-line MINI fuse holder Optifuse LPM-01 (its data sheet Rev E 10/2025, read 10 Dec 2026): 40.5 long between its lead
#   ferrules (its leads leave its two ends, in line), 11 wide, 24.6 tall with its cap on; drawn lying on its side on a 1 mm seat of the tray: 40.5 along z, 24.6 along x, 11 tall
#   (until 10 Dec drawn as the 50 x 17 x 12 of a Littelfuse 0FHM0002ZXJN, the 32 V holder the order list dropped on 9 Dec)
FSEAT = 1.0                                                          # the printed seat under each holder: its top at YF, where the packs' foam needs it
YF = YT + FSEAT + FH[2]                                              # (102) the top of the parts under the packs: a 4 mm foam pad on it, drawn at the 3 mm left (25 %), presses the pack
LEAD = dict(L=100.0, od=4.2, cond=4.2, bend=4.4, dy=5.0, side=3.0, out=2.6)          # (4 Dec) each main wire on its own (12 AWG silicone, 4.2 assumed): it leaves the lead end face 5 mm from a big
#   face and 3 mm from the side face, goes 2.6 mm out, then up the gap; L: the shortest listed XT60 lead (iFlight: 130 +/- 8 mm; a reseller: 100 mm; both versions ship)
BALD = dict(L=40.0, od=4.5, cond=1.3)                                # its balance lead: 7 wires 22 AWG (one 4.5 mm bundle) from the same edge at mid-height; L: the shortest listed (iFlight: 45)
YRUN = dict(bal=137.3, lo=139.6, hi=PY0 + PACK[2] - LEAD['dy'])     # where the leads run along the gaps: over the plugs' tops (134) by 1 mm or more, under the deck by 2 mm or more
LEXIT = {1: (PX, -1.0, PZP + PACK[1], -1.0), 2: (PX, -1.0, PZP + PACK[1] + GPZ, 1.0), 3: (XF, 1.0, PZP + PACK[1], -1.0), 4: (XF, 1.0, PZP + PACK[1] + GPZ, 1.0)}
#   each pack's lead edge: (its lead end face x, outwards, the side face's z, into the pack): all four at the middle of the block (the rear packs' at their rear ends, the front packs' at their
#   front ends), the same pack turned, never mirrored; the gaps' ends stay free (rear left: the motor leads; front left: the XT90-S; front right: until 9 Dec the switch's wires)
# where each pack's plugs hang (x0, x1, y0, y1, z0, z1): the rear packs' in the 9 mm gap behind them (x 304..313): pack 1's balance socket left of the leads, the rest right of them (the
# bulkhead's two bend-slot tapes, z -40.5..-28.5 and 55.5..67.5, may not be under an XT60: its way down to the pan); the front packs' in the
# gap in front of them (467..483.5), right of the XT90-S and of the leads: pack 3's balance socket, pack 4's, pack 3's XT60, pack 4's (each balance socket as near its lead as it can be)
def jst_xh_width(n):
    """(10 Dec) a JST XH housing's width across its row of n contacts, by JST's XH data sheet (eXH.pdf, read 10 Dec 2026): the XHP-n housing 2.5 (n - 1) + 4.8, the
    B#B-XH-A header 2.5 (n - 1) + 4.9: drawn at the larger. A 6S balance pair (7 pins): 19.9 (until 10 Dec drawn 12 wide)"""
    return 2.5 * (n - 1) + 4.9


XH7 = jst_xh_width(7)
# (10 Dec) where each pack's plugs hang (x0, x1, y0, y1, z0, z1), at their true widths (an XT60 pair 16, a balance pair XH7): the rear packs' in the 9 mm gap behind them
# (x 304..313), the front packs' in the gap in front of them (467..477.46, where the front panel's flange does not cover them from the pan's side). Left to right in each gap:
# the left pack's XT60, its balance pair, the right pack's balance pair, its XT60: each balance pair within reach of its 40 mm lead (the leads leave the packs at the middle,
# z 12.65 and 19.15), the XT60s outside them; in the rear gap no XT60 over the bulkhead's bend-slot tapes (z -40.5..-28.5, 55.5..67.5: its way down to the pan).
# (until 10 Dec the sockets were 12 wide and the shifted packs' leads came down over their neighbours' sockets)
PLUG = {1: (304.5, 312.5, 104.0, 134.0, -26.0, -10.0), 2: (304.5, 312.5, 104.0, 134.0, 38.0, 54.0), 3: (468.45, 476.45, 104.0, 134.0, -40.0, -24.0), 4: (468.45, 476.45, 104.0, 134.0, 45.0, 61.0)}
BALS = {1: (305.5, 311.5, 114.0, 134.0, -8.0, -8.0 + XH7), 2: (305.5, 311.5, 114.0, 134.0, 16.0, 16.0 + XH7), 3: (468.45, 474.45, 114.0, 134.0, -12.0, -12.0 + XH7),
        4: (468.45, 474.45, 114.0, 134.0, 23.0, 23.0 + XH7)}
def _ptcg(k):
    """(10 Dec) the five PTCs RXEF110 of balance socket k, in one heat shrink right under it, clear of the main leads that come down beside it (the gap's two packs')"""
    b = BALS[k]; z0, z1 = b[4] - 0.5, b[5] + 0.5; keep = LEAD['od'] / 2.0 + 0.5
    for j in ((1, 2) if k in (1, 2) else (3, 4)):
        zx = LEXIT[j][2] + LEXIT[j][3] * LEAD['side']
        if z0 < zx + keep and zx - keep < z1:
            if zx < 0.5 * (b[4] + b[5]): z0 = max(z0, zx + keep)
            else: z1 = min(z1, zx - keep)
    return (b[0] - 0.5, b[1] + 0.5, 100.0, 113.0, z0, z1)


PTCG = {k: _ptcg(k) for k in BALS}
#   (4 Dec) the front gap, left to right: the XT90-S (z -50..4) with the four leads' edges above and behind its right end; the sockets and XT60s (until 9 Dec its right end, z 70..84,
#   was kept free for the switch's wires; since 9 Dec the board's wires are the wiring solver's)
# the parts on the tray, under the packs. Each pack stands on two foam pads, one under each of its ends, each on a fuse or on a boss of the tray (on the BMS for pack 2's front end)
FUS = {1: (313.7, 338.3, -45.0, -4.5), 2: (313.7, 338.3, 21.0, 61.5), 5: (365.0, 389.6, -45.0, -4.5), 3: (399.3, 423.9, 20.0, 60.5), 4: (442.0, 466.6, 20.0, 60.5)}          # (10 Dec) lying along z:
#   F1 under pack 1's rear end, F5 under its front end, F2 under pack 2's rear end, F3 and F4 under pack 4's two ends (each carries its pack's foam pad)
BMS = dict(x=(339.3, 392.3), z=(6.0, 70.0), H=12.0)                  # JBD-SP14S004, 64 x 53 x 12 (charge only), flat on the tray under pack 2's front part, turned (53 along the board)
SPLV = dict(x=(339.5, 364.0), z=(-46.0, -6.0), H=8.0)               # (4 Dec, E6; 10 Dec: 25 x 40) the 13 sense splices L0-L12 (22 AWG, solder + 3 mm heat shrink each, about 20 long), in two rows in one
#   heat-shrink sleeve, flat on the tray under pack 1's middle where the hub PCB was: drawn as their envelope (37 x 40 x 8); the tap wires come in at its +x edge, the BMS's harness leaves at its +z edge
DTAPE = dict(r=19.0, t=1.5, dy=-0.2, dz=0.46)                       # (4 Dec, E4) the display's hole in the public kit: a 38 mm disc of the butyl sealing tape on the panel's inner face, its centre 0.5 mm
#   away from the port (3.0 mm of tape round the Ø30.93 cut-out, 1.75 beyond its key notch; 1.25 mm clear of the port's nut, 2.0 from the panel's right leg)
STOPS = ((314.0, 322.0), (408.5, 412.5))                           # (10 Dec) the two stops' x ranges: under packs 1 and 3, on the strip, where no tray wire crosses it
BOSS = {'b3a': (410.0, 425.0, -23.85, -8.85), 'b3b': (451.0, 466.0, -23.85, -8.85)}          # (10 Dec) printed bosses of the tray, 12 tall, under pack 3's two ends
FOAM = {'foam_1a': ('f1', 1, (318.5, 333.5, -23.85, -8.85)), 'foam_1b': ('f5', 1, (370.0, 385.0, -23.85, -8.85)), 'foam_2a': ('f2', 2, (318.5, 333.5, 40.65, 55.65)),
        'foam_2b': ('bms', 2, (372.0, 387.0, 40.65, 55.65)), 'foam_3a': ('b3a', 3, (410.0, 425.0, -23.85, -8.85)), 'foam_3b': ('b3b', 3, (451.0, 466.0, -23.85, -8.85)),
        'foam_4a': ('f3', 4, (404.5, 419.5, 40.65, 55.65)), 'foam_4b': ('f4', 4, (451.0, 466.0, 40.65, 55.65))}
#   (id: (what it is stuck on, its pack, (x0, x1, z0, z1))): 15 x 15, 4 mm foam (the soft pad grade), drawn squeezed to 3: about 10 N each, 21 N a pack; (10 Dec) under the middle
#   of each pack across the board (until 10 Dec 13.85 mm left of it: the packs moved, the foam had not)
FOAM_T = 4.0
ARCH = dict(x=(BMS['x'][1] + 1.0, BMS['x'][1] + 6.0), z=(PZP + PACK[1] + GPZ / 2.0 - 2.0, PZP + PACK[1] + GPZ / 2.0 + 3.0), y=(102.0, 103.5), legs=None)          # (10 Dec: in front of the BMS)          # a bridge of the tray over the channel under the temperature sensor: its finger
#   stands on it (4 Dec: at the corner where the four packs meet, x 390, clear of the BMS)
SPL = dict(x=(394.0, 404.0), yP=101.0, yN=93.5, z=-57.5, M1=(308.5, 97.5, 11.0, 21.0), M2=(430.0, 440.0, YT + 5.0, 64.0))          # (10 Dec) the + and - splices on the tray's strip, behind the XT90-S's
#   battery half (as before 4 Dec); M1 in the rear gap, along z (x, y, z0, z1; 4 Dec: under the rear packs' leads, between the two XT60s); M2 under pack 4, beside the channel, joining F3's
#   and F4's -z leads and the bridge W8 (x0, x1, y, z)
YW = YT + 5.0                                                        # the tray's wires lie at this height (12 AWG: 3 mm over the base)
W12 = dict(od=4.5, L0=YT + 2.3, L1=YT + 6.85, L2=YT + 11.4, TL=YT + 11.4, zL=-2.1, zR=2.5)          # (10 Dec, late) the tray's 12 AWG silicone drawn at its listing's
#   outside diameter (4.5) and the three layers it lies in: L0 on the tray, L1 and L2 4.55 mm over the one below; TL the sense and charge leads' layer over L1 (their centres).
#   zL, zR: the channel's two lanes beside the BMS (W3 left, W8 right, side by side on the tray: z -6..6 between the sense splices or F5 and the BMS)
ZC = 1.0                                                             # the tray's channel along the board (z -4..6), between the left packs' parts and the right packs': its middle
D1 = dict(x=(484.4, 494.6), y=(YDU - 1.0 - 4.7, YDU - 1.0), z=(20.0, 36.0), lead=13.5, pad=1.0, strap=(19.0, 1.1))          # port diode MBRF20200CT (200 V, TO-220F) flat on a 1 mm silicone pad
#   against the deck in the nose; its leads point -z; a 19 mm strip of the project's VHB holds it
NTC = dict(x=(PX + PACK[0] - 3.5, PX + PACK[0] + 7.5), z=PZP + PACK[1] + GP / 2.0, r=2.0)          # the BMS's temperature sensor in the valley under the packs where all four meet: it touches
#   their four rounded edges
NTC['y'] = PY0 + PACK_R - math.sqrt((PACK_R + NTC['r'] + 0.03) ** 2 - (PACK_R + GP / 2.0) ** 2)
GXP = dict(p=(BAY.GX['x0'], BAY.GX['y'] + 2.5, BAY.GX['z']), n=(BAY.GX['x0'], BAY.GX['y'] - 2.5, BAY.GX['z']))          # the charge port's solder cups (pin 1 + over pin 2 -), at its back
CPLUG = (469.0, 477.0, 118.0, 138.0, 64.0, 72.0)                  # (10 Dec) the 2-pin charge plug (JST RCY or XT30, 5 A), hanging at the front gap's right end: the tray's half (sockets, cplug,
#   y 118..128) under the board's half (pins, cplug_b, y 128..138): with the tray out the board's pins are dead unless a charger is on the port (D1)
CPM = 128.0                                                          # where the two halves meet
# (10 Dec) THE XT90-S, a flying pair: the Ubox's own battery leads in its male half (the board's), the tray's 10 AWG leads W9 and W10 in its female half (the battery's,
# with the anti-spark contact). It lies on edge in the lane between the Ubox's lid and the packs, at the pan: pulled first (with the pan off it is lifted straight out of the
# box on its leads, then taken apart in the hand: study/hatch8.py), plugged last (outside the box, then laid back in), and apart for storage (each half laid back in its place).
# Until 10 Dec it was fixed in the front gap, under the front panel's flange: no hand could reach it
XTP = dict(x=(413.0, 467.0), mate=440.0, y=(90.5, 111.5), z=(-61.2, -51.0), cup=(96.5, 105.5))          # the pair (54 x 21 x 10.2), the plane where its halves meet, its cups' heights (-, +)
XT_SLACK = 20.0                                                      # mm of slack in each of W9 and W10 (cut longer than their routes, laid as a bow on the strip): they let the pair out
BOUGHT = {'xt90_bat': 'xt90', 'xt90_hrn': 'xt90'}                     # (10 Dec) the public parts that are an order line of the board's (sourcing8.lines: that line is for both kits)
TO_TRAY = {'xt90_bat'}                                               # the pair's battery half goes with the tray (on W9/W10)
PLUGS = ['xt60_1', 'xt60_2', 'xt60_3', 'xt60_4', 'bal_k1', 'bal_k2', 'bal_k3', 'bal_k4', 'cplug', 'xt90_bat']          # what is pulled to take the packs and the tray out


def pack_solid(x, y, z):
    """one pack: the 3 x 2 cells' block in its shrink wrap (the four long edges round over the outer cells, r 9), the ends' edges eased"""
    s = cq.Workplane('XY').box(PACK[0], PACK[2], PACK[1], centered=False).edges('|X').fillet(PACK_R)
    try: s = s.faces('<X or >X').edges().fillet(1.0)
    except Exception: pass
    return s.val().translate(V(x, y, z))


def packs(): return {'pack_%d' % (k + 1): pack_solid(x, y, z) for k, (x, y, z) in enumerate(PACKS)}


def tpads():
    """the four thermal pads (4 Dec): on each pack's flat top, against the deck"""
    t = TPAD; return {'pub_tpad_%d' % (k + 1): box(x + t['inset'], x + PACK[0] - t['inset'], y + PACK[2], YDU, z + t['flat'], z + PACK[1] - t['flat']) for k, (x, y, z) in enumerate(PACKS)}


def fuse_box(k): a0, a1, b0, b1 = FUS[k]; return box(a0, a1, YT + FSEAT, YF, b0, b1)          # (10 Dec) on its 1 mm seat


def fuse_ends(k):
    """the two leads' ends of fuse k (where its wires leave the holder: its -z end, its +z end)"""
    a0, a1, b0, b1 = FUS[k]; xm = 0.5 * (a0 + a1); fy = YT + FSEAT + FH[2] / 2.0; return (xm, fy, b0 + 1.0), (xm, fy, b1 - 1.0)          # (10 Dec) at its leads' axis


def tray():
    """the printed tray (4 Dec; re-laid 10 Dec): a 1 mm base on the pan inside its seal, under the packs and, left of them, a strip as far forward as x 410 (TR); a 1 mm seat
    under each fuse holder; bosses (12 tall) under pack 3's ends; ribs at the block's ends that place the packs along the board; two stops on the strip that place them
    across it; a post for the temperature sensor's finger. One piece; it carries no riding load"""
    (x0, x1), (z0, z1) = TR['x'], TR['z']; st = TR['strip']
    s = box(x0, x1, BAY.YFL, YT, z0, z1).fuse(box(*st['x'], BAY.YFL, YT, st['z'][0], z0 + 0.01))
    for k, (a0, a1, b0, b1) in BOSS.items(): s = s.fuse(box(a0, a1, YT - 0.01, YF, b0, b1))
    for k, (a0, a1, b0, b1) in FUS.items(): s = s.fuse(box(a0 + 1.0, a1 - 1.0, YT - 0.01, YT + FSEAT, b0 + 2.0, b1 - 2.0))          # (10 Dec) the holders' seats
    yr = PY0 + 6.0
    for (za, zb) in RIB_F:                                                                                   # the ribs: 6 mm up the block's ends, where no wire passes. In front:
        s = s.fuse(box(XF + 0.3, x1, YT - 0.01, yr, za, zb))                                                 # between the packs and the base's front edge
    for (za, zb) in RIB_R:                                                                                   # (4 Dec) behind: the base is at the packs' ends, so each rear rib
        s = s.fuse(box(RIB_X0, x0 + 0.01, BAY.YFL, YT, za, zb)).fuse(box(RIB_X0, PX - 0.3, YT - 0.01, yr, za, zb))          # stands on a tongue of it, inside the seal
    a = ARCH; (ax0, ax1), (az0, az1), (ay0, ay1) = a['x'], a['z'], a['y']
    s = s.fuse(box(ax0, ax1, YT - 0.01, ay1, az0, az1))                                                     # (option 1) the sensor's post
    for (xa, xb) in STOPS:                                                                                   # the packs' stops across the board, on the strip: the
        s = s.fuse(box(xa, xb, YT - 0.01, PY0 + 7.0, PZP - 0.5 - 2.5, PZP - 0.5))                            # left packs' left faces 0.5 mm off them, 7 mm up
    return s.clean()


def bms(): b = BMS; return box(*b['x'], YT, YT + b['H'], *b['z'])
def splices(): b = SPLV; return box(*b['x'], YT, YT + b['H'], *b['z'])



def ntc(): n = NTC; return cyl(n['r'], (n['x'][0], n['y'], n['z']), (n['x'][1], n['y'], n['z']))


def diode():
    """D1 on its thermal pad against the deck: the isolated TO-220F body, its three leads (the two anodes in parallel, the cathode in the middle), the pad; a strip of VHB across it onto the deck"""
    d = D1; (x0, x1), (y0, y1), (z0, z1) = d['x'], d['y'], d['z']; ym = 0.5 * (y0 + y1); s = box(x0, x1, y0, y1, z0, z1).fuse(box(x0, x1, y1, YDU, z0, z1))
    for k in (-1, 0, 1): s = s.fuse(box(0.5 * (x0 + x1) + 2.54 * k - 0.4, 0.5 * (x0 + x1) + 2.54 * k + 0.4, ym - 0.3, ym + 0.3, z0 - d['lead'], z0 + 0.1))
    w, t = d['strap']; zc = 0.5 * (z0 + z1)
    st = box(x0 - t, x1 + t, y0 - t, y0, zc - w / 2, zc + w / 2).fuse(box(x0 - t, x0, y0 - t, YDU, zc - w / 2, zc + w / 2)).fuse(box(x1, x1 + t, y0 - t, YDU, zc - w / 2, zc + w / 2))
    return s.fuse(st)


def foam():
    """the packs' foam pads (4 Dec): {id: (box, pack)}"""
    return {k: (box(a0, a1, YF, PY0, b0, b1), pk) for k, (on, pk, (a0, a1, b0, b1)) in FOAM.items()}


NAMES = {'pack_1': 'Pack 1 (rear left, slot 1, lower block, label 1 RED): iFlight Fullsend 6S 4000 mAh Li-ion, 77 × 64 × 43 (the larger of iFlight\'s two listed sizes), 88.8 Wh', 'pack_2': 'Pack 2 (rear right, slot 2, upper block, label 2 BLUE)',
         'pack_3': 'Pack 3 (front left, slot 3, lower block, label 3 RED)', 'pack_4': 'Pack 4 (front right, slot 4, upper block, label 4 BLUE)',
         'tray': 'Pack tray (3D-printed PA12): stands on the pan inside its seal; places the packs, carries their foam and the charging and fuse parts under them; no riding load',
         'ctrl': 'Controller Spintend Ubox single 80V 100A (VESC-based, 102 × 57 × 21), on its edge on the left side plate (VHB and a thermal pad)',
         'pad_1': 'Thermal pad behind the side plate (three layers of 0.5 mm, squeezed to 1.1)', 'pad_2': 'Thermal pad 1.5 mm (3.5 W/mK, t-Global TG-A3500), 80 × 33, between the controller and the side plate, squeezed to 1.1',
         'ctrl_vhb1': 'VHB strip 1.1 × 10 (the project\'s 5952F) along the controller\'s lower edge', 'ctrl_vhb2': 'VHB strip 1.1 × 10 along the controller\'s upper edge',
         'bms': 'BMS JBD-SP14S004 (12S, Bluetooth), 64 × 53 × 12, flat on the tray under pack 2: wired for charging only; its own sense plug (at the BMS) is the last in, first out (tag it)',
         'spl_lv': 'The 13 sense splices L0-L12 (4 Dec, E6: instead of a balance-hub PCB): each level\'s tap wires and the BMS\'s own sense wire soldered together, each in heat shrink, two rows in one sleeve, flat on the tray under pack 1',
         'd1': 'Port diode MBRF20200CT (200 V 20 A, fully isolated TO-220F) on a 1 mm silicone pad against the deck, a strip of VHB across it (in the nose, above the display\'s place, its leads to the left)',
         'ntc': 'The BMS\'s temperature sensor, in the valley under the packs where all four meet', 'gx12': 'Charge port Tensility 54-00181: M12 A-coded 4-pin female socket (IP67, 4 A; pins 1+2 +, 3+4 −), O-ring under its Ø18 flange, its cap not captive: the public kit\'s 12S port, in the two-flat seat of the recessed PA12 carrier. The charger lead: Amphenol LTW M12 4-pin male moulded cable, its free end\'s four cores screwed into the charger\'s terminal block (Mean Well NPB-240-48TB)',
         'cplug': 'Charge plug, 2 pins, 5 A (JST RCY or XT30), the tray\'s half: sockets, from F5 and the BMS\'s P−; pulled off the board\'s half before the tray comes out',
         'cplug_b': 'Charge plug, the board\'s half: pins, from D1 and the port\'s −; stays on the board',
         'foam_n': 'Foam finger 4 × 6, 4 mm (the soft pad grade) on the tray\'s bridge over the channel: presses the temperature sensor up into the valley between the packs'}
for k in (1, 2, 3, 4):
    NAMES['xt60_%d' % k] = 'XT60 pair, slot %d (%s): pack %d\'s lead (XT60H female) ↔ the tray\'s XT60H male; hangs beside the pack\'s lead edge' % (k, 'lower block, label %d RED' % k if k in (1, 3) else 'upper block, label %d BLUE' % k, k)
    NAMES['bal_k%d' % k] = 'Balance pair, slot %d: pack %d\'s balance plug (JST-XH 7 pin, 40 to 45 mm lead) in the tray\'s 6S XH socket (wires 1 and 7 pulled out, a PTC in each other wire right under it)' % (k, k)
    NAMES['pub_tpad_%d' % k] = 'Thermal gap pad %.1f mm, %.1f W/mK or better, soft (e.g. Bergquist GAP PAD 1500), %.0f × %.0f: on pack %d\'s flat top, against the deck' % (TPAD['t'], TPAD['k'], PACK[0] - 2 * TPAD['inset'], PACK[1] - 2 * TPAD['flat'], k)
for k, (on, pk, _) in FOAM.items(): NAMES[k] = 'Foam pad %s, %.0f mm (the soft pad grade, self-adhesive) under pack %d\'s %s end, on %s, drawn squeezed to %.1f' % (
    '%.0f × %.0f' % (FOAM[k][2][1] - FOAM[k][2][0], FOAM[k][2][3] - FOAM[k][2][2]), FOAM_T, pk, 'rear' if k.endswith('a') else 'front', {'f1': 'F1', 'f2': 'F2', 'f3': 'F3', 'f4': 'F4', 'f5': 'F5', 'bms': 'the BMS'}.get(on, 'a boss of the tray'), PY0 - YF)
MODULE = {'tray', 'bms', 'spl_lv', 'ntc', 'foam_n', 'cplug'} | {'xt60_%d' % k for k in (1, 2, 3, 4)} | {'bal_k%d' % k for k in (1, 2, 3, 4)} | set(FOAM)
#   (4 Dec) what comes out with the tray (it is lifted off after the plugs are pulled; the tray halves of the plugs go with it, drawn mated with the packs' halves); the packs come out after it
PACKSET = {'pack_1', 'pack_2', 'pack_3', 'pack_4'}
ALLOW = {'tray': ['pan', 'bms', 'spl_lv', 'foam_n'], 'pad_1': ['rail_rl', 'side_l'], 'pad_2': ['side_l', 'ctrl'], 'ctrl_vhb1': ['side_l', 'ctrl'], 'ctrl_vhb2': ['side_l', 'ctrl'],
         'ctrl': ['pad_2', 'ctrl_vhb1', 'ctrl_vhb2'], 'bms': ['tray', 'foam_2b'], 'spl_lv': ['tray'],
         'd1': ['deck_r'], 'ntc': ['pack_1', 'pack_2', 'pack_3', 'pack_4', 'foam_n'], 'foam_n': ['tray', 'ntc'], 'gx12': ['bayf'], 'cplug': ['cplug_b'], 'cplug_b': ['cplug']}
for k in (1, 2, 3, 4): ALLOW['pub_tpad_%d' % k] = ['pack_%d' % k, 'deck_r']
for k, (on, pk, _) in FOAM.items(): ALLOW[k] = ['tray', 'pack_%d' % pk] + (['bms'] if on == 'bms' else [])
NAMES.update(carrier='Recessed charge-port carrier (PA12)', carrierseal='Charge carrier face gasket (1 mm EPDM)', carrierclip='Rotor Clip DSH-30SG stainless external retaining ring',
             button='Power button: the Ubox\'s own LATCHING button (its accessory pack: metal, R/G LED ring, GH1.25 4-pin lead to PWR.BTN; Ø16 thread assumed: check on arrival), '
                    'its O-ring behind its bezel, recessed in its guard',
             btnguard='Power-button guard (PA12, HP MJF): a U round the button, its rim 4 mm over the button\'s cap, open to the deck above, a 2 mm drain slot at the bottom; '
                      'clamped under the button\'s bezel by the button\'s own nut',
             btngasket='Button guard gasket: 1 mm EPDM ring, Ø16.6 / Ø22 (from the carrier gasket\'s sheet), between the guard and the panel')
NAMES['xt90_bat'] = 'XT90-S female (the battery half, with the anti-spark contact): on the tray\'s 10 AWG leads W9 and W10; the pair lies in the lane beside the Ubox, at the pan'
NAMES['xt90_hrn'] = 'XT90-S male (the board half): the Ubox\'s own battery leads soldered into its cups (its factory XT90 cut off)'
NAMES['ctrl_leads'] = 'The Ubox\'s three factory phase leads where they leave its top face (Ø5.5, the first 5.5 mm straight out of their grommets)'
ALLOW['ctrl_leads'] = ['ctrl']
ALLOW.update(xt90_bat=['xt90_hrn'], xt90_hrn=['xt90_bat'])
ALLOW.update(button=['btnguard', 'btngasket', 'bayf'], btnguard=['button', 'btngasket'], btngasket=['btnguard', 'button', 'bayf'])
TOUCH = {frozenset(q) for q in [('tray', f) for f in FOAM] + [('pack_%d' % FOAM[f][1], f) for f in FOAM] + [('bms', 'foam_2b')] + [('pack_%d' % k, 'pub_tpad_%d' % k) for k in (1, 2, 3, 4)] +
         [('tray', 'bms'), ('tray', 'spl_lv'), ('foam_n', 'ntc'), ('foam_n', 'tray'), ('ctrl', 'pad_2'), ('ctrl', 'ctrl_vhb1'), ('ctrl', 'ctrl_vhb2'),
          ('cplug', 'cplug_b')] + [('ntc', 'pack_%d' % k) for k in (1, 2, 3, 4)] + [('pack_%d' % a, 'pack_%d' % b) for a in (1, 2, 3, 4) for b in (1, 2, 3, 4) if a < b]}
TOUCH_CAD = {('tray', 'pan'), ('pad_1', 'rail_rl'), ('pad_1', 'side_l'), ('pad_2', 'side_l'), ('ctrl_vhb1', 'side_l'), ('ctrl_vhb2', 'side_l'), ('d1', 'deck_r'), ('gx12', 'bayf'),
             ('ctrl', 'seal_t2')} | {
    ('pub_tpad_%d' % k, 'deck_r') for k in (1, 2, 3, 4)}


TOUCH.update(frozenset(pair) for pair in [('gx12','carrier'),('carrier','carrierseal'),('carrier','carrierclip'),('ctrl','ctrl_leads'),('xt90_bat','xt90_hrn'),('button','btnguard'),('btnguard','btngasket'),('button','btngasket')])
TOUCH_CAD.update((k,'bayf') for k in ('carrier','carrierseal','carrierclip','btngasket','button'))          # (the button's Ø16 body in the panel's Ø16.2 hole)



# (9 Dec, option 1) the Ubox's own LATCHING power button, recessed: Spintend recommends a momentary one because a latching one can be knocked off
# (FAQ 9.2, read 9 Dec 2026), and a knocked-off controller has no brakes. It sits in the panel's Ø16 hole (both panels, as before), its bezel on a printed
# guard 2 mm thick on a 1 mm EPDM ring (drawn squeezed to 0.8): its own nut inside clamps bezel, its O-ring, the guard, the ring and the panel. The guard
# is a U round it, open at the top where the deck (y 150) and the panel's foam strip close it, its rim 4 mm over the button's cap (a 22 mm bore: a
# fingertip reaches the cap; a flat face, a shoe or anything rounder than R 13 cannot: at 4 mm + 2 mm of travel it needs R <= 13.1 to press it), a 2 mm
# drain slot at its bottom. The panel keeps its hole and its process: nothing is cut or formed in it. Its O-ring and the ring keep the water out
# (study/leaks8.py: the button through the panel on its own seal; the hose test in the build steps)
BTN = dict(gasket=0.8, t=2.0, bore=22.0, wall=2.5, over=4.0, proud=3.0, drain=2.0, hole=16.2, g_id=16.6, g_od=22.0, top=BAY.YTOP - 0.4)
BTN['seat'] = BAY.XPAN1 + BTN['gasket'] + BTN['t']                    # the button's bezel seat (its face on the guard)
BTN['rim'] = BTN['seat'] + BTN['proud'] + BTN['over']                  # the rim's top: 9.8 mm proud of the panel


def _btn_u(r, x0, x1):
    """the U in the panel's plane round the button, as a solid from x0 to x1 (along the button's axis): a disc of r at the button, a box up to the guard's top"""
    by, bz = BAY.SV['button']
    return cyl(r, (x0, by, bz), (x1, by, bz)).fuse(box(x0, x1, by, BTN['top'], bz - r, bz + r)).cut(box(x0 - 1.0, x1 + 1.0, BTN['top'], BTN['top'] + 20.0, bz - r - 1.0, bz + r + 1.0))


def button_guard():
    """the printed guard round the Ubox's button (PA12, HP MJF): base plate + U rim, the button's thread hole and the drain slot"""
    by, bz = BAY.SV['button']; ro = BTN['bore'] / 2 + BTN['wall']; ri = BTN['bore'] / 2; x0 = BAY.XPAN1 + BTN['gasket']
    base = _btn_u(ro, x0, BTN['seat']).cut(cyl(BTN['hole'] / 2, (x0 - 1, by, bz), (BTN['seat'] + 1, by, bz)))
    rim = _btn_u(ro, BTN['seat'] - 0.01, BTN['rim']).cut(_btn_u(ri, BTN['seat'] - 1.0, BTN['rim'] + 1.0).fuse(box(BTN['seat'] - 1.0, BTN['rim'] + 1.0, by, BTN['top'] + 2.0, bz - ri, bz + ri)))
    rim = rim.cut(box(BTN['seat'], BTN['rim'] + 1.0, by - ro - 1.0, by - ri + 1.0, bz - BTN['drain'] / 2, bz + BTN['drain'] / 2))          # the drain slot at the U's bottom
    return base.fuse(rim).clean()


def button_guard_part():
    """the guard as an order part (its STL and drawing, like the charge carrier)"""
    return Part('pub_btnguard', 'Power-button guard (PA12, HP MJF): a U round the Ubox\'s latching button, its rim 4 mm over the button\'s cap; clamped under the button\'s bezel',
                'rear', 'button_guard', button_guard(), mat='pa12', color=COL['print'], file='public_button_guard', proc='PRINT')


def button_gasket():
    by, bz = BAY.SV['button']; x0 = BAY.XPAN1
    return cyl(BTN['g_od'] / 2, (x0, by, bz), (x0 + BTN['gasket'], by, bz)).cut(cyl(BTN['g_id'] / 2, (x0 - 0.1, by, bz), (x0 + BTN['gasket'] + 0.1, by, bz)))


def button_public():
    """the Ubox's button as drawn: the same envelope as the personal kit's LED button (Ø16 x 36 behind its seat, its Ø20 bezel 3 proud), on the guard"""
    by, bz = BAY.SV['button']; xs = BTN['seat']; r = PT['btn_hole'] / 2
    return cyl(r, (xs + 3.0 - PT['btn_L'], by, bz), (xs, by, bz)).fuse(cyl(r + 2.0, (xs, by, bz), (xs + BTN['proud'], by, bz)))


def side_fixings():
    """The personal controller bolts also clamp the left enclosure wall.
    In the public kit the left wall needs its own two fasteners, like the right wall."""
    result={}
    for i,(x,y) in enumerate(BAY.VESC_SCREWS,1):
        for kind,name,shape,z,axis in [
            ('screw','M5 × 25 button screw',L.bhcs(5,25),-SIDE_IN,(0,0,1)),
            ('washer','M5 flat washer',L.washer(5),-ZR1,(0,0,-1)),
            ('nut','M5 nyloc nut',L.nyloc(5),-ZR1-L.DIN125[5][2],(0,0,-1))]:
            key=f'sidefix_{kind}_{i}'
            result[key]=place(shape,at(x,y,z,axis))
            NAMES[key]=f'Left enclosure wall {name}, station {i}'
    return result


for i in ():                                                                  # (9 Dec: the base CAD fixes the left plate itself now)
    screw,washer,nut=(f'sidefix_{k}_{i}' for k in ('screw','washer','nut'))
    TOUCH.update(frozenset(pair) for pair in [(screw,washer),(screw,nut),(washer,nut)])
    TOUCH_CAD.update([(screw,'side_l'),(screw,'rail_rl'),(washer,'rail_rl')])


def parts():
    c = CTRL; P = dict(packs()); P.update(tpads()); P['tray'] = tray()
    P['ctrl'] = box(*c['x'], *c['y'], c['z0'], c['z0'] + c['T'])
    xe = BAY.EAR['x0'] - 13.5                                                   # (the front corner's sealing tape starts at x 444: the pad and the tape stop before it; the controller's end lies on it)
    P['pad_2'] = box(c['x'][0] + 11.0, xe - 2.0, c['y'][0] + 12.0, c['y'][1] - 12.0, -SIDE_IN, c['z0'])          # between the VHB strips
    P['ctrl_vhb1'] = box(c['x'][0] + 2.0, xe, c['y'][0] + 1.0, c['y'][0] + 11.0, -SIDE_IN, c['z0']); P['ctrl_vhb2'] = box(c['x'][0] + 2.0, xe, c['y'][1] - 11.0, c['y'][1] - 1.0, -SIDE_IN, c['z0'])
    P['pad_1'] = box(c['x'][0] + 11.0, min(c['x'][1] - 11.0, BAY.EAR['x0'] - 2.0), 120.5, 144.0, -ZR0, -ZR0 + SIDE['tape'])          # behind the side plate, above its tape, before the ear
    P['button'] = button_public(); P['btnguard'] = button_guard(); P['btngasket'] = button_gasket()          # (9 Dec, option 1: no switch; the Ubox's latching button, recessed)
    for k, (sh, _) in foam().items(): P[k] = sh
    for k in (1, 2, 3, 4): P['xt60_%d' % k] = box(*PLUG[k]); P['bal_k%d' % k] = box(*BALS[k])
    P['bms'] = bms(); P['spl_lv'] = splices(); P['d1'] = diode(); P['ntc'] = ntc(); P['gx12'] = BAY.gx12_solid(); P['carrier'] = BAY.charge_carrier().shape; P['carrierseal'] = BAY.carrier_seal(); P['carrierclip'] = BAY.carrier_clip()
    n = NTC; P['foam_n'] = box(ARCH['x'][0] + 0.5, ARCH['x'][1] - 0.5, ARCH['y'][1], n['y'] - n['r'], n['z'] - 3.0, n['z'] + 3.0)          # on the tray's bridge over the channel
    c = CPLUG; P['cplug'] = box(c[0], c[1], c[2], CPM, c[4], c[5]); P['cplug_b'] = box(c[0], c[1], CPM, c[3], c[4], c[5])
    P['ctrl_leads'] = ctrl_leads()
    t = XTP; P['xt90_bat'] = box(t['x'][0], t['mate'], *t['y'], *t['z']); P['xt90_hrn'] = box(t['mate'], t['x'][1], *t['y'], *t['z'])          # (10 Dec) the flying pair, stowed
    return P


# (9 Dec) The Ubox ALU 85V 150A as Spintend sells it ("Vertical motor cable" is the only style, read 9 Dec 2026): its three 12 cm 10 AWG phase leads
# leave its broad top face through grommets (the listing's photos), 52, 69 and 85 mm from its battery-lead end and 30 mm from its port edge. Drawn here
# is their shortest possible straight piece out of the face (5.5 mm, the lead's own diameter): where the controller sits today that face is 0.5 mm from
# packs 1 and 3, so these pieces run into the packs. study/public_kit.py reports it (a real conflict: never drawn away). The layouts that do fit
# are in study/wiring8.py fit (model/wiring9.py).
UBOX_EXITS = dict(x_from_lead_end=(52.0, 69.0, 85.0), y_from_port_edge=30.0, od=5.5, straight=2.0)          # (option 1: they turn 2 mm out of their grommets, as routed)


def ctrl_leads():
    c = CTRL; e = UBOX_EXITS; zt = c['z0'] + c['T']; y = c['y'][1] - e['y_from_port_edge']
    s = None
    for dx in e['x_from_lead_end']:
        x = c['x'][1] - dx
        q = cyl(e['od'] / 2, (x, y, zt), (x, y, zt + e['straight']))
        s = q if s is None else s.fuse(q)
    return s


def foam_squeeze():
    """each foam piece: (id, sheet thickness, drawn height, force in N at that squeeze (FOAM_K, linear), the pack it presses)"""
    out = []; h = PY0 - YF
    for k, (on, pk, (a0, a1, b0, b1)) in FOAM.items(): out.append((k, FOAM_T, h, FOAM_K * (a1 - a0) * (b1 - b0) * (1.0 - h / FOAM_T), pk))
    n = NTC; hn = n['y'] - n['r'] - ARCH['y'][1]; out.append(('foam_n', 4.0, hn, FOAM_K * (ARCH['x'][1] - ARCH['x'][0] - 1.0) * 6.0 * (1.0 - hn / 4.0), 0))
    return out


FOAM_PACK = {k: v[1] for k, v in FOAM.items()}


def mine(p):
    """(the public board) the part of the CAD the public kit replaces: the front panel the stress runs model (the board is built with the public panel)"""
    i = p.id
    return i in ('battery', 'bat_tpad', 'vesc', 'vpad', 'vpad2', 'antispark', 'vhb', 'gxplug', 'display', 'dcjack', 'bayf', 'fuse_main', 'foam_fuse', 'button', 'xt90_bat', 'xt90_hrn', 'fuse_chg', 'fuse_disp', 'fuse_cap', 'xt30_f', 'xt30', 'hd75_pad', 'hd75_railpad') or i.startswith(('foam_b', 'foam_s', 'hbolt_M3x40', 'velcro_', 'fsh_tape_')) or (i.startswith('w_') and i not in ('w_mot', 'w_h_p')) or (
        str(p.bom) in ('washerL3', 'nylocM3', 'washerM3') and 310.0 < p.shape.Center().x < 380.0)


# ------------------------------------------------------------------------------------------------ wires
def _w(out, wid, name, pts, od, color, spec, allow, bend=None, cond=None, group='fixed', node='', unprot=False, sleeved=False):
    """group: 'module' (on the tray, comes out with it), 'pack' (a pack's own lead, comes out with it), 'fixed' (stays on the board). node: its electrical node for cables8's rule; unprot: a thin
    wire with nothing at its source end to protect it (it must keep 2 mm from every other node); sleeved: in its own sleeve (the rule allows it to touch)"""
    try:
        solid, Lp, r_b = BAY.wire_solid(pts, od, bend, False, wid)
    except RuntimeError as err:          # (9 Dec) a hand route whose corners leave no room for its bend: drawn without its bends, recorded as bent at 0 mm
        print('cad8_public: %s (drawn without bends: study/cables8.py reports it)' % err)          #   so that study/cables8.py fails it (never drawn away)
        solid, Lp, r_b = BAY.wire_solid(pts, od, bend, True, wid); r_b = 0.0
    out.append(dict(id=wid, name=name, spec=spec, shape=solid, od_mm=od, cond_mm=cond or od, bend_r=r_b, route_mm=round(Lp), cut_mm=int(math.ceil(Lp * 1.12 / 10.0) * 10), allow=allow, color=color,
                    pts=[[round(float(c), 2) for c in q] for q in pts], group=group, node=node, unprot=unprot, sleeved=sleeved))


def _part(out, wid, name, shape, allow, color, od=7.0, group='fixed', node=''):
    """an item on the wires (a splice, an in-line fuse holder, an in-line PTC): checked like a wire, not cut to length"""
    out.append(dict(id=wid, name=name, spec='', shape=shape, od_mm=od, cond_mm=None, bend_r=None, route_mm=0, cut_mm=0, allow=allow, color=color, pts=[], group=group, node=node, unprot=False, sleeved=False))


TAIL_ENDS = {}          # (4 Dec: no tails any more: the tray joins the board at two plugs, the XT90-S and the charge plug)


SOLVED_PUB = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'wiring', 'public_4pack_none.json')
NODE_OF = {'XF+': 'P', 'UB+': 'P', 'UB-': 'N', 'PA': 'ph1', 'PB': 'ph2', 'PC': 'ph3', 'MA': 'ph1', 'MB': 'ph2', 'MC': 'ph3', 'SEN': 'sen', 'COM': 'com', 'BTN': 'btn'}


def solved_packs():
    """(option 1) True once the solved layout has the packs' own leads"""
    import json
    if not os.path.exists(SOLVED_PUB):
        return False
    return 'pk1a' in json.load(open(SOLVED_PUB)).get('wires', {})


def solved_bay(out):
    """(option 1) the solver's routes as harness records (straight runs and circular bends, as routed), and the three bullet pairs where the
    solver put them on the phase wires (the last 32 mm before the grommet end's stub)"""
    import json, sys as _s
    _s.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
    from wiring import geometry as G
    import meshsolid as MS
    if not os.path.exists(SOLVED_PUB):          # (no board wires drawn; study/wiring8.py check fails the kit as not solved)
        print('cad8_public: %s is missing (python study/wiring8.py public 4pack none)' % SOLVED_PUB)
        return
    d = json.load(open(SOLVED_PUB))
    cols = dict(red=(0.85, 0.15, 0.15), black=(0.12, 0.12, 0.12), white=(0.92, 0.92, 0.92))
    cut = {r['id']: r for r in d.get('cut_list', [])}
    pid = lambda w: 'pw_' + w.lower().replace('+', 'p').replace('-', 'n')
    for wid, rec in sorted(d['wires'].items()):
        if rec.get('status') != 'routed':          # (9 Dec) left out of the CAD, never drawn by hand: study/wiring8.py check fails the layout for it
            print('cad8_public: the solved public layout has no route for %s (study/wiring8.py fails it)' % wid)
            continue
        r = cut.get(wid, {}); fa, fb = r['frm'].split('.')[0], r['to'].split('.')[0]
        ends = [fa, fb]                                                  # (the solver names the CAD's parts)
        if 'ctrl' in (fa, fb): ends += ['ctrl_leads']
        if 'grommet' in (fa, fb): ends += ['w_mot']
        if 'xt90_hrn' in (fa, fb): ends += ['xt90_bat']
        if wid in ('PA', 'PB', 'PC', 'MA', 'MB', 'MC'): ends += ['bul_p' + wid[1].lower()]          # (10 Dec: and the motor leads, M*, to the bullet pairs' rear ends)
        solid, L_ = BAY.solved_wire(rec['points'], rec['radii'], rec['od_mm'])
        if wid.startswith(('pk', 'bal')):
            k = int(wid[3] if wid.startswith('bal') else wid[2])
            out.append(dict(id=wid, name=r.get('name', wid), spec=r.get('spec', ''), shape=solid, od_mm=rec['od_mm'], cond_mm=rec['od_mm'] if wid.startswith('pk') else BALD['cond'],
                            bend_r=float(min(rec['radii'])) if rec['radii'] else None, route_mm=round(L_), cut_mm=0,
                            allow=['pack_%d' % k, 'xt60_%d' % k, 'bal_k%d' % k, 'pk%da' % k, 'pk%db' % k, 'bal%d' % k], color=cols.get(r.get('color', 'black'), (0.12, 0.12, 0.12)),
                            pts=[[round(float(c_), 2) for c_ in q] for q in rec['points']], group='pack', node='pack%d' % k, unprot=wid.startswith('bal'), sleeved=wid.startswith('bal'),
                            lead_L=LEAD['L'] if wid.startswith('pk') else BALD['L'], into=0.0))
            continue
        out.append(dict(id=pid(wid), name='%s · %s' % (wid, r.get('name', wid)), spec=r.get('spec', ''), shape=solid, od_mm=rec['od_mm'],
                        cond_mm=rec['od_mm'] if wid in ('XF+', 'UB+', 'UB-', 'PA', 'PB', 'PC', 'MA', 'MB', 'MC') else 1.2, bend_r=float(min(rec['radii'])) if rec['radii'] else None,
                        route_mm=round(L_), cut_mm=r.get('cut_mm') or int(math.ceil(L_ * 1.12 / 10.0) * 10), allow=ends, color=cols.get(r.get('color', 'black'), (0.12, 0.12, 0.12)),
                        pts=[[round(float(c), 2) for c in q] for q in rec['points']], group='fixed', node=NODE_OF.get(wid, wid), unprot=False, sleeved=False))
        if 'xt90_hrn' in (fa, fb):          # (10 Dec) the XT90-S male's leads: their Ubox end is fixed, their cup end comes out of the box with the pair (study/hatch8.py)
            q_ = rec['points']; a_, b_ = (q_[-1], q_[0]) if fa == 'xt90_hrn' else (q_[0], q_[-1])
            out[-1].update(slack_mm=0.0, xt90=dict(fixed=[float(c) for c in a_], cup=[float(c) for c in b_]))
        if wid in ('PA', 'PB', 'PC') and 'bul_a' not in d.get('parts', {}):          # (until 10 Dec the bullet pairs were items on the phase wires)
            secs = G.sections(np.array(rec['points']), np.array(rec['radii']))
            S, _ = G.sample(secs, 0.1); cum = np.r_[0, np.cumsum(np.linalg.norm(np.diff(S, axis=0), axis=1))]
            win = rec.get('items', {}).get('bul' + wid[1]) or [cum[-1] - 6.0 - 32.0, cum[-1] - 6.0]          # (where the solver put it along the wire)
            sel = (cum >= win[0]) & (cum <= win[1])
            bul = MS.to_solid(MS.tube(S[sel], 7.0, 24))
            out.append(dict(id='bul_p' + wid[1].lower(), name='Bullet pair 4 mm, phase %s, in heat shrink (Ø7 × 32): the Ubox\'s lead ↔ the motor\'s lead' % wid[1], spec='', shape=bul,
                            od_mm=7.0, cond_mm=None, bend_r=None, route_mm=0, cut_mm=0, allow=[pid(wid), 'w_mot'], color=(0.9, 0.75, 0.1), pts=[], group='fixed',
                            node=NODE_OF[wid], unprot=False, sleeved=False))


def solved_bullets(out):
    """(10 Dec) the three bullet pairs, parts of the public solve (model/wiring9.py BULLETS): a Ø7 tube along the board in each part box"""
    import json
    if not os.path.exists(SOLVED_PUB):
        return
    d = json.load(open(SOLVED_PUB))
    for cid, row in sorted(d.get('parts', {}).items()):
        if not cid.startswith('bul_') or not row.get('box'):
            continue
        (x0, y0, z0), (x1, y1, z1) = row['box']; ph = cid[-1]
        out.append(dict(id='bul_p' + ph, name='Bullet pair 4 mm, phase %s, in heat shrink (Ø7 × 32): the Ubox\'s lead ↔ the motor\'s lead' % ph.upper(), spec='', shape=cyl(3.5, (x0, 0.5 * (y0 + y1), 0.5 * (z0 + z1)),
                        (x1, 0.5 * (y0 + y1), 0.5 * (z0 + z1))), od_mm=7.0, cond_mm=None, bend_r=None, route_mm=0, cut_mm=0, allow=['pw_p' + ph, 'pw_m' + ph, 'w_mot'],
                        color=(0.9, 0.75, 0.1), pts=[], group='fixed', node=NODE_OF['P' + ph.upper()], unprot=False, sleeved=False))


def harness(solved=True):
    """(option 1: solved=False leaves out the board's wires the wiring solver routes, for its obstacles.) the public kit's wires (4 Dec layout), at their real diameters and bends (study/cables8.py checks them like the personal kit's): the wiring list's ids (W1-W15, C1-C4, B1-B4, S0/S6/S12, H1, T1)
    start each name; each wire has its group (module: on the tray, comes out with it; pack: a pack's own lead; fixed: on the board) and its electrical node.
    The tray's wires run in one channel along the board (z -4 to 6, between the left packs' parts and the right packs'), two layers: YW and Y2"""
    out = []; v = CTRL; x = BAY.XT; vz = v['z0'] + v['T'] / 2.0
    RED, BLK, WHT, BLU = (0.85, 0.15, 0.15), (0.12, 0.12, 0.12), (0.92, 0.92, 0.92), (0.15, 0.35, 0.85)
    G12, G18, G22 = '12 AWG silicone', '18 AWG silicone', '22 AWG silicone'
    M, PK, F = 'module', 'pack', 'fixed'
    TAIL_ENDS.clear()
    cx = lambda b: 0.5 * (b[0] + b[1]); cz = lambda b: 0.5 * (b[4] + b[5])
    Y2 = YW + 4.5; YR = 96.5
    e = {k: fuse_ends(k) for k in FUS}
    # 1. (4 Dec, iFlight's photos) each pack's three leads leave its lead end face along its edge with a narrow side face (LEXIT), 3 mm from that face: one main wire 5 mm under the top
    #    (by the deck), the balance lead at mid-height, the other main wire 5 mm over the bottom. Each goes 2.6 mm out of the face and up the gap (the lower one climbs past the others: they
    #    are one bundle), runs along the gap over the plugs (YRUN) and goes down into the top of its plug. Their routes are checked against the shortest listed lengths (study/public_kit.py)
    for k in ((1, 2, 3, 4) if not solved_packs() else ()):          # (9 Dec: by hand; they are also the wiring solver's obstacles, harness(solved=False))
        xf, d, ze, s = LEXIT[k]; zx = ze + s * LEAD['side']; xc = xf + d * LEAD['out']; pb, bb = PLUG[k], BALS[k]
        sg = 1.0 if cz(pb) > zx else -1.0; mine_ = ['pack_%d' % k, 'xt60_%d' % k, 'bal_k%d' % k, 'pk%da' % k, 'pk%db' % k, 'bal%d' % k]
        yt_, ym_, yb_ = PY0 + PACK[2] - LEAD['dy'], PY0 + PACK[2] / 2.0, PY0 + LEAD['dy']
        xh = xf + d * (LEAD['bend'] + 0.2)          # the top wire turns straight along the gap at its own height (YRUN['hi'] is its exit's); the others go out and up at 45 degrees first
        for wid, pts_, nm in (('pk%da' % k, [(xf, yt_, zx), (xh, yt_, zx), (xh, yt_, cz(pb) + sg * 2.1), (xh, pb[3] - 3.0, cz(pb) + sg * 2.1)], 'by the deck'),
                              ('pk%db' % k, [(xf, yb_, zx), (xc, yb_ + LEAD['out'], zx), (xc, YRUN['lo'], zx), (xc, YRUN['lo'], cz(pb) - sg * 2.1), (xc, pb[3] - 3.0, cz(pb) - sg * 2.1)], 'by the tray')):
            _w(out, wid, 'Pack %d\'s main wire %s (to its XT60H female), as it comes: out of its end at the side edge, along the gap over the plugs and down into its XT60 pair' % (k, nm),
               pts_, LEAD['od'], RED if wid.endswith('a') else BLK, 'the pack\'s own 12 AWG wire to its XT60H (100 to 138 mm listed)', mine_, bend=LEAD['bend'], cond=LEAD['cond'], group=PK,
               node='pack%d' % k)
            out[-1].update(lead_L=LEAD['L'], into=3.0)
        _w(out, 'bal%d' % k, 'Pack %d\'s balance lead (JST-XH 7 pin) from the same edge at mid-height, up the gap, over the plugs and into its socket' % k,
           [(xf, ym_, zx), (xc, ym_ + LEAD['out'], zx), (xc, YRUN['bal'], zx), (xc, YRUN['bal'], cz(bb)), (xc, bb[3] - 2.0, cz(bb))], BALD['od'], WHT,
           'the pack\'s own balance lead, in a 6 mm split sleeve (heat shrink over it; 40 to 45 mm listed)', mine_, bend=3.0, cond=BALD['cond'], group=PK, node='pack%d' % k, unprot=True, sleeved=True)
        out[-1].update(lead_L=BALD['L'], into=2.0)
    # 2. (10 Dec) the tray's power wires (12 AWG silicone, drawn at Ø4.5, W12) round the re-laid tray. Each XT60 male's two wires leave its lower end and go down to its
    #    gap's floor. The - and + splices lie on the tray's strip (x 394..404), right behind the XT90-S's battery half. (10 Dec, late) No two wires of different nodes
    #    run through each other (study/cables8.py): along the channel beside the BMS the two long 12 AWG wires lie side by side on the tray (L0: W3 in the left lane, W8
    #    in the right), the sense and charge leads over them (TL); a wire that crosses them goes one layer up (L1): H1 (the sense splices to the BMS), C4 (the BMS to the
    #    - splice), W4 (to F3). In the alley in front of F5 (x 389.6..410) W3, W7 and C4 turn left to the strip one behind the other; W6 comes in from under pack 3.
    #    In the front gap W7 runs on the floor under W5, which comes down from slot 4 one layer up
    def m_(k, s_): b = PLUG[k]; return (cx(b), b[2] + 2.0, cz(b) + s_ * 3.6)
    n1, p1, n2, p2, n3, p3, n4, p4 = m_(1, -1), m_(1, 1), m_(2, -1), m_(2, 1), m_(3, -1), m_(3, 1), m_(4, -1), m_(4, 1)
    sx, yN, yP, sz = SPL['x'], SPL['yN'], SPL['yP'], SPL['z']; m1, m2 = SPL['M1'], SPL['M2']
    D, L0, L1, L2, TL, zL, zR = W12['od'], W12['L0'], W12['L1'], W12['L2'], W12['TL'], W12['zL'], W12['zR']
    xr0, xr1 = 307.25, 311.85                                                       # the rear gap's two runs along it (1.0 mm off the bulkhead; the other against F1's and F2's backs)
    _w(out, 'he1a', 'W1 · slot 1 − → F1 (30 A) (12 AWG, along the rear gap\'s floor and into the channel, one layer up)', [n1, (xr1, L1, n1[2]), (xr1, L1, 0.0), (326.0, L1, 0.0), e[1][1]], D, BLK, G12,
       ['xt60_1', 'f1', 'tray'], bend=D, cond=D, group=M, node='N')
    _w(out, 'he1', 'W1 · F1 → the − splice (12 AWG, along the tray\'s strip)', [e[1][0], (326.0, L0, -54.0), (388.0, L0, -54.0), (sx[0] + 1.5, yN, sz)], D, BLK, G12, ['f1', 'spl_n', 'tray'],
       bend=D, cond=D, group=M, node='N')
    _w(out, 'hs1', 'W2 · slot 1 + → M1, the mid bus (12 AWG)', [p1, (xr0, 97.25, p1[2]), (xr0, 97.25, 5.0), (m1[0], m1[1], m1[2] + 0.5)], D, RED, G12, ['xt60_1', 'spl_m1', 'hm', 'tray'],
       bend=D, cond=D, group=M, node='MB')
    _w(out, 'hs1b', 'W2 · slot 2 − → M1 (12 AWG)', [n2, (xr0, 97.25, n2[2]), (xr0, 97.25, 27.0), (m1[0], m1[1], m1[3] - 0.5)], D, BLK, G12, ['xt60_2', 'spl_m1', 'hm', 'tray'],
       bend=D, cond=D, group=M, node='MB')
    _w(out, 'he2a', 'W3 · slot 2 + → F2 (30 A) (12 AWG)', [p2, (xr1, L1, p2[2]), (xr1, L1, 66.0), (326.0, L1, 66.0), e[2][1]], D, RED, G12, ['xt60_2', 'f2', 'tray'],
       bend=D, cond=D, group=M, node='P')
    _w(out, 'he2', 'W3 · F2 → the + splice (12 AWG: over W8 into the channel\'s left lane, along it on the tray, left in front of F5 and up to the splice)',
       [e[2][0], (326.0, L1, 15.0), (331.0, L1, 10.0), (331.0, L1, zL), (337.0, L0, zL), (394.0, L0, zL), (394.0, L0, -12.0), (394.0, L2, -21.0), (394.0, L2, -50.0),
        (sx[0] + 2.5, yP, sz + 1.0)], D, RED, G12, ['f2', 'spl_p', 'tray'], bend=D, cond=D, group=M, node='P')
    _part(out, 'spl_m1', 'M1, the mid bus: W2\'s two wires and the bridge W8 soldered together (heat shrink Ø7 × 10), on the floor of the gap behind the packs',
          cyl(3.5, (m1[0], m1[1], m1[2]), (m1[0], m1[1], m1[3])), ['hs1', 'hs1b', 'hm'], BLK, group=M, node='MB')
    _w(out, 'hm', 'W8 · the mid-bus bridge M1 → M2 (12 AWG, along the channel\'s right lane on the tray, right in front of F3)', [(m1[0] + 1.0, m1[1], 0.5 * (m1[2] + m1[3])), (314.5, L1, 8.0),
       (319.5, L0, zR), (427.0, L0, zR), (427.0, L0, m2[3]), (m2[0] + 1.0, m2[2], m2[3])], D, BLK, G12, ['spl_m1', 'spl_m2', 'tray', 'hs1', 'hs1b'], bend=D, cond=D, group=M, node='MB')
    _w(out, 'hs2', 'W4 · slot 3 + → F3 (30 A) (12 AWG, along the front gap and the channel one layer up, over W7 and W8, then right to F3)', [p3, (471.2, L1, p3[2]), (471.2, L1, 0.2),
       (cx(FUS[3][:2]), L1, 0.2), e[3][0]], D, RED, G12, ['xt60_3', 'f3', 'tray'], bend=D, cond=D, group=M, node='MB')
    _w(out, 'hs2c', 'W4 · F3 → M2 (12 AWG)', [e[3][1], (e[3][1][0], L1, 68.0), (433.0, L1, 68.0), (434.0, m2[2], m2[3])], D, RED, G12, ['f3', 'spl_m2', 'tray'],
       bend=D, cond=D, group=M, node='MB')
    _w(out, 'hs2d', 'W5 · M2 → F4 (12 AWG)', [(m2[1] - 1.0, m2[2], m2[3]), (446.0, L1, 68.0), (e[4][1][0], L1, 68.0), e[4][1]], D, BLK, G12, ['f4', 'spl_m2', 'tray'],
       bend=D, cond=D, group=M, node='MB')
    _w(out, 'hs2b', 'W5 · F4 (30 A) → slot 4 − (12 AWG, along the front gap one layer up, over W7)', [e[4][0], (e[4][0][0], L1, 12.0), (470.5, L1, 12.0), (470.5, L1, n4[2]), n4], D, BLK, G12,
       ['xt60_4', 'f4', 'tray'], bend=D, cond=D, group=M, node='MB')
    _part(out, 'spl_m2', 'M2: F3\'s and F4\'s leads and the bridge W8 soldered together (heat shrink Ø7 × 10), on the tray under pack 4', cyl(3.5, (m2[0], m2[2], m2[3]), (m2[1], m2[2], m2[3])),
          ['hs2c', 'hs2d', 'hm', 'ptc6', 'tray', 's6'], BLK, group=M, node='MB')
    _w(out, 'he3', 'W6 · slot 3 − → the − splice (12 AWG; F3 is in its loop), on the tray under pack 3 and left in front of the alley', [n3, (470.5, L0, n3[2]), (408.1, L0, n3[2]),
       (408.1, L0, -42.0), (sx[1] - 1.5, yN, sz + 1.0)], D, BLK, G12, ['xt60_3', 'spl_n', 'tray'], bend=D, cond=D, group=M, node='N')
    _w(out, 'he4', 'W7 · slot 4 + → the + splice (12 AWG; F4 is in its loop): along the front gap\'s floor under W5, the channel\'s left lane on the tray, left down the alley and up to the splice',
       [p4, (473.2, L0, p4[2]), (473.2, L0, zL), (398.6, L0, zL), (398.6, L0, -12.0), (398.6, L2, -21.0), (398.6, L2, -50.0), (sx[0] + 5.5, yP, sz + 1.0)], D, RED, G12,
       ['xt60_4', 'spl_p', 'tray'], bend=D, cond=D, group=M, node='P')
    for k in (1, 2, 3, 4, 5):
        on = {1: ['he1a', 'he1'], 2: ['he2a', 'he2'], 3: ['hs2', 'hs2c'], 4: ['hs2d', 'hs2b'], 5: ['c1a', 'c1']}[k] + ['tray'] + [f_ for f_, (o, pk_, _) in FOAM.items() if o == 'f%d' % k]
        _part(out, 'f%d' % k, ('F%d: fuse 30 A / 58 V MINI (Littelfuse 0997030.WXN) in an in-line holder Optifuse LPM-01B-12Y (125 V DC, IP65), in pack %d\'s %s lead' % (k, k, '−+'[k in (2, 3)])) if k < 5 else
              'F5: fuse 5 A / 58 V MINI (Littelfuse 0997005.WXN) in the in-line holder Optifuse LPM-01B-18R: the charge port\'s, its lead from the + splice', fuse_box(k), on, (0.85, 0.55, 0.10), 12.0,
              group=M, node={1: 'N', 2: 'P', 3: 'MB', 4: 'MB', 5: 'P'}[k])
    for nm, yc, col, ws in (('p', yP, RED, ['he2', 'he4', 'hp', 'c1a', 'ptc12', 's12']), ('n', yN, BLK, ['he1', 'he3', 'hn', 'ptc0', 's0', 'c4'])):
        _part(out, 'spl_' + nm, 'Splice %s (solder, heat shrink Ø7 × 10): the blocks\' ends, the XT90-S\'s battery half, the charge and sense leads' % '+−'[nm == 'n'], cyl(3.5, (sx[0], yc, sz), (sx[1], yc, sz)), ws, col,
              group=M, node='P' if nm == 'p' else 'N')
    # (10 Dec) W9 and W10: the XT90-S female's two 10 AWG leads, from its cups (they face the splices) to the splices; each is cut XT_SLACK longer than its route, the slack laid
    # as a bow on the strip: it lets the pair be lifted out of the box on its leads (study/hatch8.py)
    zc = 0.5 * (XTP['z'][0] + XTP['z'][1])
    for nm, yc, cupy, col in (('p', yP, XTP['cup'][1], RED), ('n', yN, XTP['cup'][0], BLK)):
        _w(out, 'h' + nm, 'W%d · the XT90-S female\'s %s cup → the %s splice (10 AWG, %d mm of slack laid on the strip: it lets the pair out of the box)' % (9 if nm == 'p' else 10, '+−'[nm == 'n'], '+−'[nm == 'n'], XT_SLACK),
           [(XTP['x'][0], cupy, zc), (XTP['x'][0] - 4.0, cupy, zc), (sx[1] - 1.5, yc, sz)], 5.0, col, '10 AWG silicone, soldered into the cup', ['spl_' + nm, 'xt90_bat', 'tray'], bend=5.0, cond=5.0,
           group=M, node='P' if nm == 'p' else 'N')
        out[-1].update(slack_mm=XT_SLACK, cut_mm=int(math.ceil((out[-1]['route_mm'] + XT_SLACK) * 1.12 / 10.0) * 10), xt90=dict(fixed=[sx[1] - 1.5, yc, sz], cup=[XTP['x'][0], cupy, zc]))
    # 3.-5. (option 1) the board's wires as the wiring solver routed them round the Ubox's real lead exits: the XT90-S male's + and - cups -> the
    #    Ubox's battery leads (no switch, no main fuse), its three phase leads -> 4 mm bullets -> the motor's leads at the grommet, the sensor cable,
    #    COMM -> the receiver, PWR.BTN -> its latching button; and the packs' own leads (study/wiring8.py public 4pack none; model/wiring/public_4pack_none.json)
    if solved:
        solved_bay(out); solved_bullets(out)
    # 6. charging. Board: C2 D1's anodes → the port's pins 1 and 2; C1 D1's cathode → the charge plug's pin +; C3 the port's return pair → its pin −. Tray: C1 the + splice → F5 (F5's own 12 AWG lead),
    # F5 → the plug's socket +; C3 the BMS's P− → its socket −; C4 the BMS's B− → the − splice. (10 Dec) the charge plug hangs at the front gap's right end
    d = D1; xd = 0.5 * sum(d['x']); yd = 0.5 * sum(d['y']); zl = d['z'][0] - d['lead']; gp, gn = GXP['p'], GXP['n']; xa = xd + 2.54; cp = CPLUG
    # (integration, 10 Dec) its riser 1 mm further forward (x 486.8, was 485.8): there its centreline came within 1.83 mm of C3b's (x 484.5, z 26 to 30), less than their 2.2 mm
    # diameters (0.37 mm into each other near x 485, z 26.6); now 2.6 mm apart
    _w(out, 'c2', 'C2 · D1\'s anodes (both, in parallel) → the charge port\'s pins 1 and 2 + (18 AWG trunk with paired 22 AWG cup ends)', [(xa, yd, zl + 1.0), (xa, yd, zl - 5.0), (xa, 138.5, 4.0),
       (486.8, 134.5, 15.0), (486.8, gp[1], gp[2]), (gp[0]+1.0,gp[1],gp[2])], 2.2, RED, G18, ['d1', 'gx12'], bend=3.0, cond=2.2, node='port+')
    _w(out, 'c1b', 'C1 · D1\'s cathode → the charge plug\'s pin + (18 AWG, along the front gap over the plugs)', [(xd, yd, zl + 0.5), (xd, 145.0, zl - 4.0), (481.0, 145.0, 0.0), (481.0, 145.0, 60.0),
       (cx(cp) + 1.5, 144.0, cz(cp)), (cx(cp) + 1.5, cp[3] - 2.0, cz(cp))], 2.2, RED, G18, ['d1', 'cplug_b'], bend=3.0, cond=2.2, node='chg+')
    _w(out, 'c3b', 'C3 · the charge port\'s pins 3 and 4 − → the charge plug\'s pin − (18 AWG)', [(gn[0] + 1.0, gn[1], gn[2]), (484.5, gn[1], gn[2]), (484.5, 140.0, 30.0), (479.0, 140.0, 36.0),
       (479.0, 140.0, 60.0), (cx(cp) - 1.5, 140.0, cz(cp)), (cx(cp) - 1.5, cp[3] - 2.0, cz(cp))], 2.2, BLK, G18, ['gx12', 'cplug_b'], bend=3.0, cond=2.2, node='P-')
    _w(out, 'c1a', 'C1 · the + splice → F5 (F5\'s own 12 AWG lead, on the tray\'s strip)', [(sx[0] + 1.5, yP, sz), (384.5, yP, -54.5), (e[5][0][0], 99.0, -49.0), e[5][0]], D, RED,
       '12 AWG (the fuse holder\'s own lead)', ['spl_p', 'f5', 'tray'], bend=D, cond=D, group=M, node='P')
    _w(out, 'c1', 'C1 · F5 (5 A) → the charge plug\'s socket + (18 AWG: out of F5 over W3 into the channel\'s right lane, under the sense leads; up in front of the BMS over C4 and W4, '
       'right in front of F3 and along the tray\'s right edge)', [e[5][1], (e[5][1][0], 96.5, 3.0), (393.5, 96.5, 3.0), (399.0, TL + 0.2, 6.5), (428.5, TL + 0.2, 6.5), (428.5, TL + 0.2, 75.0),
       (472.0, TL + 0.2, 75.0), (cx(cp) + 1.5, 112.0, cz(cp) + 1.5), (cx(cp) + 1.5, cp[2] + 2.0, cz(cp))], 2.2, RED, G18, ['f5', 'cplug', 'tray'], bend=3.0, cond=2.2, group=M, node='chg+')
    bx = BMS['x'][1]
    _w(out, 'c3', 'C3 · the BMS\'s P− → the charge plug\'s socket − (18 AWG, along the tray\'s right edge)', [(bx - 1.0, 96.0, BMS['z'][1] - 1.5), (397.0, 99.0, 72.5), (469.5, 99.0, 72.5),
       (cx(cp) - 1.5, 112.0, cz(cp) + 0.5), (cx(cp) - 1.5, cp[2] + 2.0, cz(cp))], 2.2, BLK, G18 + ', soldered at the BMS', ['bms', 'cplug', 'tray'], bend=3.0, cond=2.2, group=M, node='P-')
    _w(out, 'c4', 'C4 · the BMS\'s B− → the − splice (12 AWG, the BMS\'s own B− lead, extended: out of its front end, across the channel one layer up over W7 and W8 and under '
       'the sense leads, down to the strip)', [(bx - 1.0, L1, 11.0), (403.6, L1, 11.0), (403.6, L1, -12.0), (403.6, L0, -21.0), (403.6, L0, -45.0), (sx[0] + 5.5, yN, sz + 0.5)], D, BLK,
       G12 + ' (the BMS\'s own B− lead, extended)', ['bms', 'spl_n', 'tray'], bend=D, cond=D, group=M, node='N')
    # 7. sense (22 AWG): B1-B4 the sockets → the sense splices (5 wires each, each with its PTC right under the socket); S0, S12 the bus splices → the sense splices through their PTCs;
    # S6 M2 → them through ptc6; H1 the BMS's own sense harness from the splices to the BMS across the channel; T1 the BMS's sensor (4 Dec, E6: 13 hand splices instead of the hub PCB)
    # (10 Dec) the tap wires come into the sense splices at their +z and -z edges
    for k in (1, 2, 3, 4):
        _part(out, 'ptcg%d' % k, 'B%d · its five PTCs RXEF110 (72 V, 1.1 A), one in each tap wire right under socket %d, each in heat shrink, in one 20 mm heat shrink' % ({1: 1, 2: 3, 3: 2, 4: 4}[k], k),
              box(*PTCG[k]), ['bal_k%d' % k, {1: 'b1', 2: 'b3', 3: 'b2', 4: 'b4'}[k]], (0.95, 0.85, 0.55), 9.0, group=M, node='taps%d' % k)
    g = PTCG; zt = SPLV['z'][1] - 1.5
    SENSE = dict(          # (10 Dec, late) along the channel in its top layer TL over the 12 AWG wires, each turned left over the sense splices and down into their top,
        #                    the rear sockets' first (B1, B3), then S6, B4, B2: none crosses another; H1 leaves the splices under them
        b1=('B1 · slot 1\'s socket and PTCs → the sense splices, lower block a (L1-L5; 5 × 22 AWG)', 'ptcg1', 'taps1', [(cx(g[1]), 101.75, cz(g[1])), (313.0, TL, -1.0), (341.5, TL, -1.0),
            (341.5, TL, -11.0), (341.5, 97.5, -11.0)]),
        b3=('B3 · slot 2\'s socket and PTCs → the sense splices, upper block a (L7-L11; 5 × 22 AWG)', 'ptcg2', 'taps2', [(cx(g[2]), 101.75, cz(g[2])), (311.5, 103.0, 19.5), (318.0, 102.75, 12.0),
            (330.0, TL, 2.75), (345.5, TL, 2.75), (345.5, TL, -10.0), (345.5, 97.5, -10.0)]),
        b2=('B2 · slot 3\'s socket and PTCs → the sense splices, lower block b (L1-L5; 5 × 22 AWG)', 'ptcg3', 'taps3', [(cx(g[3]), TL, cz(g[3])), (462.0, TL, -3.6), (399.0, TL, -3.6),
            (390.0, TL, -2.7), (357.0, TL, -2.7), (357.0, TL, -10.0), (357.0, 97.5, -10.0)]),
        b4=('B4 · slot 4\'s socket and PTCs → the sense splices, upper block b (L7-L11; 5 × 22 AWG)', 'ptcg4', 'taps4', [(cx(g[4]), TL, cz(g[4])), (cx(g[4]), TL, 15.0), (450.0, TL, 15.0),
            (440.0, TL, 0.0), (399.0, TL, 0.0), (390.0, TL, 0.9), (353.0, TL, 0.9), (353.0, TL, -10.0), (353.0, 97.5, -10.0)]))
    for wid, (nm, grp, node, pts) in SENSE.items():
        _w(out, wid, nm, pts, 3.5, WHT, '6S JST-XH extension lead, wires 1 and 7 pulled out, a PTC RXEF110 in each other wire at the socket; each wire into its level\'s splice', [grp, 'spl_lv', 'tray'], bend=3.0, cond=1.3,
           group=M, node=node)
    _part(out, 'ptc0', 'In-line PTC RXEF110 (72 V, 1.1 A) soldered into the − splice\'s end, in heat shrink: S0', box(sx[0] - 11.0, sx[0] + 0.5, yN - 1.8, yN + 1.8, sz - 2.4, sz + 1.2), ['s0', 'spl_n', 'ptc12'], BLU, 5.0, group=M, node='N')
    _part(out, 'ptc12', 'In-line PTC RXEF110 soldered into the + splice\'s end, in heat shrink: S12', box(sx[0] - 11.0, sx[0] + 0.5, yP - 1.8, yP + 1.8, sz - 2.4, sz + 1.2), ['s12', 'spl_p', 'ptc0'], BLU, 5.0, group=M, node='P')
    _part(out, 'ptc6', 'In-line PTC RXEF110 at M2, in heat shrink: S6', box(m2[0] + 1.0, m2[1] - 1.0, YT + 8.5, YT + 12.0, m2[3] - 16.0, m2[3] - 4.5), ['s6', 'spl_m2', 'tray'], BLU, 5.0, group=M, node='MB')
    _w(out, 's0', 'S0 · the − splice (L0) → the sense splices (22 AWG, from its PTC, along the strip)', [(sx[0] - 11.0, yN, sz - 0.6), (352.0, yN, sz - 0.6), (348.0, 97.5, -51.5), (348.0, 95.0, SPLV['z'][0] + 1.0)],
       1.8, BLU, G22, ['ptc0', 'spl_n', 'spl_lv', 'tray'], bend=2.0, cond=1.4, group=M, node='N')
    _w(out, 's12', 'S12 · the + splice (L12) → the sense splices (22 AWG, from its PTC, along the strip)', [(sx[0] - 11.0, yP, sz - 0.6), (356.0, yP, sz - 0.6), (352.0, 98.0, -51.5), (352.0, 95.0, SPLV['z'][0] + 1.0)],
       1.8, BLU, G22, ['ptc12', 'spl_p', 'spl_lv', 'tray'], bend=2.0, cond=1.4, group=M, node='P')
    _w(out, 's6', 'S6 · M2 (L6) → ptc6 → the sense splices (22 AWG, beside the other sense leads)', [(0.5 * (m2[0] + m2[1]), YT + 11.0, m2[3] - 16.0), (0.5 * (m2[0] + m2[1]), YT + 11.0, 3.2),
       (399.0, YT + 11.0, 3.2), (390.0, YT + 11.0, 3.65), (349.5, YT + 11.0, 3.65), (349.5, YT + 11.0, -10.0), (349.5, 97.5, -10.0)], 1.8, BLU, G22, ['ptc6', 'spl_m2', 'spl_lv', 'tray'],
       bend=2.0, cond=1.4, group=M, node='MB')
    px0 = SPLV["x"][0] + 2.5
    _w(out, 'h1', 'H1 · the sense splices (L0-L12) → the BMS\'s sense plug (its own harness, across the channel one layer up, over W3 and W8)', [(px0, L1, SPLV['z'][1] - 1.0), (px0, L1, BMS['z'][0] + 1.5)],
       4.0, WHT, 'the BMS\'s own sense harness (13 wires), spliced level by level; its plug at the BMS', ['spl_lv', 'bms', 'tray'], bend=2.5, cond=1.2, group=M, node='levels')
    n = NTC
    _w(out, 't1', 'T1 · the BMS\'s temperature sensor → the groove under the packs where they meet', [(bx - 2.0, YF - 2.0, 17.0), (n['x'][0] - 4.5, YF - 2.0, n['z'] + 2.0),
       (n['x'][0] - 4.5, n['y'], n['z']), (n['x'][0] + 1.0, n['y'], n['z'])], 2.5, WHT, 'the BMS\'s NTC lead', ['bms', 'ntc', 'pack_1', 'pack_2', 'pack_3', 'pack_4', 'foam_n', 'foam_2b', 'tray'], bend=2.5, cond=1.2,
       group=M, node='ntc')
    return out
