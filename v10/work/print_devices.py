"""Local workshop adapters for the CuraEngine API, Moonraker and OctoPrint."""

import http.client
import ipaddress
import json
import math
import os
import re
import secrets
import socket
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote, urlsplit


def endpoint(value):
    raw = str(value or "").strip()
    u = urlsplit(raw if "://" in raw else "http://" + raw)
    if (
        u.scheme not in ("http", "https")
        or u.username
        or u.password
        or u.query
        or u.fragment
        or u.path not in ("", "/")
    ):
        raise ValueError("Enter the local IP address and optional port.")
    host = u.hostname
    if host == "localhost":
        host = "127.0.0.1"
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        raise ValueError("Use the numerical IP address on your local network.")
    allowed = (
        "10.0.0.0/8",
        "172.16.0.0/12",
        "192.168.0.0/16",
        "127.0.0.0/8",
        "fc00::/7",
        "::1/128",
    )
    if not any(ip in ipaddress.ip_network(n) for n in allowed):
        raise ValueError("Use a local network address.")
    name = "[" + str(ip) + "]" if ip.version == 6 else str(ip)
    return u.scheme + "://" + name + (":" + str(u.port) if u.port else "")


class DeviceResponseError(ValueError):
    def __init__(self,status):
        self.status=status
        super().__init__(f"The device returned HTTP {status}. Check its address, profile and API key.")


def request(device, path, method="GET", fields=None, file=None, payload=None, binary=False, timeout=None):
    base = urlsplit(endpoint(device["url"]))
    cls = http.client.HTTPSConnection if base.scheme == "https" else http.client.HTTPConnection
    conn = cls(base.hostname, base.port, timeout=timeout or (40 if file or binary else 8))
    headers = {}
    data = None
    if device.get("key"):
        headers["X-Api-Key"] = device["key"]
    if file or fields:
        boundary = "cad-" + secrets.token_hex(18)
        pieces = []
        for k, v in (fields or {}).items():
            pieces.append(
                (
                    "--"
                    + boundary
                    + '\r\nContent-Disposition: form-data; name="'
                    + k
                    + '"\r\n\r\n'
                    + str(v)
                    + "\r\n"
                ).encode()
            )
        if file:
            k, name, content = file
            pieces.extend(
                [
                    (
                        "--"
                        + boundary
                        + '\r\nContent-Disposition: form-data; name="'
                        + k
                        + '"; filename="'
                        + name
                        + '"\r\nContent-Type: application/octet-stream\r\n\r\n'
                    ).encode(),
                    content,
                    b"\r\n",
                ]
            )
        pieces.append(("--" + boundary + "--\r\n").encode())
        data = b"".join(pieces)
        headers["Content-Type"] = "multipart/form-data; boundary=" + boundary
    elif payload is not None:
        data = json.dumps(payload).encode()
        headers["Content-Type"] = "application/json"
    try:
        conn.request(method, path, data, headers)
        r = conn.getresponse()
        if not 200 <= r.status < 300:
            r.read(4096)
            raise DeviceResponseError(r.status)
        limit = 96 * 1024**2 if binary else 4 * 1024**2
        content = r.read(limit + 1)
        if len(content) > limit:
            raise ValueError("Result too large. Split this bed.")
        if binary:
            return content
        return json.loads(content) if content else {}
    except (OSError, http.client.HTTPException) as exc:
        raise ValueError("Device unavailable. Check its address and Wi-Fi connection.") from exc
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError("Unexpected device response. Check the API type and port.") from exc
    finally:
        conn.close()


def profile_check(engine, printer, material):
    name = printer["profiles"].get(material)
    if not name:
        raise ValueError("Assign a Cura profile to this filament in Workshop settings.")
    profile = request(engine, "/profiles/" + quote(name, safe=""))
    if profile.get("id") != name:
        raise ValueError("This Cura profile is unavailable.")
    for key, setting in zip(
        ("build_width", "build_depth", "build_height", "nozzle_size"),
        [*printer["volume"], printer["nozzle"]],
    ):
        value = profile.get(key)
        if value is not None and (
            not math.isfinite(float(value)) or abs(float(value) - setting) > 0.02
        ):
            raise ValueError("Cura profile and workshop printer dimensions or nozzle differ.")
    return name


def _seconds(value):
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) and value >= 0 else None


def _count(value):
    value = _seconds(value)
    return int(value) if value else None


