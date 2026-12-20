#!/usr/bin/env python3
"""check_slicing_settings.py (19 Dec) — every setting of the printer page's Slicing reaches the printer's G-code, through the platform's own
path, on real printers: the slicer from --image on a port of its own (the guided setup, as check_slicer_e2e.py), each --profile printer added
with its Cura project (--marlin adds a second printer made from the first: a 0.6 mm nozzle, 300 mm cube, no heated bed, Marlin's start code
with G29), one project with a test part (a ring with a square hole, a tower, an arm over the ring, a ramp apart), and for each of the More
settings a slice with it changed against the same slice without it (the project's settings action, prepare, slice_bed, poll: a profile
folded for the job, read back, sliced with the profile's own values, validate_gcode): their commands differ. For the temperatures, the layer
height, the walls and the fan the value itself is in the file. Detail and Strength: their layers and walls, a load-bearing part's floor.
  python3 v10/study/check_slicing_settings.py --image IMAGE --profile PRINTER.3mf [--marlin] [--port 8013] [--name oe-cura-settings-test]
      [--only key,key]
PASS/FAIL lines, exit 0 when all pass. A throwaway data folder; the container it starts is removed at the end (never one it did not start)."""
import argparse
import configparser
import io
import json
import math
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import zipfile

ap = argparse.ArgumentParser()
ap.add_argument("--image", required=True)
ap.add_argument("--profile", required=True)
ap.add_argument("--marlin", action="store_true", help="a second printer made from the first")
ap.add_argument("--name", default="oe-cura-settings-test")
ap.add_argument("--port", type=int, default=8013)
ap.add_argument("--only", default="", help="only these settings (comma separated)")
ap.add_argument("--keep", action="store_true", help="leave the test container running (to look into a failed slice), its name printed")
a = ap.parse_args()
if a.name in ("curaengine-api", "own-everything-cura"):
    sys.exit("Refused: this check only starts and removes a container of its own (choose another --name).")

HERE = Path(__file__).resolve().parent
TMP = Path(tempfile.mkdtemp(prefix="slicing-settings-"))
os.environ.update(BOARD_WORK_DATA=str(TMP / "data"), BOARD_WORK_EVENTS=str(TMP / "events.jsonl"), BOARD_SLICER_IMAGE=a.image,
                  BOARD_SLICER_NAME=a.name, BOARD_SLICER_PORT=str(a.port), BOARD_ENGINES=str(TMP / "engines"))
(TMP / "data").mkdir()
sys.path.insert(0, str(HERE.parent / "work"))
sys.path.insert(0, str(HERE))
import projects as P  # noqa: E402
P.initialize()
import workshop_cura as C  # noqa: E402
import workshop as W  # noqa: E402
import print_devices as D  # noqa: E402
import cad_history as CAD  # noqa: E402

FAILS = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else " · " + str(detail)[:700]), flush=True)
    if not ok:
        FAILS.append(name)


# ---- the test part: boxes and a ramp, each a closed shell, touching but never overlapping

def box(x0, y0, z0, x1, y1, z1):
    v = [(x, y, z) for z in (z0, z1) for y in (y0, y1) for x in (x0, x1)]
    q = [(0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)]
    return [(v[a_], v[b], v[c]) for a_, b, c, d in q for a_, b, c in ((a_, b, c), (a_, c, d))]


def ramp(x0, y0, x1, y1, h):
    """a wedge: its top slopes from h at x0 to 0 at x1"""
    p = [(x0, y0, 0), (x1, y0, 0), (x1, y1, 0), (x0, y1, 0), (x0, y0, h), (x0, y1, h)]
    return [(p[0], p[3], p[2]), (p[0], p[2], p[1]), (p[0], p[1], p[4]), (p[3], p[5], p[2]), (p[0], p[4], p[5]), (p[0], p[5], p[3]),
            (p[1], p[2], p[5]), (p[1], p[5], p[4])]


def part_mesh():
    tris = (box(0, 0, 0, 30, 10, 6) + box(0, 20, 0, 30, 30, 6) + box(0, 10, 0, 10, 20, 6) + box(20, 10, 0, 30, 20, 6)          # (a ring, its hole 10 mm)
            + box(0, 0, 6, 8, 8, 20) + box(8, 0, 16, 24, 8, 20)          # (a tower, and an arm over the ring: an overhang)
            + ramp(40, 0, 60, 10, 10))          # (a ramp apart: a slope, a second island)
    index, v, f = {}, [], []
    for t in tris:
        face = []
        for p in t:
            if p not in index:
                index[p] = len(v)
                v.append(list(p))
            face.append(index[p])
        f.append(face)
    vol = abs(sum((t[0][0] * (t[1][1] * t[2][2] - t[1][2] * t[2][1]) - t[0][1] * (t[1][0] * t[2][2] - t[1][2] * t[2][0])
                   + t[0][2] * (t[1][0] * t[2][1] - t[1][1] * t[2][0])) / 6 for t in tris))
    return {"v": v, "f": f, "volume": vol}


