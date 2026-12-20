#!/usr/bin/env python3
"""check_printer_materials.py (16 Dec 2026) — a printer's materials and its slicer settings, generic for any printer with a Cura project:
each one's home, its actions, and the profile every slice is made from. Offline: a throwaway data folder, the fixture Cura project
(cura_fixture.py) and the mock slicer (mock_cura.py); no printer, no Docker.
  M1 an older printer record is read as this version keeps it, with nothing written: its .3mf's material from its .3mf, ready; the others from
     Cura's generic materials, to be checked; a derived type from its base's; a profile id the builder made goes, one set by hand stays (and
     is never to be checked); a save that echoes the filaments keeps all of it
  M2 the material actions: add from Cura's library (its values for this printer), the same type only when replacing, set (a main field, a
     value out of bounds refused in its own words, a rename that confirms nothing), back to its source's values, never the last one removed,
     the material prototypes print in; a type that needs a max flow waits for one; a type the planner does not know refused; a material file
     of another filament diameter refused
  M3 the printer's own settings: changed, refused with where they live when they live elsewhere, given back with null; Replace its .3mf keeps
     a material of the previous .3mf
  M4 a project's supports and bed adhesion: options of the printer's definition, null clears one
  M5 a bed slices from a profile made for it: one from-3mf with an oe- id, the material's values in it and no other material's, read back,
     the same plan again makes no second one; a value the slicer stored wrong refuses the slice with the setting's name and deletes it
  M6 stamps: an edit of one material changes only its beds' stamps; a Connect none; the bed's self-calibration all of them
  M7 validate_gcode against what was read back: start-line temperatures, the heating before the first layer, the change after it (a raft's
     layers counted as CuraEngine numbers them), braces left unexpanded, a heater over its limit, a flow over the max flow; the mock's own
     file passes
  M8 a profile set by hand slices as before: the recipe's seven fields with it
  M9 a job's weight from its own material's density and the printer's filament diameter
  M10 the builder's old profiles: one unused for 15 days is deleted from the slicer and forgotten, nothing else
  python3 v10/study/check_printer_materials.py      exit 0 when every case passes"""
import json
import os
from pathlib import Path
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "work"))
sys.path.insert(0, str(HERE))
OWN = None
if not os.environ.get("BOARD_WORK_DATA"):          # (run by hand: its own throwaway data folder; check_builder.py gives each check one)
    OWN = tempfile.mkdtemp(prefix="printer-materials-")
    os.environ.update(BOARD_WORK_DATA=str(Path(OWN) / "data"), BOARD_WORK_EVENTS=str(Path(OWN) / "events.jsonl"))
import print_devices as D  # noqa: E402

failed = []


def case(name):
    def run(fn):
        try:
            fn()
            print("PASS", name, flush=True)
        except Exception as exc:
            failed.append(name)
            print("FAIL", name, "·", type(exc).__name__, str(exc)[:900], flush=True)
        return fn
    return run


def refused(fn, *words):
    """fn raises a ValueError naming every word"""
    try:
        fn()
    except ValueError as exc:
        for w in words:
            assert w in str(exc), (w, str(exc))
        return str(exc)
    raise AssertionError("not refused: " + " / ".join(words))


# ---- M7 first: the G-code rules need no printer project

MACHINE = dict(volume=[220, 215, 245], origin="corner")


def gcode(start, layers, flavor="Marlin", feed=1800, e=1.0):
    """a CuraEngine-shaped file: its header, the start section, then each layer (raft layers numbered below 0, as CuraEngine does) with its
    own lines and a 20 mm square extruded at the given feed"""
    out = [";FLAVOR:" + flavor, ";TIME:50", ";Filament used: 0.1m", ";Layer height: 0.2", ";MINX:50.000", ";MINY:50.000", ";MINZ:0.200",
           ";MAXX:70.000", ";MAXY:70.000", ";MAXZ:1.000", "", ";Generated with Cura_SteamEngine 5.6.0"] + start + ["G90", "M83", ";LAYER_COUNT:%d" % len(layers)]
    for i, (number, extra) in enumerate(layers):
        z = 0.2 * (i + 1)
        out += [";LAYER:%d" % number] + extra + ["G0 X50 Y50 Z%.3f" % z, "G1 X70 Y50 E%g F%d" % (e, feed), "G1 X70 Y70 E%g" % e,
                                                 "G1 X50 Y70 E%g" % e, "G1 X50 Y50 E%g" % e, ";TIME_ELAPSED:%d" % (10 * (i + 1))]
    return ("\n".join(out) + "\n").encode()


EXPECT = dict(layer=0.2, startMacro="START_PRINT", startTemps=True, material=dict(type="PETG", name="Generic PETG", diameter=1.75),
              temps=dict(nozzle0=245, nozzle=240, bed0=75, bed=70),
              startLines=[dict(template="START_PRINT EXTRUDER_TEMP={material_print_temperature_layer_0} BED_TEMP={material_bed_temperature_layer_0}",
                               keys=["material_print_temperature_layer_0", "material_bed_temperature_layer_0"], values=[245, 75])])
GOOD_START = ["M140 S0", "M104 S0", "START_PRINT EXTRUDER_TEMP=245 BED_TEMP=75"]
GOOD_LAYERS = [(0, []), (1, ["M104 S240", "M140 S70"]), (2, []), (3, [])]