def telemetry(machine, timeout=None):
    """the printer now: its state, the file it has, how far in % and (15 Dec) the
    time: how long it has printed (s, pauses and heating left out), what its file says the whole print takes when the printer reads that out
    (Creality's K2 series: the print's own record; OctoPrint: the job), its own time left when it gives one, the layer it is on of how many.
    remaining() turns these into the time left."""
    if machine["driver"] == "moonraker":
        status = request(machine, "/printer/objects/query?print_stats&virtual_sdcard", timeout=timeout)["result"][
            "status"
        ]
        ps, sd = status["print_stats"], status.get("virtual_sdcard") or {}
        info, meta = ps.get("info") or {}, (sd.get("cur_print_data") or {}).get("metadata") or {}
        fraction = min(1.0, _seconds(sd.get("progress")) or 0.0)
        return dict(
            state=ps.get("state", "unknown"),
            file=ps.get("filename", ""),
            progress=round(100 * fraction),
            fraction=fraction,
            printed=_seconds(ps.get("print_duration")),
            estimate=_seconds(meta.get("estimated_time")),
            left=None,
            layer=_count(info.get("current_layer") or sd.get("layer")),
            layers=_count(info.get("total_layer") or sd.get("layer_count") or meta.get("layer_count")),
        )
    s = request(machine, "/api/job", timeout=timeout)
    job, p = s.get("job") or {}, s.get("progress") or {}
    f = job.get("file") or {}
    fraction = min(1.0, (_seconds(p.get("completion")) or 0.0) / 100)
    return dict(
        state=str(s.get("state", "unknown")).lower(),
        file=f.get("path") or f.get("name") or "",
        progress=round(100 * fraction),
        fraction=fraction,
        printed=_seconds(p.get("printTime")),
        estimate=_seconds(job.get("estimatedPrintTime")),
        left=_seconds(p.get("printTimeLeft")),
        layer=None,
        layers=None,
    )


def remaining(t, estimate=None):
    """(15 Dec) a print's time left in s, or None: the printer's own when it gives one; else what its file says the print takes (the printer's
    reading, else `estimate`: our own file's ;TIME:) less the time printed, leaning on what the progress says from a tenth on (the slicer's
    figure drifts on a long print; the progress alone is wild at the start)"""
    if t.get("left") is not None:
        return round(t["left"])
    est, printed, fraction = t.get("estimate") or estimate, t.get("printed"), t.get("fraction") or 0.0
    if printed is None:
        return round(est) if est else None
    by_file = max(0.0, est - printed) if est else None
    by_progress = printed / fraction - printed if fraction >= 0.1 and printed > 0 else None
    if by_file is None or by_progress is None:
        return None if by_file is None and by_progress is None else round(by_file if by_progress is None else by_progress)
    lean = min(1.0, (fraction - 0.1) / 0.8)          # (none at 10 %, all at 90 %)
    return round(by_file * (1 - lean) + by_progress * lean)


def gcode_facts(path):
    """(15 Dec) what a sliced file says: the print's time (s) and its filament (m), from the header finish_gcode wrote (Cura's ;TIME: and
    ;Filament used:, the figures the printer's own screen shows); (19 Dec) its layers (CuraEngine's ;LAYER_COUNT:, after the start G-code);
    {} for a file without them"""
    try:
        with open(path, "rb") as f:
            head = f.read(65536)
    except OSError:
        return {}
    out = {}
    lines = head.splitlines()
    for line in lines[:150]:
        key, _, value = line.partition(b":")
        if key == b";TIME" and "time" not in out:
            out["time"] = _count(value.strip().decode("ascii", "replace"))
        elif key == b";Filament used" and "filament" not in out:          # (one figure per extruder: "1.2m, 0m")
            metres = [_seconds(x.strip().rstrip(b"m").decode("ascii", "replace")) for x in value.split(b",")]
            out["filament"] = round(sum(m for m in metres if m), 3) if any(metres) else None
    count = next((line[len(b";LAYER_COUNT:"):].strip() for line in lines if line.startswith(b";LAYER_COUNT:")), b"")
    if count.isdigit():
        out["layers"] = int(count)
    return {k: v for k, v in out.items() if v}


DENSITY = {"PLA": 1.24, "PETG": 1.27, "PET": 1.27, "ABS": 1.04, "ASA": 1.07, "TPU": 1.21, "PA": 1.14, "NYLON": 1.14, "PC": 1.2, "PVA": 1.23, "HIPS": 1.04}


def grams(metres, material="", diameter=1.75, density=None):
    """(15 Dec) a filament length's weight in g: its cross-section (the printer's filament diameter) times the material's own density when its
    record has one, else a density by its name (PLA's when the material is not known)"""
    if not (type(density) in (int, float) and math.isfinite(density) and density > 0):
        name = re.sub(r"[^A-Z]", "", str(material or "").upper())
        density = next((d for k, d in sorted(DENSITY.items(), key=lambda kv: -len(kv[0])) if name.startswith(k)), DENSITY["PLA"])
    if not (type(diameter) in (int, float) and math.isfinite(diameter) and diameter > 0):
        diameter = 1.75
    return round(metres * 1000 * math.pi * (diameter / 2) ** 2 / 1000 * density, 1)


