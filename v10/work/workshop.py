"""Workshop settings, project bed plans and revision-bound print jobs."""

import hashlib
import json
import math
import re
import secrets
import time
import threading
from pathlib import Path
from tempfile import NamedTemporaryFile

import projects as P
import cad_history as CAD
import print_beds as beds
import print_devices as dev

DEVICE_LOCKS = {}
DEVICE_GUARD = threading.Lock()

import planning_printer

DEFAULT_ENGINE = {"enabled": False, "url": "http://127.0.0.1:8000", "key": ""}


def schema(db):
    db.execute(
        "CREATE TABLE IF NOT EXISTS workshop_config (id TEXT PRIMARY KEY, version INTEGER, data TEXT NOT NULL)"
    )
    db.execute(
        "CREATE TABLE IF NOT EXISTS workshop_job (id TEXT PRIMARY KEY, project TEXT, revision INTEGER, stamp TEXT, printer TEXT, bed INTEGER, remote TEXT, engine TEXT, state TEXT, message TEXT, created REAL)"
    )
    db.execute("""CREATE TABLE IF NOT EXISTS workshop_bed_export(
        project TEXT NOT NULL,revision INTEGER NOT NULL,kit TEXT NOT NULL,stamp TEXT NOT NULL,
        setup TEXT NOT NULL,PRIMARY KEY(project,revision,kit,stamp))""")
    db.execute("""CREATE INDEX IF NOT EXISTS workshop_quote_buyers
        ON workshop_config(json_extract(data,'$.buyerScope')) WHERE id GLOB 'supplier-quote/*'""")
    db.execute("CREATE INDEX IF NOT EXISTS workshop_jobs ON workshop_job(project,revision,created)")


def config(db, key, default):
    r = db.execute("SELECT version,data FROM workshop_config WHERE id=?", (key,)).fetchone()
    return (r[0], json.loads(r[1])) if r else (0, default)


def save(db, key, version, data):
    if type(version) != int:
        raise ValueError("Reload these settings.")
    raw = json.dumps(data, allow_nan=False)
    if version == 0:
        cur = db.execute("INSERT OR IGNORE INTO workshop_config VALUES(?,1,?)", (key, raw))
    else:
        cur = db.execute(
            "UPDATE workshop_config SET data=?,version=version+1 WHERE id=? AND version=?",
            (raw, key, version),
        )
    if not cur.rowcount:
        raise P.Conflict("Settings changed on another device. Reload before saving.")
    db.commit()


def masked(d):
    return {**{k: v for k, v in d.items() if k != "key"}, "hasKey": bool(d.get("key"))}


def secret(old, new):
    if new is None:
        return old.get("key", "")
    if not isinstance(new, str) or len(new) > 500 or any(ord(c) < 32 or ord(c) > 126 for c in new):
        raise ValueError("Invalid API key.")
    return new


def machines(db):
    result = []
    for r in db.execute(
        "SELECT id,version,data FROM workshop_config WHERE id LIKE 'machine/%' ORDER BY id"
    ):
        result.append(own_bed(dict(json.loads(r[2]), id=r[0][8:], version=r[1])))
    return result


def own_bed(p):
    """(14 Dec: a slice was refused because the Cura profile and the workshop printer's dimensions or nozzle differed) a printer added from its
    slicer project prints on that project's printable bed and nozzle, the ones its slicer profile is made from (a K2 SE's .3mf: 220 x 215 x 245
    mm); what the printer reported at its first connection (its axes' travel, 234 x 228 x 253) stays in found. A record its first connection
    overwrote is read right here, without a change to it."""
    sp = p.get("slicerProfile") or {}
    vol = sp.get("volume")
    if isinstance(vol, list) and len(vol) == 3 and all(type(v) in (int, float) and 10 <= v <= 2500 for v in vol):
        p["volume"] = [float(v) for v in vol]
    if type(sp.get("nozzle")) in (int, float) and 0.1 <= sp["nozzle"] <= 2.4:
        p["nozzle"] = sp["nozzle"]
    return p


def scalar(value, lo, hi, label):
    if type(value) not in (int, float) or not math.isfinite(value) or not lo <= value <= hi:
        raise ValueError("Check " + label + ".")
    return value


def machine_data(d, old):
    driver = d.get("driver")
    if driver not in ("moonraker", "octoprint"):
        raise ValueError("Choose a supported printer connection.")
    volume = d.get("volume")
    if not isinstance(volume, list) or len(volume) != 3:
        raise ValueError("Enter the printable width, depth and height.")
    volume = [scalar(x, 10, 2500, "build volume") for x in volume]
    nozzle = scalar(d.get("nozzle"), 0.1, 2.4, "nozzle diameter")
    gap = scalar(d.get("clearance"), 1, min(volume[:2]) / 3, "bed clearance")
    mats = d.get("profiles")
    if (
        not isinstance(mats, dict)
        or not mats
        or any(
            m not in beds.MATERIALS
            or not isinstance(p, str)
            or not re.fullmatch(r"[\w.-]{0,80}", p, re.ASCII)
            for m, p in mats.items()
        )
    ):
        raise ValueError("Choose supported filaments and their Cura profile IDs.")
    if d.get("origin") not in ("corner", "center"):
        raise ValueError("Choose the machine origin.")
    # (11 Dec) its series (manufacturing/printers.json) and model; a printer not on the network yet is saved with no address, waiting for its
    # first connection (connect() fills in what it reports then); what the printer reported last is kept as 'found'
    series_id = d.get("series") or old.get("series") or ""
    if series_id and not dev.series(series_id):
        raise ValueError("Choose a printer series the workshop knows, or none.")
    model = d.get("model", old.get("model", "")) or ""
    if not isinstance(model, str) or len(model) > 40:
        raise ValueError("Name the model in up to 40 characters.")
    url = d.get("url")
    return dict(
        kind="fdm",
        name=P.clean(d.get("name"), 80, "a printer name"),
        driver=driver,
        url=dev.endpoint(url) if isinstance(url, str) and url.strip() else "",
        volume=volume,
        nozzle=nozzle,
        clearance=gap,
        origin=d["origin"],
        profiles=mats,
        key=secret(old, d.get("key")),
        series=series_id,
        model=model.strip(),
        # (13 Dec) what the printer reported last, and the slicer profile its .3mf gave (import_printer_profile: its engine profile slices its
        # beds), stay through a save or a Connect: a printer added with its name and .3mf is saved again with its series and connected after
        **{k: old[k] for k in ("found", "slicerProfile") if old.get(k)},
    )


def printer_facts(p):
    """What the page shows of a printer: its series and model, whether it waits for its first connection, what it reported last, and what its
    maker publishes for that model (materials, temperatures) with the page and the date read."""
    found = p.get("found") or {}
    ser = dev.series(p.get("series", "")) or {}
    spec = next((m for m in ser.get("models", []) if m["name"] == (p.get("model") or found.get("model"))), None)
    return dict(series=p.get("series", ""), seriesName=ser.get("name", ""), model=p.get("model") or found.get("model", ""),
                waiting=not found, address=p.get("url", "").split("://", 1)[-1], found=found,
                maker={k: spec[k] for k in ("materials", "withCfs", "maxNozzleC", "maxBedC", "source") if k in spec} if spec else {})


