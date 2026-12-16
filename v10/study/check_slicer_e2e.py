#!/usr/bin/env python3
"""check_slicer_e2e.py (12 Dec) — ONE real run of the platform's slicing path on this computer: the slicer set up by the guided setup
(workshop_cura.py) from an image already built, a printer whose Cura project becomes the slicer's profile, a part sliced through the bed plan
(workshop.slice_bed and poll), the G-code checked (validate_gcode and the questions below) and sent to a mock Moonraker printer. A throwaway data
folder; the container it starts is removed at the end (never one it did not start).
  python3 v10/study/check_slicer_e2e.py --image IMAGE --profile PRINTER.3mf --stl PART.stl [--name curaengine-api-test] [--port 8012]
      [--keep OUT.gcode]
What it answers, with the printer's own numbers read from its profile: the layers are the profile's; the start macro comes before any heating
wait (none before it when the macro takes the temperatures); the header is filled (time, filament, layer height, MINX..MAXZ, no placeholder);
every move, travel too, is inside the printer's volume; the mock printer received exactly the checked file. PASS/FAIL lines, exit 0 when all pass."""
import argparse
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
ap.add_argument("--keep", default="")
a = ap.parse_args()
if a.name in ("curaengine-api", "own-everything-cura"):
    sys.exit("Refused: this check only starts and removes a container of its own (choose another --name).")

HERE = Path(__file__).resolve().parent
TMP = Path(tempfile.mkdtemp(prefix="slicer-e2e-"))
os.environ.update(BOARD_WORK_DATA=str(TMP / "data"), BOARD_SLICER_IMAGE=a.image, BOARD_SLICER_NAME=a.name, BOARD_SLICER_PORT=str(a.port),
                  BOARD_ENGINES=str(TMP / "engines"))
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
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else " · " + str(detail)[:600]), flush=True)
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

    # ---- 2 a printer (a mock Moonraker with the profile's volume) and its Cura project, which becomes the slicer's profile too
    data = Path(a.profile).read_bytes()
    prof = W.read_3mf_profile(data)
    vol = prof["volume"]
    server, mock = mock_moonraker.serve(0, size=tuple(vol), nozzle=prof["nozzle"] or 0.4)
    with P.database() as db:
        W.schema(db)
        W.setup(db, "machine", dict(name="E2E printer", driver="moonraker", url="127.0.0.1:%d" % server.server_address[1], profiles={"PLA": ""},
                                    volume=list(vol), origin="corner", nozzle=prof["nozzle"] or 0.4, clearance=5, version=0))
        printer = W.machines(db)[0]
        r = W.import_printer_profile(db, printer["id"], printer["version"], data)["result"]["profile"]
        printer = W.machines(db)[0]
        check("the printer's Cura project became the slicer's profile, set for its filament", r.get("engineProfile") and
              printer["profiles"].get("PLA") == r["engineProfile"], (r, printer["profiles"]))
        check("its profile read the Cura way: %s mm layers, start macro %s" % (r["layerHeight"], r["startMacro"] or "none"),
              r["layerHeight"] and r["volume"] == vol, r)

        # ---- 3 a project with the part, its bed planned for this printer, sliced through the platform's path
        pid = P.create(db, "Slicer E2E")
        db.commit()
        doc = {"parts": {"part": dict(id="part", name="Part", policy="parametric", manufacturing={"material": "PLA", "process": "FDM"},
                                      features=[], tip=0, loads=[])}, "working": True}
        rid = CAD.append(db, pid, 0, doc, "Test", "Add the part", ["part"], {"part": stl_mesh(a.stl)})
        db.commit()
        state, items, _ = W.prepare(db, pid, rid, "mine")
        W.change(db, pid, "preferences", dict(version=0, enabled=True, printer=printer["id"]), state, items)
        state, items, machine = W.prepare(db, pid, rid, "mine")
        bed = state["beds"][0]
        check("the bed's recipe takes the profile's layer height (%s mm)" % r["layerHeight"], abs(bed["recipe"]["layer_height"] - r["layerHeight"]) < 1e-6,
              bed["recipe"])
        job = W.slice_bed(db, pid, dict(bed=0, stamp=bed["stamp"]), state, items, machine)["id"]
        t1 = time.time()
        while True:
            try:
                st = W.poll(db, pid, job)
            except ValueError as exc:
                st = dict(state="failed", message=str(exc))
            if st["state"] not in ("starting", "slicing") or time.time() - t1 > 900:
                break
            time.sleep(2)
        check("sliced through the platform's path and accepted (validate_gcode)", st["state"] == "ready", st)
        print("   slicing took %.0f s" % (time.time() - t1), flush=True)
        g = W.gfile(job).read_bytes()
        # the slicer's own file, before the platform finishes it: the profile alone (cura_profile.fold) already keeps CuraEngine from heating
        # and waiting before the start macro when the macro takes the temperatures; finish_gcode's removal is the second guard
        remote = db.execute("SELECT remote FROM workshop_job WHERE id=?", (job,)).fetchone()[0]
        raw = D.request(W.enabled_engine(db), "/slice/result/" + remote, binary=True)
        rm = D.measure(raw)
        check("the slicer's own file already has no heating wait before %s (the profile's prepend settings)" % (r["startMacro"] or "the start"),
              not r["startTemps"] or (rm["macro"] == r["startMacro"] and not rm["heatBefore"]), rm["heatBefore"])
        if a.keep:
            Path(a.keep).write_bytes(g)

        # ---- 4 the G-code, asked directly
        m = D.measure(g, dict(volume=vol, origin="corner"))
        lh = D.layer_height(m)
        check("layers: %s mm, the profile's %s mm (%d layers)" % (lh, r["layerHeight"], len(m["layers"])), lh and abs(lh - r["layerHeight"]) < 0.004, lh)
        lines = g.decode("utf-8", "replace").splitlines()
        macro = next((i for i, l in enumerate(lines) if l.split(";")[0].strip().split(" ")[0] == (r["startMacro"] or "\0")), None)
        waits = [i for i, l in enumerate(lines) if re.match(r"^M(109|190)\b", l.split(";")[0].strip())]
        heats = [l for l in lines[:macro or 0] if re.match(r"^M(104|140)\s+S([1-9])", l.split(";")[0].strip())]
        check("%s before any heating wait, no heating before it" % (r["startMacro"] or "the start code"),
              macro is not None and all(w > macro for w in waits) and not heats, (macro, waits[:3], heats[:3]))
        head = {l[1:].split(":", 1)[0]: l.split(":", 1)[1].strip() for l in lines[:20] if l.startswith(";") and ":" in l}
        print("   header: " + " · ".join("%s %s" % (k, head.get(k)) for k in ("TIME", "Filament used", "Layer height", "MINX", "MAXX", "MAXZ")), flush=True)
        filled = (head.get("TIME") not in (None, "6666") and head.get("Filament used", "0m") not in ("0m",) and
                  all(k in head and abs(float(head[k])) < 1e5 for k in ("MINX", "MINY", "MINZ", "MAXX", "MAXY", "MAXZ")))
        check("the header filled (time, filament, layer height, MINX..MAXZ)", filled and head.get("Layer height") == "%g" % r["layerHeight"], head)
        # every move, travel too, anywhere in the file (stricter than validate_gcode, which lets the printer's own start code travel off the bed)
        pos, absolute, off = [None, None, None], True, []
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

        # ---- 5 sent to the printer (a mock Moonraker): what it received is the checked file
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