def limits(machine):
    """a printer's heater limits in °C, {'nozzle': .., 'bed': ..}, each None when unknown: its maker's published maximum for its model
    (manufacturing/printers.json), else what its Klipper reports less 10 (Klipper's max_temp is where it shuts the heater down, not a printing
    temperature)"""
    found = (machine or {}).get("found") or {}
    ser = series((machine or {}).get("series", "")) or {}
    spec = next((m for m in ser.get("models", []) if m["name"] == ((machine or {}).get("model") or found.get("model"))), {})
    out = {}
    for heater, key in (("nozzle", "maxNozzleC"), ("bed", "maxBedC")):
        if type(spec.get(key)) in (int, float):
            out[heater] = float(spec[key])
        elif type(found.get(key)) in (int, float) and math.isfinite(found[key]):
            out[heater] = float(found[key]) - 10
        else:
            out[heater] = None
    return out


def send(machine, name, data):
    if machine["driver"] == "moonraker":
        result = request(
            machine, "/server/files/upload", "POST", {"root": "gcodes"}, ("file", name, data)
        )
        if result.get("item", {}).get("path") != name:
            raise ValueError("Printer did not confirm the uploaded file.")
        request(
            machine, "/printer/print/start?filename=" + quote(name, safe=""), "POST", payload={}
        )
    else:
        result = request(
            machine,
            "/api/files/local",
            "POST",
            {"select": "true", "print": "true"},
            ("file", name, data),
        )
        if result.get("files", {}).get("local", {}).get("path") != name:
            raise ValueError("Printer did not confirm the uploaded file.")


def control(machine, action):
    if action not in ("pause", "resume", "cancel"):
        raise ValueError("Unknown printer control.")
    if machine["driver"] == "moonraker":
        request(machine, "/printer/print/" + action, "POST", payload={})
    else:
        request(
            machine,
            "/api/job",
            "POST",
            payload={"command": "cancel"}
            if action == "cancel"
            else {"command": "pause", "action": action},
        )


# ---- (12 Dec) print-ready G-code: what the sliced file does, measured in one pass (measure), its header filled after slicing as Cura's front end
# fills it (finish_gcode), and what the workshop refuses to send (validate_gcode), each with a plain reason. 'expect' is what the slice asked for,
# kept with the job: {layer: the layer height in mm, startMacro: the printer's start macro ('START_PRINT'), startTemps: its start G-code passes
# the temperatures to the printer}; a slice from a profile the workshop made adds what the slicer stored (workshop.ensure_profile's read-back):
# {profile, material: {type, name, density, diameter}, temps: {nozzle0, nozzle, bed0, bed, coolMin}, startLines: [{template, keys, values}],
# maxFlow}.
TEMP_CMD = re.compile(rb"^M(104|109|140|190)$")
PREPEND = re.compile(rb"^M(104|105|109|140|190)\b")
MACRO_WORD = re.compile(rb"^[A-Z][A-Z0-9_]{2,}$")
TEMP_ARG = re.compile(rb"(TEMP|HOTEND|NOZZLE|EXTRUDER|BED)\w*=\s*[0-9]", re.I)
_TOKEN = re.compile(rb"([XYZEF])([-+]?(?:[0-9]+\.?[0-9]*|\.[0-9]+))")
_SENTINEL = 2.0e6                                                     # (CuraEngine's header before the front end fills it: MINX:2.14748e+06)