# ---- a second printer made from the first: what a different machine brings (another nozzle, bed, firmware, no heated bed)

def marlin_project(data):
    src = zipfile.ZipFile(io.BytesIO(data))
    files = {n: src.read(n) for n in src.namelist()}

    def ini(raw):
        c = configparser.RawConfigParser(strict=False, interpolation=None)
        c.optionxform = str
        c.read_string(raw.decode("utf-8", "replace"))
        return c

    def text(c):
        buf = io.StringIO()
        c.write(buf)
        return buf.getvalue().encode()
    start = "G28 ;Home\nG29 ;Level\nM104 S{material_print_temperature_layer_0}\nM109 S{material_print_temperature_layer_0}\nG92 E0\nG1 Z5 F3000\n"
    for n, body in list(files.items()):
        if not n.endswith(".inst.cfg"):
            continue
        c = ini(body)
        kind = c.get("metadata", "type", fallback="")
        if kind == "variant" and c.has_option("values", "machine_nozzle_size"):
            c.set("values", "machine_nozzle_size", "0.6")
            files[n] = text(c)
        elif kind == "definition_changes" and c.has_option("values", "machine_start_gcode"):
            for k, v in (("machine_width", "300"), ("machine_depth", "300"), ("machine_height", "300"), ("machine_heated_bed", "False"),
                         ("machine_start_gcode", start), ("machine_gcode_flavor", "RepRap (Marlin/Sprinter)")):
                c.set("values", k, v.rstrip("\n"))          # (configparser writes a value's lines indented, as Cura does)
            files[n] = text(c)
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for n, body in files.items():
            z.writestr(n, body)
    return out.getvalue()


# ---- the slices

def commands(g):
    """a file's commands, its comments and header aside (what the printer runs)"""
    return [l.split(";", 1)[0].strip() for l in g.decode("utf-8", "replace").splitlines() if l.split(";", 1)[0].strip()]


def per_material(settings, state, machine):
    """(20 Dec) a material's own setting (its temperatures, flow, cooling, retraction) under materials, for the bed's material, as the page
    sends it: the project's level refuses one"""
    import cura_settings
    r, mtype = W.resolver(machine), state["beds"][0]["material"]
    out = {k: v for k, v in settings.items() if k == "materials" or not (r.schema.has(k) and cura_settings.level_of(r.schema, k)[0] == "material")}
    own = {k: v for k, v in settings.items() if k not in out}
    if own:
        mats = dict(out.get("materials") or {})
        mats[mtype] = dict(own, **(mats.get(mtype) or {}))
        out["materials"] = mats
    return out


def sliced(db, pid, rid, settings, wait=900):
    """the project's settings saved through its settings action, then its one bed sliced through the platform's path: (state, G-code, bed)"""
    state, items, machine = W.prepare(db, pid, rid, "mine")
    settings = per_material(settings, state, machine)
    W.change(db, pid, "settings", dict(version=state["version"], settings=settings), state, items)
    db.commit()
    state, items, machine = W.prepare(db, pid, rid, "mine")
    bed = state["beds"][0]
    try:
        job = W.slice_bed(db, pid, dict(bed=0, stamp=bed["stamp"]), state, items, machine)["id"]
    except ValueError as exc:
        return dict(state="refused", message=str(exc)), b"", bed
    t1 = time.time()
    while True:
        try:
            st = W.poll(db, pid, job)
        except ValueError as exc:
            st = dict(state="failed", message=str(exc))
        if st["state"] not in ("starting", "slicing") or time.time() - t1 > wait:
            break
        time.sleep(1)
    g = W.gfile(job).read_bytes() if st["state"] == "ready" else b""
    db.execute("UPDATE workshop_job SET state='failed' WHERE id=?", (job,))          # (the next slice of the same plan is a new one)
    db.commit()
    return st, g, bed


