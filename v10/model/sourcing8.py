"""sourcing8.py — where every bought part of V8 comes from: the exact thing, shops that ship it, how to pick it, the price and how that price is known.
Quantities are never typed in: they are counted from the CAD (bought()). A bought part without an entry here stops the order pack, and so does an entry that no part uses.

Shops first, because the whole board should come from as few as possible, wherever you are:
  PCBWay  every made part (study/order_pack.py): flat parts, bent sheets with their pressed-in nuts, printed parts. Worldwide.
  JLCMC   almost everything from a catalogue: screws, nuts, washers, shafts, spacers, shoulder screws, plungers, drill bushes, the belt. Worldwide, also to private buyers.
  others  the few things JLCMC does not have (each entry names them).

how      'page'   the product page was opened by script (30 Nov 2026): it exists; sizes and prices load only in a browser, so choose them there as 'pick' says
         'read'   price and size read on the page itself
         'search' price and size from a web search summary: check on the page
         'est'    no price found: an estimate
Prices: about EUR, per piece, without shipping or tax ($1 = 0.92 EUR, GBP 1 = 1.17 EUR). (9 Dec) An exact item's cost on the order list includes VAT: a price read
without it gets 19 % added (_exact); delivery per shop to Germany is DELIVERY / deliveries() (the order pack's your_kit_shops.csv)."""
import re
from collections import Counter

J = 'https://jlcmc.com/product/s/'
DK = 'https://www.digikey.de/en/products/'                     # (4 Dec) DigiKey Germany: the display, jack, port, cap, charger lead, fuse and gap pad lines
SHOPS = {
    'PCBWay': 'https://www.pcbway.com/rapid-prototyping/sheet-metal/', 'JLCMC': 'https://jlcmc.com/product', 'Motedis': 'https://www.motedis.es/en/', 'MISUMI': 'https://uk.misumi-ec.com/',
    'LEMU': 'https://www.lemu.dk/en/', 'Keller & Kalmbach': 'https://www.keller-kalmbach.com/', 'Zoro': 'https://www.zoro.com/', 'RS': 'https://uk.rs-online.com/',
}

# ---------------------------------------------------------------- screws, nuts and washers: by kind; the size comes from the CAD
FAST = {
    'shcs':   dict(what='Socket cap screw DIN 912 / ISO 4762, class 12.9', url=J + 'E02/EDLA/hex-socket-screw-full-partial-thread-standard-type-(din-912-gb-t-70.1)', pick='class 12.9, this size', price=0.15),
    'bhcs':   dict(what='Button head screw ISO 7380-1, class 10.9', url=J + 'E02/EDLG/iso-7380-hex-socket-button-head-screw', pick='class 10.9, this size, no flange', price=0.10),
    'bhcsf':  dict(what='Button head screw with flange ISO 7380-2, class 10.9', url=J + 'E02/EDLG/iso-7380-hex-socket-button-head-screw', pick='the type with a flange (ISO 7380-2)', price=0.15),
    'fhcs':   dict(what='Countersunk screw DIN 7991, class 10.9 (90 degree head, 2 d across; not ISO 10642: its heads reach 2.24 d)', url=J + 'E02/EDLJ/din-7991-gb-t-70.3-hex-socket-countersunk-head-screw',
                   pick='DIN 7991, class 10.9, this size; on arrival the head is at most 2 d across (4 Dec, design freeze: PCBWay cuts the countersinks for DIN 7991 heads)', price=0.12),
    'hbolt':  dict(what='Hex bolt DIN 931 / ISO 4014 (long ones partly threaded), class 10.9; the bars\' M10 x 35: DIN 933, class 12.9 (their 64 N·m needs it)', url='https://www.lemu.dk/en/product/m12x220-hex-bolt-109-id-2101012220',
                   pick='class 10.9 (12.9 for the M10 x 35), NOT 8.8: the friction checks need their full force. LEMU sells single pieces (link: the M12 x 220); also Keller & Kalmbach, Würth. Both kinds of rear plates: 10.9, tightened to 93 N·m (5 Dec: the standard plates too, was 90): see the build steps', price=2.0, shop='LEMU', how='search'),
    'hexs':   dict(what='Hex screw DIN 933 / ISO 4017, class 8.8, zinc plated', url=J + 'E08/ESLA/full-threaded-hexagon-head-bolt', pick='this size; any shop (V10: no hex key needed, the same spanner as its nut)', price=0.06),
    'nyloc':  dict(what='Lock nut with nylon ring DIN 985 / ISO 10511, class 8 or 10', url=J + 'E04/EMLC/anti-loosening-nut', pick='nylon insert, this size', price=0.08),
    'fnut':   dict(what='Flange nut DIN 6923, class 8, smooth flange (NOT serrated)', url=J + 'E04/EMLB/din-6923-1587-carbon-stainless-steel-serrated-flange-and-cap-nuts', pick='DIN 6923, class 8 or 10, no serrations (4 Dec, cost set: class 8 in packs of 100; it holds every screw\'s highest force, rules_check rule 6, with the strut tips at 11.8 N·m)', price=0.15),
    'hnut':   dict(what='Hex nut DIN 934 / ISO 4032, full height, class 10 or 12', url=J + 'E04/EMLA/hex-nut-standard-thin-thickened-coarse-fine-thread', pick='standard height, class 10 or 12', price=0.25),
    'tnut':   dict(what='Thin nut DIN 439 / ISO 4035', url=J + 'E04/EMLA/hex-nut-standard-thin-thickened-coarse-fine-thread', pick='thin type', price=0.15),
    'washer': dict(what='Washer DIN 125 A / ISO 7089: 300 HV (hardened and tempered) for M5 to M12, under the 10.9 and 12.9 screws (4 Dec: M5 and M6 too); 200 HV for M3', url=J + 'E06/EPDA/flat-washer-level-a', pick='this size, this hardness', price=0.04),
    'washerL': dict(what='Large washer DIN 9021 / ISO 7093', url=J + 'E06/EPDN/flat-washers-grade-c-gb-t-95-zinc-plated-carbon-steel-sus304', pick='outside about 3 x the screw; any shop', price=0.06),
}

_ESLU = J + 'E08/ESLU/hex-socket-head-reamer-bolts-dimension-configurable-type-carbon-steel-stainless-steel'
_ADQC = J + 'A06/ADQC/metal-washer-general-precision-size-specified'
_ADQA = J + 'A06/ADQA/metal-washer-general-precision-thickness-selection'

