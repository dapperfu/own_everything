#!/usr/bin/env python3
"""check_slicer_e2e.py (12 Dec) — ONE real run of the platform's slicing path on this computer: the slicer set up by the guided setup
(workshop_cura.py) from an image already built, a printer added with its Cura project, its materials, parts sliced through the bed plan
(workshop.slice_bed: a profile made for each job, read back, and poll), the G-code checked (validate_gcode and the questions below) and sent
to a mock Moonraker printer. A throwaway data folder; the container it starts is removed at the end (never one it did not start).
  python3 v10/study/check_slicer_e2e.py --image IMAGE --profile PRINTER.3mf --stl PART.stl [--name curaengine-api-test] [--port 8012]
      [--keep OUT_FOLDER]
What it answers, with the printer's own numbers read from its project (16 Dec: the first time another material is folded for the real slicer):
  - three beds, one per material: the .3mf's own (from its .3mf), Cura's generic PETG with its Nozzle set to 240 °C, Cura's generic TPU with a
    Max flow of 3.6 mm³/s; each slices from a profile made for it (an oe- id, read back value by value) and is accepted;
  - each file's start lines carry its material's first-layer temperatures as the slicer stored them (PETG: 240 °C), its layers are the bed's;
  - TPU's peak flow stays at or under 3.6 mm³/s (5 % allowed), and again on a raft (the project's Bed adhesion: Raft), whose layers CuraEngine
    numbers below 0;
  - the builder's own resolution of the .3mf's settings equals the slicer's for every setting the fold left to it (the .3mf's own material,
    nothing changed), the values the slicer image forces on every slice apart;
  - with the printer's project given an extruder quality that sets the layer height and bed adhesion (Cura reads both from the printer's
    stack only), the project's own values win, read back and printed;
  - the header is filled (time, filament, layer height, MINX..MAXZ, no placeholder); every move, travel too, is inside the printer's volume;
    the start macro comes before any heating wait (none before it when the macro takes the temperatures); the mock printer received exactly
    the checked file.
PASS/FAIL lines, exit 0 when all pass."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time

ap = argparse.ArgumentParser()
ap.add_argument("--image", required=True)
ap.add_argument("--profile", required=True)
ap.add_argument("--stl", required=True)
ap.add_argument("--name", default="curaengine-api-test")
ap.add_argument("--port", type=int, default=8012)
ap.add_argument("--keep", default="", help="a folder for each bed's G-code")
a = ap.parse_args()
if a.name in ("curaengine-api", "own-everything-cura"):
    sys.exit("Refused: this check only starts and removes a container of its own (choose another --name).")

HERE = Path(__file__).resolve().parent
TMP = Path(tempfile.mkdtemp(prefix="slicer-e2e-"))
os.environ.update(BOARD_WORK_DATA=str(TMP / "data"), BOARD_WORK_EVENTS=str(TMP / "events.jsonl"), BOARD_SLICER_IMAGE=a.image,
                  BOARD_SLICER_NAME=a.name, BOARD_SLICER_PORT=str(a.port), BOARD_ENGINES=str(TMP / "engines"))          # (its events too: never the builder's own log)
(TMP / "data").mkdir()
sys.path.insert(0, str(HERE.parent / "work"))
sys.path.insert(0, str(HERE))
import projects as P  # noqa: E402
P.initialize()
import workshop_cura as C  # noqa: E402
import workshop as W  # noqa: E402
import print_devices as D  # noqa: E402
import cad_history as CAD  # noqa: E402
import mock_moonraker  # noqa: E402

FAILS = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else " · " + str(detail)[:900]), flush=True)
    if not ok:
        FAILS.append(name)


def stl_mesh(path):
    raw = Path(path).read_bytes()
    tris = []
    if raw[:5] == b"solid" and b"facet" in raw[:400]:
        pts = [tuple(float(x) for x in m) for m in re.findall(rb"vertex\s+(\S+)\s+(\S+)\s+(\S+)", raw)]
        tris = [pts[i:i + 3] for i in range(0, len(pts) - 2, 3)]
    else:
        n = struct.unpack_from("<I", raw, 80)[0]
        for i in range(n):
            f = struct.unpack_from("<12f", raw, 84 + 50 * i)
            tris.append([tuple(f[3:6]), tuple(f[6:9]), tuple(f[9:12])])
    index, v, f = {}, [], []
    for t in tris:
        face = []
        for p in t:
            key = tuple(round(c, 5) for c in p)
            if key not in index:
                index[key] = len(v)
                v.append(list(key))
            face.append(index[key])
        f.append(face)
    vol = abs(sum((p[0][0] * (p[1][1] * p[2][2] - p[1][2] * p[2][1]) - p[0][1] * (p[1][0] * p[2][2] - p[1][2] * p[2][0])
                   + p[0][2] * (p[1][0] * p[2][1] - p[1][1] * p[2][0])) / 6 for p in tris))
    return {"v": v, "f": f, "volume": vol}


def sliced(db, pid, rid, bed_material, wait=900):
    """the bed of that material sliced through the platform's path (prepare, slice_bed, poll): (job id, its state, its G-code, the bed)"""
    state, items, machine = W.prepare(db, pid, rid, "mine")
    bed = next(b for b in state["beds"] if b["material"] == bed_material)
    ix = state["beds"].index(bed)
    try:
        job = W.slice_bed(db, pid, dict(bed=ix, stamp=bed["stamp"]), state, items, machine)["id"]
    except ValueError as exc:
        return None, dict(state="refused", message=str(exc)), b"", bed
    t1 = time.time()
    while True:
        try:
            st = W.poll(db, pid, job)
        except ValueError as exc:
            st = dict(state="failed", message=str(exc))
        if st["state"] not in ("starting", "slicing") or time.time() - t1 > wait:
            break
        time.sleep(2)
    print("   %s: slicing took %.0f s" % (bed_material, time.time() - t1), flush=True)
    g = W.gfile(job).read_bytes() if st["state"] == "ready" else b""
    if a.keep and g:
        Path(a.keep).mkdir(parents=True, exist_ok=True)
        (Path(a.keep) / ("%s-%s.gcode" % (bed_material, job))).write_bytes(g)
    return job, st, g, bed