def workshop_state(db):
    ver, eng = config(db, "engine", DEFAULT_ENGINE)
    tver, tools = config(db, "tools", {"items": []})
    due = [p["id"] for p in machines(db) if eng.get("enabled") and (p.get("slicerProfile") or {}).get("app") == "Cura"
           and not (p.get("slicerProfile") or {}).get("engineProfile") and printer_file(p["id"]).is_file() and time.time() - _TRIED.get(p["id"], 0) > 60]
    for i in due:
        _TRIED[i] = time.time()
    if due:          # (14 Dec: a printer's slicer profile once the slicer runs, off this request)
        threading.Thread(target=pending_profiles, args=(due,), daemon=True).start()
    return dict(
        engine=dict(masked(eng), version=ver),
        printers=[dict(masked(p), **printer_facts(p)) for p in machines(db)],
        materials=beds.MATERIALS,
        tools=dict(items=tools.get("items", []), version=tver),
        series=dev.SERIES,
        discovery=_where(),                                            # (where Find it on my network looks)
    )


def _where():
    try:
        return ", ".join(str(n) for n in dev.look_where())
    except ValueError:
        return ""


def read_3mf_profile(data):
    """(11 Dec) What a slicer project (.3mf) says about its printer and print settings: Creality Print and OrcaSlicer keep them as JSON in
    Metadata/project_settings.config, Cura as stacks under Cura/ ([values] key = value). Returns the app, the profile's name, the build volume,
    the nozzle, the layer height, (13 Dec) whether it prints supports, and the filament types it names."""
    import io
    import zipfile
    first = lambda v: v[0] if isinstance(v, list) and v else v
    def num(v):
        try:
            x = float(first(v))
        except (TypeError, ValueError):
            return None
        return x if math.isfinite(x) and x > 0 else None
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            entries = z.infolist()
            if len(entries) > 3000 or sum(e.file_size for e in entries) > 512 * 1024**2 or any(
                    e.filename.startswith("/") or ".." in Path(e.filename).parts for e in entries):
                raise ValueError("Choose a smaller slicer project.")
            names = {e.filename for e in entries}
            if "Metadata/project_settings.config" in names:
                s = json.loads(z.read("Metadata/project_settings.config"))
                model = (z.read("3D/3dmodel.model")[:4096].decode("utf-8", "replace") if "3D/3dmodel.model" in names else "")
                app = "Creality Print" if re.search(r"Creality", model + " " + str(s.get("printer_model", "")) + str(s.get("name", ""))) else "OrcaSlicer"
                area = [tuple(float(c) for c in p.split("x")) for p in (s.get("printable_area") or []) if re.fullmatch(r"-?[\d.]+x-?[\d.]+", str(p))]
                volume = ([round(max(x for x, _ in area) - min(x for x, _ in area), 1), round(max(y for _, y in area) - min(y for _, y in area), 1)]
                          + [num(s.get("printable_height"))]) if area else [None, None, num(s.get("printable_height"))]
                found = dict(app=app, name=str(s.get("print_settings_id") or s.get("printer_settings_id") or "")[:80], volume=volume,
                             nozzle=num(s.get("nozzle_diameter")), layerHeight=num(s.get("layer_height")),
                             materials=list(dict.fromkeys(str(t).upper() for t in (s.get("filament_type") or []) if t)))
                if num(s.get("line_width")):
                    found["lineWidth"] = num(s.get("line_width"))
                if "enable_support" in s:          # (13 Dec: the printer page shows it)
                    found["supports"] = str(first(s["enable_support"])).strip().lower() in ("1", "true")
                start = str(first(s.get("machine_start_gcode")) or "")          # (12 Dec) its start macro; temperatures as [placeholders]
                if start.strip():
                    macro = re.search(r"^\s*([A-Z][A-Z0-9_]{2,})(?:\s|$)", "\n".join(l for l in start.splitlines() if not re.match(r"\s*([GMT]\d|;)", l)), re.M)
                    found.update(startMacro=macro.group(1) if macro else "", startTemps=bool(re.search(r"[\[{][^\]}]*(nozzle_temp|first_layer_temp)", start)),
                                 startBedTemps=bool(re.search(r"[\[{][^\]}]*bed_temp", start)))
            elif any(n.startswith("Cura/") for n in names):
                # (12 Dec) Cura's own stack order (user > quality_changes > intent > quality > material > variant > machine settings):
                # cura_profile.py; the filaments it names come from its material files
                import cura_profile
                found = cura_profile.summary(z)
                found["materials"] = found["materials"] or list(dict.fromkeys(
                    m.upper() for m in re.findall(r"\b(PLA|PETG|ABS|ASA|TPU|PA|PC)\b", " ".join(names), re.I)))
            else:
                raise ValueError("Choose a project saved by Cura, Creality Print or OrcaSlicer (.3mf).")
    except zipfile.BadZipFile as exc:
        raise ValueError("Choose a slicer project saved as .3mf.") from exc
    except (json.JSONDecodeError, UnicodeError) as exc:
        raise ValueError("This project's settings could not be read.") from exc
    return found


def import_printer_profile(db, mid, version, data):
    """(11 Dec) A printer's slicer profile from its .3mf, before or after its first connection: the build volume, the nozzle and the filaments it
    names set the printer's own, the profile's name and layer height are kept with it (local data)."""
    p = find_machine(db, mid)
    prof = read_3mf_profile(data)
    record = {k: v for k, v in p.items() if k not in ("id", "version")}
    if prof["volume"] and all(prof["volume"]):
        record["volume"] = [scalar(v, 10, 2500, "the profile's build volume") for v in prof["volume"]]
    if prof["nozzle"]:
        record["nozzle"] = scalar(prof["nozzle"], 0.1, 2.4, "the profile's nozzle")
    mats = [m for m in prof["materials"] if m in beds.MATERIALS]
    record["profiles"] = {**record["profiles"], **{m: record["profiles"].get(m, "") for m in mats}}
    # (12 Dec) a Cura project, with the slicer on: the slicer's own profile is made from it at once (its whole stack folded in: cura_profile.fold)
    # and set for the filaments it names (every filament of this printer when it names none) that had none or had the one it replaces
    made, old_made, missed = "", (p.get("slicerProfile") or {}).get("engineProfile", ""), ""
    _, eng = config(db, "engine", DEFAULT_ENGINE)
    if prof["app"] == "Cura" and eng.get("enabled"):
        try:
            made = engine_profile(eng, data, "workshop-" + mid[:8], prof.get("name") or p["name"], record.get("nozzle") or 0.4)
        except ValueError as exc:                                     # (the printer keeps what its project says; import again once the slicer runs)
            missed = "The slicer did not take it (" + str(exc)[:160] + "): import it again once the slicer runs."
        for m in (mats or list(record["profiles"])) if made else ():
            if not record["profiles"].get(m) or record["profiles"].get(m) == old_made:
                record["profiles"][m] = made
    # (14 Dec: all of the 3MF is read; the main settings show first, the rest on expanding) every setting the project holds is kept with it
    # (its settings), and the project itself beside the data (printer_file): a Cura project's slicer profile is made from it whenever the slicer
    # runs (pending_profiles), with no import again
    keep = printer_file(mid)
    keep.parent.mkdir(parents=True, exist_ok=True)
    keep.write_bytes(data)
    record["slicerProfile"] = dict(prof, importedAt=round(time.time()), settings=slicer_settings(data),
                                   **({"engineProfile": made or old_made} if made or old_made else {}))
    save(db, "machine/" + mid, version, record)
    if made and old_made and old_made != made and old_made not in record["profiles"].values():
        try:
            dev.request(eng, "/profiles/" + old_made, "DELETE")
        except ValueError:
            pass                                                      # (an old profile left on the slicer is harmless)
    return dict(workshop_state(db), result=dict(ok=True, id=mid, profile=record["slicerProfile"], **({"engineError": missed} if missed else {})))


