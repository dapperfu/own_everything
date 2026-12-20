"""Workshop settings, project bed plans and revision-bound print jobs.

A printer's materials (machine/<id>.materials, an ordered list: the first is the one prototypes print in) each hold a Cura material's values for
this printer and the owner's changes over them; the printer's own changes over its .3mf sit beside them (machine/<id>.changes); a project keeps
its job settings (project/<pid>.settings). Every slice from a printer's Cura project uses a profile made for exactly that job: the .3mf, the
material, the printer's changes and the job folded the way Cura resolves them (cura_profile.fold_job), sent once under an id that is the hash
of those inputs, read back and compared before it slices (ensure_profile); its G-code is checked against what was read back (validate_gcode).
A material set to a profile by hand slices with that profile as it is."""

import copy
import hashlib
import io
import json
import math
import re
import secrets
import time
import threading
import zipfile
from pathlib import Path
from tempfile import NamedTemporaryFile

import projects as P
import cad_history as CAD
import fdm_recipe
import print_beds as beds
import print_devices as dev

DEVICE_LOCKS = {}
DEVICE_GUARD = threading.Lock()
PROFILE_LOCK = threading.Lock()          # (the slicer API rewrites its registry unlocked: one profile made or deleted at a time)

import planning_printer

DEFAULT_ENGINE = {"enabled": False, "url": "http://127.0.0.1:8000", "key": ""}


def schema(db):
    db.execute(
        "CREATE TABLE IF NOT EXISTS workshop_config (id TEXT PRIMARY KEY, version INTEGER, data TEXT NOT NULL)"
    )
    db.execute(
        "CREATE TABLE IF NOT EXISTS workshop_job (id TEXT PRIMARY KEY, project TEXT, revision INTEGER, stamp TEXT, printer TEXT, bed INTEGER, remote TEXT, engine TEXT, state TEXT, message TEXT, created REAL)"
    )
    # the profiles this workshop made on the slicer: what went in, what it wrote, what the slicer read back, when made and last used (GC)
    db.execute("""CREATE TABLE IF NOT EXISTS workshop_profile(id TEXT PRIMARY KEY, printer TEXT, inputs TEXT NOT NULL,
        written TEXT NOT NULL, readback TEXT, engine TEXT, made REAL, used REAL)""")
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
    overwrote is read right here, without a change to it. Its record as this version keeps it (upgraded), with the filaments it has as the
    planner and the agent read them: {type: the profile set by hand, or ''} (profiles, never stored)."""
    p = upgraded(p)
    sp = p.get("slicerProfile") or {}
    vol = sp.get("volume")
    if isinstance(vol, list) and len(vol) == 3 and all(type(v) in (int, float) and 10 <= v <= 2500 for v in vol):
        p["volume"] = [float(v) for v in vol]
    if type(sp.get("nozzle")) in (int, float) and 0.1 <= sp["nozzle"] <= 2.4:
        p["nozzle"] = sp["nozzle"]
    p["profiles"] = {m["type"]: m.get("profile") or "" for m in p["materials"]}
    return p


MAX_FLOW = "material_max_flowrate"          # (the builder's own setting, not Cura's: a material's max volumetric flow, which caps its speeds)
CHECK_TEMPS, SET_TEMPS, SET_FLOW = "Check its temperatures", "Set its temperatures", "Set its Max flow"
TEMPERATURE_KEYS = ("material_print_temperature", "material_print_temperature_layer_0", "material_bed_temperature",
                    "material_bed_temperature_layer_0")
_KEPT = {}          # (a printer's kept Cura project by its path and when it was written: its bytes, settings schema and facts, read once)


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", str(text).lower()).strip("-") or "x"


def upgraded(p):
    """A printer's record as this version keeps it, read from any older one, the same every time and without writing (its next save keeps it).
    A Cura printer's facts from its kept .3mf (its file's hash, definition, nozzle variant, filament diameter, extruders) when the record has
    none. Its materials, when it has none, from the filaments it had ({type: profile id}, in that order): the one its .3mf names from that
    .3mf, the others from Cura's generic materials, to be checked (the builder chose them); a profile id the builder once made ('workshop-')
    goes, one set by hand stays that material's profile; no Cura project: the types alone."""
    p = dict(p)
    sp = dict(p.get("slicerProfile") or {})
    facts = kept_facts(p) if sp.get("app") == "Cura" and p.get("id") else None
    if facts and not all(k in sp for k in ("sha256", "definition", "variant", "diameter")):
        sp.update({k: facts[k] for k in ("sha256", "definition", "definitionName", "variant", "diameter", "extruders") if k not in sp})
        p["slicerProfile"] = sp
    if not isinstance(p.get("materials"), list):
        old = p.get("profiles") if isinstance(p.get("profiles"), dict) else {}
        own = own_material(facts)
        mats = []
        for t, hand in old.items():
            hand = "" if not isinstance(hand, str) or hand.startswith("workshop-") else hand
            if own and own["type"] == t:
                m = dict(own, id="m-" + slug(t), profile=hand)
            elif facts:
                m = sourced(p, t, mid="m-" + slug(t), check=CHECK_TEMPS)
                m["profile"] = hand
            else:
                m = bare(t, mid="m-" + slug(t))
                m["profile"] = hand
            if hand:
                m["check"] = ""          # (a profile set by hand slices as it is: nothing of it is the builder's to check)
            mats.append(m)
        p["materials"] = mats
    p.setdefault("changes", {})
    p.pop("profiles", None)
    return p


def own_material(facts):
    """the printer's .3mf's own material as one of its materials (a copy: the facts are read once and shared), ready to slice unless its type
    wants a max flow it has none of"""
    own = copy.deepcopy((facts or {}).get("material"))
    if own:
        own["check"] = SET_FLOW if needs_flow(own["type"]) and max_flow(own) is None else ""
    return own


def bare(t, mid=None, check=""):
    """a material of a type with no values of its own: the printer's .3mf decides them"""
    return dict(id=mid or "m-" + secrets.token_hex(3), type=t, name="", brand="", density=None, guid="", source=dict(kind="bare"), values={},
                changes={}, check=check, profile="")


def from_entry(entry, values, kind="library", mid=None, check="", file=""):
    """a material from a Cura material (an entry of the generic library, a file the owner brought, the printer's .3mf), with its values for
    this printer"""
    t = beds.material_type(entry.get("type") or entry.get("material"))
    source = dict(kind=kind, id=str(entry.get("id") or "")[:120], version=str(entry.get("version") or "")[:20], sha256=str(entry.get("sha256") or "")[:64],
                  name=str(entry.get("name") or "")[:60], type=t)
    if file:
        source["file"] = file[:120]
    density = entry.get("density")
    return dict(id=mid or "m-" + secrets.token_hex(3), type=t, name=str(entry.get("name") or "")[:60],
                brand=str(entry.get("brand") or "")[:60], density=float(density) if type(density) in (int, float) and density > 0 else None,
                guid=str(entry.get("guid") or "")[:60], source=source, values=clean_values(values), changes={}, check=check, profile="")


def clean_values(values):
    """a material's values never carry a filament diameter: the printer's own (its .3mf) is the one a slice uses, whatever the material's file
    was made for"""
    return {k: v for k, v in (values or {}).items() if k != "material_diameter"}


def sourced(p, t, mid=None, check=CHECK_TEMPS, facts=None):
    """a material of type t for this printer from Cura's generic materials, by the derived-type rule (cura_materials.for_type: that type at the
    printer's filament diameter, else at another one, else its base type's; checked when its values were made for something else); the type
    alone when the library has nothing for it, its temperatures to be set. facts: the printer's Cura project's (cura_facts), its kept one's
    when not given"""
    facts = facts or kept_facts(p)
    found = None
    if facts:
        import cura_materials
        found = cura_materials.for_type(t, facts, facts["schema"])
    if not found:
        return bare(t, mid=mid, check=SET_TEMPS if facts else "")
    m = from_entry(found["entry"], found["values"], mid=mid, check=found.get("check") or check)
    m["type"] = t
    if found.get("check"):
        m["name"] = ""          # (a type with another type's values has no product name of its own: shown as from that material)
    return m


def kept_facts(p):
    """what a printer's kept Cura project fixes (cura_facts), read once per version of its file; None without one"""
    if (p.get("slicerProfile") or {}).get("app") != "Cura" or not p.get("id"):
        return None
    path = printer_file(p["id"])
    try:
        st = path.stat()
    except OSError:
        return None
    key = (str(path), st.st_mtime_ns, st.st_size)
    if key not in _KEPT:
        if len(_KEPT) > 16:
            _KEPT.clear()
        try:
            _KEPT[key] = cura_facts(path.read_bytes())
        except (ValueError, KeyError, zipfile.BadZipFile) as exc:
            print("the kept Cura project of", p.get("name") or p["id"], "could not be read:", str(exc)[:160], flush=True)
            _KEPT[key] = None
    return _KEPT[key]


def cura_facts(data):
    """What a Cura project (.3mf) fixes for its printer, read the way Cura reads it (cura_profile.containers): the file's hash, the printer's
    definition (its id and its name), its first extruder's nozzle variant, the filament diameter (never a material's), its extruders, the
    materials it excludes and whether it takes materials at all, its start G-code; its settings schema and containers (where every resolution
    starts), and its own material (cura_materials.project: the .3mf's material, its values as the project set them)."""
    import cura_materials
    import cura_profile
    import cura_settings
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        cont = cura_profile.containers(z)
        schema = cura_settings.Schema.from_zip(z, cont["extruderDefinition"])
        facts = dict(sha256=hashlib.sha256(data).hexdigest(), definition=cont["machine"], definitionName=cont["definitionName"],
                     variant=cont["variant"], diameter=cont["diameter"], extruders=cont["extruders"], exclude=cont["exclude"],
                     hasMaterials=cont["hasMaterials"], start=cont["start"] or "", schema=schema, containers=cont, data=data, material=None)
        own = cura_materials.project(z, facts, schema) if facts["hasMaterials"] else None
        if own:
            m = from_entry(own["entry"], own["values"], kind="project")
            facts["material"] = m if m["type"] else None
            facts["materialText"] = str(own["entry"].get("material") or own["entry"].get("type") or "")
        return facts