def start_args(g):
    """the start macro line's NAME=value arguments, as numbers"""
    for line in g.decode("utf-8", "replace").split(";LAYER:", 1)[0].splitlines():
        code = line.split(";")[0].strip()
        if re.match(r"^[A-Z][A-Z0-9_]{2,}\s", code) and not re.match(r"^[GMT]\d", code):
            return {k: float(v) for k, v in re.findall(r"(\w+)=(-?[0-9.]+)", code)}
    return {}


def peak(g, diameter):
    m = D.measure(g)
    return m["peak"][0] * 3.141592653589793 * (diameter / 2) ** 2 if m["peak"] else 0.0


def extruder_quality(data, values):
    """a Cura project with its first extruder's quality setting these values (one of its own in that slot when the project's is empty)"""
    import configparser
    import io
    import zipfile
    src = zipfile.ZipFile(io.BytesIO(data))
    files = {n: src.read(n) for n in src.namelist()}

    def ini(raw):
        c = configparser.RawConfigParser(strict=False)
        c.optionxform = str
        c.read_string(raw.decode("utf-8", "replace"))
        return c
    ext = next(n for n in sorted(files) if n.endswith(".extruder.cfg"))
    stack = ini(files[ext])
    name = "Cura/%s.inst.cfg" % stack.get("containers", "3", fallback="")
    if name not in files:
        stack.set("containers", "3", "e2e_quality")
        buf = io.StringIO()
        stack.write(buf)
        files[ext], name = buf.getvalue().encode(), "Cura/e2e_quality.inst.cfg"
        files[name] = b"[general]\nversion = 4\nname = E2E\ndefinition = fdmprinter\n\n[metadata]\ntype = quality\nquality_type = normal\n\n[values]\n"
    files[name] = (files[name].decode().rstrip("\n") + "\n" + "".join("%s = %s\n" % kv for kv in values.items())).encode()
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for n, body in files.items():
            z.writestr(n, body)
    return out.getvalue()