def measure(data, machine=None):
    """One pass over the G-code: the height of each layer, the extruded box, the filament (mm), the print time (s), the start macro and what
    heats before it, and the first move off the machine's volume (machine: its volume and origin). Inside the layers every move is checked, and
    every extrusion anywhere; the printer's own start code may travel off the bed (a purge position), as its maker wrote it.
    Also: every heater command's value with the layer it is in (temps: (layer, 'M104', °C, line); layer -1 is the start section, 0 the first
    layer CuraEngine prints, a raft's base included, whatever number it gives it), the start section's lines (start: (line, code)), the lines
    whose code still has a brace (braces: (line, code), the first 50), and the fastest filament feed of an extrusion move of 1 mm or more
    after the start section (peak: (mm of filament per s, line), F carried from move to move as the firmware does)."""
    if b"\0" in data:
        raise ValueError("The slicer returned a damaged file (binary data in the G-code). Slice again.")
    out = dict(layers=[], box=None, filament=0.0, time=None, macro=None, macroLine=b"", heatBefore=[], outside=None, extruded=False,
               header={}, generated=None, arcs=False, temps=[], start=[], braces=[], peak=None)
    limits = machine["volume"] if machine else None
    low = [-v / 2 if i < 2 and machine["origin"] == "center" else 0 for i, v in enumerate(limits)] if machine else None
    position = [None, None, None]
    absolute, relative_e, e = True, False, 0.0
    active, layer_z = False, None
    ordinal, feed = -1, None
    box = [[math.inf] * 3, [-math.inf] * 3]
    for n, raw in enumerate(data.splitlines()):
        if raw.startswith(b";"):
            if raw.startswith(b";LAYER:"):
                if layer_z is not None:
                    out["layers"].append(layer_z)
                layer_z, active = None, True
                ordinal += 1
            elif raw.startswith(b";TIME_ELAPSED:"):
                try:
                    out["time"] = float(raw.split(b":", 1)[1])
                except ValueError:
                    pass
            elif out["generated"] is None and raw.startswith(b";Generated with"):
                out["generated"] = n
            elif out["generated"] is None and not active and b":" in raw:
                k, _, v = raw[1:].partition(b":")
                out["header"].setdefault(k.decode("ascii", "replace").strip(), v.decode("ascii", "replace").strip())
            continue
        text = raw.partition(b";")[0]
        code = text.strip().split(None, 1)
        if not code:
            continue
        op = code[0]
        if (b"{" in text or b"}" in text) and len(out["braces"]) < 50:
            out["braces"].append((n + 1, text.strip().decode("ascii", "replace")))
        if not active:
            out["start"].append((n + 1, text.strip().decode("ascii", "replace")))
        if TEMP_CMD.match(op):
            s = re.search(rb"\s[SR]([0-9]+(?:\.[0-9]*)?|\.[0-9]+)", text)
            if s:
                out["temps"].append((ordinal, op.decode(), float(s.group(1)), n + 1))
        if not active and out["macro"] is None:
            if MACRO_WORD.match(op) and not re.match(rb"^[GMT][0-9]", op):
                out["macro"], out["macroLine"] = op.decode("ascii", "replace"), raw.strip()
            elif TEMP_CMD.match(op):
                s = re.search(rb"\s[SR]([0-9.]+)", raw.partition(b";")[0])
                if op in (b"M109", b"M190") or (s and float(s.group(1)) > 0):
                    out["heatBefore"].append(raw.partition(b";")[0].strip().decode("ascii", "replace"))
        if op == b"M82":
            relative_e = False
        elif op == b"M83":
            relative_e = True
        elif op == b"G90":
            absolute = True
        elif op == b"G91":
            absolute = False
        elif op in (b"G2", b"G3", b"G02", b"G03", b"G20") and active:
            out["arcs"] = True
        elif op in (b"G92", b"G0", b"G00", b"G1", b"G01") and len(code) > 1:
            vals = {k: float(v) for k, v in _TOKEN.findall(code[1])}
            if b"F" in vals and op != b"G92":
                feed = vals[b"F"]
            before = position.copy()
            for i, k in enumerate((b"X", b"Y", b"Z")):
                if k in vals:
                    if not absolute and op != b"G92" and position[i] is None:
                        if active:
                            raise ValueError("The G-code moves relative to a position it never set: the workshop cannot check that it stays on "
                                             "the bed.")
                        continue
                    position[i] = vals[k] if absolute or op == b"G92" else position[i] + vals[k]
            delta = 0.0
            if b"E" in vals:
                delta = vals[b"E"] if relative_e else vals[b"E"] - e
                e = vals[b"E"] if op == b"G92" or not relative_e else e + vals[b"E"]
                if op == b"G92":
                    delta = 0.0
                out["filament"] += delta if active else 0.0          # (as CuraEngine counts it: the print, not the start code's purge)
            if op == b"G92":
                continue
            extruding = delta > 0 and (b"X" in vals or b"Y" in vals)
            if extruding and active and any(v is None for v in before + position):
                raise ValueError("The G-code extrudes from a position it never set: the workshop cannot check that it stays on the bed.")
            if limits and out["outside"] is None and (extruding or (active and any(k in vals for k in (b"X", b"Y", b"Z")))):
                for point in (before, position) if extruding else (position,):
                    for i, v in enumerate(point):
                        if v is not None and not low[i] - 0.05 <= v <= low[i] + limits[i] + 0.05 and out["outside"] is None:
                            out["outside"] = ("XYZ"[i], v, n + 1, extruding)
            if extruding and active:
                out["extruded"] = True
                if layer_z is None:
                    layer_z = position[2]
                for p in (before, position):
                    for i in range(3):
                        box[0][i], box[1][i] = min(box[0][i], p[i]), max(box[1][i], p[i])
                length = math.dist(before, position)
                if length >= 1 and feed and feed > 0:
                    rate = delta * feed / 60 / length
                    if out["peak"] is None or rate > out["peak"][0]:
                        out["peak"] = (rate, n + 1)
    if layer_z is not None:
        out["layers"].append(layer_z)
    if out["extruded"]:
        out["box"] = box
    return out


def layer_height(m):
    """the layer height the G-code prints: the most common step between its layers, the first layer apart"""
    z = m["layers"]
    steps = [round(b - a, 3) for a, b in zip(z[1:], z[2:]) if b > a] or [round(b - a, 3) for a, b in zip(z, z[1:]) if b > a]
    return max(sorted(set(steps)), key=steps.count) if steps else None