def printer_file(mid):
    """(14 Dec) a printer's slicer project (.3mf) as it was imported: in the local data, never in git"""
    return P.ROOT / "printers" / (mid + ".3mf")


def slicer_settings(data, limit=400):
    """(14 Dec) every setting a slicer project holds, as name -> value text, for its printer's settings to show (the main ones first, all on demand):
    Cura's resolved stacks (the printer's, then its extruder's, cura_profile.stack), or Creality Print's and OrcaSlicer's project_settings.config.
    Long values (G-code macros) are left out; at most `limit` settings."""
    import io
    import zipfile
    out = {}
    def put(k, v):
        if isinstance(v, list):
            v = v[0] if len(v) == 1 else ", ".join(str(x) for x in v[:4])
        v = str(v).strip()
        if k and v and not v.startswith("=") and len(v) <= 80 and "\n" not in v and len(out) < limit:          # (a Cura formula is no setting)
            out[str(k)] = v
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            names = set(z.namelist())
            if "Metadata/project_settings.config" in names:
                for k, v in sorted(json.loads(z.read("Metadata/project_settings.config")).items()):
                    put(k, v)
            elif any(n.startswith("Cura/") for n in names):
                import cura_profile
                s = cura_profile.stack(z)
                extruders = s["extruderValues"] if isinstance(s["extruderValues"], list) else [s["extruderValues"]]
                for k, v in sorted({**s["globalValues"], **(extruders[0] if extruders else {})}.items()):
                    put(k, v)
                if s.get("machine"):
                    out.setdefault("machine definition", s["machine"])
    except (zipfile.BadZipFile, ValueError, KeyError, TypeError, UnicodeError):
        pass
    return out


_TRIED = {}          # printer id -> when its slicer profile was last tried (pending_profiles)


def pending_profiles(ids):
    """(14 Dec) the printers whose Cura project has no slicer profile yet (imported while the slicer was off, or it failed): made now from the
    project kept beside the data, once the slicer runs (workshop_state starts this in a thread, each printer at most once a minute)"""
    with P.database() as db:
        schema(db)
        _, eng = config(db, "engine", DEFAULT_ENGINE)
        due = [p for p in machines(db) if p["id"] in ids]
    for p in due:
        try:
            made = engine_profile(eng, printer_file(p["id"]).read_bytes(), "workshop-" + p["id"][:8], p["slicerProfile"].get("name") or p["name"], p.get("nozzle") or 0.4)
        except (ValueError, OSError) as exc:
            print("slicer profile of", p["name"], "not made yet:", str(exc)[:160])
            continue
        with P.database() as db:
            now = find_machine(db, p["id"])
            record = {k: v for k, v in now.items() if k not in ("id", "version")}
            mats = [m for m in (record["slicerProfile"].get("materials") or []) if m in beds.MATERIALS]
            for m in mats or list(record["profiles"]):
                if not record["profiles"].get(m):
                    record["profiles"][m] = made
            record["slicerProfile"] = dict(record["slicerProfile"], engineProfile=made)
            save(db, "machine/" + p["id"], now["version"], record)


def engine_profile(eng, data, prefix, name, nozzle):
    """(12 Dec) the slicer's profile made from a Cura project with Cura's whole stack folded in (cura_profile.fold); its id is the prefix and the
    folded project's fingerprint, so the same project imported again is the same profile"""
    import cura_profile
    folded = cura_profile.fold(data, name)
    pid = prefix + "-" + hashlib.sha256(folded).hexdigest()[:10]
    try:
        dev.request(eng, "/profiles/from-3mf", "POST", {"name": str(name)[:80], "nozzle_size": nozzle, "profile_id": pid},
                    ("file_3mf", "profile.3mf", folded))
    except dev.DeviceResponseError as exc:
        if exc.status != 409:                                         # (409: this very profile is there already)
            raise ValueError("The slicer could not read this Cura project (it answered %d): export it again from Cura as a 3MF project."
                             % exc.status) from exc
    return pid


def connect(db, d):
    """(11 Dec) Save the printer (a new one too) and read what it reports, on the owner's click. Connected: its address, what it reported (kept as
    'found'), and on its first connection the model named from its bed size, the build volume, the nozzle and (12 Dec) the filaments its maker
    lists (what the owner set otherwise stays). Not answering: saved as it is, still waiting, with what to try."""
    mid = d.get("id") or secrets.token_hex(8)
    if not re.fullmatch("[0-9a-f]{16}", mid):
        raise ValueError("Unknown printer.")
    version, old = config(db, "machine/" + mid, {})
    if d.get("id") and not old:
        raise ValueError("Printer is no longer configured.")
    data = machine_data(d, old)
    if data["driver"] != "moonraker":
        save(db, "machine/" + mid, d.get("version"), data)
        return dict(workshop_state(db), result=dict(ok=False, id=mid, reason="An OctoPrint printer is saved; test it with its API key.", tips=[]))
    ser = dev.series(data["series"])
    if not data["url"]:
        save(db, "machine/" + mid, d.get("version"), data)
        return dict(workshop_state(db), result=dict(ok=False, id=mid, reason="Saved, waiting for its first connection: type its address, or find it on your network.",
                                                    tips=dev.not_found_tips(ser, looked=False)))
    # (14 Dec: a K2's IP typed alone got 'No answer ... HTTP 404': port 80 is its own web page) an IP typed without a port is tried
    # on its series' ports, in order (a K2: 4408, then 7125; as claw3d connects to it), and the one that answers is kept
    from urllib.parse import urlsplit
    typed = urlsplit(data["url"])
    tries = [data["url"]] if typed.port else [data["url"].rstrip("/") + ":%d" % p for p in (ser or {}).get("ports") or [7125]] + [data["url"]]
    found = None
    for url in tries:
        try:
            found = dev.probe(url, data["key"], data["series"])
            data["url"] = dev.endpoint(url)
            break
        except ValueError:
            continue
    if found is None:
        save(db, "machine/" + mid, d.get("version"), data)
        ports = ", ".join(str(urlsplit(u).port or 80) for u in tries)
        return dict(workshop_state(db), result=dict(ok=False, id=mid, reason="No printer answered at %s (port%s %s)." % (typed.hostname, "s" if len(tries) > 1 else "", ports), tips=[]))
    first = not old.get("found")
    if first and found["model"] and not data["model"]:
        data["model"] = found["model"]
    own = (data.get("slicerProfile") or {}).get("volume")          # (14 Dec: a printer from its .3mf keeps that project's printable bed and nozzle)
    if first and found["volume"] and not own:
        data["volume"] = [scalar(v, 10, 2500, "the reported build volume") for v in found["volume"]]
    if first and found["nozzle"] and not own:
        data["nozzle"] = scalar(found["nozzle"], 0.1, 2.4, "the reported nozzle")
    data["found"] = dict(found, readAt=round(time.time()))
    if first:          # (12 Dec) the filaments its maker lists, in the bed planner's words, join the owner's (the owner's profiles kept), as an imported profile's do
        listed = [beds.material_named(m) for m in printer_facts(data)["maker"].get("materials", [])]
        data["profiles"] = {**data["profiles"], **{m: data["profiles"].get(m, "") for m in listed if m}}
    save(db, "machine/" + mid, d.get("version"), data)
    return dict(workshop_state(db), result=dict(ok=True, id=mid, found=data["found"], first=first))