def scalar(value, lo, hi, label):
    if type(value) not in (int, float) or not math.isfinite(value) or not lo <= value <= hi:
        raise ValueError("Check " + label + ".")
    return value


def reconciled(old, mats):
    """A printer's materials after a save that names its filaments as {type: profile id set by hand, or ''} (an older page, a check, the
    first connection): the materials of the types named stay, with that profile (a 'workshop-' id the builder once made counts as none);
    types not named go; a new type comes from Cura's generic materials when the printer has its Cura project (to be checked: the builder chose
    its values), else as the type alone. A save that names none keeps them as they are."""
    if mats is None:
        return [dict(m) for m in old.get("materials") or []]
    if not isinstance(mats, dict) or any(
            m not in beds.MATERIALS or not isinstance(p, str) or not re.fullmatch(r"[\w.-]{0,80}", p, re.ASCII) for m, p in mats.items()):
        raise ValueError("Choose supported filaments and their Cura profile IDs.")
    out = []
    have = {m["type"]: m for m in old.get("materials") or []}
    for t in [m["type"] for m in old.get("materials") or [] if m["type"] in mats] + [t for t in mats if t not in have]:
        hand = "" if mats[t].startswith("workshop-") else mats[t]
        m = dict(have[t]) if t in have else (sourced(old, t) if old.get("id") else bare(t))
        m["profile"] = hand
        if hand:
            m["check"] = ""          # (a profile set by hand slices as it is: nothing of it is the builder's to check)
        out.append(m)
    return out


def machine_data(d, old, mid=""):
    old = upgraded(dict(old, id=mid)) if old else {}          # (its materials as this version keeps them, read from any older record first)
    driver = d.get("driver")
    if driver not in ("moonraker", "octoprint"):
        raise ValueError("Choose a supported printer connection.")
    volume = d.get("volume")
    if not isinstance(volume, list) or len(volume) != 3:
        raise ValueError("Enter the printable width, depth and height.")
    volume = [scalar(x, 10, 2500, "build volume") for x in volume]
    nozzle = scalar(d.get("nozzle"), 0.1, 2.4, "nozzle diameter")
    gap = scalar(d.get("clearance"), 1, min(volume[:2]) / 3, "bed clearance")
    materials = reconciled(old, d.get("profiles"))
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
        materials=materials,
        changes=dict(old.get("changes") or {}),
        key=secret(old, d.get("key")),
        series=series_id,
        model=model.strip(),
        # (13 Dec) what the printer reported last, and what its .3mf says (import_printer_profile), stay through a save or a Connect: a printer
        # added with its name and .3mf is saved again with its series and connected after; its materials and its own setting changes have their
        # own actions (material_action, printer_settings_action) and stay as they are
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
                maker={k: spec[k] for k in ("materials", "maxNozzleC", "maxBedC", "source") if k in spec} if spec else {})


def workshop_state(db):
    ver, eng = config(db, "engine", DEFAULT_ENGINE)
    tver, tools = config(db, "tools", {"items": []})
    return dict(
        engine=dict(masked(eng), version=ver),
        printers=[dict(masked(p), **printer_facts(p), **printer_card(p)) for p in machines(db)],
        materials=beds.MATERIALS,
        tools=dict(items=tools.get("items", []), version=tver),
        series=dev.SERIES,
        discovery=_where(),                                            # (where Find it on my network looks)
    )


# ---- a printer's materials and its own settings (Settings > Workshop > 3D printing > the printer): one home each, the same actions for the
# page and the agent's printing tool


_SHIPPED = {}


def shipped(name):
    """a tracked data file of v10/manufacturing, read once ({} when a checkout has none)"""
    if name not in _SHIPPED:
        try:
            _SHIPPED[name] = json.loads((beds.MANUFACTURING / name).read_text())
        except (OSError, ValueError):
            _SHIPPED[name] = {}
    return _SHIPPED[name]


def is_cura(p):
    """a printer with its Cura project kept: its materials and settings fold into the profiles it slices with"""
    return (p.get("slicerProfile") or {}).get("app") == "Cura" and kept_facts(p) is not None


def material_of(p, key):
    """one of the printer's materials by its id or its type"""
    return next((m for m in p.get("materials") or [] if key in (m["id"], m["type"])), None)


def max_flow(m):
    """a material's max flow in mm³/s (its own change, else its source's), None for no limit"""
    if MAX_FLOW in (m.get("changes") or {}):
        return m["changes"][MAX_FLOW]
    v = (m.get("values") or {}).get(MAX_FLOW)
    return v if type(v) in (int, float) else None


_PEAK = {}


def profile_peak(p, m):
    """(19 Dec) the most the printer's own Cura profile extrudes with this material, in mm³/s (cura_settings.peak_flow: its tuned speeds at
    its own layers and widths); None when it cannot be worked out"""
    facts = kept_facts(p)
    if not facts or m is None:
        return None
    spec = fold_inputs(p, m, None, cap=False)
    key = json.dumps(spec, sort_keys=True, default=str)
    if key not in _PEAK:
        import cura_settings
        if len(_PEAK) > 64:
            _PEAK.clear()
        try:
            _PEAK[key] = cura_settings.peak_flow(cura_settings.resolve(facts["schema"], facts["containers"], spec), used_only=True)
        except Exception:          # (a formula the resolver refuses: no cap of its own, as before)
            _PEAK[key] = None
    return _PEAK[key]


def fold_inputs(p, m=None, job=None, cap=True):
    """everything a profile is made from, as cura_profile.fold_job takes it: the code and data that fold it (cura_profile.FOLD_VERSION, their
    hash: a change to any of them makes new profiles), the slicer's pin, the printer's .3mf (its hash), its nozzle and filament diameter, the
    material's type, values and changes (its max flow apart: it caps the speeds), the printer's own changes and the job's values. The
    material's identity as Cura gives it to a start G-code ({material_name}, {material_id}, {material_brand}, {material_density}) comes from
    its source, never its name here: a rename makes no new profile. (19 Dec) flowCap: for a material without a max flow of its own, the most
    the printer's own profile extrudes with it (profile_peak): a coarser Detail or a wider line prints slower, never asks the hotend for more
    than the printer's profile does; it caps the speeds only (the G-code check holds a material's own max flow)."""
    import cura_profile
    import slicers
    sp = p.get("slicerProfile") or {}
    drop = (MAX_FLOW, "material_diameter")
    src = (m or {}).get("source") or {}
    tokens = {k: v for k, v in (("material_id", src.get("id")), ("material_name", src.get("name")), ("material_brand", (m or {}).get("brand")),
                                ("material_density", (m or {}).get("density"))) if v not in (None, "")}
    out = dict(v=cura_profile.FOLD_VERSION, engine=slicers.get("cura")["install"]["commit"], project=sp.get("sha256", ""), nozzle=p["nozzle"],
               diameter=sp.get("diameter"),
               material=dict(type=m["type"], values={k: v for k, v in m["values"].items() if k not in drop},
                             changes={k: v for k, v in m["changes"].items() if k not in drop}, tokens=tokens) if m else None,
               printer=dict(p.get("changes") or {}), job=dict(job or {}), maxFlow=max_flow(m) if m else None)
    if cap and m and out["maxFlow"] is None:
        peak = profile_peak(p, m)
        if peak:
            out["flowCap"] = peak
    return out


def resolver(p, m=None, job=None):
    """Cura's resolution of a printer's settings with a material and a job on top (cura_settings.resolve, as the fold resolves them), None
    without its Cura project"""
    facts = kept_facts(p)
    if not facts:
        return None
    import cura_settings
    return cura_settings.resolve(facts["schema"], facts["containers"], fold_inputs(p, m, job))


def value(r, key):
    """a setting's resolved value, None when the resolver has none or cannot work it out"""
    try:
        return r.value(key) if r is not None else None
    except Exception:          # (an unknown setting, or a formula the resolver refuses: no value to show)
        return None


def over_limit(p, m, r=None):
    """a heater value of a material over the printer's limit (dev.limits), worked out again on every read from its effective values
    (cura_settings.over_limit); '' when none is, or when the printer has no Cura project to fold it with"""
    lim = dev.limits(p)
    if lim.get("nozzle") is None and lim.get("bed") is None:
        return ""
    r = r if r is not None else resolver(p, m)
    if r is None:
        return ""
    import cura_settings
    return cura_settings.over_limit(r, lim)


def material_check(p, m, r=None):
    """why a material cannot slice yet, '' when it can: a heater value over the printer's limit, else what is left to check (stored with it:
    values the builder chose, another type's, the type alone, a max flow to set). A material with a profile set by hand has none: that
    profile is used as it is."""
    if m.get("profile"):
        return ""
    return over_limit(p, m, r) or m.get("check") or ""