def other_value(row, now):
    """a value other than this setting's now, within its bounds: a number moved by a fair step, a switch turned, another option"""
    kind = row.get("type")
    if kind == "bool" or isinstance(now, bool):
        return not now
    if kind == "enum" or row.get("options"):
        opts = [o[0] for o in row.get("options") or []]
        return next((o for o in opts if o != now), now)
    lo, hi = row.get("min"), row.get("max")
    step = row.get("step") or 1
    if kind == "int":
        cand = [now + 2, now + 1, now - 1]
    elif row["key"].startswith(("speed_", "acceleration_")):          # (slower: a faster speed may be held at the printer's max flow)
        cand = [now * 0.6, now * 0.8]
    else:
        cand = [now * 1.4 if now else step * 4, now * 0.6 if now else step * 2, now + step * 5]
    for c in cand:
        c = round(c, 3) if kind != "int" else int(c)
        if (lo is None or c >= lo) and (hi is None or c <= hi) and c != now:
            return c
    return now


# the settings a slice needs before another one shows: what each is tried with (over the shared base: supports everywhere, a skirt, retraction,
# cooling, acceleration control on)
NORMAL = {"support_structure": "normal"}
NEEDS = {"brim_width": {"adhesion_type": "brim"}, "raft_margin": {"adhesion_type": "raft"}, "raft_airgap": {"adhesion_type": "raft"},
         "retraction_hop": {"retraction_hop_enabled": True}, "z_seam_position": {"z_seam_type": "back"},
         "support_interface_enable": NORMAL, "support_offset": NORMAL, "support_pattern": NORMAL, "support_infill_rate": NORMAL,
         "support_wall_count": NORMAL, "support_roof_enable": NORMAL, "support_bottom_enable": NORMAL}
VALUE = {"layer_height_0": 0.3, "xy_offset": 0.2, "xy_offset_layer_0": -0.2, "hole_xy_offset": 0.4, "infill_overlap": 30, "gradual_infill_steps": 2,
         "roofing_layer_count": 2, "cool_min_layer_time": 30, "support_angle": 30, "magic_spiralize": True, "adhesion_type": "brim",
         "cool_min_speed": 40, "travel_avoid_distance": 3, "material_flow_layer_0": 90}
BASE = {"support_enable": True, "support_type": "everywhere", "adhesion_type": "skirt", "retraction_enable": True, "cool_fan_enabled": True,
        "acceleration_enabled": True, "infill_sparse_density": 20}