@case("M7 validate_gcode checks what the slicer stored: the start line's temperatures, the change after the first layer, braces, limits, flow")
def m7():
    D.validate_gcode(gcode(GOOD_START, GOOD_LAYERS), MACHINE, EXPECT)
    refused(lambda: D.validate_gcode(gcode(["START_PRINT EXTRUDER_TEMP=200 BED_TEMP=75"], GOOD_LAYERS), MACHINE, EXPECT),
            "heats the nozzle to 200 °C (EXTRUDER_TEMP)", "PETG on this printer is set to 245 °C")
    refused(lambda: D.validate_gcode(gcode(["START_PRINT EXTRUDER=245"], GOOD_LAYERS), MACHINE, EXPECT), "The start line START_PRINT … is not in the file")
    refused(lambda: D.validate_gcode(gcode(GOOD_START, [(0, []), (1, ["M140 S70"]), (2, []), (3, [])]), MACHINE, EXPECT),
            "never sets the nozzle to 240 °C after the first layer")
    refused(lambda: D.validate_gcode(gcode(GOOD_START, [(0, []), (1, ["M104 S240"]), (2, []), (3, [])]), MACHINE, EXPECT),
            "never sets the bed to 70 °C after the first layer")
    # a short layer may print cooler, down to cool_min_temperature (CuraEngine blends it): accepted within that range only
    cool = dict(EXPECT, temps=dict(EXPECT["temps"], coolMin=230))
    D.validate_gcode(gcode(GOOD_START, [(0, []), (1, ["M104 S236", "M140 S70"]), (2, []), (3, [])]), MACHINE, cool)
    refused(lambda: D.validate_gcode(gcode(GOOD_START, [(0, []), (1, ["M104 S225", "M140 S70"]), (2, []), (3, [])]), MACHINE, cool), "never sets the nozzle")
    # a raft: CuraEngine numbers its layers below 0; its base is the first layer, the switch comes at the next one, whatever its number
    raft = [(-2, []), (-1, ["M104 S240", "M140 S70"]), (0, []), (1, [])]
    D.validate_gcode(gcode(GOOD_START, raft), MACHINE, EXPECT)
    # a start G-code that takes no temperatures: CuraEngine's own heating before the first layer must be the material's first-layer one
    plain = dict(EXPECT, startTemps=False, startMacro="", startLines=[])
    D.validate_gcode(gcode(["M190 S75", "M109 S245", "G28"], GOOD_LAYERS), MACHINE, plain)
    refused(lambda: D.validate_gcode(gcode(["M190 S75", "M109 S245", "G28", "M109 S215"], GOOD_LAYERS), MACHINE, plain),
            "heats the nozzle to 215 °C before the first layer", "245 °C")
    refused(lambda: D.validate_gcode(gcode(["G28"], GOOD_LAYERS), MACHINE, plain), "does not heat the nozzle before the first layer")
    # a brace left unexpanded: Cura's syntax reaching the printer; RepRap firmware evaluates its own
    braces = GOOD_START + ["G1 Y{machine_depth - 5}"]
    refused(lambda: D.validate_gcode(gcode(braces, GOOD_LAYERS), MACHINE, EXPECT), "still has {…}", "line 16")
    D.validate_gcode(gcode(braces, GOOD_LAYERS, flavor="RepRap"), MACHINE, EXPECT)
    refused(lambda: D.validate_gcode(gcode(GOOD_START + ["M104 S{material_print_temperature}"], GOOD_LAYERS, flavor="RepRap"), MACHINE, EXPECT),
            "still has {…}", "line 16")          # (a plain setting name is Cura's own, on any firmware)
    refused(lambda: D.validate_gcode(gcode(GOOD_START + ["; {not code} in a comment", "M117 {x}"], GOOD_LAYERS), MACHINE, {}), "still has {…}")
    D.validate_gcode(gcode(GOOD_START + ["; {not code} in a comment"], GOOD_LAYERS), MACHINE, {})
    # a heater over the printer's limit: its maker's maximum, else what its Klipper reports less 10
    k2 = dict(MACHINE, series="creality-k2", model="K2 SE")
    assert D.limits(k2) == dict(nozzle=300.0, bed=100.0), D.limits(k2)
    assert D.limits(dict(MACHINE, found=dict(maxNozzleC=320.0, maxBedC=120.0))) == dict(nozzle=310.0, bed=110.0)
    assert D.limits(MACHINE) == dict(nozzle=None, bed=None)
    hot = dict(EXPECT, temps=dict(nozzle0=310, nozzle=310, bed0=75, bed=70), startLines=[dict(EXPECT["startLines"][0], values=[310, 75])])
    refused(lambda: D.validate_gcode(gcode(["START_PRINT EXTRUDER_TEMP=310 BED_TEMP=75"], [(0, []), (1, ["M140 S70"]), (2, []), (3, [])]), k2, hot),
            "heats the nozzle to 310 °C", "takes up to 300 °C")
    D.validate_gcode(gcode(["START_PRINT EXTRUDER_TEMP=310 BED_TEMP=75"], [(0, []), (1, ["M140 S70"]), (2, []), (3, [])]), MACHINE, hot)
    # the flow: E 1 mm over a 20 mm side at 1800 mm/min is 1.5 mm/s of 1.75 mm filament, 3.6 mm³/s
    flow = dict(EXPECT, maxFlow=3.6)
    D.validate_gcode(gcode(GOOD_START, GOOD_LAYERS), MACHINE, flow)
    msg = refused(lambda: D.validate_gcode(gcode(GOOD_START, GOOD_LAYERS, feed=2400), MACHINE, flow), "It extrudes PETG at 4.8 mm³/s", "its max flow is 3.6")
    assert "(line " in msg, msg
    # the start code's own purge, before the first layer, is not the print: never measured
    D.validate_gcode(gcode(GOOD_START + ["G1 X5 Y5 F6000", "G1 X100 Y5 E40 F6000"], GOOD_LAYERS), MACHINE, flow)
    # a file a hand-set profile made has no temperatures to check: only braces and limits apply (the fixtures of check_gcode_ready stay valid)
    D.validate_gcode(gcode(["M190 S60", "M109 S210", "START_PRINT"], GOOD_LAYERS), MACHINE, dict(layer=0.2, startMacro="START_PRINT"))


@case("M9 a job's weight comes from its own material's density and the printer's filament diameter")
def m9():
    assert D.grams(1, "PLA") == 3.0, D.grams(1, "PLA")          # (1 m of 1.75 mm PLA at 1.24 g/cm³: 2.98 g)
    assert D.grams(1, "PETG", 2.85, 1.27) == round(1000 * 3.141592653589793 * 1.425 ** 2 / 1000 * 1.27, 1)
    assert D.grams(1, "PP", 1.75, 0.9) < D.grams(1, "PLA")          # (its own density, not PLA's)
    import workshop as W
    import projects as P
    P.initialize()
    jid = "c" * 24
    W.gfile(jid).write_bytes(b";FLAVOR:Marlin\n;TIME:600\n;Filament used: 2m\n;Generated with Cura_SteamEngine 5.6.0\n")
    W.keep_expected(jid, dict(layer=0.2, material=dict(type="PETG", name="Generic PETG", density=1.27, diameter=2.85)))
    got = W.job_facts(dict(id=jid, state="ready", stamp="s"), [dict(stamp="s", material="PLA")])
    assert got["grams"] == D.grams(2, "PETG", 2.85, 1.27), got


class Slicer:
    """a stand-in for the slicer's profile routes, for the GC: what was deleted, and a 404 for one already gone"""
    def __init__(self, gone=()):
        self.deleted, self.gone = [], set(gone)

    def __call__(self, engine, path, method="GET", *a, **k):
        if method == "DELETE":
            pid = path.rsplit("/", 1)[1]
            if pid in self.gone:
                raise D.DeviceResponseError(404)
            self.deleted.append(pid)
            return {}
        raise AssertionError("unexpected " + method + " " + path)


@case("M10 the builder's old profiles: one unused for 15 days is deleted from the slicer and forgotten, nothing else")
def m10():
    import workshop as W
    import projects as P
    P.initialize()
    now = time.time()
    with P.database() as db:
        W.schema(db)
        rows = [("oe-" + "a" * 24, now - 15 * 86400), ("oe-" + "b" * 24, now - 13 * 86400), ("hand-set-profile", now - 30 * 86400),
                ("oe-" + "c" * 24, now - 20 * 86400)]
        for pid, used in rows:
            db.execute("INSERT OR REPLACE INTO workshop_profile VALUES(?,?,?,?,?,?,?,?)", (pid, "p", "{}", "{}", "{}", "http://127.0.0.1:1", used, used))
        db.commit()
        real = W.dev.request
        try:
            W.dev.request = fake = Slicer(gone={"oe-" + "c" * 24})
            W._GC["at"] = 0.0
            W.gc_profiles(db, dict(url="http://127.0.0.1:1"), now)
            W.gc_profiles(db, dict(url="http://127.0.0.1:1"), now + 60)          # (at most once every 10 minutes)
        finally:
            W.dev.request = real
        left = {r[0] for r in db.execute("SELECT id FROM workshop_profile")}
    assert fake.deleted == ["oe-" + "a" * 24], fake.deleted
    assert left == {"oe-" + "b" * 24, "hand-set-profile"}, left          # (one already gone from the slicer is forgotten too)


# ---- the cases with a printer: the fixture Cura project, varied in memory where a case needs another one


def fixture():
    """the checks' small Cura project (cura_fixture.py: a PLA material at 200 / 60 °C, a two-placeholder START_PRINT)"""
    import subprocess
    out = Path(os.environ["BOARD_WORK_DATA"]).parent / "fixture.3mf"
    if not out.is_file():
        made = subprocess.run([sys.executable, str(HERE / "cura_fixture.py"), str(out)], capture_output=True, text=True)
        if made.returncode or not out.is_file():
            raise RuntimeError("cura_fixture.py did not write its Cura project: " + made.stderr[-600:])
    return out.read_bytes()