def slice_block(p, m, r=None):
    """why a bed of this material cannot slice on this printer, in plain words with where to fix it; '' when it can"""
    if m is None:
        return "Add a material to %s: Settings > Workshop > %s." % (p["name"], p["name"])
    if m.get("profile"):
        return ""
    if not is_cura(p):
        return "Slicing needs this printer's Cura project: Settings > Workshop > %s > Replace its .3mf." % p["name"]
    over = over_limit(p, m, r)
    c = m.get("check") or ""
    if over or not c:
        return over
    word = "Max flow" if c == SET_FLOW else "temperatures"
    return "%s %s's %s in Settings > Workshop > %s first." % ("Set" if c in (SET_FLOW, SET_TEMPS) else "Check", m["type"], word, p["name"])


def material_label(m):
    """where a material's values come from, as its row says it"""
    s = m.get("source") or {}
    kind = s.get("kind")
    if kind == "library":
        return "From Cura's " + (s.get("name") or m.get("name") or s.get("id", ""))
    if kind == "project":
        return "From its .3mf"
    if kind == "previous":
        return "From the previous .3mf"
    if kind == "file":
        return "From " + (s.get("file") or s.get("id") or "a Cura material file")
    return ""


def material_row(p, m, first=False):
    """a material as Settings shows it: its main fields (slicer_settings.json 'material': the value the setting it drives has now, whether
    it is the owner's own, its limits), where its values come from, what is left to check, why it cannot slice, its profile set by hand"""
    cura = is_cura(p)
    r = resolver(p, m) if cura and not m.get("profile") else None
    lim = dev.limits(p)
    main = []
    if r is not None:
        import cura_settings
    for f in shipped("slicer_settings.json").get("material") or []:
        key = f["edit"]
        if f.get("builder"):
            v, lo, hi = max_flow(m), f.get("min"), f.get("max")
        else:
            v = value(r, f.get("shown") or key) if r is not None else m["changes"].get(key, m["values"].get(key))
            heater = cura_settings.heater_of(key) if r is not None else ""
            lo, hi = None, lim.get(heater) if heater else None
        field = dict(label=f["label"], key=key, unit=f.get("unit", ""), value=v, own=key in m["changes"], min=lo, max=hi)
        if f.get("builder"):
            field["builder"] = True          # (the builder's own setting, not Cura's: the page shows it with the profile's own peak flow)
        elif r is not None:
            also = cura_settings.also_changes(r, key, "material")          # (the settings an edit here sets back to follow it, named on its row)
            if also:
                field["also"] = also
        main.append(field)
    src = m.get("source") or {}
    derived = src.get("kind") in ("library", "file", "project", "previous") and src.get("type") and src.get("type") != m["type"]
    # check: what is left to confirm, which Use these values confirms; a heater over the printer's limit is only in why (no confirming makes
    # it printable: its value has to change)
    out = dict(id=m["id"], type=m["type"], name=m.get("name") or "", sourceLabel=material_label(m), derivedFrom=src.get("name", "") if derived else "",
               main=main, check=(m.get("check") or "") if cura and not m.get("profile") else "", hand=m.get("profile") or "", why=slice_block(p, m, r),
               first=first, changed=len(m.get("changes") or {}))          # (any value of its own, a main field's or another's: Back to its source's values)
    if r is not None:
        out["peakFlow"] = cura_settings.peak_flow(r)          # (the profile's own highest flow, beside its Max flow field)
    return out


def offers(p):
    """what Settings offers to add to a printer: Cura's generic materials for it (cura_materials.offers: its filament diameter, the materials its
    definition excludes, those Cura marks not for its nozzle, no support material on one extruder), then each planner type the library has no
    material of, with the values of the one it is derived from; each with the material of its type it would replace"""
    facts = kept_facts(p)
    if not facts:
        return []
    import cura_materials
    have = {m["type"]: m for m in p.get("materials") or []}
    out, seen = [], set()
    for e in cura_materials.offers(facts):
        t = beds.material_type(e.get("type") or e.get("material"))
        if not t:
            continue
        seen.add(t)
        out.append(dict(value=e["id"], type=t, label="%s · %s" % (t, e.get("name") or e["id"]),
                        replaces=(have[t].get("name") or t) if t in have else ""))
    for t in beds.MATERIALS:
        if t in seen:
            continue
        found = cura_materials.for_type(t, facts, facts["schema"])
        if found:
            out.append(dict(value=t, type=t, label="%s · from %s" % (t, found["entry"].get("name") or found["entry"]["id"]),
                            replaces=(have[t].get("name") or t) if t in have else ""))
    return out


def setting_rows(p, level, keys, m=None, r=None):
    """the rows of these settings as Find a setting shows them (cura_settings.row), in this order"""
    r = r if r is not None else resolver(p, m)
    if r is None:
        return []
    import cura_settings
    return [cura_settings.row(r, k, level) for k in keys]


def printer_card(p):
    """what Settings shows of a printer beyond its facts: whether it has its Cura project, its heaters' limits, its materials (the first is
    the one prototypes print in), what it can add, and the settings it changed over its .3mf"""
    cura = is_cura(p)
    rows = [material_row(p, m, i == 0) for i, m in enumerate(p.get("materials") or [])]
    return dict(cura=cura, limits=dev.limits(p), materialRows=rows, addable=offers(p) if cura else [],
                changed=setting_rows(p, "printer", list(p.get("changes") or {})) if cura else [])


def stored(p, **change):
    """a printer's record as it is saved: what it holds, without what reading it adds (its id, version and the filaments it derives)"""
    return dict({k: v for k, v in p.items() if k not in ("id", "version", "profiles")}, **change)


def needs_flow(t):
    return t in (beds.MATERIAL_RULES.get("needsMaxFlow") or [])


def new_material(p, d):
    """the material an add asks for: a material of Cura's library offered for this printer (from), or a type (its values by the derived-type
    rule); checked when its values were made for another type or filament, or when its type needs a max flow (materials.json needsMaxFlow)"""
    facts = kept_facts(p)
    if d.get("from"):
        import cura_materials
        entry = next((e for e in (cura_materials.offers(facts) if facts else []) if e["id"] == d["from"]), None)
        if entry is None:
            raise ValueError("That material is not one Cura offers for this printer (its filament, its nozzle or its maker exclude it).")
        m = from_entry(entry, cura_materials.for_printer(entry, facts, facts["schema"]) or {})
        if not m["type"]:
            raise ValueError("Its type (%s) is not one the bed planner knows." % (entry.get("material") or entry.get("type") or "none"))
    else:
        t = beds.material_type(d.get("type"))
        if not t:
            raise ValueError("Its type (%s) is not one the bed planner knows." % (str(d.get("type") or "none")[:40]))
        m = sourced(p, t, check="") if facts else bare(t)
    if not m["check"] and facts and needs_flow(m["type"]):
        m["check"] = SET_FLOW
    return m


def put_material(mats, m, replace):
    """a material in the printer's list: in the place of the one of its type when replace is asked (it keeps that one's place and id, so the
    material prototypes print in stays the same), refused otherwise (the page and the agent ask first)"""
    old = next((i for i, x in enumerate(mats) if x["type"] == m["type"]), None)
    if old is None:
        mats.append(m)
        return m
    if not replace:
        name = mats[old].get("name") or mats[old]["type"]
        refused = P.Conflict("It replaces %s." % name)
        refused.answer = dict(replaces=name)          # (the 409's answer names it: the page asks before it sends replace)
        raise refused
    m["id"] = mats[old]["id"]
    mats[old] = m
    return m


def validate_changes(p, level, changes, m=None):
    """each change at its level as cura_settings.validate checks it (where it lives, its type, the definition's hard bounds with the change in
    place, Cura's usual range as a warning, the printer's heater limits, the builder's own max flow), and a nozzle below 150 °C warned (most
    filaments do not melt there); refused with the setting's own words. Returns the changes, typed (None clears one), and the warnings."""
    if not isinstance(changes, dict) or len(changes) > 60 or not all(isinstance(k, str) for k in changes):
        raise ValueError("Send the settings to change.")
    if changes and not is_cura(p):
        raise ValueError("This printer has no Cura project: its settings come with its slicer profile. Replace its .3mf with a Cura project.")
    import cura_settings
    lim = dev.limits(p)
    out, warnings = {}, []
    work = dict(m, changes=dict(m["changes"])) if m else None
    own = dict(p.get("changes") or {})
    for key, v in changes.items():
        if v is None:
            out[key] = None
        else:
            typed, warning = cura_settings.validate(level, key, v, resolver(dict(p, changes=own), work), lim)
            if not warning and cura_settings.heater_of(key) == "nozzle" and type(typed) in (int, float) and typed < 150:
                warning = "Below 150 °C, where most filaments do not melt."
            out[key] = float(typed) if key == MAX_FLOW else typed
            if warning:
                warnings.append(dict(key=key, text=warning))
        applied(work["changes"] if level == "material" else own, {key: out[key]})          # (the next one is checked with this one in place)
    return out, warnings


def applied(changes, new):
    """changes with new ones in place, None removing one"""
    for k, v in new.items():
        if v is None:
            changes.pop(k, None)
        else:
            changes[k] = v
    return changes