def owner_tools(db):
    """The owner's other machines and hand tools (saws, drills, laser cutter, CNC...), one line each: the agent designs for them."""
    return config(db, "tools", {"items": []})[1].get("items", [])


def enabled_engine(db):
    _, eng = config(db, "engine", DEFAULT_ENGINE)
    if not eng["enabled"]:
        raise ValueError("Enable Cura in Workshop settings first.")
    return eng


def setup(db, action, d):
    if action == "engine":
        ver, old = config(db, "engine", DEFAULT_ENGINE)
        if type(d.get("enabled")) != bool:
            raise ValueError("Choose whether to enable Cura.")
        save(
            db,
            "engine",
            d.get("version"),
            dict(
                enabled=d["enabled"], url=dev.endpoint(d.get("url")), key=secret(old, d.get("key"))
            ),
        )
    elif action == "machine":
        mid = d.get("id") or secrets.token_hex(8)
        if not re.fullmatch("[0-9a-f]{16}", mid):
            raise ValueError("Unknown printer.")
        _, old = config(db, "machine/" + mid, {})
        save(db, "machine/" + mid, d.get("version"), machine_data(d, old))
    elif action in ("test", "remove"):
        machine = find_machine(db, d.get("id"))
        if action == "test":
            return dev.telemetry(machine)
        row = db.execute(
            "DELETE FROM workshop_config WHERE id=? AND version=?",
            ("machine/" + machine["id"], d.get("version")),
        )
        if not row.rowcount:
            raise P.Conflict("Printer settings changed. Reload first.")
        db.commit()
        printer_file(machine["id"]).unlink(missing_ok=True)          # (14 Dec: its slicer project goes with it)
    elif action == "profiles":
        return dev.request(enabled_engine(db), "/profiles")
    elif action == "discover":                                         # (11 Dec) on the owner's click only: read-only GETs on this network
        return dev.discover(d.get("series") or "klipper")
    elif action == "connect":
        return connect(db, d)
    elif action == "tools":
        items = d.get("items")
        if not isinstance(items, list) or len(items) > 60 or any(not isinstance(x, str) for x in items):
            raise ValueError("List up to 60 tools or machines, one per line.")
        items = [P.clean(" ".join(x.split()), 120, "a tool") for x in items if x.strip()]
        save(db, "tools", d.get("version"), dict(items=list(dict.fromkeys(items))))
    else:
        raise LookupError("Unknown workshop action.")
    return workshop_state(db)


def status(db, mid):
    """(13 Dec: a connected printer shows green) a printer read now (GET only, a short timeout): connected when it answers, with what it does
    (its state, the file, the progress in %); offline with the reason. A printer saved without an address waits for its first connection."""
    machine = find_machine(db, mid)
    if not machine.get("url"):
        return dict(id=mid, connected=False, reason="Waiting for its first connection: type its address in its settings.")
    if not dev.may_read(machine["url"]):
        return dict(id=mid, connected=False, reason="This copy of the dashboard reads printers on this computer only.")
    try:
        t = dev.telemetry(machine, timeout=3)
    except ValueError as exc:
        return dict(id=mid, connected=False, reason=str(exc))
    out = dict(id=mid, connected=True, **t)
    out.update(print_time(t))          # (the printer's own time left, when it gives one, already in `left`: kept unless it has none)
    return out


def print_time(t):
    """(15 Dec) while a print runs or is paused: its time left (s) and when it ends (epoch s), from what the printer says and, for a file this
    builder sent (oe-<job>.gcode), that file's own print time"""
    if not re.match(r"^(printing|paused|pausing)$", str(t.get("state") or "").lower()):
        return {}
    sent = re.fullmatch(r"(?:.*/)?oe-([0-9a-f]{24})\.gcode", str(t.get("file") or ""))
    left = dev.remaining(t, gcode_facts(sent.group(1)).get("time") if sent else None)
    if left is None:
        return {}
    return dict(left=left, endsAt=round(time.time() + left) if str(t["state"]).lower() == "printing" else None)


def span(sec):
    """a time span in words: 45 min, 1 h 05 min (the pages' UIKit.duration)"""
    m = max(1, round(sec / 60))
    return "%d h %02d min" % divmod(m, 60) if m >= 60 else "%d min" % m


def job_words(job):
    """(15 Dec) a sliced bed's print time and filament for the agent's printing tool (project_chat): the file's own figures, never a guess (it
    once said the slicer gave no time)"""
    if not job or not job.get("printTime"):
        return {}
    return dict(printTime=span(job["printTime"]),
                filament=("%g g, " % job["grams"] if job.get("grams") else "") + "%.2f m" % (job.get("filament") or 0))


def printing_now(db, state):
    """(15 Dec) what the project's printer prints now, when it is a bed of this project: its state, the bed, how far, the layer, the time left and
    when it ends; None otherwise (for the agent's printing tool)"""
    sent = [j for j in state.get("jobs") or [] if j["state"] in ("sent", "check printer")]
    if not sent or not state.get("printer"):
        return None
    try:
        st = status(db, state["printer"])
    except (ValueError, LookupError, OSError):
        return None
    name = re.sub(r"^.*/", "", str(st.get("file") or ""))
    job = next((j for j in sent if "oe-" + j["id"] + ".gcode" == name), None)
    if not st.get("connected") or not job:
        return None
    bed = next((i + 1 for i, b in enumerate(state.get("beds") or []) if b["stamp"] == job["stamp"]), None)
    return dict(state=st.get("state"), bed=bed, progress="%d %%" % (st.get("progress") or 0),
                layer="%d of %d" % (st["layer"], st["layers"]) if st.get("layer") and st.get("layers") else None,
                left=span(st["left"]) if st.get("left") is not None else None,
                endsAt=time.strftime("%H:%M", time.localtime(st["endsAt"])) if st.get("endsAt") else None)


def find_machine(db, mid):
    return next((p for p in machines(db) if p["id"] == mid), None) or missing(
        "Printer is no longer configured."
    )


def missing(message):
    raise ValueError(message)


def project_settings(db, pid, revision, kit):
    version, project = config(db, "project/" + pid, {"enabled": False, "printer": ""})
    key = f"parts/{pid}/{revision}/{kit}"
    part_ver, parts = config(db, key, {})
    return project, version, parts, part_ver, key


def builder_context(db, pid, *, owner_sources=None):
    schema(db)
    _, project = config(db, "project/" + pid, {})
    equipment = machines(db)
    import manufacturers
    sourcing=manufacturers.context(db,pid)
    _,declared = planning_printer.read(db,pid,owner_sources)
    tools=owner_tools(db)
    if not equipment and not declared:
        return dict(sourcing=sourcing,tools=tools) if tools else dict(sourcing=sourcing)
    return dict(
        sourcing=sourcing,
        tools=tools,
        planningPrinter=declared,
        selected=project.get("printer") or (equipment[0]["id"] if len(equipment) == 1 else None),
        # (14 Dec) 3D printing's switch in Manufacturing, the one on/off of a method (project/<pid>.enabled says only that its beds are planned on a
        # workshop printer: a printer's page opened)
        printingEnabled="printing" not in sourcing["methods"]["off"],
        printers=[
            {k: p[k] for k in ("id", "name", "volume", "nozzle")}
            | {"filaments": list(p["profiles"])}
            for p in equipment
        ],
        rule="Use only supported material, process and build volume. Route other parts to an external process or request revised requirements. Filament prototypes do not qualify production designs.",
    )


