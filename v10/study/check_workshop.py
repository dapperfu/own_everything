"""Run offline regression checks for workshop planning and G-code bounds."""

from pathlib import Path
import itertools
import json
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "work"))
import print_beds as B
import print_devices as D
import projects as P
import cad_history as CAD
import workshop as W
import bom_tasks


def block(x, y, z):
    return {
        "v": [[i * x, j * y, k * z] for k in (0, 1) for i, j in ((0, 0), (1, 0), (1, 1), (0, 1))],
        "f": [
            [0, 2, 1],
            [0, 3, 2],
            [4, 5, 6],
            [4, 6, 7],
            [0, 1, 5],
            [0, 5, 4],
            [1, 2, 6],
            [1, 6, 5],
            [2, 3, 7],
            [2, 7, 6],
            [3, 0, 4],
            [3, 4, 7],
        ],
        "volume": x * y * z,
    }


class WorkshopTest(unittest.TestCase):
    def test_release_before_workshop_catalog_existed(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.addCleanup(setattr, P, "ROOT", P.ROOT)
            P.ROOT = Path(tmp)
            P.initialize()
            keys = ("spool", "tray", "plate")
            parts = {k: dict(id=k, name=k, source=k, policy="fixed", features=[]) for k in keys}
            doc = dict(signature="archived", release="old-design", parts=parts)
            review = dict(design="different-design", pi={k: {"m": k} for k in keys},
                          made={k: dict(proc="CNC" if k == "plate" else "SLS",
                                        mat="PA12", qty=2) for k in keys})
            saved = dict(review=review, parts={"parts": [dict(id=k, kit="public" if k == "tray" else None)
                                                          for k in keys]})
            page = P.ROOT / "guides/releases/archived/page.html"
            page.parent.mkdir(parents=True)
            with P.database() as db:
                W.schema(db)
                rid = CAD.append(db, P.BOARD, 0, doc, "Test", "Saved release", list(keys),
                                 {k: block(10, 10, 2) for k in keys})
                db.execute("INSERT INTO cad_source VALUES(?,?)", (P.BOARD, "new-signature"))
                for design, expected in (("different-design", set()), ("old-design", {"spool", "tray"})):
                    review["design"] = design
                    page.write_text("<script>window.BOARD = " + json.dumps(saved) + ";</script>")
                    _, public = B.catalog(db, P.BOARD, rid, "public")
                    self.assertEqual(set(public), expected)
                self.assertEqual(public["tray"]["qty"], 2)
                self.assertEqual(public["tray"]["process"], "SLS")
                self.assertFalse(public["tray"]["fdm"])
                self.assertEqual(set(B.catalog(db, P.BOARD, rid, "mine")[1]), {"spool"})

    def test_publication_signature_pins_initial_plan(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.addCleanup(setattr, P, "ROOT", P.ROOT)
            P.ROOT = Path(tmp)
            P.initialize()
            with P.database() as db:
                W.schema(db)
                pid = P.create(db, "Same design name, different releases")
                doc = {"parts": {}, "release": "fixture", "signature": "first"}
                one = CAD.append(db, pid, 0, doc, "CAD exporter", "First release", [])
                doc["signature"] = "second"
                two = CAD.append(db, pid, one, doc, "CAD exporter", "Second release", [])
                CAD.append(db, pid, two, doc, "Designer", "Working edit", [])
                for signature, expected in (("first", one), ("second", two)):
                    release = {"design": "fixture", "signature": signature}
                    state, _, _ = W.prepare(db, pid, None, "mine", release=release)
                    self.assertEqual(state["revision"], expected)
                with self.assertRaises(LookupError):
                    W.prepare(db, pid, None, "mine", release={"design": "fixture", "signature": "other"})

    def test_design_print_setup_uses_component_coordinates(self):
        with tempfile.TemporaryDirectory() as tmp:
            original=P.ROOT
            self.addCleanup(setattr,P,'ROOT',original)
            P.ROOT=Path(tmp)
            P.initialize()
            with P.database() as db:
                W.schema(db)
                pid=P.create(db,'Rotated extrusion')
                spec=dict(material='PETG',process='FDM',print=dict(face='-Z',preset='Functional',reason='Stand on the end face for vertical bores.'))
                model=dict(name='Extrusion',features=[dict(id='blank',type='block',args=dict(width=22,depth=84,height=64))],tip=1,
                           placement=dict(origin=[120,6,40],rotation=[0,90,25]),manufacturing=spec)
                rid=CAD.commit(db,pid,dict(base=0,component='bar',message='Author print setup',definition=model),'Test')
                _,items=B.catalog(db,pid,rid,'mine')
                machine=dict(volume=[140,140,140],clearance=2,profiles={'PETG':'p'})
                rows,beds=B.plan(db,items,{},machine)
                self.assertEqual((rows[0]['preset'],rows[0]['localAxes'],rows[0]['face']),('Functional',True,'-Z'))
                placed=beds[0]['placed'][0]
                self.assertAlmostEqual(placed['h'],64,places=3)
                for v,real in zip(sorted([placed['w'],placed['d']]),[22,84]):self.assertAlmostEqual(v,real,places=3)
                blob=B.stl(db,items,beds[0])
                xyz=[f[3:12] for f in struct.iter_unpack('<12fH',blob[84:])]
                zs=[row[i] for row in xyz for i in (2,5,8)]
                self.assertAlmostEqual(max(zs)-min(zs),64,places=3)
                saved={'parts':{'bar':{'face':'+X','preset':'Standard'}}}
                manual,manual_beds=B.plan(db,items,saved,machine)
                self.assertEqual(manual[0]['preset'],'Standard')
                self.assertAlmostEqual(manual_beds[0]['placed'][0]['h'],22,places=3)

    def test_filament_colors_have_separate_single_material_beds(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.addCleanup(setattr,P,'ROOT',P.ROOT)
            P.ROOT=Path(tmp)
            P.initialize()
            with P.database() as db:
                W.schema(db)
                pid=P.create(db,'Two spool colors')
                rev=0
                for key,color in [('first','#Eee8DB'),('second','#414347'),('third','#414347')]:
                    part=dict(name=key,features=[dict(id='blank',type='block',args=dict(width=18,depth=16,height=6))],
                              tip=1,manufacturing=dict(material='PETG',process='FDM',color=color))
                    rev=W.CAD.commit(db,pid,dict(base=rev,component=key,message=key,definition=part),'Fixture')
                _,items=B.catalog(db,pid,rev,'mine')
                machine=dict(volume=[150,150,150],clearance=3,profiles={'PETG':''})
                rows,plans=B.plan(db,items,{},machine)
                self.assertEqual(len(plans),2)
                placements={b['filamentColor']:{p['id'] for p in b['placed']} for b in plans}
                self.assertEqual(placements,{'#eee8db':{'first'},'#414347':{'second','third'}})
                self.assertEqual({row['filamentColor'] for row in rows},set(placements))
                # Projects without a specified color retain the original one-bed plan and stamp inputs.
                for part in items.values():part.pop('filamentColor')
                _,plain=B.plan(db,items,{},machine)
                self.assertEqual(len(plain),1)
                self.assertNotIn('filamentColor',plain[0])

    def test_project_process_and_revision(self):
        with tempfile.TemporaryDirectory() as tmp:
            original = P.ROOT
            self.addCleanup(setattr, P, "ROOT", original)
            P.ROOT = Path(tmp)
            P.initialize()
            with P.database() as db:
                W.schema(db)
                pid = P.create(db, "Fixture")
                db.commit()
                self.assertFalse(W.workshop_state(db)["engine"]["enabled"])
                self.assertEqual(W.builder_context(db, pid)["sourcing"]["providers"], [])
                self.assertNotIn("printers",W.builder_context(db,pid))
                m = dict(
                    name="Bench",
                    driver="moonraker",
                    url="192.168.1.25:7125",
                    profiles={"PLA": "pla", "PETG": "petg"},
                    volume=[120, 120, 120],
                    origin="corner",
                    nozzle=0.4,
                    clearance=4,
                    key="private",
                    version=0,
                )
                W.setup(db, "machine", m)
                printer = W.machines(db)[0]
                self.assertNotIn("private", str(W.workshop_state(db)))
                doc = {"parts": {}, "working": True}
                meshes = {}
                for k, mat, size in [
                    ("panel", "PLA", (58, 58, 8)),
                    ("peg", "PETG", (8, 5, 12)),
                    ("shell", "ASA", (35, 25, 12)),
                    ("plate", "6061", (10, 10, 2)),
                ]:
                    doc["parts"][k] = dict(
                        id=k,
                        name=k,
                        policy="parametric",
                        manufacturing={
                            "material": mat,
                            "process": "FDM" if k != "plate" else "CNC",
                        },
                        features=[],
                        tip=0,
                        loads=[{"force": [0, 0, -12]}] if k == "peg" else [],
                    )
                    meshes[k] = block(*size)
                rid = CAD.append(db, pid, 0, doc, "Test", "Add components", list(meshes), meshes)
                db.commit()
                s, items, _ = W.prepare(db, pid, rid, "mine")
                W.change(
                    db,
                    pid,
                    "preferences",
                    dict(version=0, enabled=True, printer=printer["id"]),
                    s,
                    items,
                )
                s, items, _ = W.prepare(db, pid, rid, "mine")
                W.change(
                    db,
                    pid,
                    "part",
                    dict(
                        version=0,
                        part="panel",
                        choice=dict(
                            selected=True,
                            qty=5,
                            prototype=False,
                            material="",
                            face="-Z",
                            preset="Standard",
                        ),
                    ),
                    s,
                    items,
                )
                s, items, _ = W.prepare(db, pid, rid, "mine")
                empty, _, _ = W.prepare(db, pid, "0", "mine")
                self.assertEqual((empty["revision"], empty["rows"], empty["beds"]), (0, [], []))
                self.assertEqual(len(s["beds"]), 6)
                self.assertEqual({b["material"] for b in s["beds"]}, {"PLA", "PETG"})
                self.assertEqual(
                    next(r for r in s["rows"] if r["id"] == "peg")["preset"], "Functional"
                )
                self.assertTrue(
                    any(
                        x["key"] == "route-shell"
                        for x in bom_tasks.get(db, pid, rid, "mine")["items"]
                    )
                )
                self.assertEqual(W.builder_context(db, pid)["selected"], printer["id"])
                self.assertNotIn("private", str(W.builder_context(db, pid)))
                # (14 Dec) the agent's printingEnabled is 3D printing's switch in Manufacturing: off, the beds are no longer planned on the workshop
                # printer (its route tasks go) and printing is not one of the owner's processes; a printer's page opened switches it on again
                import manufacturers as M
                import project_rules
                self.assertTrue(W.builder_context(db, pid)["printingEnabled"])
                self.assertIn("fdm", project_rules.allowed(db, pid)["processes"])
                M.save_method(db, pid, dict(version=M.methods(db, pid)["version"], off="printing"))
                self.assertFalse(W.builder_context(db, pid)["printingEnabled"])
                self.assertFalse(W.config(db, "project/" + pid, {})[1]["enabled"])
                self.assertNotIn("fdm", project_rules.allowed(db, pid)["processes"])
                self.assertFalse(any(x["key"] == "route-shell" for x in bom_tasks.get(db, pid, rid, "mine")["items"]))
                s, items, _ = W.prepare(db, pid, rid, "mine")
                W.change(db, pid, "preferences", dict(version=s["version"], enabled=True, printer=printer["id"]), s, items)
                self.assertEqual(M.methods(db, pid)["off"], [])
                self.assertTrue(W.builder_context(db, pid)["printingEnabled"])
                self.assertTrue(any(x["key"] == "route-shell" for x in bom_tasks.get(db, pid, rid, "mine")["items"]))
                s, items, _ = W.prepare(db, pid, rid, "mine")
                data = B.stl(db, items, s["beds"][0])
                self.assertEqual(len(data), 84 + 50 * struct.unpack_from("<I", data, 80)[0])
                CAD.append(db, pid, rid, doc, "Test", "Revise", list(meshes), meshes)
                db.commit()
                current, _, _ = W.prepare(db, pid, None, "mine")
                old, _, _ = W.prepare(db, pid, rid, "mine")
                self.assertNotEqual(current["beds"][0]["stamp"], s["beds"][0]["stamp"])
                self.assertEqual(old["beds"][0]["stamp"], s["beds"][0]["stamp"])

    def test_a_printer_from_its_3mf_keeps_that_bed(self):
        # (14 Dec) a K2 SE was added from
        # its .3mf (220 x 215 x 245, the bed its Cura profile is made from); its first connection reported its axes' travel (234 x 228 x 253) and
        # overwrote the bed: every slice was refused. A printer with a slicer project prints on that project's bed, a record already overwritten too
        rec = dict(id="k2", name="K2SE", volume=[234.0, 228.0, 253.0], nozzle=0.4, found=dict(volume=[234.0, 228.0, 253.0]),
                   slicerProfile=dict(app="Creality Print", name="Creality K2 SE", volume=[220.0, 215.0, 245.0], nozzle=0.4))
        self.assertEqual(W.own_bed(dict(rec))["volume"], [220.0, 215.0, 245.0])
        self.assertEqual(W.own_bed(dict(rec, slicerProfile=None))["volume"], [234.0, 228.0, 253.0])          # (no slicer project: what it reported)
        with tempfile.TemporaryDirectory() as tmp:
            original = P.ROOT
            self.addCleanup(setattr, P, "ROOT", original)
            P.ROOT = Path(tmp)
            P.initialize()
            with P.database() as db:
                W.schema(db)
                W.save(db, "machine/k2", 0, {k: v for k, v in rec.items() if k != "id"})
                db.commit()
                p = W.find_machine(db, "k2")
                self.assertEqual((p["volume"], p["nozzle"]), ([220.0, 215.0, 245.0], 0.4))
                profile = dict(id="k2-pla", build_width=220.0, build_depth=215.0, build_height=245.0, nozzle_size=0.4)
                original_request = W.dev.request
                self.addCleanup(setattr, W.dev, "request", original_request)
                W.dev.request = lambda engine, path, *a, **k: profile
                self.assertEqual(W.dev.profile_check({}, dict(p, profiles={"PLA": "k2-pla"}), "PLA"), "k2-pla")          # (the slice goes ahead)

    def test_turn_and_scale_shape_the_footprint_and_the_mesh(self):
        # (14 Dec: a part turned and scaled) one shape for the planner and the bed's mesh: a 40 x 10 x 5 bar turned 90
        # degrees lies 10 x 40; turned 45, its footprint is its rotated box; scaled 2, it is twice as big in every direction
        verts = [(x, y, z) for z in (0, 5) for y in (0, 10) for x in (0, 40)]
        pts, size = W.beds.shape(verts, (40, 10, 5), "-Z")
        self.assertEqual([round(v, 6) for v in size], [40, 10, 5])
        pts, size = W.beds.shape(verts, (40, 10, 5), "-Z", 90)
        self.assertEqual([round(v, 6) for v in size], [10, 40, 5])
        pts, size = W.beds.shape(verts, (40, 10, 5), "-Z", 45)
        self.assertAlmostEqual(size[0], (40 + 10) / 2 ** .5, places=6)
        self.assertTrue(all(min(p[i] for p in pts) > -1e-9 for i in range(3)))          # (from its footprint's corner)
        pts, size = W.beds.shape(verts, (40, 10, 5), "-Z", 0, 2)
        self.assertEqual([round(v, 6) for v in size], [80, 20, 10])

    def test_a_moved_part_keeps_its_place(self):
        # (14 Dec: a part dragged around the build plate) a pin keeps the copy where it was put: (15 Dec) its middle on
        # the plate (a turn or a scale keeps it there), where it prints: a bed with a placed part is not centred (the slicer's centring moves
        # nothing: anchors), on the bed of its group it was put on; the others packed round it, never over it; a pin past the plate's edge is held
        # at the packer's edge; two pins over each other: one is packed round the other; a bed code packed alone is centred
        machine = dict(volume=[220, 215, 245], clearance=4)
        items = [dict(id="a", copy=1, size=[40, 30, 10], face="-Z", pin=(150, 150, 0)), dict(id="b", copy=1, size=[120, 100, 10], face="-Z"),
                 dict(id="c", copy=1, size=[60, 40, 10], face="-Z")]
        beds = W.beds.nest(items, machine)
        self.assertEqual(len(beds), 1)
        a = next(p for p in beds[0] if p["id"] == "a")
        self.assertEqual((a["x"] + a["w"] / 2, a["y"] + a["d"] / 2, a.get("pinned")), (150, 150, True))
        self.assertEqual(min(p["x"] for p in beds[0]), 4)          # (not centred: code's own parts from the plate's corner, as packed)
        alone = W.beds.nest(items[1:], machine)[0]
        self.assertAlmostEqual(min(p["x"] for p in alone) + max(p["x"] + p["w"] for p in alone), 220)          # (code's bed alone: centred)
        rect = lambda p: (p["x"], p["y"], p["x"] + p["w"] + 4, p["y"] + p["d"] + 4)
        for p in beds[0]:
            for q in beds[0]:
                if p is not q:
                    r, s = rect(p), rect(q)
                    self.assertTrue(r[2] <= s[0] + 1e-6 or s[2] <= r[0] + 1e-6 or r[3] <= s[1] + 1e-6 or s[3] <= r[1] + 1e-6, (p, q))
        beds = W.beds.nest([dict(items[0], pin=(500, -20, 0)), items[1]], machine)          # (past the edges: at them, the packer's 4 mm gap kept)
        a = next(p for b in beds for p in b if p["id"] == "a")
        self.assertEqual((a["x"], a["y"], a.get("pinned")), (220 - 44, 4, True))
        beds = W.beds.nest([dict(items[0], pin=(150, 150, 0)), dict(items[2], pin=(160, 150, 0))], machine)
        both = [p for b in beds for p in b if p["id"] in ("a", "c")]
        self.assertEqual(sum(bool(p.get("pinned")) for p in both), 1, both)
        # (15 Dec, the review: dragging copy 2 moved copy 1) each copy its own place, on the bed it was put on; a bed opened for it, left empty, closes up
        two = [dict(id="d", copy=1, size=[60, 40, 10], face="-Z", pin=(40, 40, 0)), dict(id="d", copy=2, size=[60, 40, 10], face="-Z", pin=(170, 160, 0))]
        beds = W.beds.nest(two, machine)
        self.assertEqual(sorted((p["copy"], p["x"] + 30, p["y"] + 20, p.get("pinned")) for b in beds for p in b), [(1, 40, 40, True), (2, 170, 160, True)])
        beds = W.beds.nest([dict(two[0], pin=(40, 40, 1))], machine)
        self.assertEqual((len(beds), beds[0][0].get("pinned")), (1, True))
        self.assertEqual(W.beds.copy_pins([10, 20], 2), {1: (10.0, 20.0, 0)})          # ([x, y]: the first copy's, on the first bed)
        self.assertEqual(W.beds.copy_pins([None, [10, 20, 1]], 2), {2: (10.0, 20.0, 1)})
        self.assertEqual(W.beds.copy_pins([None, [10, 20, 1]], 1), {})          # (fewer copies now: that one's place goes)

    def test_the_slicer_gets_corner_particles(self):
        # (15 Dec, tested on a slicer: a part printed where it was placed only with them) four particles at the plate's
        # bottom corners, thinner than half a first layer: the model the slicer receives spans the whole plate, so its centring moves nothing
        tris = W.beds.anchors(220, 215)
        pts = [v for t in tris for v in t]
        self.assertEqual(len(tris), 16)
        lo, hi = [min(p[i] for p in pts) for i in range(3)], [max(p[i] for p in pts) for i in range(3)]
        self.assertEqual([round(v, 6) for v in lo], [0.5, 0.5, 0])
        self.assertEqual([round(v, 6) for v in hi[:2]], [219.5, 214.5])
        self.assertAlmostEqual((lo[0] + hi[0]) / 2, 110)          # (centred on the plate: a shift of nothing)
        self.assertAlmostEqual((lo[1] + hi[1]) / 2, 107.5)
        self.assertLessEqual(hi[2], 0.05)          # (under half of any first layer: never cut, never printed)

    def test_a_tilt_about_x_and_y(self):
        # (15 Dec: a turn about X, Y or Z) a 10 x 20 x 30 block tilted 90° about X lies 10 x 30 x 20; about Y 30 x 20 x 10;
        # 45° about X: its depth and its height both (20 + 30) / sqrt 2; tilted, it rests on its lowest point on the plate
        verts = [(x, y, z) for x in (0, 10) for y in (0, 20) for z in (0, 30)]
        for tilt, want in (([90, 0], [10, 30, 20]), ([0, 90], [30, 20, 10]), ([45, 0], [10, 50 / 2 ** .5, 50 / 2 ** .5])):
            pts, size = W.beds.shape(verts, [10, 20, 30], "-Z", 0, 1, tilt)
            self.assertEqual([round(v, 6) for v in size], [round(v, 6) for v in want], tilt)
            self.assertAlmostEqual(min(p[2] for p in pts), 0)
        self.assertTrue(W.beds.owned({"tilt": [0, 5]}))

    def test_a_part_the_owner_set_gets_no_quarter_turn(self):
        # (15 Dec, the review: a Rotate or Scale drag let the packer turn the part a quarter, so it swung 90° beyond the step) a part the owner
        # turned, scaled or moved lies as it was set; one never touched may still be turned a quarter to fit
        machine = dict(volume=[220, 215, 245], clearance=4)
        free = W.beds.nest([dict(id="e", copy=1, size=[200, 30, 10], face="-Z")], machine)[0][0]
        fixed = W.beds.nest([dict(id="e", copy=1, size=[200, 30, 10], face="-Z", fixed=True)], machine)[0][0]
        self.assertEqual((free["rotate"], fixed["rotate"], fixed["w"], fixed["d"]), (True, False, 200, 30))
        self.assertTrue(W.beds.owned({"turn": 0}) and W.beds.owned({"scale": 1}) and W.beds.owned({"at": [[1, 2]]}))
        self.assertFalse(W.beds.owned({"face": "auto", "selected": True}) or W.beds.owned({"at": None}))
        # (15 Dec, the review: one turn for all copies swung the others) each copy keeps its own quarter, as it lay when the owner first set the
        # part: placed by code or pinned, a copy with its quarter lies turned (its footprint across, rotate for its mesh), one without lies as set
        both = [dict(id="e", copy=1, size=[200, 30, 10], face="-Z", fixed=True, quarter=False), dict(id="e", copy=2, size=[200, 30, 10], face="-Z", fixed=True, quarter=True)]
        lie = {p["copy"]: (p["w"], p["d"], p["rotate"]) for b in W.beds.nest(both, machine) for p in b}
        self.assertEqual(lie, {1: (200, 30, False), 2: (30, 200, True)})
        pinned = W.beds.nest([dict(both[1], pin=(100, 107, 0))], machine)[0][0]
        self.assertEqual((pinned["w"], pinned["d"], pinned["rotate"], pinned["pinned"]), (30, 200, True, True))

    def test_a_quarter_turn_lies_as_the_packers_rotation(self):
        # (15 Dec) a part the packer turned a quarter to fit (stl: x, y = size[1] - y, x), then moved, keeps its look with its own turn 90° more
        # (machine-page.js sends turnBy 90 with its pin, which is placed as it lies): both give the same points and footprint
        vertices, dims = [(0, 0, 0), (30, 0, 0), (30, 10, 0), (10, 10, 0), (10, 50, 5), (0, 50, 5)], [30, 50, 5]
        for turn in (0, 45, 270):
            base, size = W.beds.shape(vertices, dims, "-Z", turn)
            quarter, size2 = W.beds.shape(vertices, dims, "-Z", turn + 90)
            self.assertEqual([round(v, 6) for v in size2[:2]], [round(size[1], 6), round(size[0], 6)])
            for a, b in zip(((size[1] - y, x, z) for x, y, z in base), quarter):
                self.assertEqual([round(v, 6) for v in a], [round(v, 6) for v in b], turn)

    def test_auto_face_prefers_the_least_support(self):
        # (14 Dec: code finds each part's best way to print) a mushroom, a 10 mm stem under a 40 x 40 mm cap: stem down, the cap's
        # underside needs support; cap down, only the stem's end does, and the cap lies flat
        verts, faces = [], []

        def box(x0, y0, z0, x1, y1, z1):
            base = len(verts)
            for k in (z0, z1):
                for j in (y0, y1):
                    for i in (x0, x1):
                        verts.append((i, j, k))
            c = lambda i, j, k: base + i + 2 * j + 4 * k
            faces.extend([(c(0, 0, 0), c(0, 1, 0), c(1, 1, 0)), (c(0, 0, 0), c(1, 1, 0), c(1, 0, 0)), (c(0, 0, 1), c(1, 0, 1), c(1, 1, 1)),
                          (c(0, 0, 1), c(1, 1, 1), c(0, 1, 1)), (c(0, 0, 0), c(1, 0, 0), c(1, 0, 1)), (c(0, 0, 0), c(1, 0, 1), c(0, 0, 1)),
                          (c(0, 1, 0), c(0, 1, 1), c(1, 1, 1)), (c(0, 1, 0), c(1, 1, 1), c(1, 1, 0)), (c(0, 0, 0), c(0, 0, 1), c(0, 1, 1)),
                          (c(0, 0, 0), c(0, 1, 1), c(0, 1, 0)), (c(1, 0, 0), c(1, 1, 0), c(1, 1, 1)), (c(1, 0, 0), c(1, 1, 1), c(1, 0, 1))])
        box(15, 15, 0, 25, 25, 10)
        box(0, 0, 10, 40, 40, 15)
        self.assertEqual(W.beds.build_face((verts, faces, (40, 40, 15)), dict(volume=[220, 215, 245], clearance=4)), "+Z")
        verts.clear(); faces.clear(); box(0, 0, 0, 60, 30, 4)          # a plate: no support any way up; it lies on its large face
        self.assertEqual(W.beds.build_face((verts, faces, (60, 30, 4)), dict(volume=[220, 215, 245], clearance=4)), "-Z")

    def test_print_from_the_components(self):
        # (14 Dec: printing starts from the components, those selected) only the chosen components go on the beds; one its
        # printer cannot print as designed is a prototype in a loaded filament; the slicing settings change every bed's recipe and stay
        with tempfile.TemporaryDirectory() as tmp:
            original = P.ROOT
            self.addCleanup(setattr, P, "ROOT", original)
            P.ROOT = Path(tmp)
            P.initialize()
            with P.database() as db:
                W.schema(db)
                pid = P.create(db, "Print fixture")
                db.commit()
                W.setup(db, "machine", dict(name="Bench", driver="moonraker", url="192.168.1.25:7125", profiles={"PLA": "pla", "PETG": "petg"},
                                            volume=[120, 120, 120], origin="corner", nozzle=0.4, clearance=4, key="private", version=0))
                printer = W.machines(db)[0]
                doc = {"parts": {}, "working": True}
                meshes = {}
                for k, mat, process, size in [("panel", "PLA", "FDM", (58, 58, 8)), ("peg", "PETG", "FDM", (8, 5, 12)),
                                              ("shell", "ASA", "FDM", (35, 25, 12)), ("plate", "6061", "CNC", (10, 10, 2))]:
                    doc["parts"][k] = dict(id=k, name=k, policy="parametric", manufacturing={"material": mat, "process": process}, features=[], tip=0)
                    meshes[k] = block(*size)
                rid = CAD.append(db, pid, 0, doc, "Test", "Add components", list(meshes), meshes)
                db.commit()
                s, items, _ = W.prepare(db, pid, rid, "mine")
                with self.assertRaises(ValueError):
                    W.change(db, pid, "print", dict(components=["nothing"], version=s["version"], partVersion=s["partVersion"]), s, items)
                W.change(db, pid, "print", dict(components=["panel", "shell", "plate"], printer=printer["id"], version=s["version"],
                                                partVersion=s["partVersion"]), s, items)
                db.commit()
                s, items, _ = W.prepare(db, pid, rid, "mine")
                self.assertTrue(s["enabled"])
                self.assertEqual(s["printer"], printer["id"])
                row = {r["id"]: r for r in s["rows"]}
                self.assertTrue(row["panel"]["selected"] and not row["panel"]["prototype"] and not row["panel"]["reason"])
                self.assertTrue(row["shell"]["prototype"] and row["shell"]["material"] == "PLA" and not row["shell"]["reason"])          # (ASA not loaded)
                self.assertTrue(row["plate"]["prototype"] and row["plate"]["material"] == "PLA" and not row["plate"]["reason"])          # (milled by design)
                self.assertFalse(row["peg"]["selected"])
                on = sorted({p["id"] for b in s["beds"] for p in b["placed"]})
                self.assertEqual(on, ["panel", "plate", "shell"])
                for k in ("panel", "plate", "shell"):
                    self.assertEqual(row[k]["face"], "auto")          # (no design reason for a face: code finds it)
                with self.assertRaises(ValueError):
                    W.change(db, pid, "settings", dict(version=s["version"], settings={"layer_height": 9}), s, items)
                W.change(db, pid, "settings", dict(version=s["version"], settings={"infill_sparse_density": 15, "wall_line_count": 2}), s, items)
                db.commit()
                s, items, _ = W.prepare(db, pid, rid, "mine")
                self.assertEqual(s["settings"], {"infill_sparse_density": 15, "wall_line_count": 2})
                self.assertTrue(s["beds"] and all(b["recipe"]["infill_sparse_density"] == 15 and b["recipe"]["wall_line_count"] == 2 for b in s["beds"]))
                W.change(db, pid, "preferences", dict(version=s["version"], enabled=True, printer=printer["id"]), s, items)
                db.commit()
                s, items, _ = W.prepare(db, pid, rid, "mine")
                self.assertEqual(s["settings"]["infill_sparse_density"], 15)          # (a printer's page opened keeps them)
                # (14 Dec: the printer's self-calibration off by default, on only when chosen, as in the Clarvis API)
                bed = s["beds"][0]
                self.assertEqual(W.slice_fields(bed, "k2-pla", s["settings"])["run_bed_autocalibration"], "false")
                with self.assertRaises(ValueError):
                    W.change(db, pid, "settings", dict(version=s["version"], settings={"bed_calibration": "yes"}), s, items)
                W.change(db, pid, "settings", dict(version=s["version"], settings={"infill_sparse_density": 15, "bed_calibration": True}), s, items)
                db.commit()
                s, items, _ = W.prepare(db, pid, rid, "mine")
                self.assertTrue(s["settings"]["bed_calibration"] and all("bed_calibration" not in b["recipe"] for b in s["beds"]))
                self.assertEqual(W.slice_fields(s["beds"][0], "k2-pla", s["settings"])["run_bed_autocalibration"], "true")
                # (14 Dec) the agent's
                # printing tool does the page's own actions: names in the owner's words, a part turned and scaled, a print only when asked
                import asyncio
                import json as _json
                import project_chat as chat
                import project_queue as queue
                mid, _ = queue.enqueue(db, pid, "Lay the panel on its top on the bench, please.", "printing-tool-0001", "codex")
                db.commit()
                tools = {t.name: t for t in chat.project_tools(pid, mid, "codex")}
                call = lambda req: _json.loads(asyncio.run(tools["printing"].handler({"json": _json.dumps(req)}))["content"][0]["text"])
                out = call({"plan": {"components": ["Panel", "peg"], "printer": "the bench printer"}})
                self.assertEqual(sorted(c["name"] for c in out["components"] if c["onBed"]), ["panel", "peg"])
                out = call({"part": "panel", "face": "+Z", "turn": 90, "scale": 1.2})
                panel = next(c for c in out["components"] if c["id"] == "panel")
                self.assertEqual((panel["face"], panel["turn"], panel["scale"]), ("+Z", 90, 1.2))
                # (15 Dec, the review) the tool sends only what it changes: a place kept through a face change; null gives it back to code
                call({"part": "panel", "at": [40, 40]})
                out = call({"part": "panel", "face": "-Z"})
                panel = next(c for c in out["components"] if c["id"] == "panel")
                self.assertEqual((panel["face"], panel["turn"], panel["scale"], panel["at"]), ("-Z", 90, 1.2, [40, 40]))
                s, items, _ = W.prepare(db, pid, rid, "mine")
                q = next(p for b in s["beds"] for p in b["placed"] if p["id"] == "panel")
                self.assertTrue(q["pinned"] and abs(q["x"] + q["w"] / 2 - 40) < 1e-6 and abs(q["y"] + q["d"] / 2 - 40) < 1e-6, q)
                # Manufacturing's Print settings (Apply) send no turn, size or place: all kept
                r = next(x for x in s["rows"] if x["id"] == "panel")
                plain = dict(selected=True, prototype=False, qty=1, face="-Z", preset=r["preset"], material="")
                W.change(db, pid, "part", dict(version=s["partVersion"], part="panel", choice=plain), s, items)
                db.commit()
                s, items, _ = W.prepare(db, pid, rid, "mine")
                r = next(x for x in s["rows"] if x["id"] == "panel")
                self.assertEqual((r["turn"], r["scale"], r["at"], r["fixed"]), (90, 1.2, [40, 40], True))
                # a size that no longer fits the printer is refused, nothing changed; a place per copy, at most one for each copy
                with self.assertRaises(ValueError) as big:
                    W.change(db, pid, "part", dict(version=s["partVersion"], part="panel", choice=dict(plain, scale=3)), s, items)
                self.assertIn("no longer fits", str(big.exception))
                with self.assertRaises(ValueError):
                    W.change(db, pid, "part", dict(version=s["partVersion"], part="panel", choice=dict(plain, at=[[10, 10, 0], [50, 50, 0]])), s, items)
                out = call({"part": "panel", "turn": None, "scale": None, "at": None})
                panel = next(c for c in out["components"] if c["id"] == "panel")
                self.assertEqual((panel["turn"], panel["scale"], panel["at"]), (0, 1, None))
                # (15 Dec) the printer page's move: the moved copy only; every other copy on its bed kept exactly where it lies (read on the
                # server: the review, the page's rounded numbers were refused), also a part with no choice saved for this revision yet (as after a
                # design change: the review, 'Unknown part.'); each set part's copies keep their quarters as they lay; null gives one back to code;
                # a copy the part does not have is refused
                s, items, _ = W.prepare(db, pid, rid, "mine")
                r = next(x for x in s["rows"] if x["id"] == "peg")
                W.change(db, pid, "part", dict(version=s["partVersion"], part="peg", choice=dict(selected=True, prototype=r["prototype"], qty=3, face=r["face"],
                                                                                            preset=r["preset"], material=r["material"] if r["prototype"] else "")), s, items)
                db.commit()
                s, items, _ = W.prepare(db, pid, rid, "mine")
                bed = next(b for b in s["beds"] if any(p["id"] == "peg" for p in b["placed"]))
                where = {p["copy"]: [p["x"] + p["w"] / 2, p["y"] + p["d"] / 2] for p in bed["placed"] if p["id"] == "peg"}
                self.assertEqual(sorted(where), [1, 2, 3])
                W.change(db, pid, "place", dict(version=s["partVersion"], places=[dict(part="peg", copy=1, bed=bed["k"], at=[30, 90])]), s, items)
                db.commit()
                s, items, _ = W.prepare(db, pid, rid, "mine")
                after = {p["copy"]: [p["x"] + p["w"] / 2, p["y"] + p["d"] / 2] for b in s["beds"] for p in b["placed"] if p["id"] == "peg"}
                self.assertEqual([round(v, 6) for v in after[1]], [30, 90])
                for n in (2, 3):
                    self.assertEqual([round(v, 6) for v in after[n]], [round(v, 6) for v in where[n]], n)          # (nothing else moved)
                _, _, saved, part_ver, key = W.project_settings(db, pid, rid, "mine")
                self.assertEqual(len(saved["peg"]["quarters"]), 3)
                saved.pop("peg")          # (as after a design change: no choice saved for this revision)
                W.save(db, key, part_ver, saved)
                db.commit()
                s, items, _ = W.prepare(db, pid, rid, "mine")
                bed = next(b for b in s["beds"] if any(p["id"] == "peg" for p in b["placed"]))
                W.change(db, pid, "place", dict(version=s["partVersion"], places=[dict(part="peg", copy=1, bed=bed["k"], at=[40, 40])]), s, items)
                db.commit()
                s, items, _ = W.prepare(db, pid, rid, "mine")
                p1 = next(p for b in s["beds"] for p in b["placed"] if p["id"] == "peg")
                self.assertEqual([round(p1["x"] + p1["w"] / 2, 6), round(p1["y"] + p1["d"] / 2, 6)], [40, 40])
                with self.assertRaises(ValueError):
                    W.change(db, pid, "place", dict(version=s["partVersion"], places=[dict(part="panel", copy=2, bed=0, at=[60, 60])]), s, items)
                W.change(db, pid, "place", dict(version=s["partVersion"], places=[dict(part="panel", copy=1, bed=0, at=None)]), s, items)
                db.commit()
                s, items, _ = W.prepare(db, pid, rid, "mine")
                self.assertIsNone(next(x for x in s["rows"] if x["id"] == "panel")["at"])
                # (15 Dec) the slicer's model: the corner particles, at the printer's plate, before the parts
                model = W.beds.stl(db, items, s["beds"][0], plate=printer["volume"][:2])
                self.assertEqual(model[84:84 + 50 * 16], W.beds.stl(db, items, s["beds"][0], plate=printer["volume"][:2])[84:84 + 50 * 16])
                n_plain = int.from_bytes(W.beds.stl(db, items, s["beds"][0])[80:84], "little")
                self.assertEqual(int.from_bytes(model[80:84], "little"), n_plain + 16)
                # (15 Dec) tilted about X through the agent's tool: the 58 x 58 x 8 panel stands on its edge, as the owner set it (no quarter of
                # the packer's); a tilt out of range refused; null gives it back to code
                out = call({"part": "panel", "tilt": [90, 0]})
                self.assertEqual(next(c for c in out["components"] if c["id"] == "panel")["tilt"], [90, 0])
                s, items, _ = W.prepare(db, pid, rid, "mine")
                q = next(p for b in s["beds"] for p in b["placed"] if p["id"] == "panel")
                self.assertEqual((round(q["w"]), round(q["d"]), round(q["h"]), q["rotate"]), (58, 8, 58, False))
                with self.assertRaises(ValueError):
                    call({"part": "panel", "tilt": [400, 0]})
                out = call({"part": "panel", "tilt": None})
                self.assertIsNone(next(c for c in out["components"] if c["id"] == "panel")["tilt"])
                with self.assertRaises(ValueError):
                    call({"plan": {"components": ["no such part"], "printer": "bench"}})
                with self.assertRaises(ValueError) as refused:
                    call({"print": 1})          # (the owner did not ask to print in this message)
                self.assertIn("only when the owner asks to print", str(refused.exception))

    def test_nesting(self):
        printer = {"volume": [100, 100, 100], "clearance": 3}
        parts = [
            dict(id=str(n), copy=1, size=[w, d, 4], face="-Z")
            for n, (w, d) in enumerate([(62, 38), (33, 62), (55, 23), (24, 38)] * 3)
        ]
        beds = B.nest(parts, printer)
        self.assertEqual(sum(map(len, beds)), 12)
        for bed in beds:
            for a in bed:
                self.assertGreaterEqual(a["x"], 3 - 1e-8)
                self.assertLessEqual(a["x"] + a["w"], 97 + 1e-8)
                self.assertGreaterEqual(a["y"], 3 - 1e-8)
                self.assertLessEqual(a["y"] + a["d"], 97 + 1e-8)
            for a, b in itertools.combinations(bed, 2):
                self.assertTrue(
                    any(
                        t + u + 3 <= v + 1e-8
                        for t, u, v in [
                            (a["x"], a["w"], b["x"]),
                            (b["x"], b["w"], a["x"]),
                            (a["y"], a["d"], b["y"]),
                            (b["y"], b["d"], a["y"]),
                        ]
                    )
                )

    def test_first_connection_adds_the_makers_filaments(self):
        """(12 Dec) a printer's first connection adds the filaments its maker lists that the bed planner knows ('TPU 95A' is TPU), beside the
        owner's (the owner's profiles kept); a later connection leaves the owner's list as it was set"""
        self.assertEqual([B.material_named(m) for m in ("PLA", "TPU 95A", "PLA-CF", "PET", "petg")], ["PLA", "TPU", "PLA-CF", "", "PETG"])
        with tempfile.TemporaryDirectory() as tmp:
            self.addCleanup(setattr, P, "ROOT", P.ROOT)
            self.addCleanup(setattr, D, "probe", D.probe)
            P.ROOT = Path(tmp)
            P.initialize()
            D.probe = lambda url, key="", series_id="", timeout=4: dict(url="127.0.0.1:4408", state="ready", hostname="k2", firmware="v0",
                                                                         moonraker="v0", volume=[220.0, 215.0, 245.0], nozzle=0.4,
                                                                         maxNozzleC=300.0, maxBedC=100.0, model="K2 SE")
            form = dict(name="K2", driver="moonraker", url="127.0.0.1:4408", volume=[220, 220, 250], nozzle=0.4, clearance=5,
                        origin="corner", profiles={"PETG": "petg-profile"}, series="creality-k2", model="", version=0)
            with P.database() as db:
                W.schema(db)
                r = W.connect(db, form)["result"]
                self.assertTrue(r["ok"] and r["first"])
                p = W.find_machine(db, r["id"])
                self.assertEqual(p["profiles"], {"PETG": "petg-profile", "PLA": "", "TPU": "", "PLA-CF": ""})
                self.assertEqual((p["model"], p["volume"]), ("K2 SE", [220.0, 215.0, 245.0]))
                again = W.connect(db, dict(form, id=r["id"], version=p["version"], profiles={"PETG": "petg-profile"}))["result"]
                self.assertFalse(again["first"])
                self.assertEqual(W.find_machine(db, r["id"])["profiles"], {"PETG": "petg-profile"})

    def test_the_3mf_profile_stays_through_a_save_and_a_connect(self):
        """(13 Dec) a printer added with its
        name and .3mf (Settings > Workshop) is saved again with the series its .3mf names, then connected: the slicer profile it gave stays"""
        import io
        import zipfile
        with tempfile.TemporaryDirectory() as tmp:
            self.addCleanup(setattr, P, "ROOT", P.ROOT)
            self.addCleanup(setattr, D, "probe", D.probe)
            P.ROOT = Path(tmp)
            P.initialize()
            D.probe = lambda url, key="", series_id="", timeout=4: dict(url="127.0.0.1:4408", state="ready", hostname="k2", firmware="v0",
                                                                         moonraker="v0", volume=[220.0, 215.0, 245.0], nozzle=0.4,
                                                                         maxNozzleC=300.0, maxBedC=100.0, model="K2 SE")
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w") as z:
                z.writestr("Metadata/project_settings.config", json.dumps(dict(
                    printable_area=["0x0", "220x0", "220x215", "0x215"], printable_height="245", nozzle_diameter=["0.4"], layer_height="0.2",
                    filament_type=["PLA", "PETG"], print_settings_id="0.20mm Standard @Creality K2 SE 0.4 nozzle")))
                z.writestr("3D/3dmodel.model", '<model><metadata name="Application">CrealityPrint-6.0</metadata></model>')
            with P.database() as db:
                W.schema(db)
                W.setup(db, "machine", dict(name="K2", driver="moonraker", volume=[220, 220, 250], nozzle=0.4, clearance=5, origin="corner",
                                            profiles={"PLA": ""}, series="", model="", version=0))
                p = W.machines(db)[0]
                W.import_printer_profile(db, p["id"], p["version"], buf.getvalue())
                p = W.find_machine(db, p["id"])
                self.assertEqual((p["slicerProfile"]["app"], p["volume"]), ("Creality Print", [220.0, 215.0, 245.0]))
                kept = {k: p[k] for k in ("name", "driver", "volume", "nozzle", "clearance", "origin", "profiles", "model")}
                W.setup(db, "machine", dict(kept, id=p["id"], version=p["version"], url="", key=None, series="creality-k2"))
                p = W.find_machine(db, p["id"])
                self.assertEqual((p["series"], p["slicerProfile"]["app"]), ("creality-k2", "Creality Print"), "kept through a save")
                r = W.connect(db, dict(kept, id=p["id"], version=p["version"], url="127.0.0.1:4408", key=None, series="creality-k2"))["result"]
                self.assertTrue(r["ok"])
                self.assertEqual(W.find_machine(db, p["id"])["slicerProfile"]["name"], "0.20mm Standard @Creality K2 SE 0.4 nozzle", "kept through a Connect")

    def test_an_ip_typed_alone_is_tried_on_its_series_ports(self):
        """(14 Dec: a K2's IP typed alone got 'No answer ... HTTP 404': port 80 is its own web page) an IP without a port is tried
        on its series' ports in order (a K2: 4408, then 7125) and the one that answers is kept; none answering says so in one line"""
        with tempfile.TemporaryDirectory() as tmp:
            self.addCleanup(setattr, P, "ROOT", P.ROOT)
            self.addCleanup(setattr, D, "probe", D.probe)
            P.ROOT = Path(tmp)
            P.initialize()
            asked = []
            def probe(url, key="", series_id="", timeout=4):
                asked.append(url)
                if not url.endswith(":4408"):
                    raise ValueError("The device returned HTTP 404.")
                return dict(url=url, state="ready", hostname="k2", firmware="v0", moonraker="v0", volume=[220.0, 215.0, 245.0], nozzle=0.4,
                            maxNozzleC=300.0, maxBedC=100.0, model="K2 SE")
            D.probe = probe
            form = dict(name="K2", driver="moonraker", url="10.0.0.1", volume=[220, 215, 245], nozzle=0.4, clearance=5, origin="corner",
                        profiles={"PLA": ""}, series="creality-k2", model="", version=0)
            with P.database() as db:
                W.schema(db)
                r = W.connect(db, form)["result"]
                self.assertTrue(r["ok"], r)
                self.assertEqual(asked, ["http://10.0.0.1:4408"])
                self.assertTrue(W.find_machine(db, r["id"])["url"].endswith("10.0.0.1:4408"))
                D.probe = lambda *a, **k: (_ for _ in ()).throw(ValueError("no answer"))
                p = W.find_machine(db, r["id"])
                r2 = W.connect(db, dict(form, id=p["id"], version=p["version"], url="10.0.0.2"))["result"]
                self.assertEqual(r2["reason"], "No printer answered at 10.0.0.2 (ports 4408, 7125, 80).")

    def test_printer_status_for_the_printer_page(self):
        """(13 Dec: whether a printer is connected, green when it is) a printer read now: connected
        with what it does while it answers (a mock Moonraker printer), offline with the reason once it stops, waiting with no address; a scratch
        dashboard (BOARD_PRINTER_DISCOVERY) never reads one outside its networks. Its slicer profile says whether it prints supports."""
        import os
        import mock_moonraker
        with tempfile.TemporaryDirectory() as tmp:
            self.addCleanup(setattr, P, "ROOT", P.ROOT)
            P.ROOT = Path(tmp)
            P.initialize()
            server, state = mock_moonraker.serve(0)
            port = server.server_address[1]
            form = dict(name="Bench", driver="moonraker", url="127.0.0.1:%d" % port, volume=[220, 215, 245], nozzle=0.4, clearance=5,
                        origin="corner", profiles={"PLA": "x"}, version=0)
            old = os.environ.pop("BOARD_PRINTER_DISCOVERY", None)
            self.addCleanup(lambda: os.environ.__setitem__("BOARD_PRINTER_DISCOVERY", old) if old is not None else os.environ.pop("BOARD_PRINTER_DISCOVERY", None))
            with P.database() as db:
                W.schema(db)
                W.setup(db, "machine", form)
                mid = W.machines(db)[0]["id"]
                state.update(print="printing", file="oe-x.gcode", progress=0.42)
                self.assertEqual(W.status(db, mid), dict(id=mid, connected=True, state="printing", file="oe-x.gcode", progress=42, fraction=0.42,
                                                         printed=0.0, estimate=None, left=None, layer=None, layers=None))          # (nothing to tell the time by: none said)
                # (15 Dec: the print time on the printer) what a K2 reports: the time printed, its file's estimate in its
                # record of the print, the layers; the time left is the estimate less the time printed, leaning on the progress from a tenth on
                import time
                state.update(printed=1200.0, estimate=4254.0, layer=20, layers=305)
                s = W.status(db, mid)
                self.assertEqual((s["layer"], s["layers"], s["printed"], s["estimate"]), (20, 305, 1200.0, 4254.0))
                self.assertEqual(s["left"], round((4254 - 1200) * 0.6 + (1200 / 0.42 - 1200) * 0.4))
                self.assertAlmostEqual(s["endsAt"], time.time() + s["left"], delta=5)
                # a file this builder sent, on a printer that gives no estimate: its own file's ;TIME: (finish_gcode's header); paused: no end
                jid = "ab" * 12
                W.gfile(jid).write_bytes(b";FLAVOR:Marlin\n;TIME:3000\n;Filament used: 2.5m, 0.25m\n;Layer height: 0.2\n;Generated with Cura_SteamEngine 5.6.0\nG28\n")
                self.assertEqual(D.gcode_facts(W.gfile(jid)), dict(time=3000, filament=2.75))
                self.assertEqual(D.grams(9.07148, "PLA"), 27.1)          # (a K2 print of 15 Dec: 9.07 m of 1.75 mm PLA)
                self.assertEqual(D.grams(1, "PETG Basic") > D.grams(1, "PLA") > D.grams(1, "ABS"), True)
                state.update(file="oe-%s.gcode" % jid, progress=0.05, printed=600.0, estimate=None)
                self.assertEqual(W.status(db, mid)["left"], 2400)
                # the agent's printing tool says the same (project_chat): what prints now, a bed of this project; each sliced bed's own figures
                plan = dict(printer=mid, jobs=[dict(id=jid, state="sent", stamp="s2")], beds=[dict(stamp="s1"), dict(stamp="s2")])
                self.assertEqual(W.printing_now(db, plan), dict(state="printing", bed=2, progress="5 %", layer="20 of 305", left="40 min",
                                                                endsAt=time.strftime("%H:%M", time.localtime(time.time() + 2400))))
                self.assertIsNone(W.printing_now(db, dict(plan, jobs=[dict(id="cd" * 12, state="sent", stamp="s2")])), "another file: not this project's")
                self.assertEqual(W.job_words(dict(printTime=4254, grams=27.1, filament=9.071)), dict(printTime="1 h 11 min", filament="27.1 g, 9.07 m"))
                self.assertEqual(W.job_words(dict(state="slicing")), {})
                state.update(print="paused")
                self.assertEqual({k: W.status(db, mid).get(k) for k in ("left", "endsAt")}, dict(left=2400, endsAt=None))
                state.update(print="printing", file="oe-x.gcode", progress=0.42, printed=0.0, layer=0, layers=0)
                os.environ["BOARD_PRINTER_DISCOVERY"] = "127.0.0.1"
                self.assertTrue(W.status(db, mid)["connected"], "a scratch dashboard reads a printer on 127.0.0.1")
                self.assertTrue(D.may_read("127.0.0.1:7125") and not D.may_read("192.0.2.77:7125"))          # (a documentation address, RFC 5737: no home network in the published tree)
                os.environ["BOARD_PRINTER_DISCOVERY"] = "198.51.100.0/24"          # (a documentation network, RFC 5737, without the printer)
                s = W.status(db, mid)
                self.assertFalse(s["connected"])
                self.assertIn("this computer only", s["reason"])
                os.environ.pop("BOARD_PRINTER_DISCOVERY")
                server.shutdown(); server.server_close()
                s = W.status(db, mid)
                self.assertFalse(s["connected"])
                self.assertIn("Device unavailable", s["reason"])
                W.setup(db, "machine", dict(form, name="Waits", url=""))
                waits = next(p for p in W.machines(db) if p["name"] == "Waits")
                self.assertEqual(W.status(db, waits["id"])["connected"], False)
                self.assertIn("first connection", W.status(db, waits["id"])["reason"])
        import io, zipfile
        def threemf(settings):
            b = io.BytesIO()
            with zipfile.ZipFile(b, "w") as z:
                z.writestr("Metadata/project_settings.config", json.dumps(settings))
            return b.getvalue()
        self.assertTrue(W.read_3mf_profile(threemf(dict(layer_height="0.2", enable_support="1")))["supports"])
        self.assertFalse(W.read_3mf_profile(threemf(dict(layer_height="0.2", enable_support="0")))["supports"])
        self.assertNotIn("supports", W.read_3mf_profile(threemf(dict(layer_height="0.2"))), "not named: not said")

    def test_motion_and_local_settings(self):
        m = {"volume": [120, 120, 120], "origin": "corner"}
        header = b"G90\nM82\n;LAYER:0\nG0 X20 Y50 Z0.2\n"
        D.validate_gcode(header + b"G1 X40 E.5\n", m)
        with self.assertRaises(ValueError):
            D.validate_gcode(header + b"G1 X140 E2\n", m)
        with self.assertRaises(ValueError):
            D.validate_gcode(header + b"G1 X30\n", m)
        with self.assertRaises(ValueError):
            D.endpoint("https://example.com")
        self.assertEqual(D.endpoint("192.168.1.3:7125"), "http://192.168.1.3:7125")


if __name__ == "__main__":
    unittest.main()