# ---------------------------------------------------------------- everything else, by the part's BOM key
PARTS = {
    'RU85': dict(group='Bearings and shafts', what='Crossed-roller ring RU85UUCC0/P5, made by TRH (Tai Sheng Bearings): 55 x 120 x 15, sealed both sides, 8 + 8 holes', per=2,
                 shops=[('AliExpress, Hydraulic Tool Store: TRH RU85UUCC0/P5', 'https://www.aliexpress.com/item/1005008290588922.html'),
                        ('AliExpress, Linear Motion Products Store: the same TRH part, EUR 69.69 (on 4 Dec it did not ship to every country)', 'https://www.aliexpress.com/item/1005007420899929.html')],
                 pick='The TRH RU85UUCC0/P5. The listing\'s own drawing matches ours: outside 8 x dia 5.5 through, counterbored dia 9.5 x 5.4 deep, on a 105 mm circle; inside 8 x M5 on 65 mm. '
                      'Arrival checks before fitting (return it if one fails; the listing has free returns for 90 days): 1. 55 / 120 / 15 mm, and both hole circles line up with the plates without force. '
                      '2. It turns smoothly all the way round, drag under 0.7 N·m (under 7 N on a 100 mm lever), no play when you rock it. 3. A file skates on the outer ring\'s edge (hardened steel). '
                      '4. Proof load, twice our worst case: bolted in the head, 115 kg on a 1 m lever for one minute; afterwards still smooth, no notch, no play', price=35.79, how='read',
                 note='Read in a browser on 4 Dec 2026: EUR 35.79 with VAT, 990 in stock, standard shipping EUR 23.57 (varies by country), free returns for 90 days. '
                      'Ratings from TRH\'s table for this part (on the second listing): C 20.3 kN, C0 29.5 kN, 1 kg, the same as THK\'s RU85. Our worst static load P0 is 13.2 kN: safety 2.24, 2 needed. '
                      'The ratings are the maker\'s claim, hence the arrival checks. THK original: about EUR 750-1,050'),
    'bar20': dict(group='Bearings and shafts', what='Shaft dia 20 (g6 or h6), hardened and ground, 168.0 long, M10 thread at least 20 deep in both ends', shops=[('JLCMC', J + 'B08/BACF/linear-shaft-solid-straight-both-ends-with-internal-thread-g6-tolerance'), ('Motedis', 'https://www.motedis.es/en/Precision-shaft-20mm-h6-with-thread-machining-M10x25'), ('MISUMI', 'https://es.misumi-ec.com/vona2/detail/110302562730')],
                  pick='JLCMC family BACF: diameter 20, length 168, M10 both ends (check the drawing: thread 20 deep or more). MISUMI: its both-ends threads are 2 x M deep, so 20 mm (from a search; MISUMI sells to businesses)', price=12.13, how='read', note='Motedis: EUR 12.13 a piece without VAT (read on its page, 2 Dec 2026); the page shows no length, so check the price for 168 mm'),
    'pin16': dict(group='Bearings and shafts', what='Hinge pin: shaft dia 16 (g6 or h6), hardened and ground, 215.0 long, M8 thread at least 16 deep in both ends', shops=[('JLCMC', J + 'B08/BACF/linear-shaft-solid-straight-both-ends-with-internal-thread-g6-tolerance'), ('MISUMI', 'https://es.misumi-ec.com/vona2/detail/110302562730')],
                  pick='family BACF: diameter 16, length 215, M8 both ends, thread 16 deep or more (MISUMI: 2 x M, so 16; from a search, MISUMI sells to businesses)', price=10.0, how='est'),
    'pin20': dict(group='Bearings and shafts', what='Steering pin: shaft dia 20 (g6 or h6), hardened and ground, 34.0 long, M12 thread 24 deep in one end (the M12 × 30 bolt goes 19.5 mm in)', shops=[('JLCMC', J + 'B08/BACD/linear-shaft-solid-straight-one-end-with-internal-thread-g6-tolerance')],
                  pick='family BACD: diameter 20, length 34, M12 (BACD-M1G1-P-D20-L34-M12; until 4 Dec this line said 32 long and M10, the CAD was right)', price=6.0, how='est'),
    # (10 Dec, order review F6) DIN 7991 leaves the thread length to the maker; its table (ISO 888) gives b = 2d + 6 = 26 mm up to l 125 and 2d + 12 = 32 above.
    # What the CAD needs is a full-diameter shank down to the last bearing ring it carries: 66 mm below the head's top face on both axles (cad8_front / cad8_rear)
    'axbolt130': dict(group='Bearings and shafts', what='Rear axle: countersunk screw DIN 7991 (head 20 across: PCBWay countersinks at most 20; not ISO 10642), M10 x 130, class 10.9, partly threaded (DIN 7991 at this length: about 32 mm of thread; the maker chooses)', shops=[('Wegertseder 2606-426 (DIN 7991, 10.9), pack of 10', 'https://www.wegertseder.com/ArticleDetails.aspx?AKNUM=2606&Diameter=10')],
                       pick='M10 x 130, DIN 7991, 10.9: 10.9 is required (an 8.8 bolt gives 1.04 against the 1.5 needed in LC2: study/hand8.py, rear axle bending). Its plain, full Ø10 shank must reach at least 66 mm below the head\'s top face: the left bearing\'s inner ring ends 65 mm below it and its 1 mm shim at 66 (a standard part has about 90 mm; the sleeves further on may sit on the thread)', price=3.08, how='read', note='Wegertseder 2606-426: 10 pcs EUR 30.77 incl. VAT (read 4 Dec 2026); no reputable shop found selling single DIN 7991 10.9 M10 x 130'),
    'axbolt100': dict(group='Bearings and shafts', what='Front axle: countersunk screw DIN 7991 (head 20 across: PCBWay countersinks at most 20; not ISO 10642), M10 x 100, class 10.9, partly threaded (DIN 7991 at this length: about 26 mm of thread; the maker chooses)', shops=[('Wegertseder 2606-420 (DIN 7991, 10.9), pack of 10', 'https://www.wegertseder.com/ArticleDetails.aspx?AKNUM=2606&Diameter=10'), ('JLCMC', J + 'E02/EDLJ/din-7991-gb-t-70.3-hex-socket-countersunk-head-screw')],
                      pick='M10 x 100, DIN 7991, 10.9. Its plain, full Ø10 shank must reach at least 66 mm below the head\'s top face: the right bearing\'s inner ring ends there. With DIN 7991\'s 26 mm of thread the shank is full to about 66.5 and the thread starts about 74 below the top; a bolt threaded 32 mm (some makers) starts its thread run-out under that bearing: return it', price=1.63, how='read'),
    'bush20': dict(group='Bearings and shafts', what='Guide bush, oil-free shouldered, high-strength brass with solid lubricant, 20 x 24 x 15, shoulder 32 x 3 (bonded into the side plates with LOCTITE 660)',
                   shops=[('JLCMC BWYH-E-d20-L15', 'https://jlcmc.com/product/s/B01/BWYH/oil-free-bushing-copper-alloy-with-shoulder'), ('MISUMI MPFZU20-15 (the same bush)', 'https://uk.misumi-ec.com/')],
                   pick='BWYH-E-d20-L15: thin-wall type, bore 20 E7, outside 24 r6, length 15. ARRIVAL TEST: one of the two Ø20 g6 bars (line bar20) slides through it by hand, no play you can feel', price=2.5, how='read',
                   note='9 Dec: replaces the sintered bronze SKF PSMF 202615 A51 (SKF: 20 N/mm² static, needs an H7 press fit). Bonded, not pressed: see the build steps'),
    'ir12x18x16': dict(group='Bearings and shafts', what='Needle bearing inner ring 12 x 18 x 16 (hardened and ground)', shops=[('123bearing IR12X18X16', 'https://www.123bearing.com/bearing-housing/needle-roller-bearin/inner-ring/ir12x18x16')],
                       pick='inner ring IR 12 x 18 x 16. Not a drill bush (its rounded hole would press on a 1 mm ring) and not IR 12 x 16 x 12 (its wall is too thin)', price=7.2, how='read', note='123bearing: USD 7.83 (read on its page, 2 Dec 2026)'),
    'washer15x1': dict(group='Spacers and shims', what='Steel washer 15 x 10 x 1.0 (on the left rear bearing: SKF allows Ø15 at most there)', shops=[('JLCMC', _ADQC)], pick='ADQC, size specified: D 15, d 10, T 1.0 (T ±0.1)', price=0.5, how='est'),
    'shim988_18x0.3': dict(group='Spacers and shims', what='Shim DIN 988 18 x 25 x 0.3', shops=[('JLCMC', _ADQA)], pick='inside 18, outside 25', price=0.5, how='est'),
    'shim988_18x0.5': dict(group='Spacers and shims', what='Shim DIN 988 18 x 25 x 0.5', shops=[('JLCMC', _ADQA)], pick='inside 18, outside 25', price=0.5, how='est'),
    'shim988_26x2.0': dict(group='Spacers and shims', what='Shim ring 26 x 37 x 2.0: a made-to-size washer (4 Dec, cost set B; was a DIN 988 shim)', shops=[('JLCMC', _ADQC)], pick='inside 26, outside 37, 2.0 thick; measure 2.0 mm on arrival', price=0.8, how='est'),
    'shim988_18x2.0': dict(group='Spacers and shims', what='Shim 18 x 25 x 2.0 for the hinge pin: each is a STACK of a DIN 988 1.5 mm shim (this line) and a 0.5 mm one (from line shim988_18x0.5, its pack of 100)', shops=[('JLCMC', _ADQA)], pick='inside 18, outside 25', price=0.7, how='est'),
    'sleeve10x35': dict(group='Spacers and shims', what='Steel spacer 10 x 6.2 x 35.0 (outside x hole x length), as a stack of three precision spacers', shops=[('JLCMC', _ADQC)],
                        pick='(9 Dec) ADQC precision type (T ±0.01; the size-specified series stops at 12 mm): per spacer TWO of D 10, d 6, T 12.0 and ONE of D 10, d 6, T 11.0, stacked on its M6 (35.00 ±0.03; d 6 is cut 6.1-6.3)', price=2.0, how='est'),
    'sleeve15x10': dict(group='Spacers and shims', what='Steel spacer 15 x 10 x 10.0 (on the rear bearing: SKF allows Ø15 at most there)', shops=[('JLCMC', _ADQC)], pick='ADQC, size specified: D 15, d 10, T 10.0 (T ±0.1)', price=1.5, how='est'),
    'sleeve16x34.5': dict(group='Spacers and shims', what='Steel spacer 16 x 10.2 x 34.5 on the rear axle, as a stack of three precision spacers', shops=[('JLCMC', _ADQC)],
                          pick='(9 Dec) ADQC precision type (T ±0.01): TWO of D 16, d 10, T 12.0 and ONE of D 16, d 10, T 10.5, stacked on the axle (34.50 ±0.03; d 10 is cut 10.1-10.3)', price=2.5, how='est'),
    'sleeve15x8': dict(group='Spacers and shims', what='Steel spacer 15 x 10 x 8.0 (on the front bearings: SKF allows Ø15 at most there)', shops=[('JLCMC', _ADQC)], pick='ADQC, size specified: D 15, d 10, T 8.0 (T ±0.1)', price=1.5, how='est'),
    'washerM12h': dict(group='Spacers and shims', what='Hardened washer M12 ISO 7089, 13 x 24 x 2.5, 300 HV', shops=[('JLCMC', FAST['washer']['url'])], pick='300 HV', price=0.2, how='est'),
    'washer6340': dict(group='Spacers and shims', what='Hardened washer DIN 6340 for M10, 10.5 x 28 x 4, 350 HV', shops=[('Kramp 634010', 'https://kramp.com/shop-ro/en/p/washer-m10x28x4mm-steel-zinc-plated-din-6340-kramp--634010'), ('Hoffmann 375340 M10', 'https://www.hoffmann-group.com/US/en/hus/p/375340-M10'), ('norelem 07320', 'https://www.norelem.fr/fr/en/Products/Workholding-Systems/Flexible-Clamping-System/Accessories/07320-Heavy-duty-washers-DIN-6340.html')], pick='M10: hole 10.5, outside 28, 4 thick, hardened. Hoffmann and norelem mostly sell to businesses', price=1.0, how='est'),
    'diespring': dict(group='Springs and plungers', what='Die springs ISO 10243, 20 x 10 x 44: ONE red (heavy load, 112 N/mm) and ONE yellow (extra heavy load, 149 N/mm)',
                      shops=[('Berger Tools (maker, UK, ships worldwide): R20-044 red and G20-044 yellow', 'https://www.berger-tools.co.uk/Die_Springs/R_-_Red_Die_Spring_Iso10243_-_Heavy_Load/PartPage/R20-044/'),
                             ('HPC Europe (France, sells to private buyers): R206407 yellow, 149 N/mm', 'https://shop.hpceurope.com/an/produit.asp?prid=1392')],
                      pick='The steering\'s centring spring is chosen by the rider\'s weight (V10): fit the RED one up to 90 kg, the YELLOW one above (drawn: the yellow; study/springs10.py checks both, 60-130 kg). Order both: the other one is for a lighter or heavier rider. '
                           'These are the standard ISO 10243 catalogue rates the design is sized for (it accepts red 110-118, yellow 143-155 N/mm): red 112 (Berger R20-044; Steinel, Norelem), yellow 149 (Berger G20-044, HPC R206407). '
                           'NOT a yellow at 166.7 (BearingBoys\' G20x44) or 170.3 (Essentra 1218628, Century D-306407CS: a US rate table), nor at about 136 (Accu). '
                           'ARRIVAL TEST, each spring: free length 43.3 to 44.7 mm (Berger: +/-0.75; the yoke then squeezes it 0.25 to 1.75 mm at rest, no play). Rate: stand it on a bathroom scale (a 10 mm rod inside keeps it straight, a flat plate on top), '
                           'press it to 43.0 and then to 40.0 mm long (calipers) and read the scale at both: the difference must be 41 to 50 kg for the yellow (134 to 164 N/mm: 149 +/-10 %), 31 to 38 kg for the red (101 to 123 N/mm: 112 +/-10 %). Outside that, send it back', price=2.16, how='read', mult=2,
                      note='5 Dec 2026, read on the maker\'s pages: Berger R20-044 112 N/mm, GBP 1.70; G20-044 149 N/mm, GBP 1.99 (ex VAT). See sourcing_exact.json'),
    'latchspring': dict(group='Springs and plungers', what='Latch: extension spring Lee Spring LE031C01M (music wire): outside 6.35, wire 0.79, 25.4 long, 1.21 N/mm', shops=[('Lee Spring, extension springs', 'https://leespring.com/extension-springs'), ('its catalogue (PDF, read)', 'https://www.leespring.com/sites/default/files/2021-02/extension-springs-lee-spring-us.pdf')],
                        pick='LE031C01 with M for music wire (0.250 x 0.031 x 1.000 inch). Buy a spare pair (4 in all). From Lee Spring GmbH (leespring.de): stock springs ship free within Germany', price=3.0, how='est', mult=2),
    'cfs': dict(group='Springs and plungers', what='Pushes the wheel out: constant-force spring Febrotec 0CF033-0413: 15.87 wide, 0.25 thick, 838 long, 18.4 N ±10 %, 4,000 cycles', per=2, shops=[('Febrotec 0CF033-0413', 'https://www.febrotec.com/en-GB/constant-force-springs/0cf033-0413')],
                pick='0CF033-0413 (Febrotec\'s drum Ø22.2: the printed drum is drawn to it). End hole Ø5.0, 8.7 mm from the tip', price=18.07, how='read', note='9 Dec: replaces Lee LCF 040 10 063S (the same strip but ±20 % on its force). Independent of the wheel lock'),
    'sleeve10x2': dict(group='Spacers and shims', what='Steel spacer 10 x 6.2 x 2.0 (outside x hole x length)', shops=[('JLCMC', _ADQC)], pick='outside 10, hole 6.2, 2.0 thick', price=1.0, how='est'),
    'sleeve10x3.5': dict(group='Spacers and shims', what='Steel spacer 10 x 5.3 x 3.5 (outside x hole x length; latch guides)', shops=[('JLCMC', _ADQC)], pick='length 3.5 +/-0.1: the lip plate (3 mm) slides on it', price=1.5, how='est'),
    'oring18': dict(group='Springs and plungers', what='O-ring 18 x 2.5, NBR 70 (inside 18, cross-section 2.5)', shops=[('eBay: NBR 70 O-rings, 2.5 mm cross-section, choose inside 18', 'https://www.ebay.de/itm/394794331697'), ('HANSA-FLEX OR 18-2.5', 'https://shop.hansa-flex.de/en_GB/sealing-equipment/static-seals/o-rings/nbr-o-rings/or-18-2-5-no/p/OR18-2-5NO')], pick='18 x 2.5, NBR 70 Shore A: squeezed between the strut and its shims (the CAD\'s squeeze: lines() reads it from the part), its friction holds the hinge-lock strut where you leave it (V9, instead of the M8 plunger). Buy a few spares', price=0.22, how='search', note='About EUR 5.38 for 25 on eBay (search result, 2 Dec 2026)'),
    'belt': dict(group='Drive', what='Timing belt HTD 750-5M, 15 wide, single-sided', shops=[('JLCMC H5M', J + 'C02/CDYA/timing-belts-h3m-3.0-h5m-5.0-h8m-8.0'), ('RS Contitech', 'https://uk.rs-online.com/web/p/timing-belts/4750478'), ('Megadyne (Zoro)', 'https://www.zoro.com/megadyne-htd-timing-g-belt-t-belts-750-5m-15/i/G211083134/')],
                 pick='H5M, 15 mm, 750 mm (150 teeth). Not a D750-5M: that one has teeth on both sides. Arrival test (4 Dec, MP2: a catalogue belt instead of Optibelt): 150 teeth, 15.0 wide, a clean mesh on the 72T and 16T pulleys, no cord showing', price=14.0, how='search'),
    'fuse': dict(group='Wiring', what='PERSONAL KIT ONLY. Main fuse 50 A: Littelfuse MAXI 58V 0999050.ZXN (58 V DC, 1 kA, slow blow; a second one as the spare) in an Optifuse LPX-01B-8R in-line MAXI holder (125 V DC, 50 A on its own red 8 AWG leads, 6 in each; maker data sheet Rev F 11/2026). It goes in as sold, its splash cap ON (53 tall with it): standing on the switch\'s lid, cap up (cad8_bay make_inline_main_fuse); its fuse is changed with the battery out, the holder tilted into its place', shops=[('DigiKey: Littelfuse 0999050.ZXN (DK 0999050.ZXN-ND)', DK + 'detail/littelfuse-inc/0999050-ZXN/701069'), ('DigiKey Marketplace, ships from OptiFuse: LPX-01B-8R (DK 2298-LPX-01B-8R-ND)', DK + 'detail/optifuse/LPX-01B-8R/11576684')], pick='2 x 0999050.ZXN and 1 x LPX-01B-8R (red leads). The LPX is a marketplace item: a separate EUR 64.97 flat shipping fee, about 5 days from OptiFuse (no stocked holder of this size is rated over 32 V)', price=30.05, how='read', note='9 Dec 2026, DigiKey DE: 0999050.ZXN EUR 3.89 ex VAT (1,257 in stock); LPX-01B-8R EUR 22.27 ex VAT (774, marketplace). Until 9 Dec this line ordered a Victron MIDI holder the CAD no longer has'),
    # (10 Dec, order review electrical F1) the charge lead's fuse, which wiring9 names in W15 ('BMS charge leads to the charge jack (5 A in-line fuse)') and no line bought.
    # (integration, 10 Dec) the CAD's part fuse_chg carries this bom ('chargefuse', the LPM-01B-18R with 18 AWG leads, wiring9 FUSE_CHG): one part, one line; the public kit's CAD takes it out
    'chargefuse': dict(group='Wiring', what='PERSONAL KIT ONLY. Charge-lead fuse 5 A (the pack\'s BMS charge leads to the charge jack): 2 x Littelfuse 0997005.WXN (MINI blade, 5 A, 58 V DC; one is the spare) in 1 x Optifuse LPM-01B-18R in-line MINI holder (125 V DC, 30 A, IP65 with its cap, red 18 AWG leads: the gauge of the pack\'s charge leads), spliced into the + charge lead where the CAD has it',          # (final fix round) where it sits and what it protects: from the wiring solve (_apply_wiring)
                       shops=[('DigiKey: Littelfuse 0997005.WXN (DK F1873-ND)', DK + 'detail/littelfuse-inc/0997005-WXN/701057'), ('DigiKey Marketplace, ships from OptiFuse: LPM-01B-18R (DK 2298-LPM-01B-18R-ND)', DK + 'detail/optifuse/LPM-01B-18R/11580548')],
                       pick='2 x 0997005.WXN and 1 x LPM-01B-18R, in the same order as the main fuse\'s holder: both holders ship from OptiFuse. 58 V fuses, not the common 32 V MINI ones (the pack is 42 V full)', price=6.18, how='read', fixed=1),
    # (integration, 10 Dec; order review electrical:F4) the display's fuse, soldered into its + lead within 30 mm of the tap at the switch OUT (CAD part fuse_disp, bom 'fusedisp'):
    # Littelfuse 0477.500MXEP. The PICO II 0251001.MXL first chosen (125 V DC, 300 A DC breaking: its data sheet) does not cover what the pack drives into a short at the tap (about
    # 370 to 480 A, wiring9 W13); the 477 breaks 1500 A at 400 V DC (Littelfuse 477 data sheet, revised 08/22/25, read 10 Dec 2026)
    'fusedisp': dict(group='Wiring', what='PERSONAL KIT ONLY. Display fuse: 2 x Littelfuse 0477.500MXEP (0.5 A time-lag, 5 x 20 ceramic with axial leads, 400 V DC, 1500 A DC breaking; one is the spare), soldered into the display\'s + lead near its tap at the switch OUT, in heat shrink (no holder)',          # (final fix round) how far from the tap: from the wiring solve (_apply_wiring)
                     shops=[('DigiKey: Littelfuse 0477.500MXEP (DK F4945-ND)', DK + 'detail/littelfuse-inc/0477-500MXEP/1982205')],
                     pick='2 x 0477.500MXEP. Murata asks for a 0.25 A time-lag fuse in the display\'s + lead; 0.5 A is the smallest 477, and the 0.25 A fuses found (Littelfuse 0215.250MXP) state no DC rating. Not the PICO II 0251001.MXL: 300 A DC breaking is less than the pack can drive into a short there', price=2.96, how='read', fixed=2),

    'thumbM5': dict(group='Battery box', what='Knurled thumb screw DIN 653, M5 x 12 (head 20 x 4)', shops=[('AMECO', 'https://eshop.ameco.cz/products/en/3/91/g1617/65423317'), ('Westfield (stainless)', 'https://www.westfieldfasteners.co.uk/A1-ScrewBolt-ThumbLow-M5.html')], pick='DIN 653, M5 x 12, head 4 mm high. Not the ones with a 7 mm head', price=2.88, how='read', note='AMECO: CZK 72.29 a piece, steel, black oxide (read on its page, 2 Dec 2026)'),

    'rubberM5s': dict(group='Deck', what='Rubber washer M4, 4.3 x 8 x 3 (solid EPDM/SBR): under the deck brackets (it passes the side screw\'s head on its way up the deck screw; 10 Dec: 8 across, the tools list\'s 8 mm hollow punch, as the CAD). You punch them from the 3 mm rubber piece of the next line (4 Dec: no shop with a readable page sells this size)', shops=[('diconfa: the rubberM5 line\'s 3 mm piece', '')], pick='4.3 inside, 8 outside (9 at most: the bracket\'s side screw head is beside it), 3 thick: the 4 mm and 8 mm hollow punches of the tools list\'s set', price=0.0, how='est'),
    'rubberM5': dict(group='Battery box', what='Rubber washer M5, 3 thick, 14 outside (solid EPDM/SBR): the pan\'s thumb screws. You punch them, and the 12 above, from one 200 × 50 × 3 mm piece of solid rubber', shops=[('diconfa: Gummistreifen EPDM/SBR nach Maß, 3 mm', 'https://diconfa.de/gummistreifen-epdm-sbr-weiss-natur-hell-nach-mass/')], pick='3 mm thick is what counts: it sets the seal\'s gap (solid rubber, not foam). Hole 5.3, outside 14: a 5 mm and a 14 mm hollow punch', price=3.75, how='est'),
    'sealP': dict(group='Battery box', what='Rubber strip, EPDM P-profile 9 x 5.5, self-adhesive, for gaps of 2 to 5 mm (about 0.8 m needed)', shops=[('K-Rauta: Stokvis EPDM P-profile 9 x 5.5, 6 m', 'https://www.k-rauta.fi/tuote/tiiviste-p-profiili-stokvis-epdm-valkoinen-9mmx55mmx6m-tlp9556wh/7317549556107'), ('tesamoll P-profile (Galaxus DE)', 'https://galaxus.de/en/s4/product/tesa-tesamoll-classic-p-profile-window-seal-rubber-seal-for-insulation-door-seal-5810227')],
                  pick='P-profile, 9 wide, 5.5 high, made for 2 to 5 mm gaps. Not the ones for 3 to 5 mm, and not E-profile', price=8.95, how='read', note='K-Rauta: EUR 8.95 for 6 m (read on its page, 2 Dec 2026)'),

    'sealtape': dict(group='Battery box', what='Sealing tape: butyl with an aluminium face, 50 x 1.5 mm, 5 to 10 m (about 3 m needed)', shops=[('Galaxus: Gerband 606 aluminium butyl, 50 mm x 10 m', 'https://www.galaxus.de/en/s4/product/gerband-aluminium-butyl-adhesive-tape-606-50-mm-x-10-m-50-mm-adhesive-tape-42323153'), ('Baustoffshop: beko butyl tape, aluminium, 50 mm x 10 m', 'https://www.baustoffshop.de/beko-butylband-dichtungsband-mit-butylkautschuk-kleber-aluminiumfarben-50-mm-x-10-m.html')],
                     pick='butyl rubber with an aluminium face (roof or car repair tape), about 1 to 1.5 mm thick. Plain foil tape does not fill gaps', price=17.7, how='search', fixed=1, note='About EUR 17.70 for 10 m at Galaxus (search result, 2 Dec 2026); the earlier Weinmann & Schanz and B&Q pages are gone'),

    'foamstrip': dict(group='Battery box', what='Foam strip 10 x 2 mm, closed-cell EPDM or neoprene, self-adhesive (about 1.2 m needed), and from the same roll the 34 x 8 strip under the motor plate\'s lower edge (squeezed to 1 mm)', shops=[('any hardware shop', '')], pick='closed cells (open foam soaks up water), 2 mm thick, about 10 wide', price=4.0, how='est', fixed=1),
    'blindgrommet': dict(group='Battery box', what='Closed rubber grommet for a 20.5 mm hole (M20), for sheet of 3 mm (up to 4); the motor\'s 3 phase leads and its sensor lead are pushed through it (2 spares: a torn web shows only at the hose test, after the leads are cut)', shops=[('Essentra GR67M20A (Farnell)', 'https://uk.farnell.com/essentra-components/gr67m20a/grommet-epdm-rubber-20-5mm-grey/dp/3823284')], pick='closed (no hole), EPDM rubber, 20.5 mm hole, up to 4 mm sheet. Many closed grommets only fit 1.5 mm sheet', price=1.5, how='search', spares=2),
    'vhb': dict(group='Battery box', what='3M VHB tape 5952F, 19 mm (side plates, switch and receiver)', shops=[('RS', 'https://uk.rs-online.com/web/p/foam-tapes/1848206')], pick='one roll', price=14.5, how='read', fixed=1),
    'foam': dict(group='Battery box', what='Soft closed-cell foam, EPDM cellular rubber, self-adhesive, A4 sheets (200 × 300) of 4, 6 and 15 mm, one each: two springs 12 × 50 (6 mm) on the pan under the battery and four blocks round it (4 mm, 15 mm and a 12 mm one: two 6 mm layers). The 2 mm strip under the motor plate is cut from the 10 × 2 foam strip roll (line foamstrip), not from these sheets', shops=[('diconfa (maker, DE): Zellkautschuk EPDM ca. DIN A4, self-adhesive, choose the thickness', 'https://diconfa.de/zellkautschuk-epdm-din-a4/')], pick='self-adhesive, 4 mm, 6 mm and 15 mm: one sheet each (50 Shore 00, closed cells, waterproof). Soft: a 30 x 15 piece should need about 25 N (2.5 kg) to squeeze by 30 % (the design\'s FOAM_K, cad8_bay): the 15 mm sheet from 15 to 10.5 mm, the 6 mm from 6 to 4.2; each spring then presses about 37 N: the battery\'s top on its thermal pad against the deck. Hard foam pushes the pan open', price=13.38, how='read', fixed=1,
              note='Read 4 Dec 2026 in a browser (the price shows once a thickness is chosen): EUR 2.62 (4 mm), 3.10 (6 mm), 7.66 (15 mm) with 19 % VAT, in stock; to Germany EUR 3.45 (4.90 with the 15 mm), free from EUR 20; other countries priced at checkout'),
    'gappad': dict(group='Battery box', what='Thermal gap pad Bergquist GAP PAD 1500, 2.03 mm (0.080 in), 1.5 W/mK, tacky both sides, one sheet 406 × 203: the pad 163 × 130 on the battery\'s top, against the deck, which takes its heat', shops=[('DigiKey: Bergquist (Henkel) GP1500-0.080-02-0816 (DK BER229-ND), EUR 32.61 ex VAT', DK + 'result?keywords=GP1500-0.080-02-0816')], pick='GP1500-0.080-02-0816: the sheet gives the 163 × 130 pad, and the public kit\'s four 75 × 48 if you build both. Cut it with a sharp knife on its liner; stick it to the deck (its upper liner off last)', price=32.61, how='read', fixed=1,
                   note='Read 4 Dec 2026 on DigiKey DE: EUR 32.61 ex VAT (38.81 with VAT), 254 in stock, a normal DigiKey listing (not marketplace). Its hardness is not on the page (the line asks for a soft pad: Shore 00 50 or less): check Bergquist\'s data sheet'),
    'display': dict(group='Battery box', what='PERSONAL KIT ONLY (4 Dec, E4: the public kit uses a recessed charge-port carrier in the service position). Battery display Murata DMR20-10-DCM-R-C (2-wire 6-75 V voltmeter, IP67 front with its EPDM gasket and M30 × 1.5 nut); its fuse is line fusedisp (10 Dec: the 0215.250MXP and its Würth holder are gone)',
                    shops=[('DigiKey: Murata DMR20-10-DCM-R-C (DK 811-2858-ND)', DK + 'detail/murata-power-solutions-inc/DMR20-10-DCM-R-C/4156737')],
                    pick='Panel cut-out Ø30.73 with its key notch at the top (as drawn); the gasket under the bezel, the nut inside at 1.3 to 1.9 N·m (its data sheet). Wire it after the AntiSpark; its fuse (line fusedisp) soldered into its + lead near the tap. It shows volts, not percent', price=51.32, how='read',
                    note='Read 4 Dec 2026 on DigiKey DE: display EUR 49.58 ex VAT, 554 in stock (last-time-buy date 31 Mar 2027); fuse EUR 2.05, 2,599 in stock; holder EUR 0.99, 1,763 in stock. The display\'s data sheet asks for a 0.25 A / 300 V time-lag fuse: no 300 V one was found at a readable shop; this one is 250 V AC and its DC rating is not on the page (check it: the pack is 42 to 50 V DC)'),
    'chargeport': dict(group='Battery box', what='Charge jack: Tensility 54-00309, panel DC jack 5.5 × 2.1, IP67 at the panel (its data sheet), M12 × 1 with its silicone gasket, lock washer and nut, 48 V / 9 A (the 10S charger is 42 V), '
                                                 'and its seal cap Tensility 55-00315 (TPV, on a strap with a ring that goes under the jack\'s head)',
                       shops=[('DigiKey: Tensility 54-00309 (DK 839-54-00309-ND), EUR 6.73 ex VAT', DK + 'result?keywords=54-00309'), ('DigiKey: Tensility 55-00315 (DK 839-55-00315-ND), EUR 0.93 ex VAT', DK + 'detail/tensility-international-corp/55-00315/29291729')],
                       pick='Panel cut-out Ø12.5 with two flats 11 apart (its data sheet; cut 0.1 bigger all round, the flats left and right), panel up to 4.5 mm (3 here, plus the cap\'s 1 mm ring). From outside: the cap\'s ring over the thread against the head, then the jack\'s '
                            'gasket; lock washer and nut inside (15 mm spanner, firm: its data sheet gives no torque). Centre pin: tab A, sleeve: tab C (wire them to match the charger\'s plug); tab B (a switch) stays free. The cap on, except while charging. '
                            'In the public kit it is not wired: it closes its hole, capped', price=7.66, how='read',
                       note='Read 4 Dec 2026 on DigiKey DE: jack EUR 6.73 ex VAT (8.01 with VAT), 10,853 in stock; cap EUR 0.93 ex VAT (1.11 with VAT), 2,217 in stock (18 weeks when out). DigiKey DE delivers free from EUR 75, else EUR 25 '
                            '(its page, read 4 Dec). Tensility: the cap is for its sealed 5.5 mm jacks; its skirt (Ø9.4 inside) fits this jack\'s Ø9.4 nose (both drawings). Tensility\'s 3D model draws the thread round: '
                            'check its two flats on arrival. Rated 48 V: below a full 12S pack (50.4 V), so the public kit charges through the M12 port. Until 4 Dec: the 54-00151 (no seal, no rating, no cap)'),
    'xt90': dict(group='Wiring', what='XT90-S anti-spark connector pair', per=2, shops=[('Funduinoshop', 'https://funduinoshop.com/en/components/cable-systems/kabeltypen/xt-system/xt90-s/xt90-plug-and-socket-anti-spark-connection')], pick='one pair', price=5.1, how='read'),
    'wiring': dict(group='Wiring', what='Wire ends: 4 mm gold bullets (3 pairs used), heat shrink 9.5 mm, braided sleeve 8-16 mm (the 10 AWG wire is the next line; 9 Dec: no M6 ring terminals, no kit has a stud for them)', shops=[('ProgressiveRC wire', 'https://www.progressiverc.com/de-de/products/prc-silicone-wire-10-awg'), ('bullets', 'https://www.gator-rc.com/products/gator-rc-4mm-gold-bullet-esc-and-motor-connectors-3-pairs')], pick='as listed', price=23.0, how='est', fixed=1, note='ProgressiveRC 10 AWG: EUR 4.95 a metre and Gator RC 4 mm bullets: USD 3.25 for 3 pairs (both read on their pages, 2 Dec 2026); ring terminals, heat shrink and sleeve estimated'),
    'griptape': dict(group='Deck', what='Grip tape 10 inch x 33 inch (254 × 838 mm), one sheet per deck: the decks are 232 mm wide and the tape stays 1 mm inside their edges (230 wide), so a 9 inch (228.6) sheet is too narrow. Stick it on whole and trim it with a sharp knife along the deck\'s edge from below; cut its openings over the deck screws the same way (no cutting file)',
                     shops=[('skatedeluxe: Jessup Standard 10" griptape, black', 'https://www.skatedeluxe.com/en/p/jessup-standard-10-griptape-black_p125369')], pick='2 sheets, 10 x 33 inch', price=8.99, how='read'),

    'deckbracket': dict(group='Deck', what='Motedis ALUBR20 angle, 6063-T5 aluminium, 20 × 20 × 18 mm, two Ø5.5 mm round holes',
                        shops=[('Motedis', 'https://www.motedis.com/de/Winkel-Alu-elox-20x20')],
                        pick='ALUBR20 with 3 mm walls and both holes 10 mm from the outside corner', price=0.73, how='read'),
    'pem5': dict(skip='pressed in by PCBWay (PEM CLS-M5-2)'), 'pem5s': dict(skip='pressed in by PCBWay (PEM S-M5-2, in the steel lip plate)'), 'pem6': dict(skip='pressed in by PCBWay (PEM CLS-M6-2, in the grip end plates)'), 'pem4': dict(skip='pressed in by PCBWay (PEM CLS-M4-2)'),
    'hubspacer': dict(skip='comes with the wheel: the Maytech wheels (5 Dec)'), 
}