def finish_gcode(data, expect=None):
    """(12 Dec) What Cura's front end does to CuraEngine's file, done here. The header's placeholders (';TIME:6666', ';Filament used: 0m',
    ';MINX:2.14748e+06'...) are replaced by the print's time, filament, layer height and extruded box, so Moonraker and OctoPrint show the right
    estimates. When the printer's start G-code passes the temperatures to the printer (expect['startTemps']), the heat-and-wait block CuraEngine
    writes right before it (M140, M190, M104, M109 between ';Generated with' and the extrusion mode) is removed: Cura's front end never asks for
    it then (the profile tells CuraEngine the same: cura_profile.fold; this keeps a profile made before that right too)."""
    expect = expect or {}
    lines = data.split(b"\n")
    gen = next((i for i, l in enumerate(lines[:80]) if l.startswith(b";Generated with")), None)
    if expect.get("startTemps") and gen is not None:
        i, drop = gen + 1, set()
        while i < len(lines) and i < gen + 16:
            code = lines[i].partition(b";")[0].strip()
            if code and not PREPEND.match(code):
                break
            if code:
                drop.add(i)
            i += 1
        if drop and i < len(lines) and re.match(rb"^M8[23]\b", lines[i].strip()):
            lines = [l for j, l in enumerate(lines) if j not in drop]
    data = b"\n".join(lines)
    m = measure(data)
    if not m["extruded"]:
        return data
    (x0, y0, z0), (x1, y1, z1) = m["box"]
    lh = layer_height(m)
    fields = [("TIME:", "%d" % round(m["time"]) if m["time"] else None), ("Filament used: ", "%.6gm" % (m["filament"] / 1000.0)),
              ("Layer height: ", "%g" % lh if lh else None), ("MINX:", "%.3f" % x0), ("MINY:", "%.3f" % y0), ("MINZ:", "%.3f" % z0),
              ("MAXX:", "%.3f" % x1), ("MAXY:", "%.3f" % y1), ("MAXZ:", "%.3f" % z1)]          # (Cura's own spelling: Moonraker reads it so)
    head = data.split(b"\n", 60)
    rest = head.pop() if len(head) > 60 else None
    for key, value in fields:
        if value is None:
            continue
        line = (";" + key + value).encode()
        k = next((i for i, l in enumerate(head) if l.startswith((";" + key.rstrip()).encode())), None)
        if k is not None:
            head[k] = line
        else:
            head.insert(next((i + 1 for i, l in enumerate(head) if l.startswith(b";FLAVOR:")), 0), line)
    return b"\n".join(head + ([rest] if rest is not None else []))


def validate_gcode(data, machine, expect=None):
    """(12 Dec) Refuse, with a plain reason, G-code that is not ready for this printer: no layers or no extrusion, arcs or inches, a move off its
    volume, the slicer's placeholder header, a layer height other than the one the slice asked for (the printer profile's), heating and waiting
    before the printer's start macro when that macro takes the temperatures, or no start macro when the printer's profile has one; also what
    _material_problems finds (the material's temperatures and flow, braces left unexpanded, a heater over its limit). Every problem found is
    named, in one message."""
    expect = expect or {}
    if b";LAYER:" not in data:
        raise ValueError("The slicer returned no layered G-code. Slice again.")
    m = measure(data, machine)
    problems = []
    if m["arcs"]:
        problems.append("It uses arcs or inches: use a slicer profile with straight moves in millimetres (Arc Welder off).")
    if m["outside"]:
        axis, v, line, extruding = m["outside"]
        problems.append("%s at line %d goes to %s %.1f mm, off this printer's %s mm volume: check the printer's size, its origin (corner or "
                        "centre) and the brim." % ("An extrusion" if extruding else "A move", line, axis, v,
                                                   " x ".join("%g" % x for x in machine["volume"])))
    if not m["extruded"]:
        problems.append("The slicer produced no printable extrusion.")
    h = m["header"]
    if m["generated"] is not None:
        def bad(k):
            try:
                v = float(h.get(k, "nan"))
            except ValueError:
                return True
            return v != v or abs(v) >= _SENTINEL
        if ((h.get("TIME") == "6666" and abs((m["time"] or 0) - 6666) > 1) or h.get("Filament used", "0m").strip() in ("0m", "0")
                or any(bad(k) for k in ("MINX", "MINY", "MINZ", "MAXX", "MAXY", "MAXZ"))):
            problems.append("Its header still has the slicer's placeholders (print time, filament used, the print's size): the printer would "
                            "show wrong estimates.")
    want = expect.get("layer")
    if want and m["extruded"]:
        got = layer_height(m)
        if got is None or abs(got - float(want)) > 0.004:
            problems.append("It prints %s layers; the printer's profile asks for %g mm." % ("%g mm" % got if got else "irregular", float(want)))
    macro = expect.get("startMacro") or ""
    if macro and m["macro"] != macro:
        problems.append("The printer's start macro %s is not before the first layer." % macro)
    if m["macro"] and m["heatBefore"] and TEMP_ARG.search(m["macroLine"]):          # (12 Dec, the slicer check) only a macro that takes the temperatures
                                                                                    # heats the printer itself: 'M190 S{bed} / M109 S{nozzle} / PRINT_START', the
                                                                                    # owner's own heating before a macro without them, is a valid Klipper start
        problems.append("It heats and waits (%s) before %s, which heats the printer itself: a nozzle that probes the bed would ooze onto it."
                        % (", ".join(m["heatBefore"][:4]), m["macro"]))
    problems += _material_problems(m, machine, expect)
    if problems:
        profile = any(x in " ".join(problems) for x in ("layers;", "start macro", "heats and waits"))
        raise ValueError("Not ready to print. " + " ".join(problems) + (" Import the printer's Cura profile again (Settings > Workshop), then "
                         "slice again." if profile else " Slice again."))