def variant(data, quality=None, material=None, metadata=None):
    """the fixture with its first extruder's quality setting these values (quality), its material file replaced (material: the XML), or its
    printer definition's metadata changed (metadata)"""
    import configparser
    import io
    import zipfile
    src = zipfile.ZipFile(io.BytesIO(data))
    names = src.namelist()

    def ini(n):
        c = configparser.RawConfigParser(strict=False)
        c.optionxform = str
        c.read_string(src.read(n).decode("utf-8", "replace"))
        return c
    ext = next(n for n in sorted(names) if n.endswith(".extruder.cfg"))
    slots = dict(ini(ext).items("containers"))
    files = {n: src.read(n) for n in names}
    if quality:
        qid = slots.get("3", "")
        name = "Cura/%s.inst.cfg" % qid
        if name not in files:          # (an empty quality: one of its own in its slot)
            qid, name = "check_quality", "Cura/check_quality.inst.cfg"
            c = ini(ext)
            c.set("containers", "3", qid)
            buf = io.StringIO()
            c.write(buf)
            files[ext] = buf.getvalue().encode()
            files[name] = b"[general]\nversion = 4\nname = Check\ndefinition = fdmprinter\n\n[metadata]\ntype = quality\nquality_type = normal\n\n[values]\n"
        text = files[name].decode()
        files[name] = (text.rstrip("\n") + "\n" + "".join("%s = %s\n" % kv for kv in quality.items())).encode()
    if material is not None:
        old = next(n for n in names if n.endswith(".xml.fdm_material"))
        files[old] = material
    if metadata:
        for n in names:
            if n.endswith(".def.json"):
                d = json.loads(files[n])
                if (d.get("metadata") or {}).get("type") == "machine":
                    d["metadata"].update(metadata)
                    files[n] = json.dumps(d).encode()
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for n in names:
            z.writestr(n, files[n])
        for n in files:
            if n not in names:
                z.writestr(n, files[n])
    return out.getvalue()


def xml(material, diameter, temp, bed, brand="Check"):
    """a small Cura material file of one material at one filament diameter"""
    return ('<?xml version="1.0" encoding="UTF-8"?><fdmmaterial xmlns="http://www.ultimaker.com/material" xmlns:cura="http://www.ultimaker.com/cura" '
            'version="1.3"><metadata><name><brand>%s</brand><material>%s</material><color>Generic</color></name>'
            '<GUID>00000000-0000-4000-8000-000000000001</GUID><version>1</version></metadata><properties><density>1.27</density>'
            '<diameter>%s</diameter></properties><settings><setting key="print temperature">%s</setting>'
            '<setting key="heated bed temperature">%s</setting></settings></fdmmaterial>' % (brand, material, diameter, temp, bed)).encode()


def block(x, y, z):          # (a box, as check_workshop's components)
    return {"v": [[i * x, j * y, k * z] for k in (0, 1) for i, j in ((0, 0), (1, 0), (1, 1), (0, 1))],
            "f": [[0, 2, 1], [0, 3, 2], [4, 5, 6], [4, 6, 7], [0, 1, 5], [0, 5, 4], [1, 2, 6], [1, 6, 5], [2, 3, 7], [2, 7, 6], [3, 0, 4], [3, 4, 7]],
            "volume": x * y * z}


S = {}          # (what the cases share: the printer, the project, the mock slicer)


def shop():
    """the workshop of these cases: a printer of a series whose maker publishes its heater limits (manufacturing/printers.json: 300 / 100 °C),
    added with the fixture's Cura project, the slicer pointed at the mock"""
    import projects as P
    import workshop as W
    import mock_cura
    if S:
        return S
    P.initialize()
    with P.database() as db:
        W.schema(db)
        W.setup(db, "machine", dict(name="Bench", driver="moonraker", volume=[220, 215, 245], nozzle=0.4, clearance=5, origin="corner",
                                    series="creality-k2", model="K2 SE", version=0))
        p = W.machines(db)[0]
        W.import_printer_profile(db, p["id"], p["version"], fixture())
        server, jobs = mock_cura.serve(0)
        W.setup(db, "engine", dict(enabled=True, url="127.0.0.1:%d" % server.server_address[1], key="", version=0))
        db.commit()
        S.update(id=p["id"], server=server, jobs=jobs, mock=server.mock)
    return S


def printer(db):
    import workshop as W
    return W.find_machine(db, shop()["id"])


def act(db, **d):
    """one material action on the printer, as Settings sends it; its result"""
    import workshop as W
    p = printer(db)
    out = W.setup(db, "material", dict(d, id=p["id"], version=p["version"]))
    db.commit()
    return out["result"]


def row(db, t):
    import workshop as W
    card = next(x for x in W.workshop_state(db)["printers"] if x["id"] == shop()["id"])
    return next((r for r in card["materialRows"] if r["type"] == t), None), card


def main_value(r, label):
    return next(f for f in r["main"] if f["label"] == label)


@case("M1 an older record is read as this version keeps it, nothing written: its .3mf's own, Cura's generic ones to check, a derived type")
def m1():
    import projects as P
    import workshop as W
    P.initialize()
    mid = "0123456789abcdef"
    W.printer_file(mid).parent.mkdir(parents=True, exist_ok=True)
    W.printer_file(mid).write_bytes(fixture())
    old = dict(kind="fdm", name="Old", driver="moonraker", url="", volume=[220.0, 215.0, 245.0], nozzle=0.4, clearance=5, origin="corner", key="",
               series="", model="", profiles={"PLA": "workshop-01234567-abcdef0123", "PETG": "", "TPU": "", "PLA-CF": "", "ABS": "my-own-abs"},
               slicerProfile=dict(app="Cura", name="Fixture", volume=[220.0, 215.0, 245.0], nozzle=0.4, engineProfile="workshop-01234567-abcdef0123"))
    with P.database() as db:
        W.schema(db)
        W.save(db, "machine/" + mid, 0, old)
        raw = db.execute("SELECT version,data FROM workshop_config WHERE id=?", ("machine/" + mid,)).fetchone()
        p, again = W.find_machine(db, mid), W.find_machine(db, mid)
        assert p == again, "the same every time"
        assert db.execute("SELECT version,data FROM workshop_config WHERE id=?", ("machine/" + mid,)).fetchone() == raw, "nothing written on read"
        m = {x["type"]: x for x in p["materials"]}
        assert [x["type"] for x in p["materials"]] == ["PLA", "PETG", "TPU", "PLA-CF", "ABS"], p["materials"]
        assert m["PLA"]["source"]["kind"] == "project" and not m["PLA"]["check"] and not m["PLA"]["profile"], m["PLA"]
        assert m["PETG"]["source"]["kind"] == "library" and m["PETG"]["check"] and m["TPU"]["check"], (m["PETG"], m["TPU"])
        assert m["PLA-CF"]["source"]["type"] == "PLA" and "Generic PLA" in m["PLA-CF"]["check"], m["PLA-CF"]
        assert m["ABS"]["profile"] == "my-own-abs" and not m["ABS"]["check"], m["ABS"]          # (set by hand: never the builder's to check)
        assert p["profiles"] == {"PLA": "", "PETG": "", "TPU": "", "PLA-CF": "", "ABS": "my-own-abs"}, p["profiles"]
        sp = p["slicerProfile"]
        assert sp.get("sha256") and sp.get("definition") and sp.get("diameter") and "variant" in sp, sp
        assert all("values" in x and "material_diameter" not in x["values"] for x in p["materials"])
        # a save that echoes the filaments as the page once sent them keeps every material as read (the .3mf's own still from its .3mf)
        W.setup(db, "machine", dict({k: old[k] for k in ("name", "driver", "volume", "nozzle", "clearance", "origin", "series", "model")},
                                    id=mid, version=p["version"], url="", key=None, profiles=p["profiles"]))
        saved = json.loads(db.execute("SELECT data FROM workshop_config WHERE id=?", ("machine/" + mid,)).fetchone()[0])
        assert "profiles" not in saved and [x["source"]["kind"] for x in saved["materials"]][:2] == ["project", "library"], saved["materials"]
        assert W.find_machine(db, mid)["materials"] == p["materials"]
        db.execute("DELETE FROM workshop_config WHERE id=?", ("machine/" + mid,))
        db.commit()
        W.printer_file(mid).unlink()