def prepare(db, pid, revision, kit, *, release=None, owner_sources=None):
    if pid == P.BOARD:
        CAD.import_board(db)
        db.commit()
    if release is not None:
        revision = CAD.published_revision(db, pid, release['design'], release['signature'])
    rid, items = beds.catalog(db, pid, revision, kit)
    project, ver, parts, part_ver, key = project_settings(db, pid, rid, kit)
    printers = machines(db)
    printer = next((p for p in printers if p["id"] == project.get("printer")), None)
    if not printer and not project["printer"] and len(printers) == 1:
        printer = printers[0]
    plan_version,declared = planning_printer.read(db,pid,owner_sources)
    planning_only = bool(declared and (not project["enabled"] or not printer))
    layout_printer = planning_printer.capability(declared,items) if planning_only else printer if project["enabled"] else None
    rows, plans = beds.plan(db, items, {"parts": parts, "overrides": recipe_settings(project)}, layout_printer)
    if planning_only and layout_printer is None:
        missing=[]
        if not all(declared["volume"]):missing.append("build volume")
        if not declared["materials"]:missing.append("filaments")
        for row in rows:
            if row["reason"]=="Choose a workshop printer":
                row["reason"]="Specify "+" and ".join(missing)+" for this bed"
    eng_ver, engine = config(db, "engine", DEFAULT_ENGINE)
    for i, plan in enumerate(plans):
        if planning_only and not declared["materials"]:
            plan["materialCheck"]="Confirm "+plan["material"]+" compatibility and filament before slicing."
        plan["stamp"] = hashlib.sha256(
            CAD.encode(
                [
                    pid,
                    rid,
                    kit,
                    i,
                    plan,
                    {k: v for k, v in layout_printer.items() if k not in ("key", "version")},
                    "planning-only" if planning_only else engine["url"],
                ]
            )
        ).hexdigest()
    seen = {}
    for plan in plans:          # (15 Dec) each bed's place among its group's beds (the same filament, preset and recipe): where a copy was moved to
        group = json.dumps([plan["material"], plan["preset"], plan["prototype"], plan.get("filamentColor", ""), plan["recipe"]], sort_keys=True)
        plan["k"] = seen[group] = seen.get(group, -1) + 1
    jobs = [
        dict(
            id=r["id"],
            state=r["state"],
            revision=r["revision"],
            bed=r["bed"],
            printer=r["printer"],
            stamp=r["stamp"],
            message=r["message"],
            created=r["created"],          # (15 Dec) when it started: the printer page shows how long a slice has run
            **job_facts(r, plans),          # (15 Dec) its print time and filament, from its file
        )
        for r in db.execute(
            "SELECT * FROM workshop_job WHERE project=? ORDER BY created DESC LIMIT 50", (pid,)
        )
    ]
    state = dict(
        project=pid,
        revision=rid,
        kit=kit,
        enabled=project["enabled"],
        version=ver,
        partVersion=part_ver,
        settings=project.get("settings") or {},          # (14 Dec) the owner's slicing settings for this project, over the design's recipe (change: settings)
        planningOnly=planning_only, planningPrinter=declared, planningVersion=plan_version,
        canSlice=bool(engine["enabled"] and printer and project["enabled"] and not planning_only),
        printer=printer["id"] if printer else "",
        printers=[
            dict(
                id=p["id"],
                name=p["name"],
                volume=p["volume"],
                clearance=p.get("clearance"),          # (15 Dec) the gap the packer keeps from the plate's edge and between parts: a part dragged on the bed stops there (print_beds.nest)
                origin=p.get("origin", "corner"),          # (15 Dec) where its G-code's 0,0 is: the printer page draws the sliced paths where they print
                nozzle=p["nozzle"],
                materials=list(p["profiles"]),
                slicerProfile=p.get("slicerProfile") or None,          # (13 Dec) what its slicer profile says: the printer page's slicing settings
                **printer_facts(p),          # (11 Dec) its series and model, waiting or what it reported, what its maker publishes
            )
            for p in printers
        ],
        rows=rows,
        beds=plans,
        jobs=jobs,
    )
    carrier = wiring_carrier(pid, rid, kit)
    if carrier:
        state["wiringCarrier"] = carrier
    return state, items, printer


def wiring_folder(pid, rid, kit="mine"):
    """a wiring solve's folder: the board kit's (v10/out/wiring/<kit>) or the project revision's (reviews/<pid>/<rev>/wiring)"""
    if pid == P.BOARD:
        return Path(__file__).resolve().parents[1] / "out" / "wiring" / (kit if kit in ("mine", "public") else "mine")
    return CAD.review_folder(pid, rid) / "wiring" if rid is not None else None


def wiring_carrier(pid, rid, kit="mine"):
    """(9 Dec) the printable wire carrier of a wiring solve (wiring_folder): its STL, pieces, clips and volume"""
    folder = wiring_folder(pid, rid, kit)
    if folder is None:
        return None
    try:
        result = json.loads((folder / "result.json").read_text())
    except (OSError, ValueError):
        return None
    name = (result.get("files") or {}).get("carrier")
    if not name or "/" in name or not (folder / name).is_file():
        return None
    info = result.get("carrier") or {}
    return dict(file=name, pieces=info.get("pieces"), clips=info.get("clip_count"), nests=len(info.get("nests") or []),
                volumeMm3=info.get("volume_mm3"), surface=info.get("surface"))