PLACEHOLDER = re.compile(r"\{\s*(\w+)\s*(?:,\s*-?\d+\s*)?\}")


def _loose(chunk):
    """a literal piece of a start line as a pattern that ignores how much white space separates its words"""
    words = chunk.split()
    if not words:
        return r"\s*"
    return (r"\s*" if chunk[0].isspace() else "") + r"\s+".join(map(re.escape, words)) + (r"\s*" if chunk[-1].isspace() else "")


def start_line_pattern(template, values):
    """a start G-code line with {key} or {key, n} placeholders as a pattern that captures what each one became; its keys and, for each, the
    word before it (EXTRUDER_TEMP, or 'M109 S')"""
    line = template.split(";", 1)[0].strip()
    parts, keys, words, pos = [], [], [], 0
    for mt in PLACEHOLDER.finditer(line):
        before = line[pos:mt.start()]
        parts.append(_loose(before))
        v = values.get(mt.group(1))
        number = type(v) in (int, float)
        parts.append(r"(-?[0-9]+(?:\.[0-9]*)?)" if number else "(" + re.escape(str(v)) + ")")
        last = (before.split() or [""])[-1].rstrip("=")
        words.append(last if len(last) > 1 else (line.split() or [""])[0] + " " + last)
        keys.append(mt.group(1))
        pos = mt.end()
    parts.append(_loose(line[pos:]))
    return re.compile(r"\s*" + "".join(parts) + r"\s*$"), keys, words


def _heater(key):
    """'nozzle' or 'bed' for a setting a heater prints at (slicer_settings.json heaters), else ''"""
    import cura_settings
    return cura_settings.heater_of(key)


def _material_problems(m, machine, expect):
    """What a made profile promised that the file must show (expect from the slicer's read-back, workshop.ensure_profile): the start lines with
    the material's temperatures, the heating before the first layer when the start code takes none, the change after the first layer (a short
    layer may print cooler, down to cool_min_temperature), the peak volumetric flow against the material's max flow. Whatever the profile:
    none of Cura's template syntax left unexpanded (cura_profile.unexpanded: the printer would get it as it is; a RepRap firmware works out
    its own {expressions}), and no heater over the printer's limit (limits)."""
    problems = []
    mat = expect.get("material") or {}
    what = mat.get("type") or "This material"
    if m["braces"]:          # (only Cura's own template syntax: a RepRap firmware works out its {expressions} itself)
        import cura_profile
        left = cura_profile.unexpanded("\n".join(code for _, code in m["braces"]), m["header"].get("FLAVOR", ""))
        if left:
            problems.append("The printer's start or end G-code still has {…} the slicer could not fill (line %d): change it in Cura's Machine "
                            "Settings and replace its .3mf." % m["braces"][left[0][0] - 1][0])
    top = limits(machine) if machine else {}
    over = {}
    for layer, op, value, line in m["temps"]:
        heater = "bed" if op in ("M140", "M190") else "nozzle"
        if top.get(heater) is not None and value > top[heater] + 0.5 and heater not in over:
            over[heater] = "It heats the %s to %g °C (line %d); this printer's %s takes up to %g °C." % (heater, value, line, heater, top[heater])
    temps = expect.get("temps") or {}
    lines = expect.get("startLines") or []
    taken = set()
    for entry in lines:
        values = dict(zip(entry.get("keys") or [], entry.get("values") or []))
        pattern, keys, words = start_line_pattern(entry.get("template") or "", values)
        if not keys:
            continue
        taken.update(_heater(k) for k in keys)
        found = [(n, pattern.match(code)) for n, code in m["start"]]
        found = [(n, x) for n, x in found if x]
        if not found:
            problems.append("The start line %s is not in the file." % " ".join(entry["template"].split(";", 1)[0].split()[:1] + ["…"]))
            continue
        wrong = None
        for n, x in found:
            bad = []
            for key, word, got in zip(keys, words, x.groups()):
                want = values.get(key)
                if type(want) in (int, float):
                    value = float(got)
                    heater = _heater(key)
                    if heater and top.get(heater) is not None and value > top[heater] + 0.5 and heater not in over:
                        over[heater] = "It heats the %s to %g °C (%s, line %d); this printer's %s takes up to %g °C." % (
                            heater, value, word, n, heater, top[heater])
                    if abs(value - want) > 0.5:
                        bad.append("It heats the %s to %g °C (%s); %s on this printer is set to %g °C." % (heater, value, word, what, want)
                                   if heater else "Its start line has %g for %s; the profile has %g." % (value, key, want))
            if not bad:
                wrong = None
                break
            wrong = wrong or bad
        if wrong:
            problems += wrong
    problems += over.values()
    if temps:
        before = [t for t in m["temps"] if t[0] == -1]
        for heater, ops, first, then in (("nozzle", ("M104", "M109"), "nozzle0", "nozzle"), ("bed", ("M140", "M190"), "bed0", "bed")):
            if first not in temps:
                continue
            if heater not in taken:
                last = next((t for t in reversed(before) if t[1] in ops), None)
                if last is None and temps[first]:
                    problems.append("It does not heat the %s before the first layer; %s on this printer is set to %g °C." % (heater, what, temps[first]))
                elif last is not None and abs(last[2] - temps[first]) > 0.5:
                    problems.append("It heats the %s to %g °C before the first layer (line %d); %s on this printer is set to %g °C."
                                    % (heater, last[2], last[3], what, temps[first]))
            want = temps.get(then)
            if want is not None and abs(want - temps[first]) > 0.5:
                low = min(temps.get("coolMin", want), want) if heater == "nozzle" else want
                if not any(t[0] in (0, 1) and t[1] in ops and low - 0.5 <= t[2] <= want + 0.5 for t in m["temps"]):
                    problems.append("It never sets the %s to %g °C after the first layer; %s on this printer is set to %g °C."
                                    % (heater, want, what, want))
    max_flow = expect.get("maxFlow")
    if max_flow and m["peak"]:
        diameter = mat.get("diameter") or (machine or {}).get("diameter") or 1.75
        rate, line = m["peak"]
        flow = rate * math.pi * (float(diameter) / 2) ** 2
        if flow > float(max_flow) * 1.05:
            problems.append("It extrudes %s at %.1f mm³/s (line %d); its max flow is %g." % (what, flow, line, float(max_flow)))
    return problems