@case("M2 material actions: add from Cura's library, replace only when asked, set and its bounds, back to the source, prototypes, the checks")
def m2():
    import projects as P
    import workshop as W
    shop()
    with P.database() as db:
        p = printer(db)
        assert [x["type"] for x in p["materials"]] == ["PLA"] and not p["materials"][0]["check"], p["materials"]
        r, card = row(db, "PLA")
        assert card["cura"] and card["limits"] == dict(nozzle=300.0, bed=100.0) and r["sourceLabel"] == "From its .3mf", (card, r)
        assert (main_value(r, "Nozzle")["value"], main_value(r, "Bed")["value"]) == (200, 60), r["main"]
        petg = next(x for x in card["addable"] if x["type"] == "PETG" and "_" in x["value"])
        res = act(db, op="add", **{"from": petg["value"]})
        r, card = row(db, "PETG")
        assert r and r["sourceLabel"].startswith("From Cura's Generic PETG") and not r["check"] and not r["why"], r
        nozzle, bed = main_value(r, "Nozzle")["value"], main_value(r, "Bed")["value"]
        assert (nozzle, bed) == (215, 70), (nozzle, bed)          # (Cura's generic PETG, 1.75 mm)
        try:
            act(db, op="add", **{"from": petg["value"]})
        except P.Conflict as exc:
            assert "replaces Generic PETG" in str(exc), exc
        else:
            raise AssertionError("a second PETG was added without replacing the first")
        first = printer(db)["materials"]
        act(db, op="add", replace=True, **{"from": petg["value"]})
        assert [(x["id"], x["type"]) for x in printer(db)["materials"]] == [(x["id"], x["type"]) for x in first], "replaced in its place"
        res = act(db, op="set", material=res["material"], changes=dict(default_material_print_temperature=240))
        r, _ = row(db, "PETG")
        assert main_value(r, "Nozzle")["value"] == 240 and main_value(r, "Nozzle")["own"], r["main"]
        refused(lambda: act(db, op="set", material=r["id"], changes=dict(default_material_print_temperature=400)), "Nozzle: up to 300 °C on this printer")
        refused(lambda: act(db, op="set", material=r["id"], changes=dict(layer_height=0.3)), "Per project, on the printer's page")
        refused(lambda: act(db, op="set", material=r["id"], changes=dict(material_max_flowrate=500)), "Max flow: from 0.5 to 100")
        out = act(db, op="set", material=r["id"], changes=dict(default_material_print_temperature=140))
        assert out["warnings"] and "150" in out["warnings"][0]["text"], out          # (saved, with what to know)
        act(db, op="reset", material=r["id"])
        r, _ = row(db, "PETG")
        assert main_value(r, "Nozzle")["value"] == 215 and not main_value(r, "Nozzle")["own"], r["main"]
        act(db, op="set", material=r["id"], changes=dict(default_material_print_temperature=240))
        # a derived type: its base's values, to be checked; a rename confirms nothing, a main field's edit or Use these values does
        res = act(db, op="add", type="PLA-CF")
        r, _ = row(db, "PLA-CF")
        assert r["derivedFrom"] == "Generic PLA" and r["check"] and "Check PLA-CF's temperatures" in r["why"], r
        act(db, op="set", material=r["id"], name="My CF")
        r, _ = row(db, "PLA-CF")
        assert r["check"] and r["name"] == "My CF", r
        act(db, op="set", material=r["id"], checked=True)
        r, _ = row(db, "PLA-CF")
        assert not r["check"] and not r["why"], r
        # a type that needs a max flow waits for one, or for an explicit no limit (Use these values)
        act(db, op="add", type="TPU")
        r, _ = row(db, "TPU")
        assert r["check"] == "Set its Max flow" and "Set TPU's Max flow" in r["why"] and r.get("peakFlow"), r
        act(db, op="set", material=r["id"], changes=dict(default_material_print_temperature=225))
        assert row(db, "TPU")[0]["check"] == "Set its Max flow"
        act(db, op="set", material=r["id"], changes=dict(material_max_flowrate=3.6))
        r, _ = row(db, "TPU")
        assert not r["check"] and main_value(r, "Max flow")["value"] == 3.6, r
        refused(lambda: act(db, op="add", type="PEKK"), "Its type (PEKK) is not one the bed planner knows")
        # Prototypes print in: the first material
        act(db, op="prototypes", material=row(db, "PETG")[0]["id"])
        assert printer(db)["materials"][0]["type"] == "PETG" and row(db, "PETG")[0]["first"]
        act(db, op="prototypes", material=row(db, "PLA")[0]["id"])
        # a material file: of another filament diameter refused; of a type there already only when replacing
        p = printer(db)
        refused(lambda: W.import_material(db, p["id"], p["version"], xml("PETG", 2.85, 245, 80), file="petg.xml.fdm_material"),
                "This material is for 2.85 mm filament; this printer takes 1.75 mm")
        try:
            W.import_material(db, p["id"], p["version"], xml("PETG", 1.75, 245, 80), file="check_petg.xml.fdm_material")
        except P.Conflict as exc:
            assert "replaces Generic PETG" in str(exc), exc
        else:
            raise AssertionError("a file replaced a material without being asked")
        W.import_material(db, p["id"], p["version"], xml("ASA", 1.75, 250, 95), file="check_asa.xml.fdm_material")
        db.commit()
        r, _ = row(db, "ASA")
        assert r["sourceLabel"] == "From check_asa.xml.fdm_material" and main_value(r, "Nozzle")["value"] == 250, r
        act(db, op="remove", material=r["id"])
        ids = [x["id"] for x in printer(db)["materials"]]
        assert "ASA" not in [x["type"] for x in printer(db)["materials"]]
        for mid in ids[1:]:
            act(db, op="remove", material=mid)
        refused(lambda: act(db, op="remove", material=ids[0]), "keeps at least one material")
        for t in ("PETG", "PLA-CF", "TPU"):          # (back, for the cases after)
            res = act(db, op="add", type=t)
            act(db, op="set", material=res["material"], checked=True, changes=dict(default_material_print_temperature=240) if t == "PETG" else {})


@case("M3 the printer's own settings: changed, refused with where they live, given back; Replace its .3mf keeps the previous one's material")
def m3():
    import projects as P
    import workshop as W
    shop()
    with P.database() as db:
        p = printer(db)
        found = W.find_settings(db, p["id"], "printer", "", "print speed")
        assert any(x["key"] == "speed_print" for x in found["results"]), [x["key"] for x in found["results"]]
        W.setup(db, "printer-settings", dict(id=p["id"], version=p["version"], changes=dict(speed_print=120)))
        db.commit()
        p = printer(db)
        assert p["changes"] == dict(speed_print=120) and [x["key"] for x in W.find_settings(db, p["id"], "printer", "", "")["changed"]] == ["speed_print"]
        card = next(x for x in W.workshop_state(db)["printers"] if x["id"] == p["id"])
        assert card["changed"][0]["value"] == 120 and card["changed"][0]["own"], card["changed"]
        locked = next(x for x in W.find_settings(db, p["id"], "printer", "", "layer height")["results"] if x["key"] == "layer_height")
        assert locked["locked"] == "Per project, on the printer's page", locked
        refused(lambda: W.setup(db, "printer-settings", dict(id=p["id"], version=p["version"], changes=dict(layer_height=0.3))),
                "Per project, on the printer's page")
        refused(lambda: W.setup(db, "printer-settings", dict(id=p["id"], version=p["version"], changes=dict(machine_width=300))), "From its .3mf")
        refused(lambda: W.setup(db, "printer-settings", dict(id=p["id"], version=p["version"], changes=dict(default_material_print_temperature=210))),
                "Per material, under Materials")
        W.setup(db, "printer-settings", dict(id=p["id"], version=p["version"], changes=dict(speed_print=None)))
        db.commit()
        assert printer(db)["changes"] == {}
        # Replace its .3mf with one whose material is ABS: the PLA its .3mf gave stays, from the previous .3mf
        p = printer(db)
        W.import_printer_profile(db, p["id"], p["version"], variant(fixture(), material=xml("ABS", 1.75, 235, 90, brand="Generic")))
        db.commit()
        m = {x["type"]: x for x in printer(db)["materials"]}
        assert m["PLA"]["source"]["kind"] == "previous" and m["ABS"]["source"]["kind"] == "project", {t: x["source"] for t, x in m.items()}
        assert row(db, "PLA")[0]["sourceLabel"] == "From the previous .3mf"
        p = printer(db)
        W.import_printer_profile(db, p["id"], p["version"], fixture())          # (and back: its PLA from its .3mf again, ABS kept from the previous)
        db.commit()
        m = {x["type"]: x for x in printer(db)["materials"]}
        assert m["PLA"]["source"]["kind"] == "project" and m["ABS"]["source"]["kind"] == "previous", {t: x["source"] for t, x in m.items()}
        act(db, op="remove", material=m["ABS"]["id"])
        # a printer whose definition takes no materials: its .3mf gives none
        W.setup(db, "machine", dict(name="No materials", driver="moonraker", volume=[220, 215, 245], nozzle=0.4, clearance=5, origin="corner", version=0))
        other = next(x for x in W.machines(db) if x["name"] == "No materials")
        W.import_printer_profile(db, other["id"], other["version"], variant(fixture(), metadata=dict(has_materials=False)))
        other = W.find_machine(db, other["id"])
        assert other["materials"] == [] and other["profiles"] == {}, other["materials"]
        import cad_history as CAD
        pid = P.create(db, "No materials")
        doc = {"parts": {"part": dict(id="part", name="Part", policy="parametric", manufacturing={"material": "PLA", "process": "FDM"}, features=[],
                                      tip=0, loads=[])}, "working": True}
        rid = CAD.append(db, pid, 0, doc, "Test", "Part", ["part"], {"part": block(20, 20, 4)})
        _, items = W.beds.catalog(db, pid, rid, "mine")
        rows, beds_ = W.beds.plan(db, items, {}, other)
        assert not beds_ and rows[0]["reason"] == "Add a material to this printer in Settings > Workshop", rows
        W.setup(db, "remove", dict(id=other["id"], version=other["version"]))
        db.commit()