def change(db, pid, action, d, state, items):
    rid = state["revision"]
    kit = state["kit"]
    project, ver, parts, part_ver, key = project_settings(db, pid, rid, kit)
    if action == "preferences":
        if type(d.get("enabled")) != bool:
            raise ValueError("Choose whether to enable 3D printing.")
        mid = d.get("printer", "")
        if mid:
            find_machine(db, mid)
        save(db, "project/" + pid, d.get("version"), dict({k: v for k, v in project.items() if k != "wasEnabled"}, enabled=d["enabled"], printer=mid))
        if d["enabled"]:          # (14 Dec) a printer's page opened: 3D printing is on for this project again (its switch in Manufacturing)
            printing_on(db, pid)
    elif action == "settings":
        # (14 Dec: the slicing settings on the printer's page, changed as in a slicer, as curaengine-slicer-api takes them per slice: layer height,
        # line width, walls, top and bottom layers, infill and its pattern) the project's own values over every bed's recipe, like a slicer's
        # process settings over its plates; {} puts the design's back
        import fdm_recipe
        values = dict(d.get("settings") or {})
        calibrate = values.pop("bed_calibration", False)          # (14 Dec: the printer's self-calibration off by default, an option here)
        if type(calibrate) != bool:
            raise ValueError("Bed calibration is on or off.")
        values = fdm_recipe.validated(values)
        save(db, "project/" + pid, d.get("version"), dict(project, settings=dict(values, **({"bed_calibration": True} if calibrate else {}))))
    elif action == "print":
        # (14 Dec: printing starts from the components, selected, then Print; the best arrangement is found automatically) the components
        # chosen go on the beds of this printer, nothing else: a component its printer
        # cannot print as designed (not 3D printed, its filament not loaded, on hold) is printed as a prototype in a loaded filament; each lies
        # on the face its design gives with a reason (its strength), else the one code finds (print_beds.build_face); the beds are packed by code
        comps = d.get("components")
        if not isinstance(comps, list) or not comps or len(comps) > 300 or any(c not in items for c in comps):
            raise ValueError("Choose the components to print.")
        mid = d.get("printer") or project.get("printer") or ""
        machine = find_machine(db, mid) if mid else next(iter(machines(db)), None)
        if not machine:
            raise ValueError("Add your printer in Settings > Workshop first.")
        loaded = list(machine["profiles"])
        stock = next((m for m in ("PLA", "PETG") if m in loaded), loaded[0] if loaded else "")
        chosen = set(comps)
        for k, item in items.items():
            old = parts.get(k) or {}
            on = k in chosen
            as_designed = item["fdm"] and not item["hold"] and item["material"] in loaded
            proto = on and not as_designed and bool(stock)
            parts[k] = dict(qty=old.get("qty", item["qty"]), preset=old["preset"] if old.get("preset") in beds.PRESETS else item["preset"],
                            face=old.get("face") or (item.get("designFace", "-Z") if item.get("buildReason") else "auto"),
                            material=stock if proto else "", selected=on, prototype=proto,
                            **{k2: old[k2] for k2 in ("turn", "tilt", "scale", "at", "quarters") if k2 in old})          # (14 Dec: as the owner turned, scaled and moved it)
        beds.plan(db, items, {"parts": parts, "overrides": recipe_settings(project)}, machine)          # (refused before anything is saved)
        save(db, key, d.get("partVersion"), parts)
        save(db, "project/" + pid, d.get("version"), dict({k: v for k, v in project.items() if k != "wasEnabled"}, enabled=True, printer=machine["id"]))
        printing_on(db, pid)
    elif action == "place":
        # (15 Dec) where the owner put copies on a bed. Each place: its part, its copy, its middle on the plate in mm ([x, y], or null: code places
        # it again), its bed in its group (0 the first). Every other copy on the bed of a moved one is kept exactly where it lies now (read here,
        # not the page's rounded numbers: 15 Dec, the review), so nothing else moves (print_beds.nest: a bed with a placed part is not centred, and
        # the slicer prints it there: stl's anchors). A copy put over another part is refused. The first time the owner sets a part, each copy's
        # quarter turn from the packer is kept as it lies (quarters; the review: one turn for all copies swung the others)
        places = d.get("places")
        if not isinstance(places, list) or not 1 <= len(places) <= 300 or not all(isinstance(p, dict) for p in places):
            raise ValueError("Send the places.")
        num = lambda c: type(c) in (int, float) and math.isfinite(c) and 0 <= c <= 5000
        lying = {(q["id"], q["copy"]): (q, b) for b in state["beds"] for q in b["placed"]}

        def choice_of(k):          # (a part with no choice saved for this revision yet, as after a design change: it plans as one, set from now on)
            if not isinstance(k, str) or k not in items:
                raise ValueError("Unknown part.")
            return parts.setdefault(k, {})

        def pin(k, n, at, bed):
            old = choice_of(k)
            qty = old.get("qty", items[k]["qty"])
            if not beds.owned(old):
                old["quarters"] = [1 if lying.get((k, c), ({}, None))[0].get("rotate") else 0 for c in range(1, qty + 1)]
            pins = beds.copy_pins(old.get("at"), qty)
            if at is None:
                pins.pop(n, None)
            else:
                pins[n] = (float(at[0]), float(at[1]), bed)
            old["at"] = [list(pins[c]) if c in pins else None for c in range(1, max(pins, default=0) + 1)]
            if not old["at"]:
                old.pop("at")

        named, held = {(p.get("part"), p.get("copy")) for p in places}, set()
        for p in places:
            k, n, at, bed = (p.get(x) for x in ("part", "copy", "at", "bed"))
            qty = choice_of(k).get("qty", items[k]["qty"])
            if type(n) != int or not 1 <= n <= qty or type(bed) != int or not 0 <= bed < 100 or (
                    at is not None and not (isinstance(at, list) and len(at) == 2 and all(num(c) for c in at))):
                raise ValueError("Its place on the bed: [x, y] in mm.")
            if at is not None and (k, n) in lying:
                b = lying[(k, n)][1]
                for q in b["placed"]:
                    if (q["id"], q["copy"]) not in named:
                        named.add((q["id"], q["copy"])); held.add((q["id"], q["copy"]))
                        pin(q["id"], q["copy"], [q["x"] + q["w"] / 2, q["y"] + q["d"] / 2], b.get("k", 0))
            pin(k, n, at, bed)
            if at is not None:
                held.add((k, n))
        selected = next((p for p in machines(db) if p["id"] == state["printer"]), None)
        _, planned = beds.plan(db, items, {"parts": parts, "overrides": recipe_settings(project)}, selected)
        # (15 Dec) a copy put over another part would be packed elsewhere, or push one aside (nest): refused instead, nothing moves
        kept = {(q["id"], q["copy"]) for b in planned for q in b["placed"] if q.get("pinned")}
        if held - kept:
            raise ValueError("Not moved: there it would be over another part.")
        save(db, key, d.get("version"), parts)
    else:
        k = d.get("part")
        v = d.get("choice")
        if (
            k not in items
            or not isinstance(v, dict)
            or set(v) - {"qty", "face", "material", "selected", "preset", "prototype", "turn", "tilt", "scale", "at"}
        ):
            raise ValueError("Unknown part or print setting.")
        if (
            type(v.get("qty")) != int
            or not 1 <= v["qty"] <= 100
            or type(v.get("prototype")) != bool
            or type(v.get("selected")) != bool
            or v.get("preset") not in beds.PRESETS
            or v.get("face") not in ("auto", "-Z", "+Z", "-Y", "+Y", "-X", "+X")
            or v.get("material") not in ("", *beds.MATERIALS)
        ):
            raise ValueError("Invalid part settings.")
        # (14 Dec) its turn about Z in degrees and its scale, kept with its other choices
        if v.get("turn") is not None and (type(v["turn"]) not in (int, float) or not math.isfinite(v["turn"]) or not 0 <= v["turn"] < 360):
            raise ValueError("Turn it by 0 to 359 degrees.")
        if v.get("scale") is not None and (type(v["scale"]) not in (int, float) or not math.isfinite(v["scale"]) or not 0.1 <= v["scale"] <= 10):
            raise ValueError("Scale it from 10 % to 1000 %.")
        # (15 Dec: a turn about X, Y or Z) its tilts about the bed's X and Y, in degrees (print_beds.shape)
        if v.get("tilt") is not None and not (isinstance(v["tilt"], list) and len(v["tilt"]) == 2 and all(
                type(a) in (int, float) and math.isfinite(a) and 0 <= a < 360 for a in v["tilt"])):
            raise ValueError("Tilt it by 0 to 359 degrees about X and Y.")
        # (14 Dec: moved by the owner) where: [x, y], its first copy's middle on the plate in mm (on the first bed of its group), where it prints, or one
        # entry per copy, each null, [x, y] or [x, y, bed] (print_beds.copy_pins)
        num = lambda c: type(c) in (int, float) and math.isfinite(c) and 0 <= c <= 5000
        at = v.get("at")
        if at is not None and not (isinstance(at, list) and (len(at) == 2 and all(num(c) for c in at) or 1 <= len(at) <= v["qty"] and all(
                p is None or isinstance(p, list) and len(p) in (2, 3) and num(p[0]) and num(p[1]) and (len(p) == 2 or type(p[2]) == int and 0 <= p[2] < 100) for p in at))):
            raise ValueError("Its place on the bed: [x, y] in mm.")
        # (15 Dec, the review: Manufacturing's Print settings and the agent's tool sent no turn, scale or place, and the stored choice lost them)
        # what a change leaves out is kept; null gives it back to code (turned 0, at 100 %, placed by the packer)
        old = parts.get(k) or {}
        new = {**{x: old[x] for x in ("turn", "tilt", "scale", "at", "quarters") if x in old}, **v}
        for x in ("turn", "tilt", "scale", "at"):
            if new.get(x) is None:
                new.pop(x, None)
        if beds.owned(new) and not beds.owned(old):          # (15 Dec: set by the owner from now on: each copy's quarter kept as it lies; place does the same)
            lying = {q["copy"]: q for b in state["beds"] for q in b["placed"] if q["id"] == k}
            new["quarters"] = [1 if lying.get(c, {}).get("rotate") else 0 for c in range(1, new["qty"] + 1)]
        parts[k] = new
        selected = next((p for p in machines(db) if p["id"] == state["printer"]), None)
        if state.get("planningOnly"):
            selected=planning_printer.capability(state["planningPrinter"],items)
        rows, _ = beds.plan(db, items, {"parts": parts, "overrides": recipe_settings(project)}, selected)
        # (15 Dec, the review) a turn, a size or a face that no longer fits the printer would take the part off every bed, out of the reach of
        # the bed's tools: refused, nothing changed
        if new["selected"] and any(new.get(x) != old.get(x) for x in ("turn", "tilt", "scale", "face")) and next(
                (r["reason"] for r in rows if r["id"] == k), "") == "Exceeds build volume":
            raise ValueError("Turned or scaled so, it no longer fits this printer: nothing was changed.")
        save(db, key, d.get("version"), parts)