def material_action(db, d):
    """Settings' (and the agent's) one action on a printer's materials, {id, version, op, ...}:
      add {from: a library id offered for it | type: a planner type, replace}: Cura's material, or a type with its derived values
      set {material, name, changes: {key: value | null}, checked}: its name, its settings (a main field's edit confirms the values that were
        left to check; checked: 'Use these values' confirms them as they are; a type that needs a max flow and has none is then asked for
        one, and the same confirm there is its 'no limit')
      reset {material}: back to its source's values; remove {material} (never the last one); prototypes {material}: prototypes print in it
    Saved with the printer; answers the workshop state and {material, warnings}."""
    p = find_machine(db, d.get("id"))
    mats = [dict(m, changes=dict(m.get("changes") or {})) for m in p["materials"]]
    op = d.get("op")
    warnings = []
    if op == "add":
        m = put_material(mats, new_material(p, d), bool(d.get("replace")))
    else:
        m = next((x for x in mats if x["id"] == d.get("material")), None)
        if m is None:
            raise ValueError("This material is no longer on this printer: reload.")
        if op == "set":
            if "name" in d:
                name = " ".join(str(d.get("name") or "").split())
                if len(name) > 60:
                    raise ValueError("Name it in up to 60 characters.")
                m["name"] = name
            changes, warnings = validate_changes(p, "material", d.get("changes") or {}, m)
            applied(m["changes"], changes)
            main = {f["edit"] for f in shipped("slicer_settings.json").get("material") or []}
            wants_flow = needs_flow(m["type"]) and max_flow(m) is None and not m.get("profile")
            if d.get("checked") is True:          # (its values confirmed; a type that needs a max flow then asks for one, unless that was the ask)
                m["check"] = SET_FLOW if wants_flow and m.get("check") not in ("", None, SET_FLOW) else ""
            elif m.get("check") == SET_FLOW:
                if changes.get(MAX_FLOW) is not None:
                    m["check"] = ""
            elif m.get("check") and any(k in main and v is not None for k, v in changes.items()):
                m["check"] = SET_FLOW if wants_flow else ""
        elif op == "reset":
            m["changes"] = {}
        elif op == "remove":
            if len(mats) == 1:
                raise ValueError("A printer keeps at least one material: add another first.")
            mats.remove(m)
        elif op == "prototypes":
            mats.remove(m)
            mats.insert(0, m)
        else:
            raise ValueError("Unknown material action.")
    save(db, "machine/" + p["id"], d.get("version"), stored(p, materials=mats))
    return dict(workshop_state(db), result=dict(material=m["id"], warnings=warnings))


def import_material(db, mid, version, data, replace=False, file=""):
    """A Cura material file (.xml.fdm_material) the owner brings, as one of the printer's materials with its values for this printer (its own
    machine and nozzle sections, as Cura applies them). Refused: a file Cura's reader would not take, a support material (one extruder), a
    filament of another diameter, a type the planner does not know, one Cura marks not for this nozzle; the same type is replaced only when
    asked (409 names the one it would replace). No file is kept."""
    import cura_materials
    p = find_machine(db, mid)
    facts = kept_facts(p) if is_cura(p) else None
    if not facts:
        raise ValueError("Materials come with a Cura project: replace this printer's .3mf with one first.")
    file = re.sub(r"[^\w .+()-]", "", Path(str(file or "")).name)[:120]
    entry = cura_materials.parse(data, file)
    if entry.get("support"):
        raise ValueError("%s is a support material: this printer prints with one extruder." % (entry.get("name") or "It"))
    width = entry.get("diameter")
    if type(width) in (int, float) and round(width) != round(facts["diameter"]):
        raise ValueError("This material is for %g mm filament; this printer takes %g mm." % (width, facts["diameter"]))
    values = cura_materials.for_printer(entry, facts, facts["schema"])
    if values is None:
        raise ValueError("Cura marks this material as not for this printer's nozzle.")
    m = from_entry(entry, values, kind="file", file=file)
    if not m["type"]:
        raise ValueError("Its type (%s) is not one the bed planner knows." % (str(entry.get("material") or entry.get("type") or "none")[:40]))
    if needs_flow(m["type"]):
        m["check"] = SET_FLOW
    mats = [dict(x) for x in p["materials"]]
    put_material(mats, m, replace)
    save(db, "machine/" + p["id"], version, stored(p, materials=mats))
    return dict(workshop_state(db), result=dict(material=m["id"], warnings=[]))


def printer_settings_action(db, d):
    """Settings' (and the agent's) change of a printer's own settings over its .3mf, {id, version, changes: {key: value | null}}: only those that
    live at the printer (not a project's, a material's, its .3mf's machine settings or what the slicer forces); null gives one back to its .3mf"""
    p = find_machine(db, d.get("id"))
    changes, warnings = validate_changes(p, "printer", d.get("changes") or {})
    own = applied(dict(p.get("changes") or {}), changes)
    save(db, "machine/" + p["id"], d.get("version"), stored(p, changes=own))
    return dict(workshop_state(db), result=dict(warnings=warnings))


def find_settings(db, mid, level, material, words):
    """Find a setting (GET /workshop/settings): the printer's or one material's settings matching the words (cura_settings.search: Cura's labels,
    keys and categories, those not used now last), and the ones changed at that level"""
    import cura_settings
    p = find_machine(db, mid)
    if level not in ("printer", "material"):
        raise ValueError("Find a printer's or a material's settings.")
    m = material_of(p, material) if level == "material" else None
    if level == "material" and m is None:
        raise ValueError("This material is no longer on this printer: reload.")
    r = resolver(p, m)
    if r is None:
        return dict(results=[], changed=[])
    words = " ".join(str(words or "").split())[:80]
    own = list((m or p).get("changes") or {})
    if level == "material":          # (a main field's own value is shown, bold, in its field: not listed again under More settings)
        main = {f["edit"] for f in shipped("slicer_settings.json").get("material") or []}
        own = [k for k in own if k not in main]
    return dict(results=cura_settings.search(level, words, r, m) if words else [], changed=setting_rows(p, level, own, m, r))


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
    """(11 Dec) A printer's slicer project (.3mf), added with it or replacing the one it had (Replace its .3mf), before or after its first
    connection: its build volume and nozzle become the printer's, and the project is kept beside the data (printer_file). Nothing is sent to the
    slicer: a profile is made for each slice (ensure_profile).
    A Cura project: its facts are kept with it (cura_facts). Its own material becomes the printer's material of that type (that one's changes
    and place kept); a material an earlier .3mf gave of another type stays, from the previous .3mf (never lost to a replacement); Cura's
    library materials take their values for the new printer and nozzle again, their changes kept; a type with no values gets them, to be
    checked; the printer's changes the new definition no longer takes at the printer go, named (dropped). A printer whose definition takes no
    materials gets none from it; a material of a type the planner does not know is not added, and said why (refused).
    A Creality Print or OrcaSlicer project: the filaments it names join as types (its settings are kept to show)."""
    p = find_machine(db, mid)
    prof = read_3mf_profile(data)
    record = stored(p)
    if prof["volume"] and all(prof["volume"]):
        record["volume"] = [scalar(v, 10, 2500, "the profile's build volume") for v in prof["volume"]]
    if prof["nozzle"]:
        record["nozzle"] = scalar(prof["nozzle"], 0.1, 2.4, "the profile's nozzle")
    mats = [dict(m, changes=dict(m.get("changes") or {})) for m in p["materials"]]
    result = dict(ok=True, id=mid, dropped=[])
    if prof["app"] == "Cura":
        import cura_settings
        facts = cura_facts(data)
        record["slicerProfile"] = dict(prof, importedAt=round(time.time()),
                                       **{k: facts[k] for k in ("sha256", "definition", "definitionName", "variant", "diameter", "extruders")})
        here = dict(p, slicerProfile=record["slicerProfile"], nozzle=record["nozzle"])
        for i, m in enumerate(mats):
            src = m.get("source") or {}
            if m.get("profile") or src.get("kind") not in ("library", "bare"):
                continue
            again = sourced(here, m["type"], check=CHECK_TEMPS if src.get("kind") == "bare" else m.get("check") or "", facts=facts)
            if (again.get("source") or {}).get("kind") == "bare" and src.get("kind") == "library":
                continue          # (the library has nothing for it on this printer now: it keeps the values it had)
            mats[i] = dict(again, id=m["id"], name=m.get("name") or again.get("name") or "", changes=m["changes"], profile=m.get("profile") or "")
        own = own_material(facts)
        if own:
            same = next((i for i, m in enumerate(mats) if m["type"] == own["type"]), None)
            if same is None:
                mats.append(own)
            else:
                mats[same] = dict(own, id=mats[same]["id"], changes=mats[same]["changes"], profile=mats[same].get("profile") or "")
            for m in mats:
                if (m.get("source") or {}).get("kind") == "project" and m["type"] != own["type"]:
                    m["source"] = dict(m["source"], kind="previous")
        elif facts.get("materialText") and facts["hasMaterials"]:
            result["refused"] = "Its material (%s) is not a type the bed planner knows: add another in its Materials." % facts["materialText"][:40]
        keep = {}
        for k, v in (p.get("changes") or {}).items():
            if cura_settings.level_of(facts["schema"], k)[0] == "printer":
                keep[k] = v
            else:
                result["dropped"].append(k)
        record["changes"] = keep
    else:
        named = [(t, beds.material_type(t)) for t in prof["materials"]]
        for t in dict.fromkeys(w for _, w in named if w):
            if not any(m["type"] == t for m in mats):
                mats.append(bare(t))
        unknown = [t for t, w in named if not w]
        if unknown:
            result["refused"] = "Not a type the bed planner knows: %s." % ", ".join(unknown[:4])
        record["slicerProfile"] = dict(prof, importedAt=round(time.time()), settings=slicer_settings(data))
    record["materials"] = mats
    keep_file = printer_file(mid)
    keep_file.parent.mkdir(parents=True, exist_ok=True)
    keep_file.write_bytes(data)
    save(db, "machine/" + mid, version, record)
    return dict(workshop_state(db), result=dict(result, profile=record["slicerProfile"]))


def printer_file(mid):
    """(14 Dec) a printer's slicer project (.3mf) as it was imported: in the local data, never in git"""
    return P.ROOT / "printers" / (mid + ".3mf")