# ---- (11 Dec) connecting a printer: the series the workshop knows (manufacturing/printers.json), finding one on this network, reading what it
# reports. Everything here only READS (GET) and only on the owner's click; sending a job stays send(), on the owner's click too. The owner's own printers (address,
# model, profiles) are kept in the local data by workshop.py, never here.
SERIES = json.loads((Path(__file__).resolve().parents[1] / "manufacturing" / "printers.json").read_text())["series"]


def series(series_id):
    return next((s for s in SERIES if s["id"] == series_id), None)


def local_ipv4():
    """This computer's own address on its local network ('' when it has none): the address a UDP socket would use (connecting one sends nothing)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("192.168.0.1", 9))
        ip = s.getsockname()[0]
    except OSError:
        return ""
    finally:
        s.close()
    return ip if ipaddress.ip_address(ip).is_private and not ip.startswith("127.") else ""


def look_where():
    """The networks to look on: this computer's /24, or BOARD_PRINTER_DISCOVERY (comma-separated networks; a scratch dashboard looks on 127.0.0.1 only)."""
    override = os.environ.get("BOARD_PRINTER_DISCOVERY", "").strip()
    nets = [ipaddress.ip_network(x.strip(), strict=False) for x in override.split(",") if x.strip()] if override else []
    if not override:
        ip = local_ipv4()
        nets = [ipaddress.ip_network(ip + "/24", strict=False)] if ip else []
    if any(not n.is_private or n.num_addresses > 256 for n in nets):
        raise ValueError("Look for printers on a local network of up to 256 addresses.")
    return nets


def may_read(url):
    """(13 Dec) Whether this dashboard reads a printer by itself (the status it shows every few seconds): always, except a scratch dashboard
    (BOARD_PRINTER_DISCOVERY set), which reads only the printers in those networks (127.0.0.1), never one on the owner's network."""
    override = os.environ.get("BOARD_PRINTER_DISCOVERY", "").strip()
    if not override:
        return True
    try:
        ip = ipaddress.ip_address(urlsplit(endpoint(url)).hostname.strip("[]"))
        return any(ip in ipaddress.ip_network(x.strip(), strict=False) for x in override.split(",") if x.strip())
    except ValueError:
        return False


def quick_get(host, port, path, timeout=0.7):
    """One read-only GET with a short timeout: (status, JSON) or (None, None) when nothing answers."""
    conn = http.client.HTTPConnection(host, port, timeout=timeout)
    try:
        conn.request("GET", path, headers={"Accept": "application/json"})
        r = conn.getresponse()
        body = r.read(512 * 1024)
        return r.status, (json.loads(body) if r.status == 200 and body else None)
    except (OSError, http.client.HTTPException, ValueError):
        return None, None
    finally:
        conn.close()