def recipe_settings(project):
    """the owner's slicing settings that are Cura's recipe fields (fdm_recipe), without the slicer API's own flags (bed_calibration)"""
    return {k: v for k, v in (project.get("settings") or {}).items() if k != "bed_calibration"}


def slice_fields(bed, profile, settings):
    """(14 Dec: the printer's self-calibration is off by default, one of the slicing options) the slice request: the bed's recipe, its printer's
    profile, and the bed's self-calibration (G29, BED_MESH_CALIBRATE) only when the owner turned it on, as the Clarvis API (default false)"""
    return dict({k: v for k, v in bed["recipe"].items() if v is not None}, profile_id=profile,
                run_bed_autocalibration="true" if settings.get("bed_calibration") else "false")


def printing_on(db, pid):
    """(14 Dec) 3D printing switched on for this project (its card's switch in Manufacturing) when its beds go on a workshop printer"""
    import manufacturers
    switches = manufacturers.methods(db, pid)
    if "printing" in switches["off"]:
        manufacturers.save_method(db, pid, dict(version=switches["version"], on="printing"))


def archive_bed(db, pid, state, machine, bed):
    """Pin only the process manifest. Immutable CAD assets supply the binary mesh on download."""
    import fdm_recipe
    selected=state["planningPrinter"] if state["planningOnly"] else machine
    rid=state["revision"];kit=state["kit"];stamp=bed["stamp"]
    index=state["beds"].index(bed)+1
    setup=dict(project=P.project(db,pid)["name"],revision=rid,kit=kit,index=index,units="mm",
               purpose="Planning" if state["planningOnly"] else "Workshop",
               machine={k:selected.get(k) for k in ("name","volume","nozzle","clearance")},
               coordinates="STL coordinates in millimetres from the lower-left bed corner, Z upwards.",
               profile=None if state["planningOnly"] else machine["profiles"].get(bed["material"]),
               profileControlled=fdm_recipe.PROFILE_FIELDS,**bed)
    db.execute("INSERT OR IGNORE INTO workshop_bed_export VALUES(?,?,?,?,?)",
               (pid,rid,kit,stamp,json.dumps(setup,allow_nan=False)))
    return f"/p/{pid}/manufacturing/bed.zip?rev={rid}&kit={kit}&stamp={stamp}"


def exported_bed(db,pid,rid,kit,stamp):
    row=db.execute("SELECT setup FROM workshop_bed_export WHERE project=? AND revision=? AND kit=? AND stamp=?",
                   (pid,rid,kit,stamp)).fetchone()
    return json.loads(row[0]) if row else None


def gfile(jid):
    root = P.ROOT / "gcode"
    root.mkdir(mode=0o700, exist_ok=True)
    return root / (jid + ".gcode")


def expected(jid):
    """(12 Dec) what a job's slice asked for (its layer height, the printer's start macro and whether that takes the temperatures), kept beside its
    G-code: validate_gcode checks the file against it when the slice comes back and again before every send"""
    try:
        return json.loads(gfile(jid).with_suffix(".json").read_text())
    except (OSError, ValueError):
        return {}


def keep_expected(jid, expect):
    path = gfile(jid).with_suffix(".json")
    with NamedTemporaryFile("w", dir=path.parent, delete=False) as f:
        json.dump(expect, f)
    Path(f.name).replace(path)


FACTS = {}          # (a sliced file's facts by its path and when it was written: read once)


def gcode_facts(jid):
    path = gfile(jid)
    try:
        key = (str(path), path.stat().st_mtime_ns)
    except OSError:
        return {}
    if key not in FACTS:
        if len(FACTS) > 400:
            FACTS.clear()
        FACTS[key] = dev.gcode_facts(path)
    return FACTS[key]


def job_facts(r, plans=()):
    """(15 Dec: the printer shows the print time; the agent had once guessed it)
    a sliced job's print time (s), filament (m) and its weight (g, in its bed's material), from its own file: the figures stay with a job sent
    or printed again (its slicer's message was lost on the send)"""
    if r["state"] in ("starting", "slicing", "failed"):
        return {}
    facts = gcode_facts(r["id"])
    if not facts:
        return {}
    material = next((p.get("material") for p in plans if p.get("stamp") == r["stamp"]), "")
    out = dict(printTime=facts.get("time"), filament=facts.get("filament"))
    if facts.get("filament"):
        out["grams"] = dev.grams(facts["filament"], material)
    return {k: v for k, v in out.items() if v}


def jobrow(db, pid, jid):
    r = db.execute("SELECT * FROM workshop_job WHERE project=? AND id=?", (pid, jid)).fetchone()
    if not r:
        raise LookupError("Print job unavailable in this project.")
    return r


def record(db, jid, state, message=""):
    db.execute("UPDATE workshop_job SET state=?,message=? WHERE id=?", (state, message[:300], jid))
    db.commit()