def project(db, materials=("PLA", "PETG")):
    """a project with a part of each material, its beds planned on the printer"""
    import cad_history as CAD
    import projects as P
    import workshop as W
    if "pid" not in S:
        pid = P.create(db, "Materials")
        doc = {"parts": {t.lower(): dict(id=t.lower(), name=t, policy="parametric", manufacturing={"material": t, "process": "FDM"}, features=[], tip=0,
                                         loads=[]) for t in materials}, "working": True}
        rid = CAD.append(db, pid, 0, doc, "Test", "Parts", list(doc["parts"]), {k: block(30, 20, 4) for k in doc["parts"]})
        db.commit()
        s, items, _ = W.prepare(db, pid, rid, "mine")
        W.change(db, pid, "preferences", dict(version=0, enabled=True, printer=S["id"]), s, items)
        db.commit()
        S.update(pid=pid, rid=rid)
    return W.prepare(db, S["pid"], S["rid"], "mine")


@case("M4 a project's supports and bed adhesion: options of the printer's definition, saved per project, null clears one")
def m4():
    import projects as P
    import workshop as W
    shop()
    with P.database() as db:
        s, items, _ = project(db)
        fields = {f["key"]: f for f in s["jobFields"]}
        assert [f["key"] for f in s["jobFields"]][-2:] == ["support", "adhesion_type"], list(fields)
        assert [o[0] for o in fields["adhesion_type"]["options"]] == ["skirt", "brim", "raft", "none"], fields["adhesion_type"]
        assert fields["layer_height"]["min"] >= 0.01 and fields["line_width"]["max"] <= 10, fields["layer_height"]
        W.change(db, s["project"], "settings", dict(version=s["version"], settings=dict(support_enable=True, support_type="everywhere", adhesion_type="brim",
                                                                                      infill_sparse_density=15)), s, items)
        db.commit()
        s, items, _ = project(db)
        assert s["settings"] == dict(support_enable=True, support_type="everywhere", adhesion_type="brim", infill_sparse_density=15), s["settings"]
        assert all({k: b["cura"][k] for k in W.JOB_KEYS} == dict(support_enable=True, support_type="everywhere", adhesion_type="brim") for b in s["beds"]), [b["cura"] for b in s["beds"]]
        assert all("support_enable" not in b["recipe"] for b in s["beds"])
        refused(lambda: W.change(db, s["project"], "settings", dict(version=s["version"], settings=dict(adhesion_type="glue")), s, items), "choose one of")
        W.change(db, s["project"], "settings", dict(version=s["version"], settings=dict(s["settings"], support_type=None, adhesion_type=None)), s, items)
        db.commit()
        s, _, _ = project(db)
        assert s["settings"] == dict(support_enable=True, infill_sparse_density=15), s["settings"]
        W.change(db, s["project"], "settings", dict(version=s["version"], settings={}), s, items)
        db.commit()


def poll(db, pid, jid):
    import workshop as W
    for _ in range(20):
        st = W.poll(db, pid, jid)
        if st["state"] not in ("starting", "slicing"):
            return st
    return st


@case("M5 a bed slices from a profile made for it: its material's values only, read back, made once; a value stored wrong refuses the slice")
def m5():
    import projects as P
    import workshop as W
    shop()
    mock = S["mock"]
    with P.database() as db:
        s, items, machine = project(db)
        bed = next(b for b in s["beds"] if b["material"] == "PETG")
        assert bed["profile"].startswith("oe-") and bed["filament"]["nozzle"] == 240 and not bed["sliceBlock"], bed
        before = len(mock["posts"])
        jid = W.slice_bed(db, s["project"], dict(bed=s["beds"].index(bed), stamp=bed["stamp"]), s, items, machine)["id"]
        st = poll(db, s["project"], jid)
        assert st["state"] == "ready", st
        posts = mock["posts"][before:]
        assert [x["id"] for x in posts] == [bed["profile"]], posts
        stored = mock["profiles"][bed["profile"]]["values"]
        nozzle = {k: stored.get(k) for k in ("default_material_print_temperature", "material_print_temperature", "material_print_temperature_layer_0")}
        assert set(nozzle.values()) == {240}, nozzle          # (PETG's, and none of the .3mf's PLA at 200)
        ex = W.expected(jid)
        assert ex["profile"] == bed["profile"] and ex["temps"]["nozzle0"] == 240 and ex["material"]["type"] == "PETG", ex
        sent = next(j["fields"] for j in S["jobs"].values() if j["fields"].get("profile_id") == bed["profile"])
        assert set(sent) == {"profile_id", "run_bed_autocalibration", "safe_profile"} and sent["safe_profile"] == "false", sent          # (the recipe is in the profile)
        # the same plan again: the profile is there and was read back, none made again
        db.execute("UPDATE workshop_job SET state='failed' WHERE id=?", (jid,))
        db.commit()
        jid = W.slice_bed(db, s["project"], dict(bed=s["beds"].index(bed), stamp=bed["stamp"]), s, items, machine)["id"]
        assert poll(db, s["project"], jid)["state"] == "ready" and len(mock["posts"]) == before + 1, mock["posts"][before:]
        # a value the slicer stores wrong: the slice is refused with the setting's name, the profile deleted, no job left
        import urllib.request
        urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:%d/mock/corrupt" % S["server"].server_address[1],
                                                      data=json.dumps(dict(key="material_print_temperature", value=200)).encode(), method="POST"))
        act(db, op="set", material=W.material_of(printer(db), "PETG")["id"], changes=dict(default_material_print_temperature=245))
        s, items, machine = project(db)
        bed = next(b for b in s["beds"] if b["material"] == "PETG")
        jobs = db.execute("SELECT count(*) FROM workshop_job").fetchone()[0]
        refused(lambda: W.slice_bed(db, s["project"], dict(bed=s["beds"].index(bed), stamp=bed["stamp"]), s, items, machine),
                "The slicer stored", "as 200, not 245", "a fault in the builder")
        assert bed["profile"] in mock["deletes"] and db.execute("SELECT count(*) FROM workshop_job").fetchone()[0] == jobs, mock["deletes"]
        assert not db.execute("SELECT 1 FROM workshop_profile WHERE id=?", (bed["profile"],)).fetchone()
        jid = W.slice_bed(db, s["project"], dict(bed=s["beds"].index(bed), stamp=bed["stamp"]), s, items, machine)["id"]          # (made again, right)
        assert poll(db, s["project"], jid)["state"] == "ready"
        # the next file heated to the wrong temperature: refused when it comes back
        urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:%d/mock/corrupt" % S["server"].server_address[1],
                                                      data=json.dumps(dict(gcodeTemp=205)).encode(), method="POST"))
        db.execute("UPDATE workshop_job SET state='failed' WHERE id=?", (jid,))
        db.commit()
        jid = W.slice_bed(db, s["project"], dict(bed=s["beds"].index(bed), stamp=bed["stamp"]), s, items, machine)["id"]
        try:
            st = poll(db, s["project"], jid)
        except ValueError as exc:
            st = dict(state="failed", message=str(exc))
        assert st["state"] == "failed" and "heats the nozzle to 205 °C" in st["message"], st