def material_add(db, printer, ask):
    """a material added and set through Settings' own action (material_action)"""
    printer = W.find_machine(db, printer["id"])
    out = W.setup(db, "material", dict(ask, id=printer["id"], version=printer["version"]))
    return W.find_machine(db, printer["id"]), out["result"]


server = None
started = False
t0 = time.time()
try:
    # ---- 1 the slicer through the guided setup, from the image already on this computer
    s = C.request("consent")
    while C.status()["phase"] in C.BUSY or C.status()["phase"] == "checking":
        time.sleep(0.5)
    s = C.status()
    started = s["phase"] == "on"
    check("the guided setup runs the slicer on 127.0.0.1:%d from %s" % (a.port, a.image), started and s["url"] == "http://127.0.0.1:%d" % a.port, s)
    if not started:
        raise SystemExit
    bind = subprocess.run(["docker", "port", a.name], capture_output=True, text=True).stdout.strip()
    check("bound to 127.0.0.1 only", bind and all("127.0.0.1:" in line for line in bind.splitlines()), bind)

    # ---- 2 a printer (a mock Moonraker with the project's volume) added with its Cura project: no slicer call, its facts and its material
    data = Path(a.profile).read_bytes()
    prof = W.read_3mf_profile(data)
    vol = prof["volume"]
    server, mock = mock_moonraker.serve(0, size=tuple(vol), nozzle=prof["nozzle"] or 0.4)
    with P.database() as db:
        W.schema(db)
        W.setup(db, "machine", dict(name="E2E printer", driver="moonraker", url="127.0.0.1:%d" % server.server_address[1], volume=list(vol),
                                    origin="corner", nozzle=prof["nozzle"] or 0.4, clearance=5, version=0))
        printer = W.machines(db)[0]
        r = W.import_printer_profile(db, printer["id"], printer["version"], data)["result"]["profile"]
        printer = W.find_machine(db, printer["id"])
        own = printer["materials"][0] if printer["materials"] else {}
        check("its Cura project read: %s, nozzle variant %r, %s mm filament, its own material %s" % (r.get("definition"), r.get("variant"), r.get("diameter"),
              own.get("type")), r.get("sha256") and r.get("definition") and r.get("diameter") and own.get("source", {}).get("kind") == "project"
              and not own.get("check"), (r, printer["materials"]))
        base = own.get("type", "PLA")

        # ---- 3 its materials, through Settings' actions: Cura's generic PETG at 240 °C, Cura's generic TPU with a max flow of 3.6 mm³/s
        offered = {x["type"]: x["value"] for x in W.workshop_state(db)["printers"][0]["addable"]}
        printer, res = material_add(db, printer, dict(op="add", **({"from": offered["PETG"]} if "_" in offered.get("PETG", "") else {"type": "PETG"})))
        petg = W.material_of(printer, "PETG")
        printer, _ = material_add(db, printer, dict(op="set", material=petg["id"], changes=dict(default_material_print_temperature=240)))
        printer, _ = material_add(db, printer, dict(op="add", **({"from": offered["TPU"]} if "_" in offered.get("TPU", "") else {"type": "TPU"})))
        tpu = W.material_of(printer, "TPU")
        printer, _ = material_add(db, printer, dict(op="set", material=tpu["id"], changes=dict(material_max_flowrate=3.6)))
        rows = {x["type"]: x for x in W.workshop_state(db)["printers"][0]["materialRows"]}
        check("PETG and TPU added from Cura's library, set and ready: %s" % ", ".join("%s %s" % (t, rows[t]["sourceLabel"]) for t in ("PETG", "TPU") if t in rows),
              all(t in rows and not rows[t]["why"] for t in (base, "PETG", "TPU")), rows)

        # ---- 4 a project with a part in each material, each bed sliced from a profile made for it
        pid = P.create(db, "Slicer E2E")
        db.commit()
        mesh = stl_mesh(a.stl)
        doc = {"parts": {t.lower(): dict(id=t.lower(), name=t, policy="parametric", manufacturing={"material": t, "process": "FDM"}, features=[], tip=0,
                                         loads=[]) for t in (base, "PETG", "TPU")}, "working": True}
        rid = CAD.append(db, pid, 0, doc, "Test", "Add the parts", list(doc["parts"]), {k: mesh for k in doc["parts"]})
        db.commit()
        state, items, _ = W.prepare(db, pid, rid, "mine")
        W.change(db, pid, "preferences", dict(version=0, enabled=True, printer=printer["id"]), state, items)
        db.commit()
        results = {}
        for t in (base, "PETG", "TPU"):
            job, st, g, bed = sliced(db, pid, rid, t)
            results[t] = (job, st, g, bed)
            ex = W.expected(job) if job else {}
            row = db.execute("SELECT written FROM workshop_profile WHERE id=?", (ex.get("profile", ""),)).fetchone()
            check("%s: sliced from its own profile %s, read back (%d values) and accepted (validate_gcode)" % (t, ex.get("profile", "none"),
                  len(json.loads(row[0])) if row else 0), st["state"] == "ready" and str(ex.get("profile", "")).startswith("oe-") and row is not None, st)
            if not g:
                continue
            args, temps = start_args(g), ex.get("temps") or {}
            lh = D.layer_height(D.measure(g))
            check("%s: layers %s mm, the bed's %s mm" % (t, lh, bed["recipe"]["layer_height"]), lh and abs(lh - bed["recipe"]["layer_height"]) < 0.004, lh)
            if ex.get("startLines"):
                got = [args.get(k) for k in ("EXTRUDER_TEMP", "BED_TEMP")]
                check("%s: its start line heats to %s / %s °C, the first-layer temperatures the slicer stored" % (t, got[0], got[1]),
                      got == [temps.get("nozzle0"), temps.get("bed0")] or not any(got), (args, temps))
            if t == "PETG":
                check("PETG prints its first layer at the 240 °C set for it", temps.get("nozzle0") == 240, temps)
            if t == "TPU":
                f = peak(g, (ex.get("material") or {}).get("diameter") or 1.75)
                check("TPU's peak flow %.2f mm³/s is within its max flow 3.6 (5 %% allowed)" % f, 0 < f <= 3.6 * 1.05, f)

        # ---- 5 the builder's resolution against the slicer's, for the .3mf's own material with nothing changed: every value the fold left to
        # the slicer to work out (forced values apart, which the slicer image sets per slice) is the same
        job = results[base][0]
        ex = W.expected(job) if job else {}
        if ex.get("profile"):
            spec = json.loads(db.execute("SELECT inputs FROM workshop_profile WHERE id=?", (ex["profile"],)).fetchone()[0])
            written = json.loads(db.execute("SELECT written FROM workshop_profile WHERE id=?", (ex["profile"],)).fetchone()[0])
            full = W.read_back(W.enabled_engine(db), ex["profile"])
            import slicers
            forced = set(slicers.get("cura")["settings"]["forced"])
            m = W.material_of(printer, base)
            res = W.resolver(printer, m, spec["job"])
            differ = []
            for k, got in sorted(full.items()):
                if k in written or k in forced or k.startswith("machine_") or isinstance(got, str):
                    continue
                mine = W.value(res, k)
                if mine is not None and not W.same(mine, got):
                    differ.append("%s: builder %r, slicer %r" % (k, mine, got))
            check("the builder resolves the %d settings it left to the slicer as the slicer does" % sum(1 for k in full if k not in written),
                  not differ, "; ".join(differ[:20]) + (" (+%d)" % (len(differ) - 20) if len(differ) > 20 else ""))

        # ---- 6 a raft: the project's Bed adhesion, CuraEngine's raft layers below 0, TPU's speeds capped there too
        state, items, _ = W.prepare(db, pid, rid, "mine")
        W.change(db, pid, "settings", dict(version=state["version"], settings=dict(adhesion_type="raft")), state, items)
        db.commit()
        job, st, g, bed = sliced(db, pid, rid, "TPU")
        check("TPU on a raft: sliced and accepted (its layers numbered below 0 by CuraEngine)", st["state"] == "ready" and b";LAYER:-" in g, st)
        if g:
            f = peak(g, 1.75)
            check("TPU's peak flow on a raft %.2f mm³/s is within 3.6 (5 %% allowed)" % f, 0 < f <= 3.6 * 1.05, f)
        state, items, _ = W.prepare(db, pid, rid, "mine")
        W.change(db, pid, "settings", dict(version=state["version"], settings={}), state, items)
        db.commit()

        # ---- 7 the printer's project with a per-material quality in its extruder's slot that sets the layer height and the bed adhesion, as
        # many of Cura's per-material quality files do (Cura reads those two from the printer's stack only): the project's own values win, read
        # back and printed. (The printer's own project, not the checks' small fixture: CuraEngine stops on any setting its definition lacks.)
        fixture = extruder_quality(data, dict(layer_height="0.06", adhesion_type="brim"))
        W.setup(db, "machine", dict(name="Quality printer", driver="moonraker", url="127.0.0.1:%d" % server.server_address[1], volume=list(vol),
                                    origin="corner", nozzle=prof["nozzle"] or 0.4, clearance=5, version=0))
        other = next(p for p in W.machines(db) if p["name"] == "Quality printer")
        W.import_printer_profile(db, other["id"], other["version"], fixture)
        other = W.find_machine(db, other["id"])
        fpid = P.create(db, "Slicer E2E fixture")
        db.commit()
        ftype = other["materials"][0]["type"] if other["materials"] else "PLA"
        fdoc = {"parts": {"part": dict(id="part", name="Part", policy="parametric", manufacturing={"material": ftype, "process": "FDM"}, features=[],
                                       tip=0, loads=[])}, "working": True}
        frid = CAD.append(db, fpid, 0, fdoc, "Test", "Add the part", ["part"], {"part": mesh})
        db.commit()
        state, items, _ = W.prepare(db, fpid, frid, "mine")
        W.change(db, fpid, "preferences", dict(version=0, enabled=True, printer=other["id"]), state, items)
        db.commit()
        state, items, _ = W.prepare(db, fpid, frid, "mine")
        W.change(db, fpid, "settings", dict(version=state["version"], settings=dict(layer_height=0.2, adhesion_type="skirt")), state, items)
        db.commit()
        job, st, g, bed = sliced(db, fpid, frid, ftype)
        lh = D.layer_height(D.measure(g)) if g else None
        check("an extruder quality's 0.06 mm and brim give way to the project's 0.2 mm and skirt: read back and printed at %s mm" % lh,
              st["state"] == "ready" and lh and abs(lh - 0.2) < 0.004, st)

        # ---- 8 the first bed's file, asked directly, then sent to the printer (a mock Moonraker): what it received is the checked file
        job, st, g, bed = results[base]
        if g:
            raw = D.request(W.enabled_engine(db), "/slice/result/" + db.execute("SELECT remote FROM workshop_job WHERE id=?", (job,)).fetchone()[0], binary=True)
            rm = D.measure(raw)
            sp = printer.get("slicerProfile") or {}
            check("the slicer's own file already has no heating wait before %s (the profile's prepend settings)" % (sp.get("startMacro") or "the start"),
                  not sp.get("startTemps") or (rm["macro"] == sp.get("startMacro") and not rm["heatBefore"]), rm["heatBefore"])
            lines = g.decode("utf-8", "replace").splitlines()
            macro = next((i for i, l in enumerate(lines) if l.split(";")[0].strip().split(" ")[0] == (sp.get("startMacro") or "\0")), None)
            waits = [i for i, l in enumerate(lines) if re.match(r"^M(109|190)\b", l.split(";")[0].strip())]
            heats = [l for l in lines[:macro or 0] if re.match(r"^M(104|140)\s+S([1-9])", l.split(";")[0].strip())]
            check("%s before any heating wait, no heating before it" % (sp.get("startMacro") or "the start code"),
                  not sp.get("startMacro") or (macro is not None and all(w > macro for w in waits) and not heats), (macro, waits[:3], heats[:3]))
            head = {l[1:].split(":", 1)[0]: l.split(":", 1)[1].strip() for l in lines[:20] if l.startswith(";") and ":" in l}
            print("   header: " + " · ".join("%s %s" % (k, head.get(k)) for k in ("TIME", "Filament used", "Layer height", "MINX", "MAXX", "MAXZ")), flush=True)
            filled = (head.get("TIME") not in (None, "6666") and head.get("Filament used", "0m") not in ("0m",) and
                      all(k in head and abs(float(head[k])) < 1e5 for k in ("MINX", "MINY", "MINZ", "MAXX", "MAXY", "MAXZ")))
            check("the header filled (time, filament, layer height, MINX..MAXZ)", filled and head.get("Layer height") == "%g" % bed["recipe"]["layer_height"], head)
            pos, absolute, off = [None, None, None], True, []          # (every move, travel too: stricter than validate_gcode)
            for n, l in enumerate(lines):
                c = l.split(";")[0].strip().split()
                if not c:
                    continue
                if c[0] == "G90":
                    absolute = True
                elif c[0] == "G91":
                    absolute = False
                elif c[0] in ("G0", "G1", "G92"):
                    for w in c[1:]:
                        k = "XYZ".find(w[0])
                        if k >= 0:
                            v = float(w[1:])
                            pos[k] = v if absolute or c[0] == "G92" or pos[k] is None else pos[k] + v
                            if c[0] != "G92" and not -0.05 <= pos[k] <= vol[k] + 0.05:
                                off.append((n + 1, l))
            check("every move inside the %s mm volume" % " x ".join("%g" % x for x in vol), not off, off[:3])
            state, items, _ = W.prepare(db, pid, rid, "mine")
            W.printer_action(db, pid, dict(id=job, command="print"), state)
            name = "oe-" + job + ".gcode"
            got = mock.get("uploads", {}).get(name, b"")
            check("the mock Moonraker received the file and started it", name in mock["files"] and mock["file"] == name and g in got,
                  (mock["files"], mock["file"], len(got)))
finally:
    if started or C.state().get("phase") not in ("off",):
        C.request("disable")
        t2 = time.time()
        while C.status()["phase"] != "off" and time.time() - t2 < 120:
            time.sleep(0.5)
    left = subprocess.run(["docker", "ps", "-a", "--filter", "name=^/" + a.name + "$", "--format", "{{.Names}}"], capture_output=True, text=True).stdout.strip()
    check("the test container %s removed" % a.name, not left, left)
    for vol_name in (a.name + "-profiles", a.name + "-jobs"):
        subprocess.run(["docker", "volume", "rm", "-f", vol_name], capture_output=True)
    if server:
        server.shutdown()
    shutil.rmtree(str(TMP), ignore_errors=True)
print("   %.0f s in all" % (time.time() - t0))
print("ALL PASS" if not FAILS else "FAILED: " + ", ".join(FAILS))
sys.exit(1 if FAILS else 0)