def slice_bed(db, pid, d, state, items, printer):
    if state.get("planningOnly") or not printer:
        raise ValueError("Select and enable a configured workshop printer to slice.")
    if not state["enabled"]:
        raise ValueError("Enable 3D printing for this project.")
    engine = enabled_engine(db)
    ix = d.get("bed")
    if type(ix) != int or not 0 <= ix < len(state["beds"]):
        raise ValueError("Choose a bed.")
    bed = state["beds"][ix]
    stamp = bed["stamp"]
    if stamp != d.get("stamp"):
        raise P.Conflict("The plan changed. Review the current bed.")
    profile = dev.profile_check(engine, printer, bed["material"])
    model = beds.stl(db, items, bed, plate=printer["volume"][:2])          # (15 Dec: the corner particles: it prints where the bed shows it)
    jid = secrets.token_hex(12)
    db.execute("BEGIN IMMEDIATE")
    existing = db.execute(
        "SELECT id FROM workshop_job WHERE project=? AND stamp=? AND state NOT IN ('failed','cancelled') ORDER BY created DESC LIMIT 1",
        (pid, stamp),
    ).fetchone()
    if existing:
        db.commit()
        return {"id": existing[0]}
    db.execute(
        "INSERT INTO workshop_job VALUES(?,?,?,?,?,?,?,?,?,?,?)",
        (
            jid,
            pid,
            state["revision"],
            stamp,
            printer["id"],
            ix,
            "",
            engine["url"],
            "starting",
            "",
            time.time(),
        ),
    )
    db.commit()
    # (12 Dec) the recipe as the bed shows it (its layer height from the printer's own profile: fdm_recipe.fields), nothing left blank
    fields = slice_fields(bed, profile, project_settings(db, pid, state["revision"], state["kit"])[0].get("settings") or {})
    sp = printer.get("slicerProfile") or {}
    keep_expected(jid, dict(layer=bed["recipe"].get("layer_height"), startMacro=sp.get("startMacro", ""), startTemps=bool(sp.get("startTemps"))))
    try:
        job = dev.request(engine, "/slice/start", "POST", fields, ("model", "bed.stl", model))
        remote = job.get("job_id", "")
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", remote):
            raise ValueError("Cura did not return a job ID.")
        db.execute("UPDATE workshop_job SET remote=?,state='slicing' WHERE id=?", (remote, jid))
        db.commit()
    except Exception as exc:
        record(db, jid, "failed", str(exc))
        raise
    return {"id": jid}


def poll(db, pid, jid):
    r = jobrow(db, pid, jid)
    if r["state"] == "starting" and r["created"] < time.time() - 90:
        record(db, jid, "failed", "Slicer submission interrupted. Retry this bed.")
    if r["state"] == "slicing":
        engine = enabled_engine(db)
        if engine["url"] != r["engine"]:
            raise ValueError("Reconnect the original slicer to recover this job.")
        try:
            result = dev.request(engine, "/slice/status/" + r["remote"])
        except dev.DeviceResponseError as exc:
            if exc.status != 404:
                raise
            # The API keeps its job registry in memory. An expired job or a service
            # restart must release this bed for a new slice. A temporary outage must not.
            db.execute("UPDATE workshop_job SET state='failed',message=? WHERE id=? AND state='slicing'",
                       ("Cura no longer has this job. Slice this bed again.", jid))
            db.commit()
            current = jobrow(db, pid, jid)
            return dict(id=jid, state=current["state"], message=current["message"])
        if result.get("status") == "failed":
            record(db, jid, "failed", str(result.get("error_message") or "Cura failed."))
        elif result.get("status") == "completed":
            data = dev.request(engine, "/slice/result/" + r["remote"], binary=True)
            machine = find_machine(db, r["printer"])
            try:
                data = dev.finish_gcode(data, expected(jid))          # (12 Dec) its header filled as Cura's front end fills it
                dev.validate_gcode(data, machine, expected(jid))
            except ValueError as exc:
                record(db, jid, "failed", str(exc))
                raise
            path = gfile(jid)
            with NamedTemporaryFile(dir=path.parent, delete=False) as f:
                f.write(data)
            Path(f.name).replace(path)
            db.execute(
                "UPDATE workshop_job SET state='ready',message=? WHERE id=? AND state='slicing'",
                (str(result.get("estimated_time_formatted") or ""), jid),
            )
            db.commit()
    r = jobrow(db, pid, jid)
    return dict(id=jid, state=r["state"], message=r["message"])


def printer_action(db, pid, d, state):
    r = jobrow(db, pid, d.get("id"))
    machine = find_machine(db, r["printer"])
    action = d.get("command")
    filename = "oe-" + r["id"] + ".gcode"
    if action == "print":
        if not state["enabled"] or r["stamp"] not in {b["stamp"] for b in state["beds"]}:
            raise P.Conflict("Printer, profile or bed changed. Slice the current bed.")
        return dispatch_print(db, pid, r, machine, filename, action)
    elif action == "repeat":
        if not state["enabled"] or r["stamp"] not in {b["stamp"] for b in state["beds"]}:
            raise P.Conflict("Review the current bed before reprinting.")
        return dispatch_print(db, pid, r, machine, filename, action)
    elif action in ("status", "pause", "resume", "cancel"):
        actual = dev.telemetry(machine)
        if actual["file"] != filename:
            raise ValueError("This printer has a different file selected.")
        if action == "status":
            return actual
        if r["state"] not in ("sent", "check printer", "sending"):
            raise ValueError("This job has not been sent.")
        dev.control(machine, action)
        return {"ok": True}
    raise ValueError("Choose a printer operation.")


def dispatch_print(db, pid, r, machine, filename, action):
    with DEVICE_GUARD:
        lock = DEVICE_LOCKS.setdefault(machine["url"], threading.Lock())
    with lock:
        actual = dev.telemetry(machine)
        if actual["state"] not in (
            "standby",
            "operational",
            "complete",
            "completed",
            "cancelled",
            "canceled",
        ):
            raise ValueError("Printer is busy or unavailable.")
        data = gfile(r["id"]).read_bytes()
        dev.validate_gcode(data, machine, expected(r["id"]))          # (12 Dec) never sent while it fails
        if action == "repeat":
            if r["state"] != "sent" or actual["state"] not in (
                "complete",
                "completed",
                "cancelled",
                "canceled",
                "operational",
                "standby",
            ):
                raise ValueError("This print is still active.")
            jid = secrets.token_hex(12)
            filename = "oe-" + jid + ".gcode"
            with NamedTemporaryFile(dir=gfile(jid).parent, delete=False) as f:
                f.write(data)
            Path(f.name).replace(gfile(jid))
            keep_expected(jid, expected(r["id"]))                     # (the reprint is checked against what its first slice asked for)
            db.execute(
                "INSERT INTO workshop_job SELECT ?,project,revision,stamp,printer,bed,remote,engine,'sending','',? FROM workshop_job WHERE id=?",
                (jid, time.time(), r["id"]),
            )
            db.commit()
        else:
            jid = r["id"]
            row = db.execute(
                "UPDATE workshop_job SET state='sending' WHERE id=? AND state='ready'", (jid,)
            )
            db.commit()
            if not row.rowcount:
                raise P.Conflict("This job has already been sent or is unavailable.")
        try:
            dev.send(machine, filename, data)
        except Exception:
            record(
                db,
                jid,
                "check printer",
                "Delivery uncertain. Check the printer before taking further action.",
            )
            raise
        record(db, jid, "sent")
    return {"ok": True}