def slicer_settings(data, limit=400):
    """(14 Dec) every setting a Creality Print or OrcaSlicer project holds (its project_settings.config), as name -> value text, for its printer's
    settings to show (the main ones first, all on demand). Long values (G-code macros) are left out; at most `limit` settings. (A Cura project's
    settings are read from it as they are: Its settings, find_settings.)"""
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
    except (zipfile.BadZipFile, ValueError, KeyError, TypeError, UnicodeError):
        pass
    return out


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
    data = machine_data(d, old, mid)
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
    if first:          # (12 Dec) the filaments its maker lists, in the bed planner's words, join the owner's (the owner's kept): the builder chose
        # their values (Cura's generic materials for a printer with its Cura project), so they are to be checked before they slice
        have = {m["type"] for m in data["materials"]}
        for t in dict.fromkeys(beds.material_named(m) for m in printer_facts(data)["maker"].get("materials", [])):
            if t and t not in have:
                data["materials"].append(sourced(dict(data, id=mid), t))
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
        save(db, "machine/" + mid, d.get("version"), machine_data(d, old, mid))
    elif action == "material":
        return material_action(db, d)
    elif action == "printer-settings":
        return printer_settings_action(db, d)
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


def prepare(db, pid, revision, kit, *, release=None, owner_sources=None, measure='cached'):
    """The printing state: rows (each printed part, on a bed or why not, with processRules: the manufacturing rules judged on
    what was measured; measure='wait' measures first, as the agent's print plan does), beds, printers and jobs."""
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
    rows, plans = beds.plan(db, items, plan_settings(parts, project), layout_printer)
    if planning_only and layout_printer is None:
        missing=[]
        if not all(declared["volume"]):missing.append("build volume")
        if not declared["materials"]:missing.append("filaments")
        for row in rows:
            if row["reason"]=="Choose a workshop printer":
                row["reason"]="Specify "+" and ".join(missing)+" for this bed"
    eng_ver, engine = config(db, "engine", DEFAULT_ENGINE)
    settings = project.get("settings") or {}
    workshop = printer if printer and project["enabled"] and not planning_only else None
    looked = {}
    for i, plan in enumerate(plans):
        if planning_only and not declared["materials"]:
            plan["materialCheck"]="Confirm "+plan["material"]+" compatibility and filament before slicing."
        m = material_of(workshop, plan["material"]) if workshop else None
        spec = profile_spec(workshop, plan, project) if workshop else None
        made = profile_id(spec) if spec else (m or {}).get("profile") or ""
        # (16 Dec) a bed's stamp follows what slices it: its plan, the printer's bed, nozzle, origin and clearance, its profile (made for exactly
        # this job: a change to its material, the printer's settings or the project's re-stamps only the beds it changes), the slicer, and the
        # bed's self-calibration; a Connect changes none
        plan["stamp"] = hashlib.sha256(CAD.encode([pid, rid, kit, i, plan, {k: layout_printer.get(k) for k in ("volume", "nozzle", "origin", "clearance")},
                                                   made, "planning-only" if planning_only else engine["url"], bool(settings.get("bed_calibration"))])).hexdigest()
        if workshop:
            plan.update(profile=made, **bed_material(workshop, m, spec, looked))
    import process_check          # each printed part against the printing rules (after the stamps: findings never re-stamp a bed)
    process_check.printing(db, items, rows, layout_printer, measure)
    seen = {}
    for plan in plans:          # (15 Dec) each bed's place among its group's beds (the same filament, preset and recipe): where a copy was moved to
        group = json.dumps([plan["material"], plan["preset"], plan["prototype"], plan.get("filamentColor", ""), plan["recipe"]], sort_keys=True)
        plan["k"] = seen[group] = seen.get(group, -1) + 1
    jobs = [
        dict(
            id=r["id"],
            state=r["state"],
            oldSlicer=r["state"] == "failed" and r["message"] == OLD_SLICER,          # (20 Dec) refused by a slicer older than the builder needs: its Update says it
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
        settings=settings,          # (14 Dec) the owner's slicing settings for this project, over the design's recipe (change: settings)
        jobFields=job_fields(workshop),          # (16 Dec) the printer page's Slicing form: its fields, their limits and options, from data
        slicing=slicing_panel(workshop),          # (19 Dec) the printer page's Slicing: Detail, Strength and More settings, from data and the printer
        planningOnly=planning_only, planningPrinter=declared, planningVersion=plan_version,
        canSlice=bool(engine["enabled"] and printer and project["enabled"] and not planning_only),
        # (20 Dec) a slice found the slicer older than the builder needs (until one it takes clears it); this computer's own: the printer page
        # offers its Update (Settings > Workshop > Slicer), a slicer server elsewhere is updated where it runs
        sliceOutdated=bool(engine.get("outdated")), sliceUpdate=bool(engine.get("outdated")) and own_slicer(engine),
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
        # (14 Dec: the slicing settings on the printer's page, changed as in a slicer: layer height, line width, walls, top and bottom layers,
        # infill and its pattern; 16 Dec: supports and bed adhesion) the project's own values over every bed's recipe, like a slicer's process
        # settings over its plates, folded into each bed's profile; {} puts the design's and the printer's back, null clears one
        # (19 Dec: the printer page's Slicing) Detail and Strength (1 to 5: each sets several of the recipe's values, print_beds.plan), every
        # setting of its More settings, and a material's own settings for the beds printed in it (materials: {type: {key: value}})
        values = {k: v for k, v in dict(d.get("settings") or {}).items() if v is not None}
        calibrate = values.pop("bed_calibration", False)          # (14 Dec: the printer's self-calibration off by default, an option here)
        if type(calibrate) != bool:
            raise ValueError("Bed calibration is on or off.")
        levels = {k: values.pop(k) for k in LEVELS if k in values}
        for k, v in levels.items():
            if type(v) is not int or not 1 <= v <= 5:
                raise ValueError("%s: a level from 1 to 5." % k.capitalize())
        mats = values.pop("materials", None) or {}
        if not isinstance(mats, dict) or not all(isinstance(t, str) and isinstance(x, dict) for t, x in mats.items()):
            raise ValueError("Send a material's own settings by its type.")
        more = set(panel_keys()) - set(fdm_recipe.RECIPE_KEYS)
        job = {k: values.pop(k) for k in list(values) if k in JOB_KEYS or k in more}
        values = fdm_recipe.validated(values)
        selected = next((p for p in machines(db) if p["id"] == state["printer"]), None)
        saved = project.get("settings") or {}
        job, warnings = job_validated(selected, values, job, saved=saved)
        own_mats = {}
        for t, x in mats.items():
            x = {k: v for k, v in x.items() if v is not None}
            if not x:
                continue
            if set(x) - more:
                raise ValueError("Unknown setting for %s." % t)
            was = (saved.get("materials") or {}).get(t) or {}
            m = material_of(selected, t) if selected else None
            if m is None:          # (20 Dec, the review: a material this printer no longer has keeps its values as they were, unused; a new one is refused)
                if x != was:
                    raise ValueError("%s is not one of this printer's materials." % t if selected else "Choose this project's printer first.")
                own_mats[t] = x
                continue
            # (20 Dec, the third review: its profile set by hand gives all its values: a new one would never reach it; one kept can be removed)
            if m.get("profile") and any(was.get(k) != v for k, v in x.items()):
                raise ValueError("%s slices with a profile set by hand: its own settings come from it." % t)
            own_mats[t], w = job_validated(selected, {}, x, m, saved=was)
            warnings += [dict(said, material=t) for said in w]          # (the fourth review: shown on its own material's rows only)
        new = dict(values, **job, **levels, **({"materials": own_mats} if own_mats else {}), **({"bed_calibration": True} if calibrate else {}))
        beds.plan(db, items, plan_settings(parts, dict(project, settings=new)), selected)          # (20 Dec, the review: a plan these settings break is refused, never saved)
        save(db, "project/" + pid, d.get("version"), dict(project, settings=new))
        return dict(warnings=warnings) if warnings else None
    elif action == "filament":
        # (19 Dec) the Filament of a bed on the printer page: every part on it prints in this material from now on (one of the printer's), as a
        # prototype unless it is the part's own designed material and it prints as designed; its other choices are kept. (20 Dec) chosen: a
        # material the owner chose, kept by the next Print (a stand-in's, given by Print, follows the printer's first material instead)
        ix, mtype = d.get("bed"), d.get("material")
        if type(ix) != int or not 0 <= ix < len(state["beds"]):
            raise ValueError("Choose a bed.")
        if state["beds"][ix]["stamp"] != d.get("stamp"):
            raise P.Conflict("The plan changed. Review the current bed.")
        selected = next((p for p in machines(db) if p["id"] == state["printer"]), None)
        if not selected or mtype not in selected["profiles"]:
            raise ValueError("Choose one of this printer's materials.")
        for k in {q["id"] for q in state["beds"][ix]["placed"]}:
            item, old = items[k], {x: y for x, y in (parts.get(k) or {}).items() if x != "chosen"}
            as_designed = item["fdm"] and not item["hold"] and item["material"] == mtype
            parts[k] = dict(old, qty=old.get("qty", item["qty"]), preset=old["preset"] if old.get("preset") in beds.PRESETS else item["preset"],
                            face=old.get("face") or (item.get("designFace", "-Z") if item.get("buildReason") else "auto"), selected=True,
                            prototype=not as_designed, material="" if as_designed else mtype, **({} if as_designed else {"chosen": True}))
        beds.plan(db, items, plan_settings(parts, project), selected)          # (refused before anything is saved)
        save(db, key, d.get("partVersion"), parts)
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
        stock = loaded[0] if loaded else ""          # (16 Dec) prototypes print in the printer's first material: Settings, its Materials
        chosen = set(comps)
        for k, item in items.items():
            old = parts.get(k) or {}
            on = k in chosen
            as_designed = item["fdm"] and not item["hold"] and item["material"] in loaded
            # (20 Dec, the review) a part a bed's Filament put in another material keeps it while this printer has it (chosen: action filament),
            # printed now or not
            kept = bool(old.get("chosen")) and bool(old.get("prototype")) and old.get("material") in loaded
            proto = kept or (on and not as_designed and bool(stock))
            parts[k] = dict(qty=old.get("qty", item["qty"]), preset=old["preset"] if old.get("preset") in beds.PRESETS else item["preset"],
                            face=old.get("face") or (item.get("designFace", "-Z") if item.get("buildReason") else "auto"),
                            material=(old["material"] if kept else stock) if proto else "", selected=on, prototype=proto,
                            **({"chosen": True} if kept else {}),
                            **{k2: old[k2] for k2 in ("turn", "tilt", "scale", "at", "quarters") if k2 in old})          # (14 Dec: as the owner turned, scaled and moved it)
        beds.plan(db, items, plan_settings(parts, project), machine)          # (refused before anything is saved)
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
        _, planned = beds.plan(db, items, plan_settings(parts, project), selected)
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
        if old.get("chosen") and v["prototype"] and v["material"] == old.get("material"):          # (20 Dec: the Filament the owner chose, still it)
            new["chosen"] = True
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
        rows, _ = beds.plan(db, items, plan_settings(parts, project), selected)
        # (15 Dec, the review) a turn, a size or a face that no longer fits the printer would take the part off every bed, out of the reach of
        # the bed's tools: refused, nothing changed
        if new["selected"] and any(new.get(x) != old.get(x) for x in ("turn", "tilt", "scale", "face")) and next(
                (r["reason"] for r in rows if r["id"] == k), "") == "Exceeds build volume":
            raise ValueError("Turned or scaled so, it no longer fits this printer: nothing was changed.")
        save(db, key, d.get("version"), parts)


def recipe_settings(project):
    """the owner's slicing settings that are a bed's recipe fields (fdm_recipe.RECIPE_KEYS): over the design's recipe of every bed"""
    return {k: v for k, v in (project.get("settings") or {}).items() if k in fdm_recipe.RECIPE_KEYS}


JOB_KEYS = ("support_enable", "support_type", "adhesion_type")
LEVELS = ("detail", "strength")
PSEUDO = ("support", "bed_calibration")          # (the panel's rows that are no single Cura setting: Supports' choice, the bed's self-calibration)


def panel():
    """(19 Dec) the printer page's Slicing (slicer_settings.json panel): Detail and Strength, each level what it sets, and More settings'
    groups of Cura settings"""
    return shipped("slicer_settings.json").get("panel") or {}


def panel_keys():
    """the Cura settings More settings shows (its rows' keys but Supports' choice and the bed's self-calibration)"""
    return [r["key"] for g in panel().get("groups") or [] for r in g["rows"] if r["key"] not in PSEUDO]


def levels_of(project):
    """(19 Dec) the project's Detail and Strength, each 1 to 5 (none: the design's recipe)"""
    s = project.get("settings") or {}
    return {k: s[k] for k in LEVELS if type(s.get(k)) is int and 1 <= s[k] <= 5}


def plan_settings(parts, project):
    """what the bed planner takes from a project (print_beds.plan): its parts' choices, its own recipe values, its Detail and Strength"""
    return {"parts": parts, "overrides": recipe_settings(project), "levels": levels_of(project)}


def job_settings(project):
    """the owner's slicing settings of a project that are not a bed's recipe: supports, bed adhesion and (19 Dec) every other setting of the
    printer page's More settings, folded into each bed's profile. A material's own settings (its temperatures, flow, cooling, retraction)
    are kept per material (settings.materials: {type: {key: value}}) and fold into the beds printed in it (profile_spec)."""
    keys = (set(JOB_KEYS) | set(panel_keys())) - set(fdm_recipe.RECIPE_KEYS)
    return {k: v for k, v in (project.get("settings") or {}).items() if k in keys}


def material_settings(project, mtype):
    """(19 Dec) the project's own settings for the beds printed in one material (its temperatures, flow, cooling, retraction)"""
    return dict(((project.get("settings") or {}).get("materials") or {}).get(mtype) or {})


def setting_row(p, key, r=None):
    """a setting of the printer's definition as Find a setting shows it (its label, options and the bounds that apply now); None when the printer
    has no Cura project"""
    r = r if r is not None else (resolver(p) if p and is_cura(p) else None)
    if r is None or not r.schema.has(key):
        return None
    import cura_settings
    return cura_settings.row(r, key, "printer")


def standard_options(key):
    """Cura's own options of a job setting as [value, label], from the page's data (slicer_settings.json job: its options, or the values its
    choices set)"""
    out = []
    for f in shipped("slicer_settings.json").get("job") or []:
        if f["key"] == key:
            return [list(o) for o in f.get("options") or []]
        for c in f.get("choices") or []:
            v = (c[2] if len(c) > 2 else {}).get(key)
            if isinstance(v, str) and v not in [o[0] for o in out]:
                out.append([v, c[1]])
    return out


def options_of(p, key, r=None):
    """a setting's options as [value, label]: the printer's definition's, Cura's own when it has none"""
    row = setting_row(p, key, r) or {}
    found = row.get("options")
    if isinstance(found, dict):
        found = list(found.items())
    return [[str(a), str(b)] for a, b in found] if found else standard_options(key)


def job_validated(p, recipe, job, m=None, saved=None):
    """a project's supports and bed adhesion (their types, options of the printer's definition), and every job value within the definition's
    hard bounds, with Cura's usual range as a warning (cura_settings.validate at the job's level), for a printer with its Cura project. (19 Dec)
    m: a material whose own settings these are (checked with its values). saved: these values as saved before (20 Dec, the reviews): one kept
    as it was stays as it is (set for another printer: unused where this printer cannot take it, outside its bounds a warning, never a block:
    its bed's slice says when it cannot print), so it never blocks a change made here; a new or changed one this printer cannot take is
    refused: without its Cura project, anything but the recipe (its profile set by hand gives its supports, bed adhesion and the rest: they
    would never reach its slicer); with it, a setting its definition lacks, and a material's own setting (its temperatures, flow, cooling,
    retraction) at the project's level: it is set per material (materials: {type: {...}}), as one value would print every material; and the
    project's own settings inside a material's (they are set for the whole project)."""
    if "support_enable" in job and type(job["support_enable"]) != bool:
        raise ValueError("Supports are on or off.")
    r = (resolver(p, m) if m is not None else resolver(p)) if p and is_cura(p) else None
    warnings = []
    fresh = {k for k, v in dict(recipe, **job).items() if (saved or {}).get(k) != v}
    if r is None:          # (no definition of its own: its profile set by hand decides all but the recipe)
        if any(k in fresh for k in job):
            raise ValueError("This printer slices with a profile set by hand: only its recipe is set here." if p
                             else "Choose this project's printer first.")
        return job, warnings
    import cura_settings
    for k in job:
        if k in fresh and not r.schema.has(k):
            raise ValueError("Unknown setting: %s." % k)
        if k in fresh and m is None and cura_settings.level_of(r.schema, k)[0] == "material":
            raise ValueError("%s is set per material." % r.schema.label(k))
        if k in fresh and m is not None and cura_settings.level_of(r.schema, k)[0] != "material":          # (20 Dec, the fifth review)
            raise ValueError("%s is set for the whole project, not per material." % r.schema.label(k))
    for k, v in dict(recipe, **job).items():
        if k in job and not r.schema.has(k):          # (kept as it was saved: a setting this printer's definition lacks, never folded)
            continue
        try:
            typed, warning = cura_settings.validate("job", k, v, r, dev.limits(p))
        except ValueError as exc:
            if k in fresh:
                raise
            typed, warning = v, str(exc)
        if k in job:
            job[k] = typed
        if warning:
            warnings.append(dict(key=k, text=warning))
    return job, warnings


def job_fields(p):
    """the printer page's Slicing form, built from data (slicer_settings.json 'job'): each field's key, label, unit and step; its bounds
    (fdm_recipe's, narrowed by the printer's definition); its options (the infill patterns, Cura's support choices, the definition's bed
    adhesion types)"""
    r = resolver(p) if p and is_cura(p) else None
    out = []
    for f in shipped("slicer_settings.json").get("job") or []:
        row = {k: v for k, v in f.items() if k != "choices"}
        key = f["key"]
        if key in fdm_recipe.BOUNDS:
            lo, hi = fdm_recipe.BOUNDS[key]
            own = setting_row(p, key, r) or {}
            row.update(min=max(lo, own["min"]) if type(own.get("min")) in (int, float) else lo,
                       max=min(hi, own["max"]) if type(own.get("max")) in (int, float) else hi)
        elif key == "infill_pattern":
            labels = dict(options_of(p, key, r))
            row["options"] = [[x, labels.get(x, x.capitalize())] for x in fdm_recipe.PATTERNS if not labels or x in labels]
        elif f.get("choices"):
            row["options"] = [[c[0], c[1]] for c in f["choices"]]
            row["sets"] = {c[0]: c[2] for c in f["choices"]}
        else:
            row["options"] = options_of(p, key, r)
        out.append(row)
    return out


def slicing_panel(p):
    """(19 Dec) the printer page's Slicing, from data (slicer_settings.json panel) and the printer's own Cura definition: Detail and Strength
    (each level's name and what it sets), and More settings' groups, each row one setting: its label, unit, step and kind (float, int, bool,
    enum), its hard bounds, its options (with the panel's picture for each), whether it follows a level (by), whether it is kept per material
    (perMaterial: its temperatures, flow, cooling, retraction). A printer without its Cura project shows the recipe, supports, bed adhesion and
    the bed's self-calibration only (any other setting would never reach its slicer)."""
    pn = panel()
    if not p:
        return dict(detail=pn.get("detail"), strength=pn.get("strength"), groups=[])
    import cura_settings
    r = resolver(p) if is_cura(p) else None
    jobs = {f["key"]: f for f in job_fields(p)}
    cold = r is not None and value(r, "machine_heated_bed") is False          # (a printer without a heated bed: no bed temperatures to set)
    bed_keys = set((shipped("slicer_settings.json").get("heaters") or {}).get("bed") or [])
    groups = []
    for g in pn.get("groups") or []:
        rows = []
        for f in g["rows"]:
            k, row = f["key"], dict(f)
            if cold and k in bed_keys:
                continue
            if k in jobs:
                j = jobs[k]
                row.update({x: v for x, v in j.items() if x in ("min", "max", "options", "sets", "unit", "step")})
                row["type"] = "enum" if j.get("options") else "int" if j.get("step") == 1 else "float"
            elif k == "bed_calibration":
                row["type"] = "bool"
            elif r is not None and r.schema.has(k) and cura_settings.level_of(r.schema, k)[0] in ("job", "material", "printer"):
                info = cura_settings.row(r, k, "printer")
                row.update(type=info["type"], unit=info["unit"], options=info["options"] or None, min=info["min"], max=info["max"],
                           perMaterial=cura_settings.level_of(r.schema, k)[0] == "material")
            else:
                continue
            if row.get("pics") and row.get("options"):
                row["options"] = [o + [row["pics"].get(o[0], "")] for o in row["options"]]
            row.pop("pics", None)
            rows.append({x: v for x, v in row.items() if v is not None})
        if rows:
            groups.append(dict(id=g["id"], icon=g["icon"], label=g["label"], rows=rows))
    return dict(detail=pn.get("detail"), strength=pn.get("strength"), groups=groups)


def bed_material(p, m, spec, looked):
    """a bed's material on a workshop printer as the printer page shows it: its type, name and the temperatures it prints at (the setting each
    main field drives, resolved for this job), what is left to check, why it cannot slice yet; the supports and bed adhesion this job prints
    with (cura, for a profile made by the builder: the project's own, else what the printer and the material give)"""
    if m is None:
        return dict(filament=None, sliceBlock=slice_block(p, None), cura=None)
    base = dict(type=m["type"], name=m.get("name") or "")
    if spec is None:
        return dict(filament=dict(base, nozzle=None, bed=None, check=""), sliceBlock=slice_block(p, m), cura=None)
    key = (m["id"], json.dumps(spec["job"], sort_keys=True))
    if key not in looked:
        r = resolver(p, m, spec["job"])
        check = material_check(p, m, r)
        # (19 Dec) every setting of the printer page's More settings as this bed prints it: the speeds as its max flow caps them (capped: the
        # ones it lowered, cura_profile.fold_job)
        import cura_settings
        flow = spec.get("maxFlow") or spec.get("flowCap")
        caps = cura_settings.speed_caps(r, flow) if flow else {}
        shown = r
        if caps:
            facts = kept_facts(p)
            shown = cura_settings.resolve(facts["schema"], facts["containers"], spec, caps=caps) if facts else r
        looked[key] = dict(filament=dict(base, nozzle=value(r, "material_print_temperature"), bed=value(r, "material_bed_temperature"), check=check),
                           sliceBlock=slice_block(p, m, r),
                           cura={k: value(shown, k) for k in (*JOB_KEYS, *panel_keys())}, capped=sorted(caps), flow=flow,
                           # (20 Dec, the review) the settings Cura does not use for this job now (as brim width with a skirt): not shown
                           off=[k for k in panel_keys() if cura_settings.unused(shown, k)])
    return looked[key]


def profile_spec(p, bed, project):
    """What the profile a bed slices with is made from (fold_inputs, with the bed's recipe and the project's supports and adhesion as its job);
    None when the bed slices with a profile set by hand (as it is: profile_check), or its printer has no Cura project to make one from."""
    m = material_of(p, bed["material"])
    if m is None or m.get("profile") or not is_cura(p) or not (p.get("slicerProfile") or {}).get("sha256"):
        return None
    job = {k: v for k, v in bed["recipe"].items() if k in fdm_recipe.RECIPE_KEYS and v is not None}
    # (19 Dec) support interfaces stay off unless the project turns them on (the slicer forced them off before: with tree supports they slice
    # many times slower); (20 Dec, the review) or the printer's own settings do
    first = {} if "support_interface_enable" in (p.get("changes") or {}) else {"support_interface_enable": False}
    job = {**first, **job, **job_settings(project), **material_settings(project, bed["material"])}
    if bed.get("floor"):          # (20 Dec, the review) a load-bearing part is never printed hollow: no vase mode, no thinning infill toward its base
        job.update(FLOOR_JOB)
    return fold_inputs(p, m, job)


FLOOR_JOB = {"magic_spiralize": False, "gradual_infill_steps": 0}


def profile_id(spec):
    """a made profile's id: its inputs' hash (the slicer API takes letters, digits, '-' and '_'): the same job is the same profile, any change a
    new one, never an id reused for other content"""
    return "oe-" + hashlib.sha256(json.dumps(spec, sort_keys=True, separators=(",", ":")).encode()).hexdigest()[:24]


def slice_fields(bed, profile, settings):
    """(14 Dec: the printer's self-calibration is off by default, one of the slicing options) the slice request with a profile set by hand: the
    bed's recipe, that profile, and the bed's self-calibration (G29, BED_MESH_CALIBRATE) only when the owner turned it on, as the Clarvis API
    (default false)"""
    return dict({k: v for k, v in bed["recipe"].items() if v is not None}, profile_id=profile,
                run_bed_autocalibration="true" if settings.get("bed_calibration") else "false")


def profile_fields(profile, settings):
    """the slice request with a profile made for the job: that profile, which already holds the recipe, and the self-calibration; (19 Dec)
    safe_profile false: the slicer prints the profile's own values (only its structural settings are its own: slicers.py forced)"""
    return dict(profile_id=profile, run_bed_autocalibration="true" if settings.get("bed_calibration") else "false", safe_profile="false")


OLD_SLICER = ("This slicer is older than the builder needs (curaengine-slicer-api b03f637): Settings > Workshop > Slicer > Update, or update "
              "its server.")


def own_slicer(engine):
    """(20 Dec, the review) the slicer in use is this computer's own install, the one Settings > Workshop > Slicer can Update (its state file
    only: no Docker call); a slicer server elsewhere is updated where it runs"""
    try:
        import slicers
        s = slicers.adapter().state()
    except Exception:
        return False
    return s.get("phase") == "on" and bool(s.get("url")) and engine.get("url") == s.get("url")


_GC = {"at": 0.0}
MISSING = object()


def read_back(engine, pid):
    """what the slicer stored for a profile (GET /profiles/{id}/download): every setting's value, the extruder's over the printer's"""
    out = {}

    def walk(node):
        if isinstance(node, dict):
            for k, v in node.items():
                if isinstance(v, dict) and "default_value" in v:
                    out[k] = v["default_value"]
                if isinstance(v, (dict, list)):
                    walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)
    try:
        with zipfile.ZipFile(io.BytesIO(dev.request(engine, "/profiles/" + pid + "/download", binary=True))) as z:
            for name in ("machine.def.json", "extruder.def.json"):
                if name in z.namelist():
                    walk(json.loads(z.read(name)))
    except (zipfile.BadZipFile, KeyError, json.JSONDecodeError) as exc:
        raise ValueError("The slicer's copy of this profile could not be read back: slice again.") from exc
    return out


def same(want, got):
    """a value the builder wrote and the one the slicer stored: numbers within a millionth, whole numbers, on/off and text exactly"""
    if isinstance(want, bool) or isinstance(got, bool):
        return isinstance(want, bool) and isinstance(got, bool) and want == got
    if isinstance(want, (int, float)) and isinstance(got, (int, float)):
        if isinstance(want, int) and isinstance(got, int):
            return want == got
        return math.isclose(float(want), float(got), rel_tol=1e-6, abs_tol=1e-9)
    return got is not MISSING and str(want) == str(got)


def fits(meta, p):
    """a profile's build size and nozzle are the printer's (as profile_check checks a profile set by hand)"""
    for key, setting in zip(("build_width", "build_depth", "build_height", "nozzle_size"), [*p["volume"], p["nozzle"]]):
        v = meta.get(key)
        if v is not None and (not math.isfinite(float(v)) or abs(float(v) - setting) > 0.02):
            raise ValueError("Cura profile and workshop printer dimensions or nozzle differ.")


def ensure_profile(db, engine, p, spec):
    """The profile a job slices with, made on the slicer when it is not there yet, one at a time (PROFILE_LOCK): its id is its inputs' hash
    (profile_id), so a profile the slicer has and this workshop read back is used as it is. Otherwise the printer's .3mf is folded for the job
    (cura_profile.fold_job: Cura's resolution of every level, written as literals), sent (POST /profiles/from-3mf; 409: there already), and
    read back (its download): every value the fold wrote must be what the slicer stored, else the profile is deleted and the slice refused
    (the same inputs would give the same mismatch: a fault in the builder, its inputs logged). Recorded with what went in and came back, and
    old profiles of this workshop removed (gc_profiles). Returns its id and what its G-code must show (expect_from)."""
    import cura_profile
    pid = profile_id(spec)
    with PROFILE_LOCK:
        row = db.execute("SELECT readback FROM workshop_profile WHERE id=?", (pid,)).fetchone()
        try:
            meta = dev.request(engine, "/profiles/" + pid)
        except dev.DeviceResponseError as exc:
            if exc.status != 404:
                raise
            meta = None
        if meta is not None and row and row[0]:
            fits(meta, p)
            db.execute("UPDATE workshop_profile SET used=? WHERE id=?", (time.time(), pid))
            db.commit()
            back = json.loads(row[0])
        else:
            facts = kept_facts(p)
            if not facts or facts["sha256"] != spec["project"]:
                raise P.Conflict("This printer's .3mf changed: review the bed again.")
            folded, written = cura_profile.fold_job(facts["data"], spec, facts["schema"])
            if meta is None:
                m = material_of(p, spec["material"]["type"]) or {}
                try:
                    dev.request(engine, "/profiles/from-3mf", "POST",
                                dict(name=("%s · %s" % (p["name"], m.get("name") or spec["material"]["type"]))[:80], nozzle_size=p["nozzle"], profile_id=pid,
                                     description="Own Everything · %s · %s" % (spec["material"]["type"], pid[3:11])), ("file_3mf", "profile.3mf", folded))
                except dev.DeviceResponseError as exc:
                    if exc.status != 409:          # (409: the same inputs made it already)
                        raise ValueError("The slicer did not take this printer's profile (it answered %d): replace its .3mf with a project saved "
                                         "by Cura." % exc.status) from exc
                meta = dev.request(engine, "/profiles/" + pid)
            fits(meta, p)
            full = read_back(engine, pid)
            for key, want in written.items():
                got = full.get(key, MISSING)
                if not same(want, got):
                    try:
                        dev.request(engine, "/profiles/" + pid, "DELETE")
                    except ValueError:
                        pass          # (gone already, or the slicer stopped: the next slice makes it again)
                    print("profile read back differs:", json.dumps(dict(id=pid, key=key, wrote=want, stored=None if got is MISSING else got,
                                                                         inputs=spec), default=str), flush=True)
                    raise ValueError("The slicer stored %s as %s, not %s: a fault in the builder, not in this printer's settings (what went in is in "
                                     "the builder's log)." % (facts["schema"].label(key), "nothing" if got is MISSING else got, want))
            keys = set(written) | set(TEMPERATURE_KEYS) | {"material_diameter", "cool_min_temperature", "machine_heated_bed"} | set(
                m.group(1) for m in dev.PLACEHOLDER.finditer(facts["start"] or ""))
            back = {k: full[k] for k in keys if k in full}
            now = time.time()
            db.execute("INSERT OR REPLACE INTO workshop_profile VALUES(?,?,?,?,?,?,?,?)",
                       (pid, p["id"], json.dumps(spec, sort_keys=True, default=str), json.dumps(written, default=str), json.dumps(back, default=str),
                        engine["url"], now, now))
            db.commit()
        gc_profiles(db, engine)
    return pid, expect_from(p, spec, pid, back)


def expect_from(p, spec, pid, back):
    """what a slice from a made profile must show in its G-code (validate_gcode), from what the slicer stored: the material (for its messages
    and its weight), the first-layer and later temperatures (and how cool a short layer may print), every start G-code line whose placeholders
    are settings the slicer filled, with their values, and the max flow"""
    facts = kept_facts(p) or {}
    m = material_of(p, spec["material"]["type"]) or {}
    num = lambda k: back.get(k) if type(back.get(k)) in (int, float) else None
    # (19 Dec: the settings check) a printer without a heated bed prints no bed temperature (the slicer forced it on before b03f637)
    heated = str(back.get("machine_heated_bed", True)).strip().lower() not in ("false", "0")          # (stored as False or as its text)
    temps = dict(nozzle0=num("material_print_temperature_layer_0"), nozzle=num("material_print_temperature"),
                 bed0=num("material_bed_temperature_layer_0") if heated else None, bed=num("material_bed_temperature") if heated else None,
                 coolMin=num("cool_min_temperature"))
    lines = []
    for line in (facts.get("start") or "").splitlines():
        code = line.split(";", 1)[0].strip()
        keys = [mt.group(1) for mt in dev.PLACEHOLDER.finditer(code)]
        if keys and all(k in back for k in keys) and code.count("{") == len(keys):          # (an expression is the fold's to expand)
            lines.append(dict(template=code, keys=keys, values=[back[k] for k in keys]))
    return dict(profile=pid, material=dict(type=spec["material"]["type"], name=m.get("name") or "", density=m.get("density"),
                                           diameter=num("material_diameter") or spec.get("diameter")),
                temps={k: v for k, v in temps.items() if v is not None}, startLines=lines, maxFlow=spec.get("maxFlow"))


def gc_profiles(db, engine, now=None):
    """the profiles this workshop made that no slice used for 14 days, deleted from the slicer (one already gone is fine) and forgotten: at most
    20 at a time, at most once every 10 minutes (a slice's job lives an hour: none of them is in use)"""
    now = now or time.time()
    if now - _GC["at"] < 600:
        return
    _GC["at"] = now
    for (pid,) in db.execute("SELECT id FROM workshop_profile WHERE used<? AND id LIKE 'oe-%' ORDER BY used LIMIT 20",
                             (now - 14 * 86400,)).fetchall():
        try:
            dev.request(engine, "/profiles/" + pid, "DELETE")
        except dev.DeviceResponseError as exc:
            if exc.status != 404:
                continue
        except ValueError:
            break          # (the slicer does not answer: next time)
        db.execute("DELETE FROM workshop_profile WHERE id=?", (pid,))
    db.commit()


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
               profile=None if state["planningOnly"] else bed.get("profile") or machine["profiles"].get(bed["material"]),
               profileControlled=fdm_recipe.PROFILE_FIELDS,**{k:v for k,v in bed.items() if k!="profile"})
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
ASKED = {}          # (the material a job's slice asked for, by its id)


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
    or printed again (its slicer's message was lost on the send). (16 Dec) Weighed with what its slice asked for, when it says (the material's
    own density and the printer's filament diameter, kept with the job: also after the plan changed), else by its bed's material."""
    if r["state"] in ("starting", "slicing", "failed"):
        return {}
    facts = gcode_facts(r["id"])
    if not facts:
        return {}
    if r["id"] not in ASKED:          # (written once, when its slice started: read once)
        if len(ASKED) > 400:
            ASKED.clear()
        ASKED[r["id"]] = expected(r["id"]).get("material") or {}
    asked = ASKED[r["id"]]
    material = asked.get("type") or next((p.get("material") for p in plans if p.get("stamp") == r["stamp"]), "")
    out = dict(printTime=facts.get("time"), filament=facts.get("filament"), layers=facts.get("layers"))
    if facts.get("filament"):
        out["grams"] = dev.grams(facts["filament"], material, asked.get("diameter") or 1.75, asked.get("density"))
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
    if bed.get("sliceBlock"):
        raise ValueError(bed["sliceBlock"])
    project = project_settings(db, pid, state["revision"], state["kit"])[0]
    settings = project.get("settings") or {}
    spec = profile_spec(printer, bed, project)
    if spec is not None:          # (16 Dec) a profile made for exactly this job, before the job's row: a refusal leaves no job behind
        profile, asked = ensure_profile(db, engine, printer, spec)
        fields = profile_fields(profile, settings)
    else:          # (a profile set by hand: used as it is, the recipe sent with the slice)
        profile, asked = dev.profile_check(engine, printer, bed["material"]), {}
        fields = slice_fields(bed, profile, settings)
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
    # (12 Dec) what the slice asked for, checked in its G-code (validate_gcode): the layer height as the bed shows it, the printer's start macro;
    # (16 Dec) for a made profile, what the slicer stored: the material's temperatures, start lines and max flow
    sp = printer.get("slicerProfile") or {}
    # (19 Dec: the settings check) adaptive layers vary the layer height by design: none to hold the file to
    adaptive = bool((bed.get("cura") or {}).get("adaptive_layer_height_enabled"))
    keep_expected(jid, dict(layer=None if adaptive else bed["recipe"].get("layer_height"), startMacro=sp.get("startMacro", ""),
                            startTemps=bool(sp.get("startTemps")), **asked))
    try:
        job = dev.request(engine, "/slice/start", "POST", fields, ("model", "bed.stl", model))
        remote = job.get("job_id", "")
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", remote):
            raise ValueError("Cura did not return a job ID.")
        if fields.get("safe_profile") == "false" and job.get("safe_profile") is not False:          # (19 Dec: a slicer from before b03f637)
            try:
                dev.request(engine, "/slice/job/" + remote, "DELETE")
            except ValueError:
                pass
            # (Settings shows its Update until the slicer is set up again: workshop_cura.engine writes the setting anew)
            ver, eng = config(db, "engine", DEFAULT_ENGINE)
            if not eng.get("outdated"):
                save(db, "engine", ver, dict(eng, outdated=True))
            raise ValueError(OLD_SLICER)
        if fields.get("safe_profile") == "false":          # (20 Dec, the review) a slicer that answers as the pin needs: updated meanwhile, wherever it runs
            ver, eng = config(db, "engine", DEFAULT_ENGINE)
            if eng.get("outdated"):
                save(db, "engine", ver, {k: v for k, v in eng.items() if k != "outdated"})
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