def run_printer(db, label, data, mesh):
    prof = W.read_3mf_profile(data)
    vol = prof["volume"]
    W.setup(db, "machine", dict(name=label, driver="moonraker", url="", volume=list(vol), origin="corner", nozzle=prof["nozzle"] or 0.4, clearance=5,
                                version=0))
    printer = next(p for p in W.machines(db) if p["name"] == label)
    W.import_printer_profile(db, printer["id"], printer["version"], data)
    printer = W.find_machine(db, printer["id"])
    mtype = printer["materials"][0]["type"]
    pid = P.create(db, "Settings " + label)
    db.commit()
    doc = {"parts": {"part": dict(id="part", name="Part", policy="parametric", manufacturing={"material": mtype, "process": "FDM"}, features=[], tip=0,
                                  loads=[])}, "working": True}
    rid = CAD.append(db, pid, 0, doc, "Test", "Add the part", ["part"], {"part": mesh})
    db.commit()
    state, items, _ = W.prepare(db, pid, rid, "mine")
    W.change(db, pid, "preferences", dict(version=0, enabled=True, printer=printer["id"]), state, items)
    db.commit()
    state, items, _ = W.prepare(db, pid, rid, "mine")
    rows = {r["key"]: r for g in state["slicing"]["groups"] for r in g["rows"]}
    heated = bool(W.value(W.resolver(printer), "machine_heated_bed"))
    # (20 Dec, the review) every row of the panel is shown, but the bed's temperatures on a printer without a heated bed: none lost silently
    panel = [r["key"] for g in W.panel()["groups"] for r in g["rows"]]
    cold = set() if heated else set((W.shipped("slicer_settings.json").get("heaters") or {}).get("bed") or [])
    want = [k for k in panel if k not in cold]
    check("%s: More settings shows all %d settings it can take" % (label, len(want)), sorted(rows) == sorted(want), sorted(set(want) ^ set(rows)))
    st, g0, bed0 = sliced(db, pid, rid, dict(BASE))
    check("%s: the base slice (supports everywhere, a skirt) is accepted" % label, st["state"] == "ready", st)
    if not g0:
        logs = subprocess.run(["docker", "logs", "--tail", "60", a.name], capture_output=True, text=True)
        print("   the slicer's log:\n" + "\n".join("     " + l[:400] for l in (logs.stdout + logs.stderr).splitlines()[-60:]), flush=True)
        return
    # (20 Dec, the review: the control) the same settings sliced again give the same commands: a difference below is the setting's own
    st, g0b, _ = sliced(db, pid, rid, dict(BASE))
    check("%s: the same settings slice to the same commands" % label, st["state"] == "ready" and commands(g0b) == commands(g0), st)
    base_cmds = commands(g0)
    cache = {json.dumps(BASE, sort_keys=True): (g0, bed0)}
    only = {k for k in a.only.split(",") if k}
    tested, skipped = [], []
    t0 = time.time()
    for key, row in rows.items():
        if only and key not in only:
            continue
        if key == "support":          # (Supports' choice: Off against the base's Everywhere)
            settings = dict(BASE, support_enable=False)
            settings.pop("support_type")
            label_key = "Supports off"
        elif key == "bed_calibration":
            settings, label_key = dict(BASE, bed_calibration=True), "Bed calibration"
        else:
            need = NEEDS.get(key, {})
            base = dict(BASE, **need)
            ck = json.dumps(base, sort_keys=True)
            if ck not in cache:
                st, gb, bb = sliced(db, pid, rid, base)
                cache[ck] = (gb, bb)
            gb, bb = cache[ck]
            now = (bb.get("cura") or {}).get(key, bb["recipe"].get(key))
            want = VALUE.get(key)
            if want is None or want == now:
                want = other_value(row, now)
            if want == now:
                check("%s: %s has another value to try" % (label, row["label"]), False, (now, row))
                continue
            if row.get("perMaterial"):
                settings = dict(base, materials={bb["material"]: {key: want}})
            else:
                settings = dict(base, **{key: want})
            label_key = "%s %s → %s" % (row["label"], now, want)
        tested.append(key)
        st, g, bed = sliced(db, pid, rid, settings)
        ref = cache.get(json.dumps(dict(BASE, **NEEDS.get(key, {})), sort_keys=True), (g0, bed0))[0] if key not in ("support", "bed_calibration") else g0
        ok = st["state"] == "ready" and commands(g) != commands(ref)
        why = st if st["state"] != "ready" else "the same commands"
        extra, text = "", g.decode("utf-8", "replace")
        if ok and key in ("material_print_temperature", "material_print_temperature_layer_0"):
            v = float(settings["materials"][bed["material"]][key])
            temps = [float(m) for m in re.findall(r"^M10[49] S(\d+(?:\.\d+)?)", text, re.M) + re.findall(r"EXTRUDER_TEMP=(\d+(?:\.\d+)?)", text)]
            ok, extra, why = v in temps, " (heats the nozzle to it)", "no nozzle temperature %g in %s" % (v, sorted(set(temps)))
        if ok and key in ("material_bed_temperature", "material_bed_temperature_layer_0"):
            v = float(settings["materials"][bed["material"]][key])
            temps = [float(m) for m in re.findall(r"^M1[49]0 S(\d+(?:\.\d+)?)", text, re.M) + re.findall(r"BED_TEMP=(\d+(?:\.\d+)?)", text)]
            ok, extra, why = v in temps, " (heats the bed to it)", "no bed temperature %g in %s" % (v, sorted(set(temps)))
        if ok and key == "layer_height":
            lh = D.layer_height(D.measure(g))
            ok, extra, why = abs(lh - settings[key]) < 0.004, " (layers %s mm)" % lh, "layers %s mm" % lh
        if ok and key == "cool_fan_speed":
            pwm = round(settings["materials"][bed["material"]][key] * 255 / 100)
            ok, extra, why = ("M106 S%d" % pwm) in text, " (M106 S%d)" % pwm, "no M106 S%d" % pwm
        check("%s: %s reaches the G-code%s" % (label, label_key, extra), ok, why)
    if not only:          # (20 Dec, the review: no row left out without a word)
        check("%s: every one of the %d settings tried" % (label, len(rows)), sorted(tested) == sorted(rows), sorted(set(rows) - set(tested)))
    print("   %s: %d settings in %.0f s" % (label, len(tested), time.time() - t0), flush=True)
    # Detail and Strength (the project's own infill taken away, so Strength sets it): the layers in the file, and the walls, infill and top and
    # bottom thickness of the bed's recipe; Strength Light and Max at the same Detail give different files
    panel = W.panel()
    lh0 = (printer.get("slicerProfile") or {}).get("layerHeight") or 0.2
    nz = printer["nozzle"]
    plain = {k: v for k, v in BASE.items() if k != "infill_sparse_density"}
    files = {}
    for d, s in ((1, 1), (5, 5)):
        want_lh = round(min(max(lh0 * panel["detail"]["levels"][d - 1]["layer"], panel["detail"]["min"] * nz), panel["detail"]["max"] * nz), 3)
        lv = panel["strength"]["levels"][s - 1]
        st, g, bed = sliced(db, pid, rid, dict(plain, detail=d, strength=s))
        lh = D.layer_height(D.measure(g)) if g else None
        r = bed["recipe"]
        skin = min(100, max(2, math.ceil(lv["skin"] / r["layer_height"] - 1e-6)))          # (Strength's thickness in whole layers, as fdm_recipe.leveled)
        check("%s: Detail %d, Strength %d: layers %s mm (want %.3f); %s walls, %s %% infill, %s/%s top/bottom (want %s, %s, %s)" % (
              label, d, s, lh, want_lh, r["wall_line_count"], r["infill_sparse_density"], r["top_layers"], r["bottom_layers"], lv["walls"], lv["infill"], skin),
              st["state"] == "ready" and lh and abs(lh - want_lh) < 0.004 and r["wall_line_count"] == lv["walls"] and
              r["infill_sparse_density"] == lv["infill"] and r["top_layers"] == r["bottom_layers"] == skin, st)
    # (20 Dec, the review: the two above differ by their layers alone) Strength by itself, at the same Detail
    for s in (1, 5):
        st, g, bed = sliced(db, pid, rid, dict(plain, detail=3, strength=s))
        files[s] = commands(g) if st["state"] == "ready" and g else []
    check("%s: Strength Light and Max at the same Detail slice to different files" % label, files[1] and files[5] and files[1] != files[5])
    # a load-bearing part (Functional): never under its own recipe, never hollow (vase mode, thinning infill, lightning infill held)
    state, items, _ = W.prepare(db, pid, rid, "mine")
    W.change(db, pid, "part", dict(version=state["partVersion"], part="part", choice=dict(qty=1, face=state["rows"][0]["face"], material="",
                                                                                          selected=True, preset="Functional", prototype=False)), state, items)
    db.commit()
    st, g, bed = sliced(db, pid, rid, dict(plain, strength=1, magic_spiralize=True, gradual_infill_steps=2, infill_pattern="lightning"))
    r, c = bed["recipe"], bed.get("cura") or {}
    check("%s: Strength Light on a load-bearing part: %s walls, %s %% infill, %s infill, vase %s, gradual %s (its own 5, 40, not hollow)" % (
          label, r["wall_line_count"], r["infill_sparse_density"], r["infill_pattern"], c.get("magic_spiralize"), c.get("gradual_infill_steps")),
          st["state"] == "ready" and r["wall_line_count"] == 5 and r["infill_sparse_density"] == 40 and r["infill_pattern"] != "lightning"
          and c.get("magic_spiralize") is False and c.get("gradual_infill_steps") == 0, st)