def look_ports(ser):
    """The series' ports. (13 Dec, NEXT 5.10) A scratch dashboard (BOARD_PRINTER_DISCOVERY set) started with BOARD_MOCK_PRINTER_PORT looks there
    instead of 4408, where the checks' mock K2 answers (mock_moonraker.py --k2): two runs at once never find each other's printer. The live
    dashboard never reads it."""
    ports = list(ser["ports"]) if ser["driver"] == "moonraker" else []
    mock = os.environ.get("BOARD_MOCK_PRINTER_PORT", "").strip()
    if mock.isdigit() and os.environ.get("BOARD_PRINTER_DISCOVERY", "").strip():
        ports = [int(mock) if p == 4408 else p for p in ports]
    return ports


def discover(series_id):
    """Find Moonraker printers on this network, on the owner's click: GET /printer/info on the series' ports of every address of the local /24."""
    ser = series(series_id) or series("klipper")
    ports = look_ports(ser)
    if not ports:
        raise ValueError("Type this printer's address: it cannot be found on the network.")
    nets = look_where()
    if not nets:
        raise ValueError("This computer is on no local network: connect it to the printer's Wi-Fi first.")
    pairs = [(str(h), p) for n in nets for h in (n.hosts() if n.num_addresses > 2 else [n.network_address]) for p in ports]
    found = []
    with ThreadPoolExecutor(max_workers=64) as pool:
        for (host, port), (status, body) in zip(pairs, pool.map(lambda hp: quick_get(hp[0], hp[1], "/printer/info"), pairs)):
            info = body.get("result") if status == 200 and isinstance(body, dict) else None
            if isinstance(info, dict) and "state" in info:
                found.append(dict(url=host + ":" + str(port), hostname=str(info.get("hostname", ""))[:80], state=str(info.get("state", ""))[:40],
                                  firmware=str(info.get("software_version", ""))[:80]))
    return dict(found=found, looked=", ".join(str(n) for n in nets), ports=ports, series=ser["id"],
                tips=[] if found else not_found_tips(ser, looked=True))


def not_found_tips(ser, looked=False, url=""):
    port = (ser or {}).get("ports", [None])
    tips = ["Is the printer on, past its start screen?",
            "Is it on this Wi-Fi? A guest network or a second router keeps it apart from this computer.",
            ("Read its IP address on its screen and type it with the port" + (" " + str(port[0]) if port and port[0] else "") + "."
             if looked else "Check the address on its screen" + (" and the port (" + ", ".join(map(str, port)) + ")" if port and port[0] else "") + ".")]
    if ser and ser.get("portNote"):
        tips.append(ser["portNote"])
    return tips


def name_model(series_id, volume):
    """A model of the series whose published build volume is the size the printer reports (each axis within 15 mm), the closest one."""
    ser = series(series_id)
    if not ser or not volume or not all(isinstance(v, (int, float)) for v in volume):
        return None
    near = [(sum(abs(a - b) for a, b in zip(m["volume"], volume)), m) for m in ser["models"]
            if all(abs(a - b) <= 15 for a, b in zip(m["volume"], volume))]
    return min(near, key=lambda x: x[0])[1] if near else None


def _axis(cfg, name):
    s = cfg.get(name) or {}
    lo, hi = s.get("position_min", 0), s.get("position_max")
    return round(float(hi) - float(lo or 0), 1) if isinstance(hi, (int, float)) else None


def probe(url, key="", series_id="", timeout=4):
    """Read what a Moonraker printer reports (read-only): its state, host and firmware, the bed size from its configuration (so a known series'
    model is named), the nozzle and the heaters' limits. Raises ValueError with what to try when nothing answers."""
    device = dict(url=endpoint(url), key=key or "")
    try:
        info = request(device, "/printer/info", timeout=timeout).get("result") or {}
    except ValueError as exc:
        raise ValueError(str(exc)) from exc
    server = {}
    try:
        server = request(device, "/server/info", timeout=timeout).get("result") or {}
    except ValueError:
        pass
    cfg = {}
    try:
        cfg = (((request(device, "/printer/objects/query?configfile=settings", timeout=timeout).get("result") or {}).get("status") or {})
               .get("configfile") or {}).get("settings") or {}
    except ValueError:
        pass
    volume = [_axis(cfg, "stepper_x"), _axis(cfg, "stepper_y"), _axis(cfg, "stepper_z")]
    ext, bed = cfg.get("extruder") or {}, cfg.get("heater_bed") or {}
    num = lambda v: float(v) if isinstance(v, (int, float)) and math.isfinite(v) else None
    model = name_model(series_id, volume) if all(volume) else None
    return dict(url=device["url"].split("://", 1)[1], state=str(info.get("state", ""))[:40], hostname=str(info.get("hostname", ""))[:80],
                firmware=str(info.get("software_version", ""))[:80], moonraker=str(server.get("moonraker_version", ""))[:80],
                volume=volume if all(volume) else None, nozzle=num(ext.get("nozzle_diameter")), maxNozzleC=num(ext.get("max_temp")),
                maxBedC=num(bed.get("max_temp")), model=model["name"] if model else "")