# ---------------------------------------------------------------- the public kit: what to buy instead of the personal kit's battery, motor, controller, switch, wheels and remote (study/public_kit.py
# builds and checks how it fits). Prices were searched on 30 Nov 2026; check them on the page. (The display, LED button, charge socket and receiver sit in the same places with both kits.)
_GF = 'https://www.getfpv.com/batteries/lithium-ion-batteries/auline-21700-s70-4500mah-6s-22-2v-70a-li-ion-battery-xt60.html'
PUBLIC = [          # (3 Dec: the public kit's electronics must be as good as the personal kit's: no Flipsky controller or motor. Keys stay with their line)
    dict(key='public:packs', what='Battery packs: 4 × iFlight Fullsend 6S 4000 mAh Li-ion (EVE 21700 40P/40PL), 88.8 Wh each, 430 g: 77 × 64 × 43 on iFlight\'s EU page and its own dimensioned picture, 74 × 63 × 43 on its US page (both versions ship at random): the CAD is drawn at the larger; XT60H female on a 130 ± 8 mm lead, 6S balance plug (JST-XH 7 pin) on a 45 mm lead (a reseller lists 100 / 40: the CAD checks its routes against those)', qty=4, price=45.99, how='read', shops=[('iFlight (US shop): USD 49.99, in stock, free air post over USD 100 (read 4 Dec)', 'https://shop.iflight.com/Fullsend-6S-4000mAh-Li-Ion-Battery-EVE-Pro2242'), ('iFlight Europe: EUR 65.90 with VAT, OUT OF STOCK on 4 Dec', 'https://iflight-rc.eu/en/products/fullsend-6s-4000mah-li-ion-battery')],
         pick='Order four together and verify the battery shipping terms at checkout. Each pack is 88.8 Wh. Check the carrier rules for the board and its removed packs separately. The four-pack kit is about 355 Wh. Fit each pack with its lead exit at the middle of the box as shown in the public-kit CAD.',
         note='Read 4 Dec 2026: the US shop says 43*63*74 mm, XT60H-F 130 (±8) mm, JST-XH 45 mm, and that the cell and the cable length changed in March 2025, both versions shipped at random; the EU shop says 43 × 64 × 77, 130 and 45 mm, and is sold out. From the US: about EUR 46 each before import VAT'),
    dict(key='public:vesc', what='Controller: Spintend Single Ubox Aluminium 85V 150A, VESC-based, 102 × 57 × 21 mm, variant "No fuse No Bluetooth" (SKU 85150); its accessory pack\'s LATCHING power button is the kit\'s power button (9 Dec: no anti-spark switch)', qty=1, price=155.48, how='read', shops=[('Spintend', 'https://spintend.com/products/single-ubox-aluminum-controller-85v-150a-based-on-vesc')],
         pick='Choose "Vertical motor cable" (the only style) and "No fuse No Bluetooth" (USD 169.00; the page opens on "Add fuse and bluetooth (Recommend)", USD 200.00; Bluetooth only USD 188.00, Fuse only USD 181.00: the listing does not say what that fuse is, so the kit does not rely on it). '
              'In the box: 12 cm 10 AWG phase wires with 4 mm female bullets, a 12 cm 10 AWG battery cable with an XT90 male (cut it off: the kit\'s XT90-S male goes on, soldered with 10 AWG to these leads), and the accessory pack with the LATCHING power button (GH1.25 4-pin to PWR.BTN) and the port cables. '
              'ARRIVAL TEST before it goes in: (1) its case is 102 × 57 × 21 and lies flat on the left side plate\'s pad; (2) the button\'s thread is 16 mm (the panel hole is Ø16.2) with at least 9 mm of free thread (panel 3 + EPDM ring 0.8 + printed guard 2, then its nut), and it has its O-ring; '
              '(3) on the bench, battery on through the XT90-S: press the button once: it comes on and STAYS on (green); press again: off. Spintend\'s FAQ says the Ubox is "assembled with a momentary button" and recommends one, while this listing ships a latching one: if it switches itself off about 3 s after a press, it is set for a momentary button: '
              'then fit Spintend\'s momentary button for the Ubox alum (SKU BUTTALUM, USD 8, the same GH1.25 plug; on: press 1 s, off: hold 3 s) in the same guard. Use the board-specific current and voltage limits in the manual'),
    dict(key='public:motor', what='Motor: Trampa 6376 160 KV with filters (the same as the personal kit\'s), 8 mm hardened shaft with a 3 mm key, 12 × M4 on a 44 mm circle', qty=1, price=215.0, how='read', shops=[('Trampa (GBP 155 without VAT, read on its page)', 'https://trampaboards.com/1x-6376-160kv-trampa-dc-motors-with-basic-filters---p-29503.html'), ('Trampa, new shop', 'https://trampa.co.uk/product/electric-motors/')],
         pick='GBP 155 without VAT on Trampa\'s page; from the UK to the EU add import VAT and handling: about EUR 215. Its 12 × M4 on 44 mm match the motor plate (confirmed on Trampa\'s page). 4 mm bullets on its leads'),
    dict(key='public:remote', what='Remote: Flipsky VX3 waterproof remote (IP67, 1500 mAh, wireless charging) with its receiver; PPM or UART to the controller', qty=1, price=65.3, how='read', shops=[('flipsky.net: USD 71, read 4 Dec 2026 (ships from CN); the receiver size is not published: check it fits the 43 x 20 x 5 room', 'https://flipsky.net/collections/remote/products/flipsky-waterproof-remote-vx3-controller-for-efoil-esurf-esk8')],
         pick='The VX3 with its receiver, wired to the controller\'s COMM port (UART). The receiver\'s size is not published: check it fits the 43 x 20 x 5 room behind the radio window before you stick it in. Charge the remote wirelessly; it is IP67, so rain is fine'),
    # (5 Dec: the Maytech MTMSKW08FBK wheels are the personal kit's own SYL-08 wheels, the same look and the same 'HW' mark inside, and the back wheel's pulley is part of the wheel. The CAD's
    #  wheels are the measured ones, so the public kit buys the full set; the MBS route (hubs, tyres, tubes, pulley, 16100 bearings, spacer tubes, shims) stays as one alternative line)
    dict(key='public:wheels', what='Wheels: Maytech MTMSKW08FBK, the full set of 2 front + 2 back wheels, 200 × 50 (8 inch) pneumatic, aluminium hubs; each back wheel with its 72-tooth HTD 5M pulley as part of the wheel (the same wheels as the personal kit\'s SYL-08: the "HW" mark inside)', qty=1, price=76.91, how='read',
         shops=[('Maytech: MTMSKW08FBK, 2 front + 2 back', 'https://maytech.cn/products/maytech-mtmskw08fbk-8-inch-front-and-rear-wheels-for-electric-mountainboard-with-72t-wheel-pulley')],
         pick='One front wheel is the board\'s front wheel, one back wheel the rear wheel with its pulley; the other front and back wheel are spares. The pulley does not come off the back wheel. '
              'ARRIVAL TEST: the "HW" mark inside each hub; a 10 mm axle bore; across the two bearings\' outer faces 45 mm on a back wheel and 48 on a front one, as the personal kit\'s (the axles, spacers and fork are made to those); '
              'a 72-tooth HTD 5M pulley that takes the 15 mm belt. If one fails, send it back before you build. '
              'Stock (9 Dec 2026): read sold out in every variant in the morning; available again in every variant at 19:21 to 19:50 CET (maytech.cn, its own store data: 2 front USD 40.00, 2 back USD 43.60, the set USD 83.60; '
              'the stock count is not shown). If it sells out again, no other wheel fits the same way: the MBS route (below) needs its own sleeves, pulley place and belt check; Flipsky\'s 8-inch ATM set has a 60T pulley for a 20 mm belt. '
              'Maintenance: the 6200-2RS bearings are cheap wear parts: spin each wheel by hand every month and replace a rough or noisy bearing (a hard side landing can dent them)'),
    dict(key='public:wheels_mbs', what='ALTERNATIVE, not bought: the MBS route (the public kit\'s wheels until 5 Dec): 2 Rockstar Pro II hubs 13273 (45 wide, 28 mm seats), 2 T3 tyres 200 × 50 with tubes, the 72T pulley 47072, 4 Enduro 16100-2RS bearings, 2 spacer tubes and 2 front hub shims 10 × 16 × 1.5', qty=0, price=189.71, how='read',
         shops=[('MBS: Rockstar Pro II hub 13273 (the tyres, tubes and pulley in the same order)', 'https://mbs.com/shop/p/mbs-rockstar-pro-ii-aluminum-hub-silver')],
         pick='Only if the Maytech set cannot be had: about EUR 190 a board without shipping (prices read 4 and 5 Dec; 9 Dec: hub, pulley 47072, tyre and tube in stock at mbs.com). It does NOT fit like the CAD\'s wheel '
              '(MBS drawings, read 9 Dec): 16100 bearings (10 × 28 × 8) 38.2 mm across their faces (the CAD: 6200, 48 front / 45 rear), the pulley on 5 × M4 on Ø80.3 (the CAD: 4 × M5 on Ø64) and its teeth about 9 mm further in, a 194 mm tyre: '
              'its sleeves, the belt line and the belt guard must be designed and checked for it before it replaces the Maytech wheels'),
    dict(key='public:pulley', what='Motor pulley HTD 5M, 16 teeth, 15 mm wide, 8 mm bore with a 3 mm keyway', qty=1, price=10.0, how='est', shops=[('any electric-skateboard shop', '')], pick='16 teeth, as drawn: with the 72-tooth wheel pulley that is 4.5 to 1. The keyway must suit the Trampa motor\'s 3 mm key'),
    dict(key='public:charger', what='Charger: Mean Well NPB-240-48TB (240 W, 4 A, adjustable 42 to 60.8 V, 2- or 3-stage; screw-terminal output: 4 Dec, E5, was the XLR version)', qty=1, price=76.53, how='read', shops=[('TME', 'https://www.tme.eu/de/katalog/?queryPhrase=NPB-240-48TB')],
         pick='Public 12S charging system only. Factory three-stage 57.6 V boost is unsuitable for this pack. Verify the cell supplier limits, two-stage settings and current limit on a calibrated electronic load before connecting the battery. Validate pack-terminal voltage through the diode over the full taper, termination and BMS trip behaviour. The system target is 49.8 V at the pack; the variable diode drop cannot establish a safe fixed charger setting.',
         note='Electrical commissioning pending. Verify lead polarity, fault protection, terminal cover and strain relief before energising.'),
    dict(key='public:chargerlead', what='Charger lead: Amphenol LTW M12A-04BMMM-SL8A01 (M12 A-coded 4-pin male, moulded on 1 m of cable, IP68); its free end\'s four cores screw into the charger\'s terminal block (4 Dec, E5: no XLR plug)', qty=1, price=7.77, how='read', shops=[('DigiKey: Amphenol LTW M12A-04BMMM-SL8A01, EUR 7.77 ex VAT (7 in stock)', DK + 'detail/amphenol-ltw/M12A-04BMMM-SL8A01/7618588')],
         pick='Two cores to each pole: M12 pins 1 + 2 to the charger\'s +V, 3 + 4 to its −V; ferrules on the cores. Check the cores\' colours against the pins with a meter before the first charge. Its cores\' gauge is not listed: 4 A shared by two',
         note='Read 4 Dec 2026 on DigiKey DE: the M12 cable EUR 7.77 ex VAT, 7 in stock (order it early), 1.0 m'),
    dict(key='public:bms', what='BMS: JBD-SP14S004 (Jiabaida) smart BMS 7 to 14S, Bluetooth + UART, 64 × 53 × 12, set to 12S Li-ion, with its sense harness and temperature sensor (4 Dec, E3: from JBD\'s own store)', qty=1, price=22.19, how='read', shops=[('AliExpress: JBD BMS Official Store', 'https://www.aliexpress.com/item/1005009770531419.html'), ('Nexun (EUR 44.73 with VAT, read 4 Dec)', 'https://nexun.pl/en/products/smart-bms-7-14s-with-bluetooth-advanced-battery-pack-management-1417.html')],
         pick='ARRIVAL TEST before it goes in (4 Dec, E3): its label and the app say JBD and SP14S004 (7-14S); it pairs over Bluetooth; set to 12 cells Li-ion and every setting below saves and reads back; measure its size (the drawing has 64 × 53 × 12; one listing text says 63 × 52 × 9) and its standby drain; on a bench supply each cell input reads its own voltage. If one fails, send it back (AliExpress buyer protection). Wired for charging only: the charger goes through it, the controller never does, so it can never cut drive or brakes (its 30 or 50 A rating does not matter). Before you order, ask: can its settings be changed (one shop says factory locked)? charge over-current 5 A or more? how are its unused inputs B13/B14 wired for 12S? Settings: the build page (4 Dec, electrical review: its discharge over-current and short-circuit protection at their lowest values: wired for charging only, any current the other way is a fault)'),
    dict(key='public:ptc', what='Resettable fuses Littelfuse RXEF110 (PolySwitch, 72 V, 1.1 A hold, 2.2 A trip, 40 A max): 20 at the balance sockets, 3 at the bus sense wires, 3 spare', qty=26, price=0.41, how='search', shops=[('Farnell AT (about EUR 0.41, search result)', 'https://at.farnell.com/en-AT/littelfuse/rxef110k/fuse-resettable-ptc-72vdc-1-1a/dp/2786695'), ('RS UK', 'https://uk.rs-online.com/web/p/resettable-fuses/5176685')],
         pick='RXEF110 (the K suffix is the bulk pack). 4 Dec (electrical review): all in-line, so no thin wire runs unprotected from where its current comes: five right behind each balance socket (one in each tap wire), and one soldered straight into each bus end (the − splice, the bridge W8, the + splice), each in heat shrink'),
    dict(key='public:fuse30', what='Pack fuses: Littelfuse 0997030.WXN, MINI blade, 58 V DC, 30 A, 1 kA breaking: one in each pack\'s own lead (4 + 2 spare)', qty=6, price=0.91, how='read', shops=[('DigiKey UK (GBP 0.78 without VAT, read on its page)', 'https://www.digikey.co.uk/en/products/detail/littelfuse-inc/0997030-WXN/701063')],
         pick='58 V, NOT the common 32 V MINI fuses: a pack fuse can see the full 50 V'),
    dict(key='public:fuse5', what='Charge-port fuse: Littelfuse 0997005.WXN, MINI blade, 58 V DC, 5 A (1 + 1 spare)', qty=2, price=0.91, how='read', shops=[('DigiKey UK (GBP 0.78, read on its page)', 'https://www.digikey.co.uk/en/products/result?keywords=0997005.WXN')], pick='58 V'),
    dict(key='public:fuseholder', what='In-line MINI fuse holders Optifuse LPM-01B-12Y (125 V DC, 30 A, IP65, 12 AWG 4" UL1015 leads; 40.5 long, 11 wide, 24.6 tall with its cap: its data sheet Rev E 10/2025): the pack fuses F1 to F4, the charge fuse F5 and one spare', qty=6, price=3.54, how='read',
         shops=[('Optifuse (maker): LPM-01 in-line fuse holders, data sheet Rev E 10/2025', 'https://www.optifuse.com/inline-fuseholders-lpm-01.php'), ('DigiKey DE: LPM-01B-12Y, 1,599 in stock; LPM-01B-18R, 1,250 in stock (9 Dec)', 'https://www.digikey.de/en/products/result?keywords=LPM-01B-12Y'), ('Zoro US: LPM-01B-12Y, USD 3.85 each, sold in 3s (9 Dec)', 'https://www.zoro.com/search?q=LPM-01B-12Y')],
         pick='Six LPM-01B-12Y (F1 to F5 and a spare). Both the -12Y and the 18 AWG -18R are DigiKey Marketplace items that ship from OptiFuse with a separate EUR 64.97 flat fee (both pages, read 10 Dec 2026): the public kit\'s delivered total counts it. They take the kit\'s standard MINI blades (Littelfuse 0997030.WXN 30 A and 0997005.WXN 5 A, both 58 V DC). Leads butt-spliced into the harness',
         note='9 Dec: replaces Littelfuse 0FHM0002ZXJN: Littelfuse\'s own FHM data sheet (2022, rev 061622-A) rates every FHM holder 32 V DC, below the packs\' 50.4 V. Optifuse rates LPM-01 at 125 V DC and lists 32, 58, 80 and 125 V MINI blades for it. Price: USD 3.85 read at Zoro (DigiKey did not show a EUR price to an automated read), here at $1 = 0.92 EUR'),
    dict(key='public:diode', what='Port diode D1: MBRF20200CT (200 V, 20 A dual Schottky, fully isolated TO-220F / ITO-220AB), both anodes in parallel', qty=1, price=1.0, how='est', shops=[('any electronics shop (Vishay, ON Semi, Diodes Inc. make it)', '')],
         pick='200 V, not 100 (4 Dec, electrical review): a home-made charger lead wired the wrong way round puts the charger and the battery in series across it, 100 to 107 V. The FULLY ISOLATED package (F in the name): its back is not the cathode. Flat against the deck on two layers of the controller\'s thermal pad (left over from that line), no screw hole, held by a 19 mm strip of the VHB tape (the main list\'s roll) across it onto the deck; about 2 W at 4 A'),
    dict(key='public:balleads', what='Balance sockets: 6S JST-XH extension leads (7 pin, 22 AWG, at least 200 mm), one per pack', qty=4, price=2.50, how='est', shops=[('any RC shop', '')], pick='Pull wires 1 and 7 out of the socket\'s end (only pins 2 to 6 go on: no thin wire may run beside a main lead). 10 to 15 mm behind the socket, cut each other wire and solder a PTC in (heat shrink each, then one 20 mm heat shrink over the five). Cut the plug end off; each wire goes into its level\'s splice (4 Dec, E6: 13 hand splices, no hub PCB)'),
    dict(key='public:labels', what='Labels: heat-shrink markers or cable tags in two colours, numbers 1 to 4, and a tag for the BMS plug; (6 Dec) the same kit is the harness\'s short heat shrink', qty=1, price=3.0, how='est', shops=[('any electronics or RC shop', '')],
         pick='4 Dec (electrical review): the packs come out with their plugs, and outside the box any lead reaches any dock. Mark each pack, its XT60 and its balance socket: 1 and 3 RED (the left packs, the lower block), 2 and 4 BLUE (the right packs, the upper block). A pack in a dock of the other block trips that socket\'s PTCs, which then drain its cells even with the board off'),
    dict(key='public:carrierclip', what='Charge carrier retaining ring: external circlip DIN 471 for a 30 mm shaft, stainless 1.4122 (the ring Rotor Clip sells as DSH-30SG)',qty=1,price=6.38,how='read',shops=[('Accu: HEC-30-A2','https://accu-components.com/de/aussenringe/73249-HEC-30-A2')],pick='Fit with external circlip pliers before installing the bay electronics. Verify full seating and axial retention in the printed groove.'),
    dict(key='public:carrierseal', what='Face gaskets, closed EPDM rings cut from one 1 mm sheet: the charge carrier\'s (OD 38.4, ID 33.3) and the power-button guard\'s (OD 22, ID 16.6)',qty=1,price=3.59,how='read',shops=[('diconfa: EPDM rubber sheet, 1 mm','https://diconfa.de/en/epdm-rubber-sheet-din-a4-or-a5/')],pick='Cut each as one continuous ring (and, converting the panel, the jack blank\'s ring OD 18 / ID 12, under its nut inside). Verify the design compression to 0.8 mm and water-test the empty enclosure.'),
    dict(key='public:chargerac', what='Grounded AC mains lead for public charger, IEC C13 to local wall plug',qty=1,price=8.11,how='read',shops=[('DigiKey: AC-11206-180','https://www.digikey.de/en/products/detail/compucableplususa/AC-11206-180/26832339')],pick='One approved grounded cord for the destination and mains voltage. The NPB-240 has a Class I C14 inlet. Confirm whether the seller includes a cord.'),
    dict(key='public:port', what='Charge port: Tensility 54-00181, M12 A-coded 4-pin FEMALE panel socket (IP67, 4 A), nut inside, O-ring under its outside flange, and its cap Amphenol LTW CAP-WBDFSMA1, for the keyed two-flat opening in the recessed carrier', qty=1, price=5.66, how='read', shops=[('DigiKey: Tensility 54-00181 (DK 839-54-00181-ND), EUR 4.91 ex VAT', 'https://www.digikey.de/de/products/detail/tensility/54-00181/13548419'), ('DigiKey: Amphenol LTW CAP-WBDFSMA1, EUR 0.75 ex VAT', DK + 'detail/amphenol-ltw/CAP-WBDFSMA1/20371817')],
         pick='Tensility drawing rev A: PG9 cutout 15.3–15.6 mm diameter, 13.5–13.8 mm across two flats, panel thickness 3.5 mm maximum. Install in the 3 mm carrier floor. Terminate using 22 AWG maximum solder-cup conductors and verify pin numbering, cable polarity and cap fit on the actual connector set.',
         note='DigiKey lists 18 weeks for manufacturer replenishment. On-hand quantity can ship from stock. Check the current quantity and delivery estimate for your destination at checkout.'),
    dict(key='public:checker', what='Cell checker: 1 to 8S Li-ion voltage checker (pocket size)', qty=1, price=8.0, how='est', shops=[('any RC shop', '')], pick='Check every pack before it goes back in: cells 3.0 to 4.2 V, within 0.03 V in a pack, pack totals within 0.3 V of each other'),
    dict(key='public:caps', what='Covers: XT60 caps and JST-XH covers for the packs (flying) and for empty docks', qty=8, price=0.60, how='est', shops=[('any RC shop', '')], pick='An empty dock\'s XT60 stays live while other packs are in: cap it'),
    dict(key='public:harness', what='Power, charge and sense harness: 4 × XT60H male (from a 5-pair XT60H kit), 18 AWG red and black 0.5 m each (C1 to C3), 22 AWG 0.5 m (S0, S6, S12), heat shrink 3, 4, 6 and 9 mm from the labels line\'s kit (6 Dec: one kit; W2 and W5 each in its own 6 mm sleeve; the 13 sense splices L0 to L12 each in 3 mm, then one sleeve over them), braided sleeve; its 10 AWG stubs come from the wiring line, its 12 AWG wire is the next line', qty=1, price=18.0, how='est', shops=[('AMASS XT60H, 5 pairs (EUR 8.49, search result)', 'https://www.handyhuellen.berlin/products/vuniversum-5-paar-10-stuck-amass-original-premium-xt60h-xt60-goldstecker-stecker-buchse-male-female-inkl-schutzkappen-2pin-verpolsicher-hochstromstecker-fur-lipo-akku-rc-60a-gelb')],
         pick='Solder it as drawn (page: the public kit\'s wires; each wire\'s name starts with its id in the wiring list). Blocks by side: the left packs in parallel, the right packs in parallel, the two blocks in series. The 13 sense splices (4 Dec, E6): for each level L0 to L12, its tap wires (L1-L5: packs 1 and 3; L7-L11: packs 2 and 4; L0, L6, L12: S0, S6, S12) and the BMS\'s own sense wire of that level, soldered, each in heat shrink; check every level against the BMS\'s 12S table with a meter before its plug goes into the BMS'),
    dict(key='public:wire12', what='12 AWG silicone wire, 1 m red + 1 m black, fine-stranded, outside Ø4.5 at most: the tray\'s power wires W1 to W8 and C4 (10 Dec: drawn at Ø4.5; about 0.7 m of each colour is cut)', qty=1, price=12.95, how='read',
         shops=[('Team Corally (maker): Ultra V+ 12AWG black and red, 2 × 1 m, C-50112', 'https://corally.com/en/product/c-50112/team-corally-ultra-v-silicone-wire-super-flexible-black-and-red-12awg-1731-005-strands-od-45mm-2x-1m')],
         pick='C-50112: one black and one red 1 m length (or C-50110 red and C-50111 black, EUR 6.95 each). Any 12 AWG silicone wire of a reputable shop with fine strands (0.08 mm or finer) and an outside diameter of 4.5 mm or less fits the routes'),
    dict(key='public:pack_big', what='Single-battery option in development: supplier-built 12S2P P50B, about 432 Wh, with pack-level protection', qty=0, price=450.0, how='est',
         shops=[('Molicel P50B cell specification', 'https://www.molicel.com/inr-21700-p50b/')],
         pick='The 158 × 136 × 50 mm case envelope clears the checked hard parts with the separate switch removed. Supplier pack, inrush protection, charge interface, wire routing, thermal path and mounting remain to be verified.',
         note='Excluded from the build quantities. EUR 450 is the earlier planning estimate. A fitted pack needs a supplier drawing and quotation.'),
    dict(key='public:charger_travel', what='OPTION, for travelling: ToolkitRC M6AC (100 W, 1 to 6S balance charger), one pack at a time, outside the board', qty=0, price=69.90, how='search', shops=[('Robitronic (EUR 69.90, search result)', 'https://shop.robitronic.com/en/toolkitrc-m6ac-tk13800'), ('RC Team', 'https://www.rcteam.com/en/products/toolkitrc-charger-m6ac-1-6s-15a-100w-ac-dc-tk13800')],
         pick='Not needed at home: the board charges itself. Only to charge packs you have taken out to fly: LiPo mode (4.20 V per cell), balance plug in, 2 A or less, and bring them all back at the same state'),
    dict(key='public:pad', what='Thermal pads for the controller (4 Dec): 1.5 mm, 80 × 33, in front of the side plate between two VHB strips (squeezed to 1.1), and 0.5 mm, three layers 80 × 23, behind it', qty=1, price=16.0, how='est', shops=[('RS Wuerth WE-TGF', 'https://de.rs-online.com/web/p/warmeleitmaterialien/2420150')], pick='1.5 mm and 0.5 mm, 3 W/mK or more, cut to size'),
    dict(key='public:gappad', what='Battery thermal pads: Bergquist Gap Pad 1500, 2.032 mm, 1.5 W/mK, tacky on both sides. Cut four 75 × 48 mm pads from two 101.6 mm square sheets.', qty=2, price=9.93, how='read',
         shops=[('DigiKey Germany: GP1500-0.080-02-0404 (BER164-ND)', 'https://www.digikey.de/en/products/detail/bergquist/GP1500-0-080-02-0404/307786')],
         pick='Cut two 75 × 48 mm pads from each sheet and stick all four to the deck. A personal and a public board built together can share the personal board’s larger sheet.',
         note='7 Dec 2026: €9.93 per sheet before VAT in stock on DigiKey Germany. Same series, thickness, conductivity and adhesive as the large GP1500-0.080-02-0816 sheet.'),
    dict(key='public:foam', what='Soft closed-cell foam, EPDM cellular rubber, self-adhesive, one A4 sheet (200 × 300) of 4 mm: eight pads 15 × 15 under the packs\' ends, on the tray\'s fuses, bosses and the BMS, and the temperature sensor\'s finger', qty=1, price=2.62, how='read', shops=[('diconfa (maker, DE): Zellkautschuk EPDM ca. DIN A4, self-adhesive, 4 mm', 'https://diconfa.de/zellkautschuk-epdm-din-a4/')],
         pick='As soft as the personal kit\'s battery pads: a 30 × 15 piece needs about 25 N to squeeze by 30 % (the design\'s FOAM_K): this 4 mm sheet from 4.0 to 2.8 mm. Cut as drawn (chosen by force): about 10 N a pad, 21 N a pack, 83 N in all: the packs\' tops pressed on their thermal pads against the deck; the pan\'s seal was worked out for that. Harder foam pushes the pan open',
         note='Read 4 Dec 2026 in a browser: 4 mm EUR 2.62 with 19 % VAT, in stock, 50 Shore 00, closed cells; to Germany EUR 3.45, free from EUR 20'),
]