@case("M6 stamps follow each bed's profile: an edit of one material changes its beds only; a Connect none; the self-calibration all of them")
def m6():
    import projects as P
    import workshop as W
    import mock_moonraker
    shop()
    with P.database() as db:
        s, items, _ = project(db)
        stamp = lambda s: {b["material"]: b["stamp"] for b in s["beds"]}
        first = stamp(s)
        act(db, op="set", material=W.material_of(printer(db), "PETG")["id"], changes=dict(retraction_amount=1.5))
        s, items, _ = project(db)
        assert stamp(s)["PLA"] == first["PLA"] and stamp(s)["PETG"] != first["PETG"], (first, stamp(s))
        first = stamp(s)
        server, _ = mock_moonraker.serve(0)
        try:
            p = printer(db)
            W.connect(db, dict({k: p[k] for k in ("name", "driver", "volume", "nozzle", "clearance", "origin", "series", "model")}, id=p["id"],
                               version=p["version"], url="127.0.0.1:%d" % server.server_address[1], key=None))
            db.commit()
        finally:
            server.shutdown()
        assert printer(db)["found"] and stamp(project(db)[0]) == first, "a Connect changes no stamp"
        s, items, _ = project(db)
        W.change(db, s["project"], "settings", dict(version=s["version"], settings=dict(bed_calibration=True)), s, items)
        db.commit()
        after = stamp(project(db)[0])
        assert all(after[t] != first[t] for t in first), (first, after)
        s, items, _ = project(db)
        W.change(db, s["project"], "settings", dict(version=s["version"], settings={}), s, items)
        db.commit()


@case("M8 a profile set by hand slices as before: the recipe's seven fields with it, never checked by the builder")
def m8():
    import projects as P
    import workshop as W
    shop()
    with P.database() as db:
        s, items, _ = project(db)
        W.setup(db, "machine", dict(name="Hand", driver="moonraker", volume=[220, 215, 245], nozzle=0.4, clearance=5, origin="corner", version=0,
                                    profiles={"PLA": "hand-set-pla", "PETG": "hand-set-petg"}))
        hand = next(x for x in W.machines(db) if x["name"] == "Hand")
        assert all(not m["check"] and m["profile"] for m in hand["materials"]), hand["materials"]
        W.change(db, s["project"], "preferences", dict(version=s["version"], enabled=True, printer=hand["id"]), s, items)
        db.commit()
        s, items, machine = project(db)
        bed = next(b for b in s["beds"] if b["material"] == "PLA")
        assert bed["profile"] == "hand-set-pla" and not bed["sliceBlock"] and bed["cura"] is None, bed
        jid = W.slice_bed(db, s["project"], dict(bed=s["beds"].index(bed), stamp=bed["stamp"]), s, items, machine)["id"]
        assert poll(db, s["project"], jid)["state"] == "ready"
        sent = next(j["fields"] for j in S["jobs"].values() if j["fields"].get("profile_id") == "hand-set-pla")
        assert set(sent) == {"layer_height", "line_width", "wall_line_count", "top_layers", "bottom_layers", "infill_sparse_density", "infill_pattern",
                             "profile_id", "run_bed_autocalibration"}, sent
        assert "profile" not in W.expected(jid)          # (nothing the builder made to check the file against)
        # (20 Dec, the third review) its profile set by hand gives its supports and bed adhesion too: a new one refused here, the recipe taken,
        # one kept as saved for another printer stays
        refused(lambda: W.change(db, s["project"], "settings", dict(version=s["version"], settings=dict(support_enable=True)), s, items), "only its recipe")
        W.change(db, s["project"], "settings", dict(version=s["version"], settings=dict(infill_sparse_density=30)), s, items)
        db.commit()
        s, items, machine = project(db)
        assert s["settings"] == {"infill_sparse_density": 30} and all(b["recipe"]["infill_sparse_density"] == 30 for b in s["beds"]), s["settings"]
        assert W.job_validated(hand, {}, {"adhesion_type": "brim"}, saved={"adhesion_type": "brim"})[0] == {"adhesion_type": "brim"}
        W.change(db, s["project"], "settings", dict(version=s["version"], settings={}), s, items)
        db.commit()
        W.change(db, s["project"], "preferences", dict(version=project(db)[0]["version"], enabled=True, printer=S["id"]), s, items)
        db.commit()


@case("M11 the pages' routes: Find a setting (GET /workshop/settings), a material file (POST /workshop/import-material: 409 names what it replaces)")
def m11():
    import io
    from urllib.parse import urlparse
    import projects as P
    import workshop_http
    from project_http import scoped_token
    shop()

    class H:
        def __init__(self, command, body=b"", headers=None):
            self.command, self.out = command, None
            self.headers = dict(headers or {}, **({"Content-Length": str(len(body))} if body else {}))
            self.rfile = io.BytesIO(body)

        def _device(self):
            return True

        def _lan(self):
            return False

        def _send(self, code, obj, *a):
            self.out = (code, obj)
            return code
    post = {"Origin": "http://127.0.0.1", "X-Project-Token": scoped_token("secret", "workshop")}
    with P.database() as db:
        p = printer(db)
    h = H("GET")
    workshop_http.settings(h, urlparse("/workshop/settings?id=%s&level=printer&q=print+speed" % p["id"]), "secret")
    assert h.out[0] == 200 and any(r["key"] == "speed_print" for r in h.out[1]["results"]) and h.out[1]["changed"] == [], h.out
    petg = next(m for m in p["materials"] if m["type"] == "PETG")
    h = H("GET")
    workshop_http.settings(h, urlparse("/workshop/settings?id=%s&level=material&material=%s&q=retraction" % (p["id"], petg["id"])), "secret")
    assert h.out[0] == 200 and h.out[1]["results"] and all(not r["locked"] for r in h.out[1]["results"]), h.out
    from project_http import dispatch          # (the dashboard's own error mapping: a conflict is a 409 with its words)
    h = H("POST", xml("PETG", 1.75, 245, 80), post)
    h.path = "/workshop/import-material?id=%s&version=%d&replace=0&file=check_petg.xml.fdm_material" % (p["id"], p["version"])
    dispatch(h, urlparse(h.path), "secret", False)
    assert h.out[0] == 409 and "replaces" in h.out[1]["error"], h.out
    h = H("POST", xml("PETG", 1.75, 245, 80), post)
    workshop_http.settings(h, urlparse("/workshop/import-material?id=%s&version=%d&replace=1&file=check_petg.xml.fdm_material" % (p["id"], p["version"])), "secret")
    assert h.out[0] == 200 and h.out[1]["result"]["material"] == petg["id"], h.out          # (in the place of the PETG it replaced)
    with P.database() as db:
        m = next(m for m in printer(db)["materials"] if m["type"] == "PETG")
        assert m["source"]["kind"] == "file" and m["source"]["file"] == "check_petg.xml.fdm_material", m["source"]


@case("M12 the printer page's Slicing (19 Dec): Detail and Strength set the beds' recipes, a load-bearing part never under its own; More settings "
      "per project, a material's own per material, folded and read back; a bed's Filament; a slicer older than the pin refused, with its Update")