server_started = False
t_all = time.time()
try:
    s = C.request("consent")
    while C.status()["phase"] in C.BUSY or C.status()["phase"] == "checking":
        time.sleep(0.5)
    s = C.status()
    server_started = s["phase"] == "on"
    check("the slicer runs on 127.0.0.1:%d from %s" % (a.port, a.image), server_started and s["url"] == "http://127.0.0.1:%d" % a.port, s)
    if not server_started:
        raise SystemExit
    data = Path(a.profile).read_bytes()
    mesh = part_mesh()
    with P.database() as db:
        W.schema(db)
        run_printer(db, "Printer A", data, mesh)
        if a.marlin:
            run_printer(db, "Printer B", marlin_project(data), mesh)
finally:
    if a.keep:
        print("   kept: the container %s (docker rm -f %s; its volumes %s-profiles and %s-jobs)" % (a.name, a.name, a.name, a.name), flush=True)
    else:
        if server_started or C.state().get("phase") not in ("off",):
            C.request("disable")
            t2 = time.time()
            while C.status()["phase"] != "off" and time.time() - t2 < 120:
                time.sleep(0.5)
        left = subprocess.run(["docker", "ps", "-a", "--filter", "name=^/" + a.name + "$", "--format", "{{.Names}}"], capture_output=True, text=True).stdout.strip()
        check("the test container %s removed" % a.name, not left, left)
        for vol_name in (a.name + "-profiles", a.name + "-jobs"):
            subprocess.run(["docker", "volume", "rm", "-f", vol_name], capture_output=True)
    shutil.rmtree(str(TMP), ignore_errors=True)
print("   %.0f s in all" % (time.time() - t_all))
print("ALL PASS" if not FAILS else "FAILED: %d · %s" % (len(FAILS), ", ".join(FAILS)))
sys.exit(1 if FAILS else 0)