def bought(parts):
    """count every bought part of the CAD: ({(kind, size): quantity}, {BOM key: quantity}, unknown keys)"""
    fast, other, unknown = Counter(), Counter(), []
    for p in parts:
        if p.proc in ('LASER', 'LASER+BEND', 'PRINT', 'REUSE'): continue
        m = re.match(r'^(shcs|bhcs|bhcsf|fhcs|hbolt|nyloc|fnut|hnut|tnut|washerL|washer)_(M[\d.]+(?:x[\d.]+)?)_\d+$', p.id)
        if m and (str(p.bom) == 'screws' or str(p.bom) not in PARTS):
            kind = 'hexs' if m.group(1) == 'hbolt' and float(m.group(2)[1:].split('x')[0]) <= 6 else m.group(1)          # (V10: small hex screws are their own line kind)
            fast[(kind, m.group(2))] += 1; continue
        k = str(p.bom)
        if p.proc == 'HARNESS': k = 'wiring'
        if k in PARTS: other[k] += 1
        else: unknown.append((p.id, k))
    return fast, other, unknown


import os as _os, json as _json, math as _math
_EX = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), 'sourcing_exact.json')
EXACT = _json.load(open(_EX))['lines'] if _os.path.exists(_EX) else {}          # (V9 final, 3 Dec) the exact item per line: shop, direct link, what to select, pack, pack price read on the page


# ---------------------------------------------------------------- (final fix round, 10 Dec) the personal kit's wiring as the CAD builds it
# The wiring lines' cut lengths, which wire meets which fuse and how far each fuse sits from its source are READ from the wiring solve
# (model/wiring/mine.json, written by study/wiring8.py solve mine; the CAD places the bay's parts from it), never typed in: the reviewers
# found W12 'cut 210 mm', W13 'cut 245 mm', a display fuse holder and '83 mm from the tap' in order texts after the bay was re-laid.
_HERE = _os.path.dirname(_os.path.abspath(__file__))
FUSE_LEAD_MM = 152.4          # the Optifuse LPX-01B-8R's own 8 AWG leads, 6 in each (its data sheet Rev F 11/2026; arrival check: 6 ±0.2 in)
THIN_BOUGHT = dict(ribbon=1000.0, red=609.6, black=609.6)          # line wirethin: 1 m of the 4 x 26 AWG ribbon, 2 ft of each 22 AWG colour


def cut_list(kit='mine'):
    """the cut list of a kit's wiring solve, in its order: [dict(id, frm, to, gauge, route_mm, cut_mm, spec, name ...)]; [] without a solve"""
    try:
        return _json.load(open(_os.path.join(_HERE, 'wiring', kit + '.json')))['cut_list']
    except (OSError, ValueError, KeyError):
        return []


def _dev(end):
    return str(end).split('.')[0]


def wire_path(cl, start, stop):
    """the wires from the pin 'start' through each connector and fuse (both halves are one device) up to the first wire that reaches the
    device 'stop': [row]; [] when the solve has no such path"""
    out, at, sign = [], start, start[-1:]
    while True:
        ws = [w for w in cl if w not in out and (w['frm'] == at if '.' in at else _dev(w['frm']) == at)]
        if sign in ('+', '-'):
            ws = [w for w in ws if w['frm'][-1:] == sign] or ws          # through a connector on the same pole (the XT90-S: b+ to h+)
        if not ws:
            return []
        w = ws[0]; out.append(w)
        if _dev(w['to']) == stop:
            return out
        at, sign = _dev(w['to']), w['to'][-1:]


def _mm(x):
    return '%.0f mm' % x


def charge_path(cl=None):
    """(D3) the charge leads from the pack's BMS charge pair to the jack, split at the 5 A fuse: (before, after); ([], []) without a solve"""
    p = wire_path(cut_list() if cl is None else cl, 'battery.chg', 'dcjack')
    k = next((i for i, w in enumerate(p) if _dev(w['to']) == 'fuse_chg'), None)
    return (p[:k + 1], p[k + 1:]) if k is not None else ([], [])


def main_path(cl=None):
    """the battery + lead to the 50 A main fuse: [row]"""
    return wire_path(cut_list() if cl is None else cl, 'battery.+', 'fuse_main')


def thin_need(cl=None):
    """(line wirethin) what the solve cuts from the thin wire: W12's row (4 x 26 AWG: the receiver's own lead, extended with the ribbon if short), the 2 x 22 AWG
    wires [(id, cut)], and the red and black 22 AWG in mm (each pair is one red and one black; another wire whose spec carries a 22 AWG conductor, W15b's -,
    adds it to the black)"""
    cl = cut_list() if cl is None else cl
    rx = next((w for w in cl if _dev(w['to']) == 'rx'), None)
    pairs = [(w['id'], w['cut_mm']) for w in cl if re.search(r'\b22 AWG', w['gauge'])]
    # (integration, 11 Dec) a black that runs on past an in-line item is ONE piece (the cut list's 'through_mm', wiring/outputs.py): counted once, at its own length
    thr = {}
    for w in cl:
        m = re.search(r'22 AWG black\): ONE piece of (\d+) mm from (\w+) past .*? through (\w+) to its end', w.get('spec') or '') if w.get('through_mm') else None
        if m: thr[(m.group(2), m.group(3))] = float(m.group(1))
    in_thr = {i for k in thr for i in k}
    extra = [(w['id'], w['cut_mm']) for w in cl if not re.search(r'\b22 AWG', w['gauge']) and re.search(r'\bblack 22 AWG', w.get('spec', '')) and w['id'] not in in_thr]
    red = sum(c for _, c in pairs)
    black = sum(c for i, c in pairs if i not in in_thr) + sum(thr.values()) + sum(c for _, c in extra)
    return dict(rx=rx, pairs=pairs, extra=extra, through=thr, red=red, black=black)