def m12():
    import urllib.request
    import projects as P
    import workshop as W
    shop()
    mock = "http://127.0.0.1:%d/mock/corrupt" % S["server"].server_address[1]
    with P.database() as db:
        s, items, machine = project(db)
        panel = s["slicing"]
        rows = {r["key"]: r for g in panel["groups"] for r in g["rows"]}
        # (the fixture's definition has 31 of the 71: a row shows only a setting the printer's own definition has)
        assert {"speed_print", "roofing_layer_count", "material_print_temperature", "infill_pattern", "support_interface_enable", "support",
                "bed_calibration"} <= set(rows) and len(rows) == 31, sorted(rows)
        assert [x["name"] for x in panel["detail"]["levels"]] == ["Draft", "Low", "Standard", "Fine", "Ultra"], panel["detail"]
        assert rows["material_print_temperature"]["perMaterial"] and not rows["speed_print"].get("perMaterial"), rows["material_print_temperature"]
        assert all(len(o) == 3 and o[2] == "fill-" + o[0] for o in rows["infill_pattern"]["options"]), rows["infill_pattern"]
        assert rows["roofing_layer_count"]["type"] == "int" and rows["support_interface_enable"]["type"] == "bool"          # (no longer forced by the slicer)
        # a load-bearing part (its preset Functional) and Detail Draft, Strength Light: the other bed goes light, it never under its own recipe
        pla = next(r for r in s["rows"] if r["material"] == "PLA")
        W.change(db, s["project"], "part", dict(version=s["partVersion"], part=pla["id"], choice=dict(qty=pla["qty"], face=pla["face"], material="",
                                                                                                       selected=True, preset="Functional", prototype=False)), s, items)
        db.commit()
        s, items, machine = project(db)
        W.change(db, s["project"], "settings", dict(version=s["version"], settings=dict(detail=1, strength=1)), s, items)
        db.commit()
        s, items, machine = project(db)
        lh = round(min(0.3, 1.5 * machine["slicerProfile"]["layerHeight"]), 3)
        b_pla, b_petg = (next(b for b in s["beds"] if b["material"] == t) for t in ("PLA", "PETG"))
        assert (b_petg["recipe"]["wall_line_count"], b_petg["recipe"]["infill_sparse_density"], b_petg["recipe"]["layer_height"]) == (2, 10, lh), b_petg["recipe"]
        assert b_pla["recipe"]["wall_line_count"] == 5 and b_pla["recipe"]["infill_sparse_density"] == 40 and b_pla["floor"]["wall_line_count"] == 5, b_pla
        # (its top thickness never under Functional's own, in mm: the floor's counts are at this bed's layer height since 20 Dec)
        import fdm_recipe
        own = fdm_recipe.fields("Functional", machine["nozzle"], {}, machine["slicerProfile"])
        assert b_pla["recipe"]["top_layers"] * lh >= own["top_layers"] * own["layer_height"] - 1e-9 and b_pla["recipe"]["top_layers"] >= b_pla["floor"]["top_layers"], b_pla
        refused(lambda: W.change(db, s["project"], "settings", dict(version=s["version"], settings=dict(detail=7)), s, items), "a level from 1 to 5")
        # More settings: the printer's own (a speed), one the slicer forced before (top surface skins), a material's own for its beds only
        W.change(db, s["project"], "settings", dict(version=s["version"], settings=dict(s["settings"], speed_print=40, roofing_layer_count=1,
                                                                                      materials={"PETG": {"material_print_temperature": 235}})), s, items)
        db.commit()
        s, items, machine = project(db)
        b_pla, b_petg = (next(b for b in s["beds"] if b["material"] == t) for t in ("PLA", "PETG"))
        assert b_petg["cura"]["material_print_temperature"] == 235 and b_petg["cura"]["material_print_temperature_layer_0"] == 235, b_petg["cura"]
        assert b_pla["cura"]["material_print_temperature"] != 235 and b_pla["cura"]["roofing_layer_count"] == 1, b_pla["cura"]
        assert b_pla["cura"]["speed_print"] == 40 or "speed_print" in b_pla["capped"], b_pla["cura"]
        refused(lambda: W.change(db, s["project"], "settings", dict(version=s["version"], settings=dict(materials={"PLA": {"machine_width": 300}})), s, items),
                "Unknown setting")
        # (20 Dec, the review) a material's setting at the project's level is refused (it would print every material at one value), and a
        # setting the printer's definition lacks; a material this printer lacks refused when set, one kept from when it had it never blocks a
        # later change; a very thin layer never breaks the plan
        refused(lambda: W.change(db, s["project"], "settings", dict(version=s["version"], settings=dict(s["settings"], material_print_temperature=215)), s, items),
                "set per material")
        lacks = next(k for k in W.panel_keys() if k not in rows and k not in W.PSEUDO and k not in W.JOB_KEYS)
        refused(lambda: W.change(db, s["project"], "settings", dict(version=s["version"], settings=dict(s["settings"], **{lacks: 1})), s, items), "Unknown setting")
        refused(lambda: W.change(db, s["project"], "settings", dict(version=s["version"], settings=dict(s["settings"], materials=dict(s["settings"]["materials"],
                                                                                                                                           ABS={"material_flow": 95}))), s, items),
                "ABS is not one of this printer's materials")
        W.change(db, s["project"], "settings", dict(version=s["version"], settings=dict(s["settings"], materials=dict(s["settings"]["materials"], TPU={"material_flow": 95}))),
                 s, items)
        db.commit()
        act(db, op="remove", material=row(db, "TPU")[0]["id"])
        s, items, machine = project(db)
        W.change(db, s["project"], "settings", dict(version=s["version"], settings=dict(s["settings"], layer_height=0.01, strength=5)), s, items)
        db.commit()
        s, items, machine = project(db)
        assert s["settings"]["materials"]["TPU"] == {"material_flow": 95} and all(b["recipe"]["top_layers"] <= 100 for b in s["beds"]), s["settings"]
        refused(lambda: W.change(db, s["project"], "settings", dict(version=s["version"], settings=dict(s["settings"], materials=dict(s["settings"]["materials"],
                                                                                                                                           TPU={"material_flow": 90}))), s, items),
                "TPU is not one of this printer's materials")
        res = act(db, op="add", type="TPU")          # (back, as M2 left it)
        act(db, op="set", material=res["material"], checked=True, changes=dict(material_max_flowrate=3.6))
        # without the printer's Cura project (or a printer): a new setting it cannot take refused, one kept as it was saved stays
        refused(lambda: W.job_validated({"name": "Hand"}, {}, {"speed_print": 40}), "profile set by hand")
        assert W.job_validated({"name": "Hand"}, {}, {"speed_print": 40}, saved={"speed_print": 40})[0] == {"speed_print": 40}
        refused(lambda: W.job_validated(None, {}, {"material_print_temperature": 200}), "printer first")
        # (the third review) a value kept as saved for another printer, outside this one's bounds: a warning on its row, never a block; new, refused
        p = printer(db)
        pla_m = next(x for x in p["materials"] if x["type"] == "PLA")
        refused(lambda: W.job_validated(p, {}, {"material_print_temperature": 999}, pla_m))
        kept, said = W.job_validated(p, {}, {"material_print_temperature": 999}, pla_m, saved={"material_print_temperature": 999})
        assert kept == {"material_print_temperature": 999} and [w["key"] for w in said] == ["material_print_temperature"], said
        W.change(db, s["project"], "settings", dict(version=s["version"], settings={k: v for k, v in s["settings"].items() if k != "layer_height"} | {"strength": 1}),
                 s, items)
        db.commit()
        s, items, machine = project(db)
        # (a load-bearing part: no lightning infill whatever is set, and a lower preset chosen for it never lowers its floor; the fixture's
        # definition has no lightning infill, so the recipe's own plan here, the real slicer's in check_slicing_settings)
        out, floor = fdm_recipe.leveled("Standard", 0.4, {}, {"infill_pattern": "lightning"}, {"strength": 1}, W.panel(), None, "Functional")
        assert out["infill_pattern"] != "lightning" and out["wall_line_count"] == floor["wall_line_count"] == 5, (out, floor)
        out, floor = fdm_recipe.leveled("Standard", 0.4, {}, {"infill_pattern": "lightning"}, {"strength": 1}, W.panel(), None, "Standard")
        assert out["infill_pattern"] == "lightning" and not floor, ("a part that carries no load takes it", out, floor)
        # (20 Dec, the final reviews) its walls held by thickness: thinner lines, more walls (5 of 0.4 mm are 2.0 mm: 7 of 0.3 mm, the floor
        # the page is told); with wider ones its own count still holds (its notes count walls); a very thin line never more than 100 walls
        base = {"layerHeight": 0.2, "lineWidth": 0.4}
        out, floor = fdm_recipe.leveled("Functional", 0.4, {}, {"line_width": 0.3}, {}, W.panel(), base, "Functional", {})
        assert (out["line_width"], out["wall_line_count"], floor["wall_line_count"]) == (0.3, 7, 7), (out, floor)
        out, floor = fdm_recipe.leveled("Functional", 0.4, {}, {"line_width": 0.5, "wall_line_count": 3}, {}, W.panel(), base, "Functional", {})
        assert (out["line_width"], out["wall_line_count"]) == (0.5, 5), out
        out, floor = fdm_recipe.leveled("Functional", 0.4, {}, {"line_width": 0.01}, {}, W.panel(), base, "Functional", {})
        assert out["wall_line_count"] == floor["wall_line_count"] == 100, (out, floor)
        b_pla, b_petg = (next(b for b in s["beds"] if b["material"] == t) for t in ("PLA", "PETG"))
        jid = W.slice_bed(db, s["project"], dict(bed=s["beds"].index(b_pla), stamp=b_pla["stamp"]), s, items, machine)["id"]
        assert poll(db, s["project"], jid)["state"] == "ready"
        stored = S["mock"]["profiles"][b_pla["profile"]]["values"]
        assert int(stored["roofing_layer_count"]) == 1 and int(stored["wall_line_count"]) == 5 and abs(float(stored["layer_height"]) - lh) < 1e-6, stored
        # a bed's Filament: its parts print in PLA (prototypes), then in their own PETG again
        W.change(db, s["project"], "filament", dict(bed=s["beds"].index(b_petg), stamp=b_petg["stamp"], material="PLA", partVersion=s["partVersion"]), s, items)
        db.commit()
        s, items, machine = project(db)
        petg = next(r for r in s["rows"] if r["specified"] == "PETG")
        assert petg["prototype"] and petg["material"] == "PLA" and all(b["material"] == "PLA" for b in s["beds"]), (petg, [b["material"] for b in s["beds"]])
        bed = next(b for b in s["beds"] if b["prototype"])
        refused(lambda: W.change(db, s["project"], "filament", dict(bed=s["beds"].index(bed), stamp=bed["stamp"], material="ABS", partVersion=s["partVersion"]),
                                 s, items), "one of this printer's materials")
        # (20 Dec, the review) Print from the components keeps a bed's Filament
        W.change(db, s["project"], "print", dict(components=[r["id"] for r in s["rows"] if r["selected"]], printer=S["id"], version=s["version"],
                                                 partVersion=s["partVersion"]), s, items)
        db.commit()
        s, items, machine = project(db)
        petg = next(r for r in s["rows"] if r["specified"] == "PETG")
        assert petg["prototype"] and petg["material"] == "PLA", ("Print kept the Filament", petg)
        # (20 Dec, the second review) a part left out of a Print keeps it too, for the next one
        for comps in ([r["id"] for r in s["rows"] if r["specified"] == "PLA"], [r["id"] for r in s["rows"]]):
            W.change(db, s["project"], "print", dict(components=comps, printer=S["id"], version=s["version"], partVersion=s["partVersion"]), s, items)
            db.commit()
            s, items, machine = project(db)
        petg = next(r for r in s["rows"] if r["specified"] == "PETG")
        assert petg["prototype"] and petg["material"] == "PLA", ("a part left out of a Print kept its Filament", petg)
        bed = next(b for b in s["beds"] if b["prototype"])
        W.change(db, s["project"], "filament", dict(bed=s["beds"].index(bed), stamp=bed["stamp"], material="PETG", partVersion=s["partVersion"]), s, items)
        db.commit()
        s, items, machine = project(db)
        petg = next(r for r in s["rows"] if r["specified"] == "PETG")
        assert not petg["prototype"] and petg["material"] == "PETG", petg
        # (20 Dec, the review) Support interface set at the printer's own level reaches its beds (the project's default no longer covers it)
        assert all(b["cura"]["support_interface_enable"] is False for b in s["beds"]), [b["cura"]["support_interface_enable"] for b in s["beds"]]
        p = printer(db)
        W.setup(db, "printer-settings", dict(id=p["id"], version=p["version"], changes=dict(support_interface_enable=True)))
        db.commit()
        s, items, machine = project(db)
        assert all(b["cura"]["support_interface_enable"] is True for b in s["beds"]), [b["cura"]["support_interface_enable"] for b in s["beds"]]
        p = printer(db)
        W.setup(db, "printer-settings", dict(id=p["id"], version=p["version"], changes=dict(support_interface_enable=None)))
        db.commit()
        s, items, machine = project(db)
        # a slicer from before the pin: refused with its Update, until it is set up again
        urllib.request.urlopen(urllib.request.Request(mock, data=json.dumps(dict(old=True)).encode(), method="POST"))
        try:
            bed = s["beds"][0]
            refused(lambda: W.slice_bed(db, s["project"], dict(bed=0, stamp=bed["stamp"]), s, items, machine), "older than the builder needs", "Update")
            assert W.workshop_state(db)["engine"].get("outdated") is True
            # (20 Dec) the printer page reads it from the plan: outdated, the refused job says why; a slicer server elsewhere (this mock):
            # no Update offered here, it is updated where it runs
            s2 = project(db)[0]
            assert s2["sliceOutdated"] is True and s2["sliceUpdate"] is False and s2["jobs"][0]["state"] == "failed" and s2["jobs"][0]["oldSlicer"] is True, (
                s2["sliceOutdated"], s2["sliceUpdate"], s2["jobs"][:1])
            # this computer's own slicer (its state file in this check's throwaway data: on, at the engine's address): its Update offered
            import workshop_cura
            own = workshop_cura.ROOT / "state.json"
            had = own.read_text() if own.exists() else None
            own.parent.mkdir(parents=True, exist_ok=True)
            own.write_text(json.dumps(dict(phase="on", url=W.config(db, "engine", W.DEFAULT_ENGINE)[1]["url"])))
            try:
                assert project(db)[0]["sliceUpdate"] is True
            finally:
                if had is None:
                    own.unlink()
                else:
                    own.write_text(had)
        finally:
            urllib.request.urlopen(urllib.request.Request(mock, data=json.dumps(dict(old=False)).encode(), method="POST"))
        # (20 Dec) a slice the slicer takes as the pin needs clears it, wherever it runs: no Update and no old refusal shown any more
        s, items, machine = project(db)
        W.slice_bed(db, s["project"], dict(bed=0, stamp=s["beds"][0]["stamp"]), s, items, machine)
        db.commit()
        s3 = project(db)[0]
        assert not W.workshop_state(db)["engine"].get("outdated") and s3["sliceOutdated"] is False and s3["sliceUpdate"] is False, (s3["sliceOutdated"], s3["sliceUpdate"])
        eng = W.workshop_state(db)["engine"]
        W.setup(db, "engine", dict(enabled=True, url="127.0.0.1:%d" % S["server"].server_address[1], key=None, version=eng["version"]))
        db.commit()
        assert not W.workshop_state(db)["engine"].get("outdated") and project(db)[0]["sliceOutdated"] is False
        s = project(db)[0]
        W.change(db, s["project"], "settings", dict(version=s["version"], settings={}), s, items)
        db.commit()


if S.get("server"):
    S["server"].shutdown()
print("printer materials: %d failed" % len(failed) if failed else "printer materials: all cases passed")
if OWN:
    import shutil
    shutil.rmtree(OWN, ignore_errors=True)
sys.exit(1 if failed else 0)