def _clip(text, n=600):
    """a source note on the order list: whole sentences, at most about n characters (until 10 Dec cut at 400 characters mid-word: '125 V DC but only')"""
    if len(text) <= n:
        return text
    cut = max(text.rfind('. ', 0, n), text.rfind('; ', 0, n))
    return (text[:cut + 1] if cut > n // 2 else text[:n].rsplit(' ', 1)[0]) + ' […]'


def _exact(x):
    """apply the exact item found for this line (if any): its link first, the pack you must buy, and the cost of the packs (not pieces x an estimate)"""
    e = EXACT.get(x['key'])
    if e and e.get('url'):
        x['shops'] = [(e['shop'], e['url'])] + ([tuple(a) for a in e['alts']] if e.get('alts') else [tuple(e['alt'])] if e.get('alt') else [s_ for s_ in x['shops'] if s_[1] and s_[1] != e['url']][:1])          # (4 Dec, freeze: an item may name its alternative; 10 Dec: a line of several items names them all, 'alts')
        if e.get('variant'): x['pick'] = e['variant'] + ('. ' + x['pick'] if x.get('pick') else '')
        x['pack'] = int(e.get('pack') or 1); x['pack_price'] = float(e['pack_price'])
        x['cost'] = round(_math.ceil(x['qty'] / x['pack']) * x['pack_price'], 2); x['price'] = round(x['cost'] / max(x['qty'], 1), 4)
        x['how'] = e.get('how', 'read'); x['note'] = _clip(e.get('note') or x.get('note') or ''); x['status'] = e.get('status', 'exact')
        if e.get('vat_included') is False:          # (9 Dec) every price on the list includes VAT: a page that shows it without gets the 19 % added here
            x['cost'] = round(x['cost'] * (1 + VAT), 2); x['price'] = round(x['cost'] / max(x['qty'], 1), 4); x['vat_added'] = True
        x['checked'] = e.get('checked', ''); x['stock'] = e.get('stock', ''); x['shop_id'] = e.get('shop_id', '')
    else:
        x['pack'] = 1; x['pack_price'] = x['price']; x['cost'] = round(x['qty'] * x['price'], 2); x['status'] = 'estimate' if x.get('how') == 'est' else x.get('how')
    x['arrival'] = ARRIVAL.get(x['key'], '')
    return x


VAT = 0.19
# (9 Dec, read on each shop's own delivery page that day) delivery to Germany per shop, for the personal kit's order: ship(goods with VAT) -> EUR with VAT,
# fees (EUR with VAT, what they are), lead time, and 'known' False where the page did not show the figure (then the number is an estimate, said so)
DELIVERY = {
    'Wegertseder': dict(ship=lambda g: 0.0 if g >= 125 else 6.90, known=True, lead='in stock; 2-3 working days', note='free in DE/AT from EUR 125, minimum order EUR 25 (its pages)'),
    'DigiKey': dict(ship=lambda g: 0.0 if g >= 75 * (1 + VAT) else 25.0 * (1 + VAT), known=True, lead='1-3 working days', note='free delivery in Germany from EUR 75 ex VAT (its banner)'),
    'DigiKey Marketplace (OptiFuse)': dict(ship=lambda g: 64.97 * (1 + VAT), known=True, lead='about 5 days from OptiFuse',
                                           fees_note='each OptiFuse listing says a separate EUR 64.97 flat shipping fee (ex VAT) applies; DigiKey does not say whether one fee covers both holders of one order '
                                                     '(its help page: marketplace shipping is set by the supplier and may depend on the item count). This sum counts ONE fee; a second would add EUR 77.31: the cart shows it before you pay',
                                           note='the two OptiFuse in-line holders only (LPX-01B-8R main fuse, LPM-01B-18R charge fuse): one parcel from OptiFuse, a separate EUR 64.97 flat shipping fee (ex VAT) on their pages'),
    'JLCMC': dict(ship=lambda g: 25.0, known=False, fees=(18.0 + 12.0, 'EU customs reform (JLC FAQ, read 9 Dec): EUR 3 temporary duty per tariff code (about 6 here) and EUR 2 handling per declaration line; '
                                                      'a courier that advances them adds at least EUR 15 unless the order is shipped DDP'),
                  lead='3-9 days to make (the made-to-size washers 9) + 8-10 working days Global Standard Direct Line',
                  note='shipping to Germany is priced at checkout (the pages estimate USD 6.47-9.38 per item for the US); about 2.2 kg in all: estimate. 19 % VAT is in the line prices'),
    'AliExpress': dict(ship=lambda g: 23.40, known=True, lead='delivery 18-25 Dec', note='standard shipping on the listing, VAT included'),
    '123bearing': dict(ship=lambda g: 6.0, known=False, lead='5-10 days by international letter', note='under 95 g it goes as an international letter from France: priced at checkout (estimate)'),
    'Motedis': dict(ship=lambda g: 5.55 if g <= 16.66 else 0.0, known=True, lead='delivered 11-15 Dec', note='accessories-only orders up to EUR 16.66 pay EUR 5.55 (its delivery page)'),
    'Blue Tomato': dict(ship=lambda g: 4.90 if g < 149 else (3.90 if g < 299 else 0.0), known=True, lead='2-4 working days', note='EUR 4.90 below EUR 149 (its shipping page)'),
    'Febrotec': dict(ship=lambda g: 10.12, known=True, fees=(6.93 * (1 + VAT), 'small-order surcharge up to EUR 25 ex VAT of goods'), lead='1-3 working days (in stock)',
                     note='EUR 8.50 + VAT per parcel in Germany; goods under EUR 25 ex VAT pay the difference as a surcharge (its delivery page)'),
    'Normteile Leinigen': dict(ship=lambda g: 6.90 if g < 250 else 0.0, known=True, lead='2-5 days', note='shipping from EUR 6.90, no minimum order, free from EUR 250'),
    'Lee Spring': dict(ship=lambda g: 0.0, known=False, lead='stock springs, ships the same day', note='order from Lee Spring GmbH (leespring.de, the line\'s first link): "FREE Shipping Available on Stock Springs within Germany" (its banner, read 10 Dec 2026); '
                       'its product page shows no price ("Price EUR 0.00") until the cart, so the goods are the UK list price as an estimate. The UK site (an order under EUR 40 pays EUR 15 handling plus import VAT) is only the second link'),
    'skatedeluxe': dict(ship=lambda g: 0.0 if g >= 100 else 3.95, known=True, lead='about 4 working days (UPS Standard; DHL Standard EUR 4.95)', note='UPS Standard to Germany EUR 3.95, free from EUR 100 (its shipping page, read 10 Dec 2026); ships from its German warehouse'),
    'Hornbach': dict(ship=lambda g: 5.70, known=True, lead='about 4 working days', note='EUR 5.70 on the product page'),
    'OBI (BMSC24)': dict(ship=lambda g: 0.0, known=True, lead='about 14 Dec', note='free shipping on the listing (seller BMSC24)'),
    'S.K.S.': dict(ship=lambda g: 0.0, known=True, lead='1-3 working days', note='free shipping in DE/AT'),
    'diconfa': dict(ship=lambda g: 0.0 if g >= 20 else 3.45, known=True, lead='delivered 11-14 Dec', note='free from EUR 20, else EUR 3.45'),
    'Rotorama': dict(ship=lambda g: 5.49, known=True, lead='2-4 working days (GLS)', note='GLS to Germany EUR 5.49 (its delivery page)'),
    'Lindinger': dict(ship=lambda g: 0.0 if g >= 99 else 7.0, known=False, lead='1-3 working days (in stock)', note='free to Germany from EUR 99; below that the rate is in a section of its '
                      'delivery page that did not open (estimate)'),
    'eBay (firatec)': dict(ship=lambda g: 0.0, known=True, lead='2-3 days', note='free 2-3 day delivery on the listing (read 10 Dec 2026 00:25)'),
    # (10 Dec) the public kit's own shops (study/order_pack8.py public_kit_shops.csv): delivery to Germany as each page showed it on 10 Dec; 'known' False is an estimate
    'iFlight': dict(ship=lambda g: 0.0, known=False, fees=(6.0, 'the courier\'s import clearance (estimate); import VAT is in the line prices'), lead='about 7-20 days (air post, estimate)',
                    note='free air post over USD 100 (its banner); battery shipping terms at checkout'),
    'Spintend': dict(ship=lambda g: 27.6, known=False, fees=(6.0, 'the courier\'s import clearance (estimate)'), lead='about 7-15 days (estimate)', note='shipping priced at checkout (estimate USD 30)'),
    'Trampa': dict(ship=lambda g: 25.0, known=False, fees=(10.0, 'UK to EU import clearance (estimate)'), lead='made to order (estimate 1-3 weeks)', note='shipping is quoted to a logged-in account (estimate)'),
    'Flipsky': dict(ship=lambda g: 18.4, known=False, fees=(6.0, 'the courier\'s import clearance (estimate)'), lead='ships in 2-3 working days, then the carrier (its shipping page)', note='shipping priced at checkout (estimate USD 20)'),
    'Maytech': dict(ship=lambda g: 62.05, known=False, fees=(6.0, 'the courier\'s import clearance (estimate)'), lead='about 5-10 days by UPS (estimate)', note='UPS USD 67.45 read on 4 Dec (estimate now)'),
    'Conrad': dict(ship=lambda g: 0.0, known=True, lead='in stock (7)', note='free shipping shown on the page'),
    # (cost pass, 10 Dec) what Conrad ships itself (line loctite660): its delivery page (lieferarten.html, read 10 Dec 2026) charges these separately from its marketplace
    #   partners' items (the public charger's 'free shipping shown' above), so they are their own parcel here
    'Conrad Electronic': dict(ship=lambda g: 0.0 if g > 100 else 4.95, known=True, lead='next working day (in stock)',
                              note='shipped by Conrad itself: private customers EUR 4.95 with VAT up to EUR 100, free above; EUR 2.95 small-order surcharge up to EUR 15 (its delivery page, read 10 Dec 2026)'),
    'AliExpress (JBD)': dict(ship=lambda g: 0.0, known=True, lead='about 10-20 days', note='free shipping on the listing, VAT included'),
    'Accu': dict(ship=lambda g: 7.0, known=False, lead='ships the same day (express stock)', note='shipping priced at checkout (estimate)'),
    'Landefeld': dict(ship=lambda g: 0.0, known=True, lead='same-day dispatch', note='free delivery within Germany (its page)'),
    'Team Corally': dict(ship=lambda g: 9.95, known=True, lead='same-day dispatch on weekdays before 13:00 CET, 1-2 days to Germany',
                         note='flat EUR 9.95 per order outside Belgium (its Global Shipping Conditions, read 10 Dec 2026)'),
}


# (10 Dec) the part of a DigiKey line that ships from a DigiKey Marketplace supplier, EUR ex VAT: its own parcel and fee
SPLIT = {'fuse': ('DigiKey Marketplace (OptiFuse)', 22.27), 'chargefuse': ('DigiKey Marketplace (OptiFuse)', 4.26),
         'public:fuseholder': ('DigiKey Marketplace (OptiFuse)', None)}          # (integration, 10 Dec) None: the whole line ships from OptiFuse


def deliveries(lines_, kits=('both', 'yours')):
    """(9 Dec) the kit's order shop by shop: [dict(shop, goods, shipping, fees, total, known, lead, note, lines)], goods with VAT.
    (10 Dec) a DigiKey line's marketplace part (SPLIT) is moved to that supplier's own parcel, shipped and charged once"""
    from collections import OrderedDict
    by, moved = OrderedDict(), OrderedDict()
    for x in lines_:
        if x.get('kit', 'both') not in kits or not x.get('qty'):
            continue
        s = x.get('shop_id') or 'open'
        by.setdefault(s, []).append(x)
        if x['key'] in SPLIT and s == 'DigiKey':
            m, ex = SPLIT[x['key']]
            moved.setdefault(m, []).append((x['key'], round(ex * (1 + VAT), 2) if ex is not None else round(x['cost'], 2)))
    out = []
    for s, xs in by.items():
        d = DELIVERY.get(s, dict(ship=lambda g: 0.0, known=False, lead='', note='no verified source'))
        goods = round(sum(x['cost'] for x in xs) - (sum(v for m in moved.values() for _, v in m) if s == 'DigiKey' else 0.0), 2)
        fee, why = d.get('fees', (0.0, ''))
        out.append(dict(shop=s, goods=goods, shipping=round(d['ship'](goods), 2), fees=round(fee, 2), fees_what=why, known=d['known'], lead=d['lead'], note=d['note'],
                        lines=[x['key'] for x in xs]))
        if s == 'DigiKey':
            for m, parts_ in moved.items():
                d_ = DELIVERY[m]; g_ = round(sum(v for _, v in parts_), 2)
                out.append(dict(shop=m, goods=g_, shipping=round(d_['ship'](g_), 2), fees=0.0, fees_what=d_.get('fees_note', ''), known=d_['known'], lead=d_['lead'], note=d_['note'],
                                lines=[k for k, _ in parts_]))
    for o in out:
        o['total'] = round(o['goods'] + o['shipping'] + o['fees'], 2)
    return out


# (9 Dec) what to measure or test when a part arrives, before it is fitted (the order list's 'On arrival' column); the rest are checked against their line
ARRIVAL = {
    'RU85': '55 / 120 / 15 mm and both hole circles line up without force; turns smoothly, drag under 0.7 N·m, no play; a file skates on the outer ring; proof load 115 kg on a 1 m lever for 1 min. Return it if one fails (90 days)',
    'bar20': 'Ø20 g6 (19.980-19.993), length 168.0 ±0.2, M10 thread at least 20 deep at both ends (a screw goes in 20 mm)',
    'pin16': 'Ø16 g6, length 215.0 ±0.2, M8 thread at least 16 deep at both ends',
    'pin20': 'Ø20 g6, length 34.0 ±0.2, M12 thread 24 deep at one end (the M12 x 30 goes in 19.5 mm)',
    'bush20': 'one of the two Ø20 g6 bars (line bar20: 19.980-19.993) slides through each bush by hand with no play you can feel; outside Ø24 r6, length 15',
    'ir12x18x16': '12 / 18 / 16 mm; hardened (a file skates on it); unbranded: check the bore on the M12 bolt',
    'axbolt130': 'DIN 7991 head at most 20 across, marked 10.9; its shank is a full Ø10 (calipers 9.8 to 10.0) for at least 66 mm below the head\'s top face (where the left bearing and its shim end); '
                 'the thread and its run-out, where the shank narrows, start below that (about 90 mm on a standard part). Otherwise return it',
    'axbolt100': 'DIN 7991 head at most 20 across, marked 10.9; its shank is a full Ø10 (calipers 9.8 to 10.0) for at least 66 mm below the head\'s top face (where the right bearing ends); '
                 'the thread and its run-out, where the shank narrows, start below that (DIN 7991: about 74 mm). A bolt whose thread starts higher puts the run-out under the bearing: return it',
    'fhcs M3x12': 'head at most 6 across', 'fhcs M5x14': 'head at most 10 across', 'fhcs M8x25': 'head at most 16 across',
    'fhcs M4x20': 'head at most 8 across', 'fhcs M4x25': 'head at most 8 across', 'fhcs M5x16': 'head at most 10 across', 'fhcs M5x20': 'head at most 10 across',
    'fhcs M8x30': 'head at most 16 across', 'fhcs M8x40': 'head at most 16 across',
    'shim988_26x2.0': 'measure 2.0 mm (an ordinary washer: its thickness tolerance is not stated)',
    'shim988_18x2.0': 'each 2.0 mm shim is a 1.5 and a 0.5 stacked: measure each stack 2.0 ±0.05',
    'sleeve10x35': 'each stack of three (12 + 12 + 11) measures 35.00 ±0.03 on the M6; the holes take the M6 freely',
    'sleeve16x34.5': 'the stack (12 + 12 + 10.5) measures 34.50 ±0.03 on the axle',
    'sleeve10x3.5': 'length 3.5 ±0.1 (the 3 mm lip plate slides on it)', 'sleeve10x2': 'length 2.0 ±0.1', 'sleeve15x10': 'length 10.0 ±0.1', 'sleeve15x8': 'length 8.0 ±0.1',
    'belt': '150 teeth, 15.0 wide, single-sided; a clean mesh on the 72T and 16T pulleys, no cord showing',
    'diespring': 'free length 43.3 to 44.7 mm; rate on a bathroom scale between 43.0 and 40.0 mm long: yellow 41 to 50 kg, red 31 to 38 kg. Outside that, send it back',
    'cfs': 'strip 15.87 wide, 0.25 thick; end hole Ø5.0, 8.7 mm from the tip; it coils on the printed Ø22.2 drum',
    'latchspring': 'outside Ø6.35, free length 25.4 ±0.76 inside the loops, rate 1.21 N/mm ±10 %',
    'oring18': '18 x 2.5, NBR 70 Shore A (its data sheet); squeezed on the pivot as the build step shims it, it holds the strut where you leave it',          # (the CAD's squeeze: _from_cad)
    'deckbracket': 'two round Ø5.5 holes in 3 mm walls, 10 mm from the outside corner, as the ALUBR20 drawing',
    'chargeport': 'the jack\'s thread has two flats 11 apart (its 3D model draws it round); the cap\'s skirt fits its Ø9.4 nose',
    'display': 'its M30 x 1.5 nut: measure its outside (drawn Ø36); the bezel gasket is in the bag',
    'fuse': 'the holder\'s leads are 8 AWG (measure the outside, drawn Ø6.0) and 152 mm (6 ±0.2 in); the fuse sits fully home in its socket; its splash cap and strap are whole: it stays on (the fuse goes in under it)',
    'xt90': 'XT90-S (anti-spark: the female has the resistor pin); the cups take the 8 AWG fuse lead',
    'gappad': 'soft (Shore 00 50 or less: it squeezes easily under a thumb); 2.03 mm thick',
    'foam': 'soft: a 30 x 15 piece of the 15 mm sheet needs about 25 N (2.5 kg on a kitchen scale) to go from 15 to 10.5 mm (30 %); much harder foam pushes the pan open: send it back',
    'foamstrip': 'closed cells (press it under water: no bubbles come out), 2 mm thick, self-adhesive',
    'blindgrommet': 'three closed EPDM grommets, no cut in the membrane; each snaps into the bulkhead\'s Ø20.5 hole (1 to 4 mm sheet) and holds there',
    'griptape': 'each sheet at least 254 x 838 mm (10 x 33 inch): wider than the 232 mm deck',
    'sealtape': 'ACCEPTANCE TEST (a marketplace seller): cut the end square: the butyl under the aluminium face is 1.3 to 1.7 mm thick (calipers, less the foil), soft and tacky, not foam or plain foil; '
                'a 50 mm piece pressed on degreased aluminium for a minute cannot be peeled off without stretching the butyl. Otherwise return it (OBI buyer protection, 14 days)',
    'sf7649': 'ACCEPTANCE TEST (a marketplace seller): the can says LOCTITE SF 7649, IDH 142479, sealed, best-before at least 6 months ahead; otherwise return it (eBay buyer protection) and buy Conrad 2356045 (LOCTITE SF 7471, 500 ml)',
    'loctite243': 'the bottle says LOCTITE 243 (blue, medium strength), sealed, best-before at least 6 months ahead',
    'loctite660': 'the tube says LOCTITE 660 (Henkel 267328), sealed, best-before at least 6 months ahead',          # (cost pass, 10 Dec: now from Conrad)
    'chargefuse': 'two fuses marked 5 (tan, 58 V: 0997005.WXN), the holder\'s leads red 18 AWG; the fuse sits fully home in the holder and its cap closes over it',
    'fusedisp': 'two ceramic 5 x 20 fuses marked T500mA and 400 V DC (Littelfuse 477) with axial leads; a meter reads a few ohms through each',
    'shcs M4x16': 'DIN 912 M4 x 16, head marked 12.9. Before the build, measure the motor\'s M4 holes (a depth gauge or a screw and the caliper): at least 6.7 mm of thread, the screw goes 6.2 mm in',
    'public:foam': 'soft: a 30 x 15 piece of the 4 mm sheet needs about 25 N (2.5 kg on a kitchen scale) to go from 4.0 to 2.8 mm (30 %); much harder foam pushes the pan open: send it back',
    'wirethin': 'the 26 AWG ribbon has four wires, 1 m; the 22 AWG wire is red and black, at least 600 mm of each; measure the receiver\'s lead now (about 150 mm, a guess) '
                'against W12\'s cut length in the cut list: shorter, and W12 is spliced: four 26 AWG wires, each joint in 2 mm heat shrink and one 6 mm piece over the four',          # (the solve's lengths: _apply_wiring)
    'rubberM5': 'solid rubber 3.0 mm thick (not foam): it sets the seal\'s gap',
    # (final fix round, 10 Dec; electrical:F4 b) until 10 Dec this said 'the switch\'s two plugs on its lid': the personal kit's switch has one (the button plug), and its check is the switch\'s (personal:switch)
    'wiring': 'two bags of Robbe 4 mm gold bullets, 2 pairs each (3 pairs used, 1 spare): each male goes into its female with a firm push and holds; 1 m of 9.5 mm heat shrink; 2 m of 8 to 16 mm braided sleeve',
    'wire10awg': '10 AWG silicone, outside about 5 mm (the routes keep Ø5.0): if thicker, re-check the passage beside the switch',
}


def public_lines():
    """the public kit's lines with their exact items"""
    return [dict(_exact(dict(e, key=e.get('key', 'public:%d' % i), shops=list(e['shops']), note=e.get('note', ''))), kit='public') for i, e in enumerate(PUBLIC)]          # (3 Dec: stable keys, so a line can move)


YOURS = 'PERSONAL KIT ONLY'
# (9 Dec) what a bought part needs that is no part of the CAD: one line each, added when the part is on the list (and in the same kits)
CONSUMABLES = {
    'wiring': [
        dict(group='Wiring', key='wire10awg', qty=2, price=3.49, how='read',
             what='Silicone wire 10 AWG, 1 m red and 1 m black: the harness\'s 10 AWG leads and splices (W5 to W7, Ø5 in the routes)',
             shops=[('Rotorama: 10AWG cable (1 meter), colour Red and Black', 'https://www.rotorama.com/product/10awg-kabel-1-metr')],
             pick='1 x Red and 1 x Black', note='9 Dec: replaces Lindinger\'s 6 mm² (thicker than the Ø5 the routes keep; its exact Robbe 10 AWG is out of stock with no date)'),
    ],
    'bush20': [
        dict(group='Bearings and shafts', key='loctite660', qty=1, price=55.99, how='read',
             what='Retaining compound LOCTITE 660 (Quick Metal), 50 ml tube: bonds the four guide bushes into their Ø24.3 laser-cut holes (gaps up to 0.5 mm; about 1 ml is used)',
             shops=[('Conrad (DE): 890609-62, LOCTITE 660 50 ml, EUR 55.99 with VAT, shipped by Conrad, read 10 Dec 2026 (cost pass; was Landefeld 660/50, EUR 79.52)',
                     'https://www.conrad.de/de/p/loctite-660-fuegeprodukt-267328-silber-50-ml-890609.html')],
             pick='LOCTITE 660, 50 ml. Henkel TDS: for bond gaps up to 0.50 mm, compressive shear >= 17.2 N/mm² on steel; on aluminium use the activator', note='Its build step: clean, activator on the holes, compound on the bush only, bars in while it cures'),
        dict(group='Bearings and shafts', key='sf7649', qty=1, price=33.29, how='read',
             what='Activator LOCTITE SF 7649, 150 ml spray: on the aluminium holes before the bushes go in (Henkel: aluminium is an inactive metal; large gaps)',
             shops=[('eBay, seller firatec (commercial, eBay Top-Service, 99.9 % positive of 54,136): LOCTITE SF 7649 150 ml, IDH 142479, EUR 33.29 incl. VAT and free 2-3 day delivery, read 10 Dec 2026 00:25', 'https://www.ebay.de/itm/404223752420')],
             pick='SF 7649 (also sold as 7649), 150 ml', note='a marketplace because the budget forces it (distributors: RS dropped 108-716, Farnell DE refuses, Conrad has only SF 7471 500 ml at EUR 79.99 incl. VAT, Conrad 2356045). ACCEPTANCE TEST on arrival: the can says LOCTITE SF 7649, IDH 142479, sealed, best-before at least 6 months ahead; otherwise return it (eBay buyer protection) and buy Conrad 2356045 LOCTITE SF 7471 500 ml, the other activator Henkel names for 660 (LOCTITE 660 TDS cure-speed chart: Activator 7471, Activator 7649, none). Henkel: spray, let it dry (30 s to 1 min), then assemble within 30 days'),
    ],
}


# (10 Dec, order review) what the build uses up besides the CAD's parts and their consumables: on every order, in the kit named
SUPPLIES = [
    dict(group='Build supplies', key='loctite243', kit='both', qty=1, price=17.89, how='read',
         what='Medium-strength thread locker LOCTITE 243 (blue), 10 ml: on every joint whose build step asks for medium thread locker (the M12 cross-bolt nuts, the steering pin\'s M12 x 30, '
              'the crown\'s two M8 x 25, the carriage stops, the bar-end M10 x 35 after the bushes have cured, the latch key\'s M5 x 14, the hinge-leaf M8 nuts, the grip\'s drive screws); about 2 ml is used',
         shops=[('Landefeld (DE): LOCTITE 243/10', 'https://www.landefeld.de/artikel/en/anaerobic-threadlocker-loctite-10-ml-mediumtight/243/10')],
         pick='LOCTITE 243, 10 ml (Landefeld 243/10; Landefeld delivers free within Germany, its page read 10 Dec 2026). Every screw WITHOUT thread locker gets a drop of light oil on its thread '
              'and under its head (the tools and supplies list): the torques assume lightly oiled or wet threads (screws8.py, friction 0.10 to 0.16); a dry zinc thread clamps up to a quarter less',
         note=''),
    dict(group='Wiring', key='wirethin', kit='yours', qty=1, price=14.53, how='read',
         what='Thin leads and small heat shrink for the signal wires: W12 (HD75 COMM to the receiver, 4 x 26 AWG: the receiver\'s lead, extended if it is shorter) and the 2 x 22 AWG '
              'display and charge leads, as the cut list cuts them, and a heat-shrink kit from 2 to 12 mm for every thin joint',          # (the solve's lengths: _apply_wiring)
         shops=[('DigiKey: Adafruit 3892, silicone ribbon 4 x 26 AWG, 1 m', DK + 'detail/adafruit-industries-llc/3892/9603618')],
         pick='1 x Adafruit 3892; 2 ft (610 mm) of the red 22 AWG and 2 ft of the black (sold by the foot); 1 x Adafruit 4559. In the DigiKey order, which already passes its free delivery',
         note=''),
]


def _cost(x):
    """a line's cost from its quantity, its pack and the pack's price (with VAT)"""
    c = _math.ceil(x['qty'] / max(x.get('pack', 1), 1)) * x['pack_price'] if x['qty'] else 0.0
    return round(c * (1 + VAT), 2) if x.get('vat_added') else round(c, 2)


for _k in ('fuse', 'chargefuse', 'fusedisp', 'foam', 'gappad', 'display', 'chargeport', 'xt30', 'hd75pad'): PARTS.pop(_k, None)          # (the public board) the personal kit's own order lines


def lines(parts):
    for _k in ('xt30', 'hd75pad'): PARTS.pop(_k, None)          # (13 Dec: these two are defined further down the file than the line above)
    """the order list: one dict per line. Stops if a bought part has no entry or an entry is not used.
    (6 Dec) each line says which kit needs it: 'both', or 'yours' when every part it buys is one the public kit's CAD takes out (cad8_public.mine: the battery, its pad and foam, the controller
    with its pads and screws, the display, the sealing plug...): those lines start with PERSONAL KIT ONLY, and a public kit is ordered without them.
    (10 Dec, order review) single-piece fastener lines (JLCMC) carry 1 or 2 spares; an entry may add spares ('spares'); an entry the CAD has yet to place (cad='pending') stands alone
    until it does; SUPPLIES go on every order; two lines that buy the same article are bought in the first one's packs"""
    import cad8_public as PUB
    fast, other, unknown = bought(parts)
    for l_ in getattr(PUB, 'BOUGHT', {}).values(): other[l_] += 1          # (the public board: its kit's XT90-S pair is the xt90 line)
    if unknown: raise RuntimeError('bought parts without a source: %s' % unknown[:20])
    unused = [k for k in PARTS if k not in other and 'skip' not in PARTS[k] and PARTS[k].get('cad') != 'pending']
    if unused: raise RuntimeError('sources that no part uses: %s' % unused)
    pf, po, _ = bought([p for p in parts if not PUB.mine(p)])          # what the public kit's CAD still holds
    for k_, line_ in getattr(PUB, 'BOUGHT', {}).items(): po[line_] = po.get(line_, 0) + 1          # (10 Dec) the public kit's own parts that are one of these lines' items (its XT90-S pair)
    out = []
    for (kind, size), n in sorted(fast.items()):
        f = FAST[kind]; key = '%s %s' % (kind, size); e_ = EXACT.get(key) or {}
        spare = (1 if n <= 4 else 2) if e_.get('shop_id') == 'JLCMC' and int(e_.get('pack') or 1) == 1 else 0          # (10 Dec, F12) a lost or cross-threaded screw must not wait for a second order from China
        out.append(dict(group='Screws, nuts, washers', key=key, what='%s: %s' % (f['what'], size.replace('x', ' x ')) + (' (%d for the board + %d spare)' % (n, spare) if spare else ''), qty=n + spare,
                        shops=[(f.get('shop', 'JLCMC'), f['url'])], pick=f['pick'], price=f['price'], how=f.get('how', 'est'), note='', kit='both' if pf.get((kind, size)) else 'yours'))
    for k in sorted([k for k, e in PARTS.items() if e.get('cad') == 'pending' and k not in other]):          # (10 Dec) not placed in the CAD yet: one set, the kit its entry says (the kit)
        e = PARTS[k]
        out.append(dict(group=e['group'], key=k, what=e['what'], qty=e.get('fixed', 1), shops=e['shops'], pick=e['pick'], price=e['price'], how=e['how'], note=e.get('note', ''), kit='yours'))
    for k, n in sorted(other.items(), key=lambda x: (PARTS[x[0]].get('group', ''), x[0])):
        e = PARTS[k]
        if 'skip' in e: continue
        q = e['fixed'] if 'fixed' in e else -(-n // e.get('per', 1)) * e.get('mult', 1) + e.get('spares', 0)
        out.append(dict(group=e['group'], key=k, what=e['what'] + (' (%d for the board + %d spare)' % (q - e['spares'], e['spares']) if e.get('spares') and 'fixed' not in e else ''), qty=q, shops=e['shops'],
                        pick=e['pick'], price=e['price'], how=e['how'], note=e.get('note', ''), kit='both' if po.get(k) else 'yours'))
    for x in out:
        if x['kit'] == 'yours' and not x['what'].startswith(YOURS): x['what'] = YOURS + ' (the public kit\'s CAD takes these parts out): ' + x['what']
    for x in list(out):
        for e in CONSUMABLES.get(x['key'], []):
            out.append(dict(e, shops=list(e['shops']), note=e.get('note', ''), kit=x['kit'], what=(YOURS + ' (the public kit\'s CAD takes these parts out): ' if x['kit'] == 'yours' else '') + e['what']))
    for e in SUPPLIES:
        out.append(dict(e, shops=list(e['shops']), what=(YOURS + ': ' if e['kit'] == 'yours' else '') + e['what']))
    res = [_exact(x) for x in out]
    first = {}          # (10 Dec, F12) two lines of one exact article (the same shop, page and article): bought once, in the first line's packs
    for x in res:
        e = EXACT.get(x['key']) or {}
        if not x['qty'] or x.get('status') != 'exact' or not e.get('url'): continue
        sig = (x.get('shop_id'), e['url'], e.get('variant'))
        y = first.setdefault(sig, x)
        if y is x or y['kit'] != x['kit']: continue
        y['qty'] += x['qty']; y['cost'] = _cost(y); y['price'] = round(y['cost'] / y['qty'], 4)
        y['what'] += ' (with the %d of line %s, the same article: bought here)' % (x['qty'], x['key'])
        x['what'] = 'IN LINE %s (the same article, bought in its packs: do not order it again): %s' % (y['key'], x['what'])
        x['merged_into'] = y['key']; x['qty'] = 0; x['cost'] = 0.0
    _from_cad(res, parts)          # (final fix round, 10 Dec) the words and the article that follow the CAD's own parts: the O-ring's squeeze, the HD75 pad's sheet
    _thin_enough()                 # the thin wire bought covers what the cut list cuts
    res += conditional(res)        # (D7) the crown's M5 fallback: lines marked CONDITIONAL, quantity 0
    return res


# ---------------------------------------------------------------- (final fix round, 10 Dec) what follows the CAD's own parts
_SQ = re.compile(r'squeezed to (?:the )?([\d.]+) mm')          # (integration, 11 Dec: the CAD's pad says 'squeezed to the 4.0 mm the strips leave')
# (D5) the t-Global TG-A3500 sheet the HD75's pad is cut from follows the pad's FREE thickness, as its CAD part hd75_pad names it; each sheet read live at DigiKey DE (DigiKey's
#   own stock, not marketplace items). There is no 4.5 mm sheet (DigiKey DE search for TG-A3500-100-100-4.5, read 10 Dec 2026 23:22: 0 results)
HD75PAD_SHEETS = {
    4.0: ('TG-A3500-100-100-4.0', '1168-TG-A3500-100-100-4.0-ND', DK + 'detail/t-global-technology/TG-A3500-100-100-4-0/10464981', 14.75, '205 in stock', '10 Dec 2026'),
    5.0: ('TG-A3500-100-100-5.0', '1168-TG-A3500-100-100-5.0-ND', DK + 'detail/t-global-technology/TG-A3500-100-100-5-0/10464885', 17.95, '87 in stock', '10 Dec 2026 23:22 CET'),
    # (integration, 11 Dec; D5) the CAD lane's pad: a 6.0 mm sheet squeezed to the 4.0 mm the strips leave (33 %, cad8_bay.HD75_PAD). Read live on DigiKey DE's own page
    #   11 Dec 2026 01:02 CET: unit price EUR 16.62 without VAT, EUR 19.78 with VAT, In-Stock 18 (DigiKey's stock, not a marketplace item)
    6.0: ('TG-A3500-100-100-6.0', '1168-TG-A3500-100-100-6.0-ND', DK + 'detail/t-global-technology/TG-A3500-100-100-6-0/27512898', 16.62, '18 in stock', '11 Dec 2026 01:02 CET'),
}
HD75PAD_RAIL = ('TG-A3500-100-100-0.5', '1168-TG-A3500-100-100-0.5-ND', DK + 'detail/t-global-technology/TG-A3500-100-100-0-5/10464870', 4.14, '126 in stock')


def pad_sheet(parts):
    """the HD75 pad's free thickness and the thickness it is squeezed to, from its CAD part (hd75_pad): (t, squeezed or None)"""
    p = next((p for p in parts if str(p.bom) == 'hd75pad' and p.id == 'hd75_pad'), None)
    if p is None:
        return None, None
    m = re.search(r'TG-A3500-\d+-\d+-(\d+(?:\.\d+)?)', p.name) or re.search(r'[Tt]hermal pad (\d+(?:\.\d+)?) mm', p.name) or re.search(r'(\d+(?:\.\d+)?) mm (?:free|thick)', p.name)
    if not m:
        raise RuntimeError('the CAD\'s HD75 pad (part hd75_pad) does not name its free thickness (\'Thermal pad X mm\' or TG-A3500-100-100-X.X): the order cannot pick its sheet')
    s = _SQ.search(p.name)
    return float(m.group(1)), (float(s.group(1)) if s else None)


def _from_cad(res, parts):
    by = {x['key']: x for x in res}
    x = by.get('oring18')          # (hardware:F3) the pivot stack squeezes the O-ring to its CAD height (cad8_mid: 1.9 of 2.5 since 10 Dec; the line said 2 mm)
    t = sorted({float(m.group(1)) for p in parts if str(p.bom) == 'oring18' for m in [_SQ.search(p.name)] if m})
    if x and t:
        sq = ' and '.join('%g' % v for v in t)
        x['pick'] = x['pick'].replace('squeezed between the strut and its shims (the CAD\'s squeeze: lines() reads it from the part)',
                                      'squeezed to %s mm between the strut and its shims (%.1f mm, %.0f %% of its 2.5: the CAD\'s pivot stack; the build step shims it and bench-tests the hold)'
                                      % (sq, 2.5 - t[0], 100 * (2.5 - t[0]) / 2.5))
        x['arrival'] = '18 x 2.5, NBR 70 Shore A (its data sheet); squeezed to %s mm on the pivot it holds the strut where you leave it (the build step\'s bench test)' % sq
    x = by.get('hd75pad')
    if x:
        t, sq = pad_sheet(parts)
        if t is not None and t not in HD75PAD_SHEETS:
            raise RuntimeError('the CAD\'s HD75 pad is %g mm free: no TG-A3500 sheet of that thickness is read in sourcing8.HD75PAD_SHEETS (read: %s mm; DigiKey DE has no 4.5)'
                               % (t, ', '.join('%g' % k for k in sorted(HD75PAD_SHEETS))))
        if t is not None and t != 4.0:          # (4.0: the line as it is in sourcing_exact.json)
            mpn, dk, url, ex, stock, read = HD75PAD_SHEETS[t]; rm, rdk, rurl, rex, rstock = HD75PAD_RAIL
            x['shops'] = [('DigiKey (digikey.de)', url), ('DigiKey: t-Global %s (DK %s), the 0.5 mm sheet' % (rm, rdk), rurl)]
            x['pick'] = ('1 x t-Global %s (100 x 100 x %.1f mm, 3.5 W/mK, silicone, tacky both sides) + 1 x %s (100 x 100 x 0.5 mm) (the public kit\'s controller pads are the same family, '
                         'line public:pad)' % (mpn, t, rm))
            x['what'] = re.sub(r'one 100 x 100 sheet of [\d.]+ mm \(', 'one 100 x 100 sheet of %.1f mm (%s' % (t, 'squeezed to %g mm, ' % sq if sq else ''), x['what'])
            x['pack_price'] = round(ex + rex, 2); x['vat_added'] = True; x['cost'] = _cost(x); x['price'] = x['cost']
            x['note'] = ('DigiKey DE read %s in a browser: %s EUR %.2f ex VAT (%.2f with VAT), %s; %s EUR %.2f ex VAT (%.2f with VAT), %s; not marketplace items (DigiKey\'s own stock): '
                         'the DigiKey parcel already in the order' % (read, mpn, ex, ex * (1 + VAT), stock, rm, rex, rex * (1 + VAT), rstock))
            x['stock'] = '%s + %s' % (stock.split(' ')[0], rstock); x['checked'] = '2026-12-%02d' % int(read.split(' ')[0])          # (the day the sheet was read: 11 Dec for the 6.0 mm)
            x['arrival'] = 'two yellow t-Global TG-A3500 sheets, 100 x 100: one %.1f mm, one 0.5 mm (calipers), tacky on both sides under their liners' % t
    # (integration, 11 Dec; the CAD lane's D5 handoff) the pad is squeezed in its maker's range only while the strips, pressed together, are as thick as its name says
    p = next((p for p in parts if p.id == 'hd75_pad'), None)
    m = re.search(r'strips may engage ([\d.]+) to ([\d.]+) mm', p.name) if p is not None else None
    if m:
        # (11 Dec; D5's new problem) the upper end is the CAD's standoff, not the pad's: strips thicker than the 4.0 mm drawn put the HD75's lid nearer the battery by as much, in
        #   the lane where the bullet pairs keep only their cables8 gap to it (1.4 mm on design ea501eb0), so they fail the box although the pad would still be in its range
        import cad8_bay as BAY_
        hi_ = min(float(m.group(2)), float(BAY_.HD75_STANDOFF))
        OWNED['velcro'] = (OWNED['velcro'][0], 'both there, about 52 x 12, still sticky: they hold the HD75 on the side plate. Press each pair together as it will hold the HD75 and measure '
                           'its thickness: %s to %g mm. Then the HD75\'s thermal pad is squeezed in its maker\'s range (it still would be up to %s) and the HD75\'s lid stays where the CAD '
                           'draws it (%g mm strips; each 0.1 mm thicker moves the lid 0.1 mm nearer the bullet pairs\' lane beside the battery); outside it, tell the design before the pad is cut'
                           % (m.group(1), hi_, m.group(2), float(BAY_.HD75_STANDOFF)))


def _thin_enough(cl=None):
    """(line wirethin) the thin wire bought covers what the cut list cuts, or the order stops"""
    t = thin_need(cl)
    short = [(c, t[c], THIN_BOUGHT[c]) for c in ('red', 'black') if t[c] > THIN_BOUGHT[c]]
    if t['rx'] and t['rx']['cut_mm'] > THIN_BOUGHT['ribbon']: short.append(('ribbon', t['rx']['cut_mm'], THIN_BOUGHT['ribbon']))
    if short:
        raise RuntimeError('line wirethin buys less thin wire than the cut list cuts: %s: buy more (DigiKey sells the 22 AWG by the foot)'
                           % '; '.join('%s %.0f mm needed, %.0f bought' % s for s in short))


# ---------------------------------------------------------------- (final fix round, 10 Dec; D7) the crown's M5 fallback, sourced as CONDITIONAL lines
# If PCBWay answers no to its question on the crown's six M5 threads (dfm8: fork_crown [tap_edge] / [tap_feature]), the crown gets plain 5.5 holes and the RU85 is held by six
# M5 x 30 12.9 with hardened washers and class 10 nuts under it (ORDER SEQUENCE.txt; out/crown_nuts_room.json measures their room, screws8 checks them on paper). PCBWay answers
# before the bought parts are ordered, so these are bought in the same orders, only then: quantity 0 here, what they would add under your_kit_shops.csv's total. Both shops are in
# the order already: no extra shipping (Wegertseder is above its EUR 125 free delivery) and no new customs line (screws are a tariff line of the JLCMC order already)
def pcbway_questions():
    """the numbered questions PCBWay is asked (out/dfm8_confirm.txt, study/dfm8.py): [(number, text)]"""
    try:
        t = open(_os.path.join(_HERE, '..', 'out', 'dfm8_confirm.txt'), encoding='utf-8').read()
    except OSError:
        return []
    return [(int(m.group(1)), m.group(2)) for m in re.finditer(r'^(\d+)\.\s+(.*)$', t, re.M)]


def crown_questions(qs=None):
    """the numbers of the questions on the crown's M5 threads"""
    qs = pcbway_questions() if qs is None else qs
    num = lambda *w: [n for n, t in qs if all(x in t for x in w)]
    return sorted(set((num('fork_crown', 'M5', 'six') or num('fork_crown', 'tap_')) + num('fork_crown', '[tap_')))


def crown_when():
    q = crown_questions()
    return 'CONDITIONAL, bought only if PCBWay answers no to %s (the crown\'s six M5 threads: then plain 5.5 holes and nuts under the crown; ORDER SEQUENCE.txt)' % (
        ('question %s in "PCBWay - please confirm.txt"' % ' or '.join(str(n) for n in q)) if q else 'its question on the crown\'s six M5 threads')


CONDITIONAL = [
    dict(key='crownM5:shcs M5x30', n=6, spare=2, kit='both', what='Socket cap screw DIN 912 / ISO 4762, class 12.9, M5 x 30: the RU85\'s six M5 through the crown\'s plain holes into the nuts '
                                                                  '(6 + 2 spare), instead of six M5 x 20 of line shcs M5x20 there',
         shop='JLCMC (CN), one order', shop_id='JLCMC',
         url='https://jlcmc.com/product/s/E02/EDLA/Hex-Socket-Screw---Full-Partial-Thread-Standard-Type-(DIN-912-GB-T-70.1)?k=EDLA-J9-M5-L30&productModelNumber=EDLA-J9-M5-L30&productCode=EDLA-J9',
         pick='EDLA-J9-M5-L30 (DIN 912, 12.9, ML40Cr, black): in the same JLCMC order as the other screws', pack=1, pack_price=0.0189, vat_included=False,
         note='JLCMC page read 10 Dec 2026 23:18 CET in a browser (its own product page, part EDLA-J9-M5-L30 selected): unit price USD 0.0207 before tax (its table: 1+ USD 0.0205), In Stock, '
              'ships within 1 day; EUR 0.0189 at 0.92; JLC adds 19 % VAT at checkout', stock='in stock, ships within 1 day', checked='2026-12-10',
         arrival='DIN 912 M5 x 30, head marked 12.9'),
    dict(key='crownM5:washer M5', n=6, kit='both', with_line='washer M5', what='Washer ISO 7089 M5, 300 HV: one under each of the six nuts (6 more of line washer M5)',
         pick='the same article as line washer M5 (Wegertseder 1638-340, 300 HV, zinc, packs of 25): its packs, enough for both', arrival='ISO 7089 M5, 300 HV (as line washer M5)'),
    dict(key='crownM5:hnut M5', n=6, kit='both', what='Hex nut DIN 934, class 10, M5 (8 across flats, 4 tall): the six nuts under the crown, held with the 8 mm spanner from the side away from the leg',
         shop='Wegertseder', shop_id='Wegertseder', url='https://www.wegertseder.com/DIN-934-Sechskantmuttern-STAHL-10-verzinkt',
         pick='Art.-Nr. 2908-354, DIN 934 STAHL 10 verzinkt, M 5, small pack of 100 (the same page as line hnut M4)', pack=100, pack_price=4.08, vat_included=True,
         note='Wegertseder page read 10 Dec 2026 23:15 CET: Art.-Nr. 2908-354, DIN, M 5: 100 St. EUR 4.08 with 19 % VAT, Lagernd (in stock); STAHL 10 (class 10), zinc plated. '
              'The ISO variant 2954-697 (200 for EUR 7.45) is the dearer pack', stock='Lagernd (in stock)', checked='2026-12-10',
         arrival='DIN 934 M5, marked 10 (class 10), 8 across flats; the 8 mm spanner of the tools list fits it'),
]


def conditional(res):
    """the CONDITIONAL lines: quantity 0 (not in any total), what they would buy and cost if needed: x['conditional'] = dict(qty, cost, when)"""
    by, when, out = {x['key']: x for x in res}, crown_when(), []
    for c in CONDITIONAL:
        n = c['n'] + c.get('spare', 0)
        if c.get('with_line'):
            e_ = EXACT.get(c['with_line'], {})
            y = by.get(c['with_line']) or dict(key=c['with_line'], qty=0, pack=int(e_.get('pack') or 1), pack_price=float(e_.get('pack_price') or 0.0), vat_added=e_.get('vat_included') is False,
                                               shops=[(e_.get('shop', ''), e_.get('url', ''))], shop_id=e_.get('shop_id', ''), stock=e_.get('stock', ''), checked=e_.get('checked', ''))
            p_ = y['pack']
            packs = -(-(y['qty'] + n) // p_) - -(-y['qty'] // p_)
            cost = packs * y['pack_price'] * ((1 + VAT) if y.get('vat_added') else 1.0)
            shop, shop_id, url, note = y['shops'][0][0], y.get('shop_id', ''), y['shops'][0][1], 'line %s buys %d in packs of %d: with these %d, %d more pack%s' % (
                y['key'], y['qty'], p_, n, packs, '' if packs == 1 else 's')
            pack, pp, stock, checked = p_, y['pack_price'], y.get('stock', ''), y.get('checked', '')
        else:
            pack, pp = c['pack'], c['pack_price']
            cost = -(-n // pack) * pp * (1.0 if c.get('vat_included') else 1 + VAT)
            shop, shop_id, url, note, stock, checked = c['shop'], c['shop_id'], c['url'], c['note'], c['stock'], c['checked']
        out.append(dict(group='Screws, nuts, washers', key=c['key'], kit=c['kit'], qty=0, what='%s. %s' % (when, c['what']), shops=[(shop, url)], pick=c['pick'], price=0.0, how='read', note=note,
                        pack=pack, pack_price=pp, cost=0.0, status='conditional', arrival=c['arrival'], checked=checked, stock=stock, shop_id=shop_id,
                        conditional=dict(qty=n, cost=round(cost, 2), when=when)))
    return out


# (10 Dec, order review hardware F16) the parts the board reuses (cad8: proc REUSE, by BOM key) and what to check on each before you start; {name} is design8.PARTS
OWNED = {
    'battery': ('The 10S battery (YOUYUAN 18650 10S4P, 36 V, 10 Ah)', 'outside {bat_L:g} x {bat_W:g} x {bat_H:g} mm (the box is made for it); its main leads leave the front face at the top left; its BMS charge leads are a separate pair (to the charge jack through the 5 A fuse)'),
    'charger': ('The matching 42 V charger', 'its plug fits the 5.5 x 2.1 jack (Tensility 54-00309); with the multimeter, find which of its contacts is + before you wire the jack (centre pin = tab A)'),
    'motor': ('The motor Trampa 6376 160 KV', '12 x M4 on a 44 mm circle (opposite holes 44 apart, neighbours about 11.4); shaft Ø{motor_shaft_d:g} with its key; phase leads with 4 mm bullets; its sensor lead'),
    'mpulley': ('The motor pulley HTD 5M 16T', 'bore Ø{motor_shaft_d:g} with a keyway for the motor\'s key; 16 teeth; takes the 15 mm belt'),
    'wheel': ('The two wheels 200 x 50, with their 6200-2RS bearings and hub spacers', 'across the two bearings\' outer faces {hubF_W:g} mm on the front wheel and {hubR_W:g} on the rear (the axles, sleeves and fork are made to these); a 10 mm axle bore; keep the hub spacers that came with them'),
    'wpulley': ('The 72T HTD 5M pulley on the rear wheel', '72 teeth, takes the 15 mm belt; it stays on the wheel'),
    'pbolt': ('The 4 rim and pulley screws on Ø{wpul_pcd:g}', 'all four there and tight; at most 5 mm proud of the rim'),
    'hd75': ('The controller HD75', 'about {vesc_L:g} x {vesc_W:g} x {vesc_H:g} mm; its COMM port (JST-PH) for the receiver lead'),
    'velcro': ('The two hook-and-loop strips', 'both there, about 52 x 12, still sticky: they hold the HD75 on the side plate'),
    'switch': ('The Flipsky Anti-spark Switch Pro V3.0', 'about {as_L:g} x {as_W:g} x {as_H:g} mm; its button plug on the lid (its only plug; drawn 8 x 6 x 4, an estimate): measure it, and its IN + lead against W4 in the cut list'),
    'button': ('The LED power button Ø16', 'its Ø16 thread with its O-ring (without the O-ring water gets into the box) and its nut; about 36 mm long'),
    'rx': ('The remote receiver', 'about {rx_L:g} x {rx_W:g} x {rx_H:g} mm; measure its lead against W12\'s cut length in the cut list (shorter: extend it with the 26 AWG ribbon, line wirethin)'),
}

# (10 Dec, order review assembly-guide F8, electrical F10, hardware F11) ONE tools and supplies list for building the kit: every tool the build steps name, what they use
# up and the jigs they rely on. Nothing records which tools you own, so a tool says 'to buy unless you have one'; a supply that is an order line names it. Read on each shop's
# page on 10 Dec 2026, prices with VAT. hex / af / torque / head: what the tool covers, for tool_check() against the order lines and the guide's own tool checks
RE_ = 'https://www.reichelt.de/de/de/shop/produkt/'
HB_ = 'https://www.hornbach.de/p/'
TOOLS = [
    dict(kind='tool', item='Hex keys 1.5 to 10 mm, long arms', mpn='Wera 950 PKLS/9 SM (5073594001)', shop='reichelt', url=RE_ + 'stiftschluesselsatz_innensechskant_1_5-10_9-teilig_lang-118535', price=31.80, stock='in stock, 1-2 working days',
         use='every socket, button and countersunk head (2, 2.5, 3, 4, 5 and 6 mm; the axle bolts 6 mm). The long arms are the guide\'s "long hex key": check the 3 and 4 mm reach at least 75 mm and the 5 mm at least 100 mm', hex=(1.5, 2, 2.5, 3, 4, 5, 6, 8, 10)),
    dict(kind='tool', item='Socket set 1/4" 4 to 14 mm, ratchet, bit holder and hex bits', mpn='Gedore red R49003046 (46 pieces)', shop='reichelt', url=RE_ + 'steckschluessel-satz_1_4_4_-_14_mm_46-teilig-351121', price=60.99, stock='in stock, 1-2 working days',
         use='the nuts and hex heads up to 13 mm (5.5 mm M3, 7 mm M4, 8 mm M5, 10 mm M6, 13 mm M8) and the hex bits on the torque wrenches', af=(5.5, 7, 8, 10, 13)),
    # (10 Dec, final fix round) reichelt's two articles are Wera's DEEP Impaktor sockets, 63 mm long (Wera's table, wera.de 8790 B Impaktor Deep, read 10 Dec 2026:
    #   17: D1 26.0, D2 23.0; 19: D1 27.0, D2 25.0); until 10 Dec named '8790 HMB'. The 19 is the one the strut pivots' side-entry check models (assembly_torque_tool)
    dict(kind='tool', item='Socket 3/8" 17 mm, deep (63 mm)', mpn='Wera 8790 B Impaktor Deep 17 (05005558001)', shop='reichelt', url=RE_ + 'steckschluesseleinsatz_3_8_-antrieb_17_0x63_0-408263', price=11.10, stock='in stock, 1-2 working days',
         use='on the MC 100: the bar ends\' M10 x 35 (DIN 933: 17 across flats, 64.5 N·m)', af=(17,), drive='3/8"'),
    dict(kind='tool', item='Socket 3/8" 19 mm, deep (63 mm)', mpn='Wera 8790 B Impaktor Deep 19 (05005560001)', shop='reichelt', url=RE_ + 'steckschluesseleinsatz_3_8_-antrieb_19_0x63_0-408258', price=12.20, stock='in stock, 1-2 working days',
         use='on the MC 100: the M12 bolts and nuts (DIN 931 / 933 / 934: 19 across flats): the cross bolts, the steering pin\'s bolt, the strut pivots\' nuts (from the side: the guide\'s check is of this socket on the MC 100)', af=(19,), drive='3/8"',
         envelope=dict(kind='socket', af=19, d=27.0, length=63.0, depth=40.0)),
    dict(kind='tool', item='Combination spanners 6 to 21 mm', mpn='KS Tools Competition 512.0215 (15 pieces)', shop='reichelt', url=RE_ + 'competition_ringmaulschluessel-satz_15-tlg-409957', price=32.50, stock='in stock, 1-2 working days',
         use='hold the nut or the head while the other side is turned (7 mm M4, 13 mm M8, 17 mm: the axles\' lock nuts, 19 mm: the strut pivots\' bolt heads, checked as a ring end Ø30 on a 250 mm handle) and the charge jack\'s nut (15 mm): check those five sizes are in the set', af=(7, 8, 10, 13, 15, 17, 19),
         envelope=dict(kind='combination spanners', length=250.0)),
    # (10 Dec, final fix round; order review assembly-guide:F8, fasteners:F4) each torque the build gives goes to ONE listed torque tool, the narrowest range that
    #   holds it, on a drive it takes: the MC 5 and MC 10 are inline torque SCREWDRIVERS (Proxxon's data sheets 23347 / 23348, read 10 Dec 2026: 165 mm long, a 1/4"
    #   square and a push-on adapter for 1/4" bits; the MC 10 with a T-handle); the MC 30 and MC 100 ratchet wrenches (Proxxon's sheet 'MC 320 - MC 200 - MC 100 -
    #   MC 30': 335 and 430 mm long, 1/4" and 3/8" square). 'envelope': what the guide's access checks model of the tool (assembly_access.long_bit,
    #   assembly_torque_tool): Proxxon gives no diameters, so the screwdrivers are taken as Ø40 (their grips in Proxxon's photos are narrower) and the MC 100's head
    #   as Ø50 x 24 (a 3/8" 100 N·m head is about Ø35 x 20); its ratchet's return is taken as 12 degrees (Proxxon gives no tooth count)
    dict(kind='tool', item='Torque screwdriver 1 to 5 N·m, 1/4" square and bit adapter', mpn='Proxxon MicroClick MC 5 (23347)', shop='reichelt', url=RE_ + 'drehmomentschluessel_1-5_nm_1_4_micoclick_mc_5-91768', price=77.99, stock='in stock, 1-2 working days',
         use='the torques up to 5 N·m: the motor\'s four M4 (3 N·m) on the 3 mm x 152 bit through the fixture ports, the latch key\'s M5 (2), the deck brackets\' side screws (1.8: on their 7 mm nut, with the socket set\'s 7 mm socket on the MC 5\'s square, the head held with the 2.5 mm hex key; the set has no 2.5 mm bit), the printed holder and cup (1), the box\'s M5 (5), the display nut',
         torque=(1, 5), envelope=dict(kind='torque screwdriver', d=40.0, length=165.0, adapter=40.0, insert=10.0)),
    dict(kind='tool', item='Torque screwdriver 2 to 10 N·m, 1/4" square, bit adapter and T-handle', mpn='Proxxon MicroClick MC 10 (23348)', shop='reichelt', url=RE_ + 'drehmomentschluessel_2-10_nm_1_4_microclick_mc_10-149154', price=78.99, stock='in stock, 1-2 working days',
         use='the torques over 5 and up to 10 N·m (the belt guard 6, the stops, the rib and the lock bar 7, the bearing ring 7 and its plate 8, the motor plate\'s M6 x 55 9), with the T-handle over 6 N·m; on the 3, 4 and 5 mm x 152 bits the two screws behind the carriage rib (8) and the motor plate\'s second M6 x 55 (9)',
         torque=(2, 10), envelope=dict(kind='torque screwdriver', d=40.0, length=165.0, adapter=40.0, insert=10.0, tee=140.0)),
    dict(kind='tool', item='Torque wrench 6 to 30 N·m, 1/4" square', mpn='Proxxon MicroClick MC 30 (23349)', shop='reichelt', url=RE_ + 'drehmomentschluessel_6-30_nm_1_4_microclick_mc_30-91769', price=71.99, stock='in stock, 1-2 working days',
         use='the torques over 10 and up to 30 N·m: the strut tips (11.8), the M8 joints (19.5 to 21: the fork legs, the carriage\'s countersunk M8, the crown screws\' nuts, the hinge leaves\' nuts, the hinge pin\'s end screws 20) and the axles (30: their 6 mm hex through the socket set\'s bit holder, the lock nut held with the 17 mm combination spanner)',
         torque=(6, 30)),
    dict(kind='tool', item='Torque wrench 20 to 100 N·m, 3/8" square', mpn='Proxxon MicroClick MC 100 (23351)', shop='reichelt', url=RE_ + 'drehmomentschluessel_20-100_nm_3_8_microclick_mc_100-91770', price=86.99, stock='in stock, 1-2 working days',
         use='the torques over 30 N·m, on the 17 and 19 mm deep sockets: the bar ends (64.5 N·m), the steering pin (85.5), the strut pivots\' nuts (90.5: the socket from the side, the bolt head held with the 19 mm combination spanner; the guide\'s check is of these tools) and the cross bolts (93.5)',
         torque=(20, 100), envelope=dict(kind='ratchet wrench', lateral=True, length=430.0, head_d=50.0, head_h=24.0, shaft_w=32.0, grip=150.0, hand_w=70.0, swing=12)),
    # (10 Dec, final fix round) where only a slim blade reaches a torque-specified screw (the motor's M4 through the fixture ports, the motor plate's second M6 x 55
    #   beside the motor, the two screws behind the carriage rib): Wera's long 1/4" hex bits (DIN ISO 1173-F 6.3), read 10 Dec 2026 on RS Components' German shop
    #   (de.rs-online.com: each EUR 9.34 ex VAT, 11.11 with VAT; in stock 146 / 199 / 119; free delivery from EUR 100, the fee below it not read) and Wera's table
    #   (wera.de 840/4 Z: the round blade behind the hex tip is Ø4.0, 5.0 and 6.0). 'shank': the 1/4" hex end taken as 35 mm long (Wera gives none)
    dict(kind='tool', item='Long hex bits 1/4", 3, 4 and 5 mm x 152 mm', mpn='Wera 840/4 Z Hex-Plus 05380033001, 05059634001, 05059635001 (RS 875-7543, 875-7041, 875-7044)', shop='RS Components',
         url='https://de.rs-online.com/web/p/schraubendreherbits/8757543', price=33.33, stock='in stock (146, 199 and 119); delivery fee below EUR 100 not read',
         use='in the MC 5 or MC 10\'s bit adapter, where only a slim blade reaches: the motor\'s M4 (3 mm), the countersunk and socket-head M5 behind the carriage rib (3 and 4 mm), the motor plate\'s second M6 x 55 (5 mm). The 4 and 5 mm: '
             'https://de.rs-online.com/web/p/schraubendreherbits/8757041, https://de.rs-online.com/web/p/schraubendreherbits/8757044', hex=(3, 4, 5),
         envelope=dict(kind='long bits', shank=35.0, sizes={3: dict(name='Wera 840/4 Z 3 x 152 (05380033001)', length=152.0, blade=4.0),
                                                            4: dict(name='Wera 840/4 Z 4 x 152 (05059634001)', length=152.0, blade=5.0),
                                                            5: dict(name='Wera 840/4 Z 5 x 152 (05059635001)', length=152.0, blade=6.0)})),
    # (integration, 10 Dec) the small torques below the MC 5: the latch filler\'s M4 (0.2 N·m, screws8 \'fill\': its nut bears on the print). Read 10 Dec 2026 on its page
    dict(kind='tool', item='Torque screwdriver 0.1 to 0.6 N·m', mpn='Wiha TorqueVario-S 26888', shop='reichelt', url=RE_ + 'drehmoment-schraubendreher_torquevario_-s-320868', price=113.99, stock='1-2 working days',
         use='the latch filler\'s M4 (0.2 N·m: its nut bears on the printed filler, more crushes it), with the 3.0 mm hex blade below (it comes without blades)', torque=(0.1, 0.6)),
    # (11 Dec; pre-existing, found re-testing the tools list: the 26888 takes Wiha's 4 mm interchangeable blades and ships with none, reichelt 320868 read 11 Dec by the
    #   reviewer; the socket set's 1/4" bits do not fit it) its 3.0 mm hex blade, read 11 Dec 2026 on reichelt: WIHA 26062 'Wechselklinge, 5,5 Nm, Sechskant (innen), 3,0 mm',
    #   a 4 mm interchangeable blade, 175 mm long, EUR 6.40 with VAT, in stock, 1-2 working days (the same shop and parcel as the screwdriver)
    dict(kind='tool', item='Torque blade hex 3.0 mm for the 0.1 to 0.6 N·m screwdriver', mpn='Wiha 26062 (interchangeable blade, 4 mm shank, hex 3.0 x 175 mm)', shop='reichelt',
         url=RE_ + 'wechselklinge_5_5_nm_sechskant_innen_3_0_mm-265279', price=6.40, stock='in stock, 1-2 working days', read='11 Dec 2026',
         use='in the Wiha TorqueVario-S 26888: the latch filler\'s M4 socket head (3 mm, 0.2 N·m)', hex=(3,)),
    dict(kind='tool', item='Compact bit ratchet 1/4"', mpn='Proxxon 23158 Micro bit ratchet (head 23 x 12 mm, 120 long)', shop='reichelt', url=RE_ + 'micro_bit-ratsche_1_4_-223240', price=17.99, stock='in stock, 1-2 working days',
         use='the 8 hinge-leaf screws and the 4 side-plate screws where the guide calls for a bit ratchet. The guide checked a head of Ø18 x 85 mm: this, the slimmest found, is 23 x 12 x 120 (see the tool check)', head=23.0),
    dict(kind='tool', item='Soldering iron 80 W', mpn='Weller WLIR8023C (80 W, EU plug)', shop='reichelt', url=RE_ + 'weller_80-watt-loetkolben_led_ringlicht_eu-315298', price=56.99, stock='in stock, 1-2 working days',
         use='the XT90-S cups (10 AWG and the main fuse\'s 8 AWG leads need 80 W), the jack\'s tabs, the thin joints'),
    dict(kind='tool', item='Heat gun', mpn='Steinel HM Stick (350 W)', shop='reichelt', url=RE_ + 'heissluftgeblaese_hm_stick-419957', price=52.95, stock='in stock, 1-2 working days', use='every heat shrink'),
    # (integration, 10 Dec; the CAD and guide lanes' handoffs) a vise for the steering pin, a caliper for the measured steps, read 10 Dec 2026 on their pages
    dict(kind='tool', item='Bench vise, 100 mm jaws', mpn='Hornbach 7472836 (cast iron, 100 mm jaws)', shop='Hornbach', url=HB_ + 'schraubstock-gusseisen-100-mm/7472836/', price=45.00, stock='online, 1-2 working days (shipping EUR 5.70)', read='11 Dec 2026 (EUR 45.00, in stock)',
         use='the steering pin\'s M12 x 30 (85.5 N·m): the base disc held by its round edge between the soft jaws, level with their tops, the pin hanging down between the jaws and the bolt\'s head up (the hand checks: about 5.4 kN of clamp). The pin hangs 42 mm below the jaw tops: check the vise is open that deep under its jaws. '
             # (11 Dec; the vise fix's new problem) Hornbach's page (read 11 Dec 2026: EUR 45.00, in stock) gives the vise's height, 130 mm, not its depth under the jaws
             'Its page gives its height (130 mm), not its depth under the jaws; if its slide sits closer, the guide\'s step clamps the disc near one end of the jaws, the pin hanging beside the slide'),
    dict(kind='jig', item='Soft jaws: two 110 mm pieces of aluminium angle 30 x 30 x 2', mpn='Hornbach 736709 (aluminium angle 30 x 30 x 2, 1 m)', shop='Hornbach', url=HB_ + 'winkelprofil-aluminium-silber-eloxiert-30x30x2-mm-1-m/736709/', price=6.05,
         stock='online (search result read 10 Dec 2026)', use='laid over the vise\'s steel jaws, so they never touch the disc or the pin\'s ground surface; cut with the hacksaw'),
    dict(kind='tool', item='Caliper 150 mm, digital', mpn='C.K T3596', shop='reichelt', url=RE_ + 'digitaler_messschieber-436504', price=38.99, stock='1-2 working days',
         use='the deck screws\' rubber washers squeezed to 1.5 mm, the pivot stack (ring length L and strut t) for its shims, the axle bolts\' full shank (9.8 to 10.0 for 66 mm), the arrival checks\' thicknesses'),
    dict(kind='tool', item='A phone app that shows a sound\'s frequency', mpn='any (free)', use='the belt\'s tension: its span, plucked at its middle, rings at the frequency the guide gives', have='owned (your phone)'),
    dict(kind='tool', item='Optional: a spring scale or luggage scale to 2.5 kg and a ruler', mpn='any', use='the belt\'s other tension check: the guide\'s force (about 1.7 to 1.9 kg) pressed on the middle of the span moves it 4 mm', have='optional (the phone app is enough)'),
    # (integration, 11 Dec; D9 and the CAD lane's handoff) VESC Tool on the HD75 in the box: the CAD's estimate of its USB-C port (cad8_bay.HD75_USB, a description) leaves no
    #   room for a straight plug in front of it; the chapter 21 bench check decides. Read live on DigiKey DE 11 Dec 2026 01:02 CET: EUR 15.12 without VAT, 17.99 with VAT,
    #   In-Stock 675; its data sheet (StarTech): USB 2.0 (480 Mbps), right-angle USB-C to straight USB-A, 30 cm. In the DigiKey parcel the kit already has
    dict(kind='tool', item='Right-angle USB-C lead, 30 cm (USB-A to USB-C, USB 2.0 data)', mpn='StarTech R2ACR-30C-USB-CABLE (DigiKey 5214-R2ACR-30C-USB-CABLE)', shop='DigiKey',
         url=DK + 'detail/startech-com/R2ACR-30C-USB-CABLE/21397926', price=17.99, stock='675 in stock', read='11 Dec 2026 01:02 CET',
         # (11 Dec; D9's new problem: at the CAD's estimated port even a right-angle plug's body meets the phase leads, so bought blind it is likely wasted) not with the kit:
         #   only once the port is measured and the box re-checked with it shows this plug clears
         use='VESC Tool on the HD75 in the box (chapter 23). Do not buy it with the kit: only after the chapter 21 bench check has measured where the HD75\'s port sits and the box, '
             're-checked with that place, shows a right-angle plug clears (at the CAD\'s estimated place even this plug\'s body meets the phase leads)',
         have='only after the port is measured', kits=('mine',)),          # (12 Dec: the personal kit's HD75 only)
    dict(kind='tool', item='Multimeter', mpn='PeakTech 2005 A', shop='reichelt', url=RE_ + 'multimeter_digital_2000_counts_temperaturmessung-301632', price=41.90, stock='in stock, 1-2 working days',
         use='the charger\'s polarity before wiring the jack, each fuse\'s continuity, every lead before it is plugged'),
    dict(kind='tool', item='Wire stripper 0.03 to 10 mm² (32 to 7 AWG)', mpn='Knipex MultiStrip 10 (12 42 195)', shop='reichelt', url=RE_ + 'abisolierzange_multistrip_10_195_mm_0_03-10_0_mm_-60329', price=88.20, stock='in stock, 1-2 working days',
         use='every wire from the 8 AWG fuse leads to the 26 AWG receiver lead'),
    dict(kind='tool', item='Side cutter', mpn='Knipex 70 02 160', shop='reichelt', url=RE_ + 'seitenschneider_vanadin-super_160_mm_kopf_poliert-40323', price=21.85, stock='in stock, 1-2 working days', use='cutting wires and heat shrink to length'),
    dict(kind='tool', item='Hollow punches 4, 6, 8, 10, 12, 14 and 16 mm', mpn='Gedore 570307 (DIN 7200)', shop='reichelt', url=RE_ + 'henkellocheisen-satz_7-teilig_4_-_16_mm-350995', price=66.99, stock='in stock, 1-2 working days',
         use='the rubber washers punched from the 3 mm rubber strip: 4 mm holes and 8 mm outsides (deck brackets; 10 Dec: 8 across in the CAD, so no 9 mm punch is needed) and 14 mm outsides (the pan\'s thumb screws); '
             'the 12 mm: the HD75 pad\'s two Ø12 holes, and (11 Dec) the rail pad\'s and the right filler tape\'s, round the side plates\' M5 spacer washers', punch=(4, 6, 8, 10, 12, 14, 16)),
    dict(kind='tool', item='Hollow punch 5 mm', mpn='Gedore 570005 (DIN 7200)', shop='Galaxus', url='https://www.galaxus.de/en/s4/product/gedore-570005-henkelli-iron-5-mm-punching-tools-10258811', price=10.41, stock='more than 10 at its supplier; delivered 14-15 Dec',
         use='the 5 mm holes of the pan\'s rubber washers (5.3 inside)', punch=(5,)),
    # (integration, 11 Dec) the HD75 pad's two holes are Ø12 since the CAD lane's D5 (cad8_bay make_velcro_mount: the set's 12 mm punch, 1.25 mm round the Ø9.5 heads): the
    #   13 mm punch the order lane added for the old Ø13 holes is not needed (tool_check still asks a listed punch for every punched hole)
    dict(kind='tool', item='Junior hacksaw 150 mm', mpn='C.K T0836A', shop='reichelt', url=RE_ + 'buegelsaege_metall_150_mm-126648', price=8.65, stock='in stock, 1-2 working days', use='cutting the temporary studs and pins from threaded rod'),
    dict(kind='tool', item='M6 hand taps (3) and tap wrench', mpn='reichelt GB M6 (3 taps) + WINDEISEN 1 (M3 to M10)', shop='reichelt', url=RE_ + 'handgewindebohrer_m6_3_-teilig-44241', price=13.65, stock='in stock, 1-2 working days',
         use='ONLY if PCBWay answers no to its question on the left plate\'s M6 thread 9 mm from the edge (ORDER SEQUENCE.txt names its number): then it cuts the 5.0 mm pilot hole and you tap it. The tap wrench: ' + RE_ + 'windeisen_m3_-_m10-44252', have='only if PCBWay says no'),
    dict(kind='tool', item='Awl (a scriber)', mpn='Hazet 2150-1', shop='reichelt', url=RE_ + 'reissnadel-325203', price=7.40, stock='in stock, 1-2 working days',
         use='pierce the closed grommet for the motor\'s four leads, holes smaller than the leads'),
    dict(kind='tool', item='A fine sewing needle', mpn='any', use='lifts the latch of each JST-PH pin when the motor\'s sensor plug is re-pinned (chapter 19); JST\'s own extractor (EJ-PH) does the same',
         have='owned (any)'),
    dict(kind='tool', item='Two small screw clamps 100 x 50', mpn='VEL 3935-10 (2 x EUR 2.65)', shop='reichelt', url=RE_ + 'schraubzwinge_stahl_100_x_50_mm-295651', price=5.30, stock='1-2 working days',
         use='keep both hinge leaves clamped while the alignment pins are swapped for their screws'),
    dict(kind='tool', item='Needle files, 12', mpn='Donau M 58 (150 mm)', shop='reichelt', url=RE_ + 'feilensortiment_nadelfeilen_150_mm_12-teilig-247235', price=8.30, stock='in stock, 1-2 working days',
         use='the arrival checks "a file skates on it" (the steering bearing\'s outer ring, the strut rings: hardened) and a burr left on a cut part'),
    dict(kind='tool', item='Safety glasses', mpn='AVIT 13020 (EN 166)', shop='reichelt', url=RE_ + 'schutzbrille_leicht_klar_en166_1f-126609', price=5.45, stock='in stock, 1-2 working days', use='soldering, cutting rod, the activator spray'),
    dict(kind='supply', item='Nitrile gloves, 100', mpn='Meditrade RD30019004 (size L)', shop='reichelt', url=RE_ + 'einmalhandschuhe_nitril_gr_l_100_stueck-357129', price=6.49, stock='in stock, 1-2 working days', use='LOCTITE 660, 243 and the activator'),
    dict(kind='supply', item='Medium-strength thread locker LOCTITE 243, 10 ml', line=('loctite243',), use='every joint whose build step asks for medium thread locker'),
    dict(kind='supply', item='Retaining compound LOCTITE 660 and its activator SF 7649', line=('loctite660', 'sf7649'), use='the four bonded guide bushes'),
    dict(kind='supply', item='Light oil', mpn='Ballistol universal oil, 50 ml', shop='reichelt', url=RE_ + 'universaloel_50_ml_flasche-199236', price=2.99, stock='in stock, 1-2 working days',
         use='a drop on the thread and under the head of every screw that gets no thread locker: the torques are for lightly oiled threads'),
    dict(kind='supply', item='Cleaner (isopropanol)', mpn='Kontakt Chemie IPA, 200 ml spray', shop='reichelt', url=RE_ + 'reinigungsspray_kontakt_ipa_200_ml_isopropanol-9533', price=10.95, stock='1-2 working days',
         use='degrease the bush holes and bushes, the rails before the VHB tape, the box seams before the butyl tape'),
    # (10 Dec, final fix round; order review assembly-guide:F8: the decks chapter asks for grit 240, then 400, and the list had none) read 10 Dec 2026 on reichelt's pages
    dict(kind='supply', item='Wet sanding paper, grit 240 and grit 400, one sheet each', mpn='Rhodius Nassschleifpapier 240 (RHO 301010) and 400 (RHO 301014)', shop='reichelt',
         url=RE_ + 'nassschleifpapier_edelstahl_stahl_ne-metalle_240_er_koernung-197141', price=1.90, stock='in stock, 1-2 working days (each EUR 0.95)',
         use='the decks\' hand hole, finger hole and the corners beside them, where a finger finds an edge (240, then 400). The 400: ' + RE_ + 'nassschleifpapier_edelstahl_stahl_ne-metalle_400_er_koernung-197145'),
    dict(kind='supply', item='Grease', mpn='Kontakt Chemie Multi Grease, 100 ml tube', shop='reichelt', url=RE_ + 'mehrzweckfett_multi_grease_100_ml_tube-108837', price=4.55, stock='in stock, 1-2 working days', use='the bar ends\' DIN 6340 washers, where the build steps say so'),
    dict(kind='supply', item='Solder wire Ø1.0 mm, 100 g (lead-free, flux core)', mpn='Weller SCN M1 (T0051402699)', shop='reichelt', url=RE_ + 'scn_m1_loetdraht_1_0mm_100g-325814', price=21.99, stock='in stock, 1-2 working days', use='every soldered joint'),
    dict(kind='supply', item='Flux gel, no-clean', mpn='Stannol Multifix 450-01, 10 ccm', shop='reichelt', url=RE_ + 'flussmittelgel_multifix_450-01_no-clean_10_ccm-430100', price=20.59, stock='in stock, 1-2 working days', use='the XT90-S cups and the thick leads'),
    dict(kind='supply', item='Heat shrink 2 to 12 mm and thin wire (26 AWG ribbon, 22 AWG red and black)', line=('wirethin',), use='W12, W13 and every thin joint'),
    dict(kind='supply', item='Heat shrink 9.5 mm, 4 mm bullets, braided sleeve; 10 AWG wire', line=('wiring', 'wire10awg'), use='the power leads'),
    dict(kind='jig', item='Threaded rod M5, 1 m (DIN 976)', mpn='Hornbach 3831306', shop='Hornbach', url=HB_ + 'gewindestange-1-m-din-976-m5-galv-verzinkt-1-stueck/3831306/', price=0.85, stock='online, 1-2 working days',
         use='cut 8 pieces of 40 mm: the lip plate\'s 2 locating studs, the bearing spacer ring\'s 2 locating pins and the pan\'s 4 rubber-washer pins'),
    dict(kind='jig', item='Threaded rod M6, 1 m (DIN 976)', mpn='Hornbach 3831307', shop='Hornbach', url=HB_ + 'gewindestange-1-m-din-976-m6-galv-verzinkt-1-stueck/3831307/', price=0.95, stock='online, 1-2 working days (shipping EUR 5.70, the same parcel as line sealP)',
         use='cut 3 pieces of 60 mm: the motor plate\'s guide studs'),
    dict(kind='jig', item='Threaded rod M8, 1 m (DIN 976)', mpn='Hornbach 3831308', shop='Hornbach', url=HB_ + 'gewindestange-1-m-din-976-m8-galv-verzinkt-1-stueck/3831308/', price=1.25, stock='online',
         use='cut 2 pieces of 60 mm: the hinge leaves\' alignment pins'),
    dict(kind='jig', item='Threaded rod M10, 1 m (DIN 976)', mpn='Hornbach 3831309', shop='Hornbach', url=HB_ + 'gewindestange-1-m-din-976-m10-galv-verzinkt-1-stueck/3831309/', price=1.85, stock='online',
         use='cut 4 pieces of 60 mm: the bar ends\' guide studs'),
    dict(kind='jig', item='Wheel arbor and alignment rod Ø10', line=('axbolt130',), use='a spare M10 x 130 axle bolt from its pack of 10 (9 spare): the arbor through the wheel bearings on the fixture and the temporary rod that the axle pushes out'),
    dict(kind='jig', item='Pivot pilot M12 and a clip', line=('hbolt M12x45',), use='a spare M12 x 45 bolt from its pack of 10 (8 spare) carries the pivot washers; any spring or binder clip holds them'),
    dict(kind='jig', item='Bench blocks and the belt fixture', use='wood offcuts; the fixture: a 12 mm board, three 40 mm blocks and 18 mm holes, made from the full-size sheets at the end of the guide PDF (a drill with an 18 mm wood bit)', have='make'),
    dict(kind='jig', item='Garden hose', use='the leak test of the closed, empty box', have='owned'),
]

HEX_KEY = {('shcs', 3): 2.5, ('shcs', 4): 3, ('shcs', 5): 4, ('shcs', 6): 5, ('shcs', 8): 6, ('bhcs', 3): 2, ('bhcs', 4): 2.5, ('bhcs', 5): 3, ('bhcs', 6): 4, ('bhcs', 8): 5,
           ('bhcsf', 4): 2.5, ('bhcsf', 5): 3, ('fhcs', 3): 2, ('fhcs', 4): 2.5, ('fhcs', 5): 3, ('fhcs', 6): 4, ('fhcs', 8): 5, ('fhcs', 10): 6}          # ISO 4762, ISO 7380, DIN 7991
SPANNER = {**{(k, d): s for k in ('hnut', 'nyloc', 'hbolt', 'hexs') for d, s in ((3, 5.5), (4, 7), (5, 8), (6, 10), (8, 13), (10, 17), (12, 19))}, ('fnut', 5): 8, ('fnut', 6): 10, ('fnut', 8): 13}          # DIN 934 / 985 / 931 / 933 / 6923 (the order's M10 and M12 hex parts are DIN: 17 and 19)
LINE_KEYS = {'axbolt100': ('hex', 6), 'axbolt130': ('hex', 6), 'chargeport': ('af', 15)}


def tool_check(lines_, plan=None, torques=(), parts=None):
    """(10 Dec) the tools list against what the order and the guide need: [(ok, text)]. lines_: the order lines; plan: the guide's assembly plan (cad/cache/assembly-plan.json 'plan');
    torques: every torque the build uses, N·m. (Final fix round, 10 Dec) parts: the CAD's parts, for the punch of every hole of its punched pads; a conditional
    line's screws and nuts need their tools too"""
    out, need_hex, need_af = [], {}, {}
    for x in lines_:
        if x.get('conditional'):          # (D7) a conditional line's screws and nuts need their tools too, if they are bought
            k_ = x['key'].split(':', 1)[-1]
            m = re.match(r'^(\w+) M(\d+)', k_)
            if m and (m.group(1), int(m.group(2))) in HEX_KEY: need_hex.setdefault(HEX_KEY[(m.group(1), int(m.group(2)))], []).append(x['key'])
            if m and (m.group(1), int(m.group(2))) in SPANNER: need_af.setdefault(SPANNER[(m.group(1), int(m.group(2)))], []).append(x['key'])
            continue
        if not x.get('qty') or x.get('kit') not in ('both', 'yours'): continue
        m = re.match(r'^(\w+) M(\d+)', x['key'])
        if m and (m.group(1), int(m.group(2))) in HEX_KEY: need_hex.setdefault(HEX_KEY[(m.group(1), int(m.group(2)))], []).append(x['key'])
        if m and (m.group(1), int(m.group(2))) in SPANNER: need_af.setdefault(SPANNER[(m.group(1), int(m.group(2)))], []).append(x['key'])
        if x['key'] in LINE_KEYS:
            k, s = LINE_KEYS[x['key']]; (need_hex if k == 'hex' else need_af).setdefault(s, []).append(x['key'])
    if parts:          # (final fix round, 10 Dec) a punch for every hole of the CAD's punched pads
        holes = {}
        for p in parts:
            if str(p.bom) == 'hd75pad':
                for d in re.findall(r'Ø(\d+(?:\.\d+)?) holes', p.name): holes.setdefault(float(d), []).append(p.id)
        have = {float(s) for t in TOOLS for s in t.get('punch', ())}
        for d, ids in sorted(holes.items()):
            out.append((d in have, 'a %g mm hollow punch for the Ø%g holes of %s' % (d, d, ', '.join(ids))))
    have_hex = {float(h) for t in TOOLS for h in t.get('hex', ())}; have_af = {float(a) for t in TOOLS for a in t.get('af', ())}
    for h, ks in sorted(need_hex.items()):
        out.append((float(h) in have_hex, 'hex key %g mm for %s' % (h, ', '.join(ks))))
    for a, ks in sorted(need_af.items()):
        out.append((float(a) in have_af, 'socket or spanner %g mm for %s' % (a, ', '.join(ks))))
    ranges = [t['torque'] for t in TOOLS if t.get('torque')]
    for q in sorted(set(round(float(q), 1) for q in torques)):
        out.append((any(lo <= q <= hi for lo, hi in ranges), 'torque %g N·m within a listed torque tool' % q))
    if plan:
        used = {}
        for v, chapters in plan.get('variants', {}).items():
            if not v.startswith('mine'): continue
            for c in chapters:
                for o in c['ops']:
                    for t in (o.get('toolChecks') or []):
                        used.setdefault((t.get('tool'), float(t.get('hexMm') or 0)), set()).add(t.get('headDiameter'))
        for (tool, size), heads in sorted(used.items(), key=lambda kv: (str(kv[0][0]), kv[0][1])):
            if tool == 'socket' or tool == 'open-end spanner' or tool == 'torque wrench':
                if size not in {float(a) for a in need_af}:
                    out.append((False, 'the guide uses a %g mm %s, but no part on the order has %g mm across flats (its M10 and M12 hex parts are DIN: 17 and 19): the guide\'s size is wrong' % (size, tool, size)))
            elif tool in ('hex bit', 'hex screwdriver', 'bit ratchet') and size not in have_hex:
                out.append((False, 'the guide uses a %g mm %s that no listed tool has' % (size, tool)))
            if tool == 'bit ratchet':
                h = min(float(x) for x in heads if x) if any(heads) else 0.0
                r = min((t['head'] for t in TOOLS if t.get('head')), default=None)
                if r is not None and h and r > h: out.append((False, 'the guide checked a bit ratchet with a head of Ø%g; the slimmest one listed is %g across: re-check those steps with it' % (h, r)))
        # (10 Dec, final fix round; order review assembly-guide:F8, fasteners:F4) every torque-specified step: the tool its access check cleared is a listed one, and a
        #   listed torque tool holds its torque on a drive it takes (1/4" sockets and bits up to 30 N·m, the 3/8" 17 and 19 mm sockets above it)
        listed = ' '.join(t.get('mpn', '') for t in TOOLS)
        ranges = {t['mpn']: t['torque'] for t in TOOLS if t.get('torque')}
        for v, chapters in plan.get('variants', {}).items():
            if not v.startswith('mine'): continue
            for c in chapters:
                for o in c['ops']:
                    q = o.get('torqueNm')
                    if not q: continue
                    o = dict(o, action=o.get('action') or o.get('pick') or c['title'] + ': ' + o.get('text', '')[:60])          # (a step's name in the rows below)
                    turned_by_bit = any(t.get('tool') in ('hex bit', 'long bit') for t in (o.get('toolChecks') or []))          # (a socket there only holds the nut)
                    for t in (o.get('toolChecks') or []):
                        if turned_by_bit and t.get('tool') == 'socket': continue
                        kind = t.get('tool'); af = float(t.get('hexMm') or 0)
                        if kind == 'hex screwdriver':
                            out.append((False, '%s: a %g N·m screw only a slim blade reaches, and no listed torque tool on a long bit was checked there' % (o.get('action') or o.get('pick'), q)))
                        elif kind == 'long bit':
                            out.append((t.get('bit', '').split(' (')[-1].rstrip(')') in listed and t.get('driver', '') in listed and any(lo <= q <= hi for m, (lo, hi) in ranges.items() if t['driver'] in m),
                                        'the %g N·m screws on a long bit: %s in the %s, both listed, the torque in its range' % (q, t.get('bit'), t.get('driver'))))
                        elif kind == 'torque wrench':
                            out.append((all(p.split(' (')[0] in listed for p in str(t.get('model', '')).split(' + ')) and (not t.get('counterhold') or str(t.get('counterholdTool', '')).split('(')[-1].rstrip(')') in listed),
                                        'the %g N·m nuts reached from the side: the checked wrench, socket and counterhold (%s; %s) are the listed ones' % (q, t.get('model'), t.get('counterholdTool'))))
                        elif kind == 'socket' and af in (17.0, 19.0) and q <= 30:
                            out.append((False, '%s: a %g mm socket (3/8") at %g N·m, which only the 1/4" MC 30 holds' % (o.get('action') or o.get('pick'), af, q)))
    seen = set()
    return [o for o in out if not (o[1] in seen or seen.add(o[1]))]


# (10 Dec, the DESIGN step: the box follows the personal kit's electronics) the lines of the parts that step added. Kept here, apart from the lines above, so the order lane's edits of the
# existing lines and these additions never meet in one place
PARTS.update({
    'xt30': dict(group='Wiring', what='PERSONAL KIT ONLY. XT30U connector pair (Amass XT30U-F + XT30U-M; Amass\'s user guide: 20 A with 16 AWG, 80 V DC, IP40) in the charge leads: the female (XT30U-F) on the '
                 'pack\'s two charge leads (W15), the male on W15c to the 5 A charge fuse. It flies at the pan like the XT90-S, so the pack comes out without a soldering iron',
                 per=2, spares=1, shops=[('Rotorama: Amass XT30 connector (1 pair)', 'https://www.rotorama.com/product/xt30-konektory-1-par')],
                 pick='one pair (male + female) and a spare pair; Amass, yellow (its user guide on the page is the XT30U\'s)', price=1.19, how='read',
                 note='Read 10 Dec 2026 in a browser: EUR 1.19 with VAT a pair, in stock; the same parcel as the XT90-S (line xt90): no extra shipping'),
    'fusecap': dict(skip='the main fuse holder\'s own splash cap (line fuse: it comes with the Optifuse LPX-01B-8R)'),
    'hd75pad': dict(group='Battery box', what='PERSONAL KIT ONLY. The HD75\'s heat path (study/heat8.py: 79 C on its hook-and-loop alone, about 60 C with these): t-Global TG-A3500 thermal pad, 3.5 W/mK, tacky both sides, '
                    'one 100 x 100 sheet of 4.0 mm (the pad between the HD75\'s base and the side plate, above the hook-and-loop strips) and one of 0.5 mm (three layers between the side plate and the rail behind it)',
                    shops=[('DigiKey: t-Global TG-A3500-100-100-4.0 (DK 1168-TG-A3500-100-100-4.0-ND)', DK + 'detail/t-global-technology/TG-A3500-100-100-4-0/10464981'),
                           ('DigiKey: t-Global TG-A3500-100-100-0.5 (DK 1168-TG-A3500-100-100-0.5-ND)', DK + 'detail/t-global-technology/TG-A3500-100-100-0-5/10464870')],
                    pick='1 x TG-A3500-100-100-4.0 and 1 x TG-A3500-100-100-0.5 (the public kit\'s controller pads are the same family, line public:pad)', price=18.89, how='read', fixed=1,
                    note='DigiKey DE read 10 Dec 2026 in a browser: 4.0 mm EUR 14.75 ex VAT (17.55 with VAT), 205 in stock; 0.5 mm EUR 4.14 ex VAT (4.93 with VAT), 126 in stock'),
})
# (final fix round, 10 Dec) the words of the wiring lines and of the parts' checks that depend on the wiring, from the solve (cut_list). Until 10 Dec they were typed in
#   here and by the design step's overrides, and fell behind the re-laid bay (W12 'cut 210', W13 'cut 245', '83 mm from the tap', the charge fuse 'after W15')
_LABEL = {'fuse_chg': 'fuse', 'fuse_main': 'main fuse', 'dcjack': 'jack', 'xt30': 'XT30', 'xt90_hrn': 'XT90-S', 'antispark': 'switch', 'vesc': 'HD75'}


def _label(end):
    return _LABEL.get(_dev(end), _dev(end))


def _via(ws):
    """the connectors a run of wires passes through: ' and the XT30'"""
    mids = [_label(w['to']) for w in ws[:-1]]
    return ''.join(' and the %s' % m for m in mids)


def _apply_wiring(cl):
    if not cl:
        return
    by_to = lambda dev: [w for w in cl if _dev(w['to']) == dev]
    by_frm = lambda dev: [w for w in cl if _dev(w['frm']) == dev]
    ids = lambda ws: ', '.join('%s %s' % (w['id'], _mm(w['cut_mm'])) for w in ws)
    # the thin wire (line wirethin) and the receiver
    t = thin_need(cl); rx = t['rx']; wt = next(e for e in SUPPLIES if e['key'] == 'wirethin')
    blk = ' (the black runs on as %s)' % ', '.join('%s\'s -, %s' % (i, _mm(c)) for i, c in t['extra']) if t['extra'] else ''
    if t.get('through'):          # (integration, 11 Dec) the blacks cut as one piece past a fuse
        blk += ' (the black of %s is one piece each: %s)' % (' and of '.join('%s + %s' % k for k in t['through']), ', '.join(_mm(v) for v in t['through'].values()))
    wt['what'] = ('Thin leads and small heat shrink for the signal wires, as the wiring solve\'s cut list cuts them: %s'
                  '; the 2 x 22 AWG leads %s: %s of red and %s of black%s, of the 610 mm of each colour bought; and a heat-shrink kit, 2 to 12 mm (2:1), for every thin joint: '
                  '2 mm on the 26 AWG joints, 3 mm on the 22 AWG ones, 6 mm over a bundle of joints, 7 mm over the display fuse\'s Ø6 body') % (
        ('%s (HD75 COMM to the receiver, 4 x 26 AWG, cut %s: the receiver\'s own lead, extended with the ribbon if it is shorter)' % (rx['id'], _mm(rx['cut_mm']))) if rx else 'the 4 x 26 AWG ribbon',
        ids([w for w in cl if re.search(r'\b22 AWG', w['gauge'])]), _mm(t['red']), _mm(t['black']), blk)
    ARRIVAL['wirethin'] = ('the 26 AWG ribbon has four wires, 1 m; the 22 AWG wire is red and black, at least 600 mm of each (the cut list cuts %s of red and %s of black); the heat-shrink kit '
                           'has 2, 3, 6 and 7 mm pieces' % (_mm(t['red']), _mm(t['black']))) + (
        '. Measure the receiver\'s lead now (about 150 mm, a guess): if it is shorter than %s (%s\'s cut length in the cut list), %s is spliced: four 26 AWG wires, '
        'each joint in 2 mm heat shrink and one 6 mm piece over the four' % (_mm(rx['cut_mm']), rx['id'], rx['id']) if rx else '')
    if rx:
        OWNED['rx'] = (OWNED['rx'][0], 'about {rx_L:g} x {rx_W:g} x {rx_H:g} mm; measure its lead: %s needs %s from the HD75 (its cut length in the cut list); shorter: '
                                       'extend it with the 26 AWG ribbon (line wirethin)' % (rx['id'], _mm(rx['cut_mm'])))
    # the pack's own leads
    bat = by_frm('battery')
    if bat:
        main_, chg_ = [w for w in bat if w['frm'] != 'battery.chg'], [w for w in bat if w['frm'] == 'battery.chg']
        OWNED['battery'] = (OWNED['battery'][0], 'outside {bat_L:g} x {bat_W:g} x {bat_H:g} mm (the box is made for it); its main leads leave the front face at the top left. '
                            'Before any of its leads is cut, measure them: the two main leads at least %s (cut %s; about 150 mm, from a photo)%s. A lead shorter than its '
                            'cut length is not cut: the wiring is solved again for it' % (
                                ' and '.join(_mm(w['cut_mm']) for w in main_), ', '.join(w['id'] for w in main_),
                                '; the BMS charge pair, a separate pair, at least %s (%s is cut from it, then the 5 A fuse; a guess: 200 mm and 18 AWG)' % (
                                    _mm(max(w['cut_mm'] for w in chg_)), ', '.join(w['id'] for w in chg_)) if chg_ else ''))
    # the main fuse holder's own leads, and the switch's IN + lead where the holder's out lead does not reach it
    fm_in, fm_out = by_to('fuse_main'), by_frm('fuse_main')
    if fm_in and fm_out:
        w3, w4 = fm_in[0], fm_out[0]; more = w4['cut_mm'] - FUSE_LEAD_MM
        ARRIVAL['fuse'] = ('the holder\'s leads are 8 AWG (measure the outside, drawn Ø6.0) and 152 mm each (6 ±0.2 in): %s (cut %s) and %s (cut %s) are cut from them%s; the fuse sits fully home '
                           'in its socket; its splash cap and strap are whole: it stays on (the fuse goes in under it)' % (
                               w3['id'], _mm(w3['cut_mm']), w4['id'], _mm(w4['cut_mm']), (': %s is %s longer than its lead (see the switch\'s IN + lead)' % (w4['id'], _mm(more))) if more > 0 else ''))
        OWNED['switch'] = (OWNED['switch'][0], 'about {as_L:g} x {as_W:g} x {as_H:g} mm; its button plug on the lid (its only plug; drawn 8 x 6 x 4, an estimate): measure it: if it is bigger, '
                           'its room beside the main fuse\'s splash cap is checked again before wiring. Its IN + lead: %s' % (
                               ('%s is cut %s, longer than the main fuse holder\'s own 152 mm lead: the other %s come from the switch\'s IN + lead (about 80 mm, a guess: measure it)' % (
                                   w4['id'], _mm(w4['cut_mm']), _mm(more))) if more > 0 else
                               ('%s (cut %s) is the main fuse holder\'s own lead and reaches it: they are soldered at the switch' % (w4['id'], _mm(w4['cut_mm'])))))
    # the HD75's phase leads
    ph = [w for w in by_frm('vesc') if 'own lead' in w.get('spec', '')]
    if ph:
        # (integration, 11 Dec; the order lane's handoff on W8c) a phase lead keeps its factory ends (the HD75 at one, its 4 mm bullet at the other): it needs its route plus
        #   the cut list's 5 %, not the cut length, which adds 15 mm for two new ends. The check asked for 140 mm, more than the 125 mm the solve allows these leads (wiring9
        #   max_length_mm), so a lead that fits would have read as too short
        need = lambda w: int(_math.ceil(float(w["route_mm"]) * 1.05))
        OWNED['hd75'] = (OWNED['hd75'][0], 'about {vesc_L:g} x {vesc_W:g} x {vesc_H:g} mm; its COMM port (JST-PH) for the receiver lead; its three phase leads, with their 4 mm bullets '
                         '(the wiring takes them as about 125 mm; an earlier guess was 100): measure them before you cut. Each must reach its bullet as it is: %s at least (its route '
                         'plus 5 %%); a longer one is cut to its length in the cut list (%s) and its bullet soldered on again, a shorter one is used as it is. A lead shorter than its '
                         'route is not cut: the wiring is solved again for it' % (', '.join('%s %s' % (w['id'], _mm(need(w))) for w in ph), ids(ph)))
    # the 5 A charge fuse (D3) and the 50 A main fuse: how much lead the pack drives before each
    pre, post = charge_path(cl); main = main_path(cl)
    if pre:
        run = lambda ws: ', then '.join('%s (%s, cut %s) to the %s' % (w['id'], w['gauge'], _mm(w['cut_mm']), _label(w['to'])) for w in ws)
        PARTS['chargefuse']['what'] += ('. From the pack: %s; after the fuse %s. Between the pack and this fuse: %s of lead%s (before the 50 A main fuse: %s%s). A short after the fuse is '
                                        'limited to 5 A; %s %s the BMS\'s charge protection only' % (
                                            run(pre), run(post) if post else 'nothing', _mm(sum(w['cut_mm'] for w in pre)), _via(pre),
                                            _mm(sum(w['cut_mm'] for w in main)), _via(main), ' and '.join(w['id'] for w in pre), 'has' if len(pre) == 1 else 'have'))
    # the XT30 in the charge leads: which wire goes into each half (D3 may move the fuse to its pack side)
    into, outof = by_to('xt30'), by_frm('xt30')
    if into and outof and 'xt30' in PARTS:
        PARTS['xt30']['what'] = re.sub(r'the female \(XT30U-F\) on .*?(?=\. It flies)', 'the female (XT30U-F) on %s, the male (XT30U-M) on %s on to the %s' % (
            ', '.join('%s (%s)' % (w['id'], 'the pack\'s two charge leads' if w['frm'] == 'battery.chg' else 'from the %s' % _label(w['frm'])) for w in into),
            ', '.join(w['id'] for w in outof), _label(outof[0]['to'])), PARTS['xt30']['what'])
    # the display fuse (D2)
    tap = next((w for w in cl if w['frm'].startswith('antispark.T') and _dev(w['to']) == 'fuse_disp'), None)
    if tap:
        on = by_frm('fuse_disp')
        PARTS['fusedisp']['what'] = PARTS['fusedisp']['what'].replace('near its tap at the switch OUT', '%s along it from its tap at the switch OUT (%s to it, %s on to the display)' % (
            _mm(tap['route_mm']), tap['id'], ', '.join(w['id'] for w in on) or 'the display\'s pair'))


_apply_wiring(cut_list())
ARRIVAL.update({'hd75pad':'two yellow t-Global TG-A3500 sheets, 100 x 100: one 4.0 mm, one 0.5 mm (calipers), tacky on both sides under their liners', 'xt30': 'XT30U-F and XT30U-M marked on the housings (Amass), + moulded on each; the pair mates in one way only and needs a firm push; calipers: the mated pair about 20 long, 10.2 tall, 5.2 thick (the CAD draws 20.6 x 10.5 x 5.6)'})


if __name__ == '__main__':
    import cad8
    L_ = lines(cad8.build()); tot = sum(x['qty'] * x['price'] for x in L_); g = None
    for x in L_:
        if x['group'] != g: g = x['group']; print('\n== ' + g)
        print('%4d x %-92s %7.2f  %-6s %s' % (x['qty'], x['what'][:92], x['qty'] * x['price'], x['how'], x['shops'][0][0]))
    print('\n%d lines, %d pieces, about EUR %.0f' % (len(L_), sum(x['qty'] for x in L_), tot))
