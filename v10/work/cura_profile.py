"""cura_profile.py (12 Dec) — a printer's Cura project (.3mf) read the way Cura reads it, and made ready for the local slicer (workshop_cura.py).

Cura resolves every setting through a stack of containers, highest first: user, quality_changes, intent, quality, material, variant,
definition_changes, definition. The project lists that order in its .global.cfg (the printer) and .extruder.cfg (each extruder). The slicer API
(makermate/curaengine-slicer-api) reads only the definition, definition_changes and quality_changes: a layer height kept in the quality container
(Cura's 'Standard Quality': 0.2 mm) or a filament's temperatures kept in the material are lost, and CuraEngine falls back to its own defaults
(0.1 mm layers). fold() writes the whole stack into the quality_changes the API reads, so what reaches CuraEngine is what Cura would slice.

It also does what Cura's front end does before it calls CuraEngine: when the printer's start G-code passes the temperatures to the printer
({material_print_temperature_layer_0} in 'START_PRINT EXTRUDER_TEMP=...'), Cura does not heat and wait before it (material_print_temp_prepend and
material_bed_temp_prepend are false). CuraEngine alone always does: a printer that probes its bed with the nozzle then oozes onto the bed.

fold_job() makes the profile of one job: the project with another material, the printer's own changes and the job's settings folded in the
way Cura resolves them (cura_settings), every value the slicer API would work out differently written as a value, speeds capped at the
material's max flow, and the start and end G-code expanded here (Cura's tokens, formulas and {if} blocks: the API fills only plain names).

  stack(zipfile)    {global, extruder, machine, variant, material, start}: the resolved values of each stack and the raw start G-code
  summary(zipfile)  what the workshop keeps of a printer's Cura project (name, build volume, nozzle, layer height, line width, start macro, and
                    the facts its materials are matched by: definition, nozzle variant, filament diameter, extruders, excluded materials)
  start_facts(start_gcode)  the start macro's name and whether the start G-code passes the nozzle and bed temperatures
  fold(data)        the .3mf with its stack written into quality_changes (and the two prepend settings), for POST /profiles/from-3mf
  containers(z)     the project's stacks as Cura orders them (first extruder), with its material's values for this printer and its facts
  resolver(data, spec, schema)  Cura's resolution of the project with a job's material, printer changes and settings on top
  fold_job(data, spec, schema)  (the job's profile as a .3mf, {setting: value} it wrote): what the slicer must read back
  expand_gcode(text, values, ...)  a start or end G-code template filled in as Cura does
  unexpanded(text, flavor)  the lines of a G-code that still hold Cura template syntax
"""

import configparser
import hashlib
import io
import json
import re
import zipfile
from pathlib import Path, PurePosixPath
from urllib.parse import unquote

import cura_materials

SUFFIXES = (".inst.cfg", ".xml.fdm_material", ".def.json", ".global.cfg", ".extruder.cfg", ".cfg")
NOZZLE_TEMPS = ("material_print_temperature", "material_print_temperature_layer_0", "default_material_print_temperature",
                "material_initial_print_temperature", "material_final_print_temperature", "material_standby_temperature", "print_temperature")
BED_TEMPS = ("material_bed_temperature", "material_bed_temperature_layer_0")
GCODE_WORD = re.compile(r"^[GMT]\d")
MACRO = re.compile(r"^([A-Z][A-Z0-9_]{2,})(?:\s|$)")
SLOTS = ("user", "quality_changes", "intent", "quality", "material", "variant", "definition_changes", "definition")
GCODE_KEYS = ("machine_start_gcode", "machine_end_gcode", "machine_extruder_start_code", "machine_extruder_end_code")
EQUALIZE = "speed_equalize_flow_width_factor"
FOLDED = ("Cura/workshop_folded_global.inst.cfg", "Cura/workshop_folded_extruder.inst.cfg", "Cura/workshop_folded_settings.inst.cfg")


def _fold_version():
    """a hash of what decides a folded profile's values: this file, the resolver, and the data files they read (a change to any of them
    gives new profile ids, so a profile made before it is never reused)"""
    here = Path(__file__).resolve().parent
    h = hashlib.sha256()
    for f in (here / "cura_profile.py", here / "cura_settings.py", cura_materials.MANUFACTURING / "slicer_settings.json",
              cura_materials.ENGINE_KEYS, cura_materials.RULES):
        h.update(f.name.encode() + b"\0" + (f.read_bytes() if f.is_file() else b"") + b"\0")
    return h.hexdigest()[:16]


FOLD_VERSION = _fold_version()


def _ini(text):
    """a Cura container or stack file; a line of a multi-line value that starts with ';' (a G-code comment) stays in the value, as Cura's own
    reader keeps it"""
    c = configparser.RawConfigParser(strict=False, comment_prefixes=())
    c.optionxform = str
    try:
        c.read_string(text)
    except configparser.Error as exc:
        raise ValueError("This Cura project's settings could not be read: export it again from Cura as a 3MF project.") from exc
    return c


def _ids(z):
    """container id -> archive entry (Cura names each file after its container's id)"""
    out = {}
    for n in z.namelist():
        if not n.startswith("Cura/"):
            continue
        base = n[5:]
        for s in SUFFIXES:
            if base.endswith(s):
                cid = base[: -len(s)]
                out.setdefault(cid, n)
                out.setdefault(unquote(cid), n)
                break
    return out


def _entry(ids, cid):
    """a container's archive entry; a material derived for a printer or a nozzle ('generic_pla_175_creality_ender3') is the material file whose
    name is its longest prefix (Cura keeps only the base file in a project)"""
    if not cid:
        return None
    if cid in ids:
        return ids[cid]
    stems = [s for s, n in ids.items() if n.endswith(".xml.fdm_material") and cid.startswith(s + "_")]
    return ids[max(stems, key=len)] if stems else None


def _material(z, entry, machine, variant):
    """a .fdm_material's settings as Cura applies them: its own, then its machine's, then that machine's nozzle (hotend); '__material_type'
    is its <material> text in capitals"""
    try:
        e = cura_materials.read(z.read(entry), entry.rsplit("/", 1)[-1])
    except ValueError:
        return {}
    out, _ = cura_materials.values(e, dict(definition=machine, variant=variant))
    for k in cura_materials.METADATA_MAP.values():
        out.pop(k, None)
    if e.get("material"):
        out["__material_type"] = e["material"].strip().upper()
    return out


def _values(z, ids, stack_entry, machine="", variant_name=""):
    """one stack's values, lowest container first so higher ones win; the definition itself (.def.json) is left to the API. Also returns
    {type: container id} of what it found."""
    st = _ini(z.read(stack_entry).decode("utf-8", "replace"))
    order = sorted(((int(k), v) for k, v in st.items("containers") if k.isdigit()), reverse=True) if st.has_section("containers") else []
    values, kinds = {}, {}
    if not order:                                                     # (a hand-made project with no stack order: its files, the stack file last)
        for n in sorted(z.namelist()):
            if n.startswith("Cura/") and n.endswith(".inst.cfg"):
                c = _ini(z.read(n).decode("utf-8", "replace"))
                values.update(c.items("values") if c.has_section("values") else [])
        values.update(st.items("values") if st.has_section("values") else [])
        return values, kinds, st
    for _, cid in order:
        entry = _entry(ids, cid)
        if not entry or entry.endswith(".def.json"):
            continue
        if entry.endswith(".fdm_material"):
            kinds["material"] = cid
            found = _material(z, entry, machine, variant_name)
            kinds["material_type"] = found.pop("__material_type", "")
            values.update(found)
            continue
        c = _ini(z.read(entry).decode("utf-8", "replace"))
        kind = c.get("metadata", "type", fallback="")
        kinds[kind] = cid
        if kind == "variant":
            kinds["variant_name"] = c.get("general", "name", fallback="")
        if c.has_section("values"):
            values.update({k: v for k, v in c.items("values")})
    return values, kinds, st


def stack(z):
    """the resolved global and extruder stacks of a Cura project"""
    ids = _ids(z)
    names = z.namelist()
    glob = next((n for n in sorted(names) if n.startswith("Cura/") and n.endswith(".global.cfg")), None)
    if not glob:
        raise ValueError("This Cura project has no printer in it: in Cura, File > Export... > 3MF with the printer selected.")
    gvals, gkinds, gst = _values(z, ids, glob)
    order = dict((int(k), v) for k, v in gst.items("containers") if k.isdigit()) if gst.has_section("containers") else {}
    machine = order.get(max(order)) if order else ""
    ext = sorted(n for n in names if n.startswith("Cura/") and n.endswith(".extruder.cfg"))
    evals, ekinds = {}, {}
    if ext:
        # the first extruder (position 0); a variant's name (its nozzle, '0.4mm Nozzle') picks the material's hotend settings
        first = min(ext, key=lambda n: _ini(z.read(n).decode("utf-8", "replace")).get("metadata", "position", fallback="9"))
        _, probe, _ = _values(z, ids, first)
        evals, ekinds, _ = _values(z, ids, first, machine, probe.get("variant_name", ""))
    start = evals.get("machine_start_gcode") or gvals.get("machine_start_gcode")
    if start is None and machine in ids and ids[machine].endswith(".def.json"):
        start = _definition_default(z.read(ids[machine]), "machine_start_gcode")
    return dict(globalValues=gvals, extruderValues=evals, machine=machine, kinds=gkinds, extruderKinds=ekinds,
                name=gst.get("general", "name", fallback=""), start=start or "",
                settingVersion=gst.get("metadata", "setting_version", fallback=""))


def _definition_default(raw, key):
    try:
        d = json.loads(raw)
    except ValueError:
        return None
    todo = [d]
    while todo:
        o = todo.pop()
        if isinstance(o, dict):
            if key in o and isinstance(o[key], dict) and "default_value" in o[key]:
                return str(o[key]["default_value"])
            todo.extend(o.values())
        elif isinstance(o, list):
            todo.extend(o)
    return None


def _uncommented(text):
    """the G-code without its ';' comments, as Cura's front end reads it before it looks for temperature placeholders (StartSliceJob)"""
    return re.sub(r";.+?(\n|$)", "\n", text or "")


def start_facts(start):
    """the printer's start macro (a Klipper macro such as START_PRINT or PRINT_START: the first word of the start G-code that is not a G, M or T
    code) and whether the start G-code passes the nozzle and the bed temperature to the printer (Cura's own test, StartSliceJob: a placeholder
    inside a comment does not count)"""
    macro = ""
    for line in (start or "").splitlines():
        code = line.split(";", 1)[0].strip()
        if not code or GCODE_WORD.match(code):
            continue
        m = MACRO.match(code)
        if m:
            macro = m.group(1)
            break
    code = _uncommented(start)
    nozzle = re.search(r"\{(%s)(,\s?\w+)?\}" % "|".join(NOZZLE_TEMPS), code) is not None
    bed = re.search(r"\{(%s)(,\s?\w+)?\}" % "|".join(BED_TEMPS), code) is not None
    return dict(startMacro=macro, startTemps=nozzle, startBedTemps=bed)


def _num(v):
    try:
        x = float(str(v).strip())
    except (TypeError, ValueError):
        return None
    return x if x == x and 0 < x < 1e6 else None


def summary(z):
    s = stack(z)
    g, e = s["globalValues"], s["extruderValues"]
    both = dict(g, **e)
    out = dict(app="Cura", name=s["name"][:80], volume=[_num(g.get(k)) for k in ("machine_width", "machine_depth", "machine_height")],
               nozzle=_num(e.get("machine_nozzle_size") or g.get("machine_nozzle_size")), layerHeight=_num(g.get("layer_height")),
               lineWidth=_num(both.get("line_width")),
               materials=[s["extruderKinds"]["material_type"]] if s["extruderKinds"].get("material_type") else [],
               supports=str(both.get("support_enable", "False")).strip().lower() in ("true", "1", "yes"))          # (13 Dec: the printer page shows it; Cura's default: off)
    out.update(start_facts(s["start"]))
    try:
        c = containers(z)
    except (ValueError, KeyError):
        return out
    out.update({k: c[k] for k in ("definition", "definitionName", "variant", "diameter", "extruders", "exclude", "hasMaterials")})
    return out


def fold(data, name=""):
    """the Cura project with its whole stack in the quality_changes the slicer API reads (one for the printer, one for its extruder), and Cura's
    prepend rule applied; everything else in the archive stays as it was"""
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as exc:
        raise ValueError("Choose a valid Cura project saved as 3MF.") from exc
    with z:
        s = stack(z)
        facts = start_facts(s["start"])
        drop = set()
        for n in z.namelist():
            if n.startswith("Cura/") and n.endswith(".inst.cfg"):
                c = _ini(z.read(n).decode("utf-8", "replace"))
                if c.get("metadata", "type", fallback="") == "quality_changes":
                    drop.add(n)
        g = {k: v for k, v in s["globalValues"].items() if k not in GCODE_KEYS}
        e = {k: v for k, v in s["extruderValues"].items() if k not in GCODE_KEYS}
        if facts["startTemps"]:
            g["material_print_temp_prepend"] = "False"
        if facts["startBedTemps"]:
            g["material_bed_temp_prepend"] = "False"
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as w:
            for info in z.infolist():
                if info.filename not in drop:
                    w.writestr(info, z.read(info.filename))
            for fname, values, extra in ((FOLDED[0], g, ""), (FOLDED[1], e, "position = 0\n")):
                w.writestr(fname, _cfg(name or s["name"] or "Workshop profile", s["machine"], s["settingVersion"], values, extra))
        return out.getvalue()


def _cfg(name, definition, version, values, extra, kind="quality_changes"):
    lines = ["[general]", "version = 4", "name = " + name.replace("\n", " "), "definition = " + (definition or "fdmprinter"), "",
             "[metadata]", "type = " + kind]
    if kind == "quality_changes":
        lines.append("quality_type = normal")
    lines.append("setting_version = " + (version or "22"))
    if extra:
        lines.append(extra.rstrip("\n"))
    lines += ["", "[values]"]
    for k, v in sorted(values.items()):
        text = str(v).replace("\r", "")
        lines.append(k + " = " + "\n\t".join(text.split("\n")))
    return "\n".join(lines) + "\n"


def entries_ok(data):
    """a quick look at the archive before anything else reads it"""
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        entries = z.infolist()
        if len(entries) > 3000 or sum(e.file_size for e in entries) > 512 * 1024 ** 2:
            raise ValueError("Choose a smaller slicer project.")
        if any(e.filename.startswith("/") or ".." in PurePosixPath(e.filename).parts for e in entries):
            raise ValueError("Invalid archive paths in the slicer project.")


# ---- one job's profile


def _stack_file(z, entry):
    st = _ini(z.read(entry).decode("utf-8", "replace"))
    order = {}
    if st.has_section("containers"):
        order = {int(k): v for k, v in st.items("containers") if k.isdigit()}
    return st, order


def _container(z, entry):
    c = _ini(z.read(entry).decode("utf-8", "replace"))
    return dict(values={k: v for k, v in c.items("values")} if c.has_section("values") else {},
                kind=c.get("metadata", "type", fallback=""), name=c.get("general", "name", fallback=""),
                definition=c.get("general", "definition", fallback=""))


def containers(z):
    """The project's stacks as Cura orders them, highest first: global and first extruder, each a list of {kind, id, entry, values (text),
    name}; the extruder's material slot holds its material file's values for this printer (its own, its machine block, its nozzle's).
    Also: machine (Cura's printer id), definitionName, extruderDefinition, variant (the nozzle's name), material (the material file's entry,
    or None), name (the printer's), start and end G-code, settingVersion, extruders (count), exclude (materials the printer excludes),
    hasMaterials, diameter (the printer's filament, Cura's order: the extruder's variant, its machine settings and definition, then the
    printer's; never a material's), flavor (the G-code flavour), and drop (archive entries of the other extruders)."""
    ids = _ids(z)
    names = z.namelist()
    glob = next((n for n in sorted(names) if n.startswith("Cura/") and n.endswith(".global.cfg")), None)
    if not glob:
        raise ValueError("This Cura project has no printer in it: in Cura, File > Export... > 3MF with the printer selected.")
    gst, gorder = _stack_file(z, glob)
    machine = gorder.get(7, "")
    stacks = []
    for n in sorted(x for x in names if x.startswith("Cura/") and x.endswith(".extruder.cfg")):
        st, order = _stack_file(z, n)
        try:
            pos = int(st.get("metadata", "position", fallback="99"))
        except ValueError:
            pos = 99
        stacks.append((pos, n, st, order))
    stacks.sort(key=lambda s: (s[0], s[1]))
    first = stacks[0] if stacks else None

    def defs(cid):
        entry = _entry(ids, cid)
        if entry and entry.endswith(".def.json"):
            try:
                return json.loads(z.read(entry))
            except ValueError:
                return {}
        return {}
    mdef = defs(machine)
    meta = mdef.get("metadata") or {}

    def build(order, extruder):
        out = []
        variant = ""
        for slot, kind in enumerate(SLOTS):
            cid = order.get(slot, "")
            entry = _entry(ids, cid)
            item = dict(kind=kind, id=cid, entry=entry, values={}, name="")
            if kind == "definition":
                pass
            elif kind == "material":
                pass
            elif entry and entry.endswith(".inst.cfg"):
                c = _container(z, entry)
                item.update(values=c["values"], name=c["name"])
                if kind == "variant":
                    variant = c["name"]
            out.append(item)
        return out, variant

    gl, _ = build(gorder, False)
    ext, variant, material = [], "", None
    if first:
        ext, variant = build(first[3], True)
        mat = next(c for c in ext if c["kind"] == "material")
        if mat["entry"] and mat["entry"].endswith(".xml.fdm_material"):
            try:
                material = cura_materials.read(z.read(mat["entry"]), mat["entry"].rsplit("/", 1)[-1])
            except ValueError:
                material = None
            if material is not None:
                mat["values"], _ = cura_materials.values(material, dict(definition=machine, variant=variant))
                mat["name"] = material.get("name", "")
    if not gorder and not ext:          # (a hand-made project with no stack order: each container by its own type)
        for n in sorted(names):
            if n.startswith("Cura/") and n.endswith(".inst.cfg"):
                c = _container(z, n)
                if c["kind"] in SLOTS:
                    gl.append(dict(kind=c["kind"], id=n[5:-9], entry=n, values=c["values"], name=c["name"]))
    edef_id = first[3].get(7, "") if first else ""
    edef = defs(edef_id)

    def first_value(key, chain):
        for c in chain:
            if key in c["values"]:
                return c["values"][key]
        return None

    def default(d, key):
        todo = [(d or {}).get("settings") or {}]
        while todo:
            node = todo.pop()
            if isinstance(node.get(key), dict):
                v = node[key].get("default_value")
                return None if v is None else str(v)
            todo.extend(v.get("children") or {} for v in node.values() if isinstance(v, dict))
        return None

    diameter = None
    for raw in (first_value("material_diameter", [c for c in ext if c["kind"] in ("variant", "definition_changes")]), default(edef, "material_diameter"),
                first_value("material_diameter", [c for c in gl if c["kind"] in ("variant", "definition_changes")]), default(mdef, "material_diameter")):
        if raw is not None and not str(raw).strip().startswith("="):
            try:
                diameter = round(float(str(raw).replace(",", ".")), 3)
                break
            except ValueError:
                continue

    def gcode(key, chain, d):
        v = first_value(key, [c for c in chain if c["kind"] != "material"])
        return v if v is not None else (default(d, key) or "")

    keep = {glob} | ({first[1]} if first else set())
    used = {c["entry"] for c in gl + ext if c.get("entry")}
    drop = set()
    for pos, n, st, order in stacks[1:]:
        drop.add(n)
        for cid in order.values():
            e = _entry(ids, cid)
            if e and e not in used and e not in keep:
                drop.add(e)
    flavor = first_value("machine_gcode_flavor", [c for c in gl if c["kind"] != "material"]) or default(mdef, "machine_gcode_flavor") or ""
    return dict(
        **{"global": gl, "extruder": ext},
        machine=machine, definitionName=str(mdef.get("name") or ""), extruderDefinition=edef_id, variant=variant, material=material,
        name=gst.get("general", "name", fallback=""), settingVersion=gst.get("metadata", "setting_version", fallback=""),
        start=gcode("machine_start_gcode", gl, mdef), end=gcode("machine_end_gcode", gl, mdef),
        extruderStart=gcode("machine_extruder_start_code", ext, edef) if first else "", extruderEnd=gcode("machine_extruder_end_code", ext, edef) if first else "",
        extruders=len(meta.get("machine_extruder_trains") or {}) or len(stacks) or 1,
        exclude=[str(x) for x in meta.get("exclude_materials") or []], hasMaterials=str(meta.get("has_materials", True)).lower() != "false",
        diameter=diameter or 2.85, flavor=str(flavor), drop=sorted(drop),
        definition=machine,
        qualityName=next((c["name"] for c in gl if c["kind"] == "quality"), ""),
        qualityChangesName=next((c["name"] for c in gl if c["kind"] == "quality_changes"), ""),
    )


_CONTAINERS = {}


def _project(data):
    """containers() of a project's bytes, kept for the few projects a session reads"""
    key = hashlib.sha256(data).hexdigest()
    if key not in _CONTAINERS:
        if len(_CONTAINERS) > 8:
            _CONTAINERS.clear()
        try:
            z = zipfile.ZipFile(io.BytesIO(data))
        except zipfile.BadZipFile as exc:
            raise ValueError("Choose a valid Cura project saved as 3MF.") from exc
        with z:
            _CONTAINERS[key] = containers(z)
    return _CONTAINERS[key]


def resolver(data, spec=None, schema=None, caps=None):
    """Cura's resolution of a project with a job's material, the printer's changes and the job's settings on top (spec as fold_job takes it);
    without spec, the project as it is"""
    import cura_settings
    cont = _project(data)
    if schema is None:
        schema = cura_settings.schema(data)
    return cura_settings.resolve(schema, cont, spec, caps=caps)


# ---- start and end G-code


_TEMPLATE = re.compile(r"{\s*(?P<condition>if|else|elif|endif)?\s*(?P<expression>[^{}]*?)\s*(?:,\s*(?P<extruder_nr>[^{},'\"]+))?\s*}(?P<end_of_line>\n?)")


class _Keep(Exception):
    """a token Cura fills only when it slices (the clock, the job's name, its filament): left as it is written"""


def gcode_tokens(r, cont, spec):
    """what Cura's front end offers a start or end G-code beyond the settings (slicer_settings.json 'gcode', from Cura's StartSliceJob):
    renamed settings, the material's identity, the quality's names and fixed values"""
    import cura_settings
    g = cura_settings.data().get("gcode") or {}
    out = {}
    for token, key in (g.get("aliases") or {}).items():
        out[token] = ("setting", key)
    mat = (spec or {}).get("material") or {}
    given = dict(mat.get("tokens") or {})
    values = dict(mat.get("values") or {})
    own = (cont or {}).get("material") or {}
    same = own and not mat
    ident = dict(material_type=values.get("material_type") or (own.get("material") if same else mat.get("type")),
                 material_brand=values.get("material_brand") or (own.get("brand") if same else None),
                 material_guid=values.get("material_guid") or (own.get("guid") if same else None),
                 material_id=own.get("id") if same else None, material_name=own.get("name") if same else None,
                 material_density=own.get("density") if same else None)
    for token in g.get("material") or []:
        v = given.get(token, ident.get(token))
        if v is not None:
            out[token] = ("value", v)
    for token, kind in (g.get("stack") or {}).items():
        out[token] = ("value", (cont or {}).get("qualityName" if kind == "quality" else "qualityChangesName", ""))
    for token, v in (g.get("fixed") or {}).items():
        out[token] = ("value", v)
    for token in g.get("later") or []:
        out[token] = ("later", None)
    return out


def expand_gcode(text, r, tokens=None, flavor=""):
    """a start or end G-code template filled in the way Cura does (Cura 5.6+ formulas, 5.9+ {if}/{elif}/{else}/{endif} blocks; CuraEngine
    5.14's GcodeTemplateResolver reads them the same way): {expr} and {expr, extruder} are worked out in the first extruder's stack (extruder
    -1 or one the printer does not have: the printer's own stack), conditions take or drop the lines up to the next statement. Returns (text,
    complete): an expression that cannot be worked out stays as written (a RepRap firmware expression such as {move.axes[0].min} is meant
    for the printer), a token Cura fills only when it slices stays as written, and a broken {if} block leaves the whole template as it was."""
    import cura_settings
    tokens = tokens or {}
    out, state, complete = [], "outside", True
    pos = 0

    def lookup_in(ctx):
        def lookup(name):
            if name in tokens:
                kind, v = tokens[name]
                if kind == "later":
                    raise _Keep(name)
                if kind == "setting":
                    return r.value(v) if ctx == "e" else r.value_global(v)
                return v
            if not r.schema.has(name):
                raise KeyError(name)
            return r.value(name) if ctx == "e" else r.value_global(name)
        return lookup

    def ev(expr, ctx):
        return cura_settings.evaluate(expr, lookup_in(ctx), r._helpers(ctx), zero_on_error=False)

    for m in _TEMPLATE.finditer(text or ""):
        if m.start() > pos and state in ("outside", "true"):
            out.append(text[pos:m.start()])
        pos = m.end()
        cond, expr, nr, eol = m.group("condition"), m.group("expression"), m.group("extruder_nr"), m.group("end_of_line")
        ctx = "e"
        try:
            if nr and nr.strip():
                n = ev(nr.strip(), "e")
                ctx = "e" if str(int(float(n))) == "0" else "g"
        except (cura_settings.Unresolvable, _Keep, ValueError, TypeError):
            if cond:
                return text, False
            out.append(m.group(0))
            complete = False
            continue
        if not cond:
            if state not in ("outside", "true"):
                continue
            try:
                v = ev(expr, ctx)
            except _Keep:
                out.append(m.group(0))
                continue
            except cura_settings.Unresolvable:
                out.append(m.group(0))
                complete = False
                continue
            out.append(str(v) + (eol or ""))
            continue
        if cond == "if":
            if state != "outside":
                return text, False
            instruction = "evaluate"
        else:
            if state == "outside":
                return text, False
            if state == "true":
                state = "done"
            if cond == "elif":
                instruction = "evaluate" if state == "false" else "skip"
            elif cond == "else":
                instruction = "skip"
                if state == "false":
                    state = "true"
            else:
                instruction = "skip"
                state = "outside"
        if instruction == "evaluate":
            try:
                state = "true" if ev(expr, ctx) else "false"
            except (cura_settings.Unresolvable, _Keep):
                return text, False
    if state != "outside":
        return text, False
    if pos < len(text or "") and state in ("outside", "true"):
        out.append(text[pos:])
    return "".join(out), complete


_RRF_NAMES = ("iterations", "line", "null", "pi", "result", "true", "false")
# RepRapFirmware as Cura's setting names it and as CuraEngine's ';FLAVOR:' header writes it ('RepRap (Marlin/Sprinter)' is Marlin's)
REPRAP_FIRMWARE = ("RepRap (RepRap)", "RepRap")


def unexpanded(text, flavor=""):
    """the lines (number, text) of a G-code that still hold Cura's template syntax outside comments: any brace, except on a RepRapFirmware
    printer, whose firmware works out its own {expressions} (only Cura's plain names and {if} blocks count there). flavor: the printer's
    machine_gcode_flavor, or the G-code header's FLAVOR"""
    reprap = str(flavor or "").strip() in REPRAP_FIRMWARE
    found = []
    for i, line in enumerate((text or "").splitlines(), 1):
        code = line.split(";", 1)[0]
        if "{" not in code and "}" not in code:
            continue
        if not reprap:
            found.append((i, line))
            continue
        for m in re.finditer(r"{([^{}]*)}", code):
            inner = m.group(1).strip()
            if re.match(r"^(if|elif|else|endif)\b", inner) or (re.fullmatch(r"[A-Za-z_]\w*(\s*,\s*-?\d+)?", inner) and inner.split(",")[0].strip() not in _RRF_NAMES):
                found.append((i, line))
                break
    return found


# ---- the fold


def _text(kind, v):
    """a value as the folded containers write it (Cura's own text: True/False, whole numbers without a point)"""
    if kind == "bool":
        return "True" if bool(v) else "False"
    if kind in ("int", "extruder", "optional_extruder") and isinstance(v, (int, float)) and not isinstance(v, bool):
        return str(int(v))
    if isinstance(v, float) and v.is_integer() and kind == "float":
        return repr(v)
    return str(v)


def _typed_for(kind, v):
    if kind == "bool":
        return bool(v)
    if kind in ("int", "extruder", "optional_extruder") and isinstance(v, (int, float)) and not isinstance(v, bool):
        return int(v)
    if kind == "enum":
        return str(v)
    return v


def fold_job(data, spec, schema=None):
    """The profile of one job: the printer's Cura project with the job's material (its values at Cura's material slot, the material settings
    taken out of the project's user, custom-profile, intent and quality containers), the printer's changes and the job's settings on top,
    resolved the way Cura resolves them. spec: {material: {type, values, changes, tokens?}, printer: {..}, job: {..}, maxFlow: n | None,
    diameter: mm}. Returns (the .3mf's bytes, written {setting: value}): every value the slicer must read back.

    Written as values, the same in both folded files (the API reads one namespace): every material setting, every printer change, every job
    setting, everything whose formula reads one of them, the filament diameter (the printer's own: a material never sets it), and every
    setting the API would work out differently from Cura (cura_settings.api_unsafe). Every other value the project's containers set stays,
    at Cura's resolution. Speeds are capped at the material's max flow for this job's own layers and widths (with Cura's flow equalizing at
    100 %, so the caps hold). A machine-settings value the fold changes is taken out of the project's definition changes (the API ranks them
    above quality changes, Cura below). The start and end G-code are expanded here and put in the machine's definition changes, so the API
    passes them as they are. The archive is deterministic: the same inputs give the same bytes."""
    import cura_settings
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as exc:
        raise ValueError("Choose a valid Cura project saved as 3MF.") from exc
    with z:
        cont = containers(z)
        if schema is None:
            schema = cura_settings.Schema.from_zip(z, cont["extruderDefinition"])
        spec = dict(spec or {})
        r = cura_settings.resolve(schema, cont, spec)
        caps = {}
        flow = spec.get("maxFlow") or spec.get("flowCap")          # (19 Dec: else the printer's own profile's most, workshop.profile_peak)
        if isinstance(flow, (int, float)) and not isinstance(flow, bool) and flow > 0:
            caps.update(cura_settings.speed_caps(r, flow))
            if schema.has(EQUALIZE):
                caps[EQUALIZE] = 100
            r = cura_settings.resolve(schema, cont, spec, caps=caps)
        values = r.all_values()
        material = spec.get("material") or {}
        seeds = set(schema.material_keys()) | set(spec.get("printer") or {}) | set(spec.get("job") or {}) | set(caps)
        seeds |= set(material.get("changes") or {})
        seeds = {k for k in seeds if schema.has(k)}
        diameter = spec.get("diameter") or cont["diameter"]
        if schema.has("material_diameter") and isinstance(diameter, (int, float)):
            values["material_diameter"] = float(diameter)
            seeds.add("material_diameter")
        unsafe = cura_settings.api_unsafe(schema)
        fixed = set(cura_settings.forced())
        wanted = (seeds | r.dependents(seeds) | unsafe) - fixed
        written = {}
        for k in wanted:
            kind = schema.kind(k)
            if k in values and kind in cura_settings.WRITABLE and (not k.startswith("machine_")):
                written[k] = _typed_for(kind, values[k])

        # everything the folded stacks still set, at its resolved value (the raw text where none could be worked out)
        dumped = {}
        layers = [vals for _, vals in r.ext] + [vals for _, vals in r.glob] + [vals for _, vals in r.user]
        for vals in layers:
            for k, raw in vals.items():
                if k in dumped or k in GCODE_KEYS or not schema.has(k):
                    continue
                kind = schema.kind(k)
                if k in values and kind in cura_settings.WRITABLE:
                    dumped[k] = _text(kind, _typed_for(kind, values[k]))
                elif kind in ("float", "int", "bool") and k in values:
                    dumped[k] = _text(kind, values[k])
                else:
                    dumped[k] = str(raw)
        for k, v in written.items():
            dumped[k] = _text(schema.kind(k), v)

        start_raw = cont["start"]
        facts = start_facts(start_raw)
        for key, on in (("material_print_temp_prepend", facts["startTemps"]), ("material_bed_temp_prepend", facts["startBedTemps"])):
            if on and schema.has(key):
                dumped[key] = "False"
                written[key] = False

        tokens = gcode_tokens(r, cont, spec)
        expanded = {}
        for key, raw in (("machine_start_gcode", cont["start"]), ("machine_end_gcode", cont["end"]),
                         ("machine_extruder_start_code", cont["extruderStart"]), ("machine_extruder_end_code", cont["extruderEnd"])):
            if raw or schema.has(key):
                expanded[key], _ = expand_gcode(raw or "", r, tokens, cont["flavor"])
        for key in ("machine_extruder_start_code", "machine_extruder_end_code"):
            if key in expanded and schema.has(key):
                dumped[key] = expanded[key]

        # the project's definition changes: a value the fold writes otherwise gives way (the API would rank it above the folded profile),
        # its own machine settings stay; the G-code is the expanded one
        replace, settings_entry = {}, None
        for c in cont["global"] + cont["extruder"]:
            if c["kind"] != "definition_changes" or not c.get("entry"):
                continue
            vals = dict(c["values"])
            for k in list(vals):
                if k in GCODE_KEYS:
                    if k in expanded:
                        vals[k] = expanded[k]
                    continue
                if k.startswith("machine_") or k == "material_diameter" or k not in dumped:
                    continue
                if str(schema.typed(k, vals[k])) != str(schema.typed(k, dumped[k])):
                    vals.pop(k)
            if any(c is x for x in cont["global"]):
                settings_entry = c["entry"]
                for k in ("machine_start_gcode", "machine_end_gcode"):
                    if k in expanded:
                        vals[k] = expanded[k]
            replace[c["entry"]] = _cfg(c.get("name") or "settings", c.get("definition") or _container(z, c["entry"])["definition"]
                                       or cont["machine"], cont["settingVersion"], vals, "", kind="definition_changes")
        extra = {}
        if settings_entry is None:
            extra[FOLDED[2]] = _cfg((cont["name"] or "Printer") + "_settings", cont["machine"], cont["settingVersion"],
                                    {k: expanded[k] for k in ("machine_start_gcode", "machine_end_gcode") if k in expanded}, "",
                                    kind="definition_changes")

        drop = set(cont["drop"])
        for n in z.namelist():
            if n.startswith("Cura/") and n.endswith(".inst.cfg") and n not in drop:
                if _container(z, n)["kind"] == "quality_changes":
                    drop.add(n)
        name = cont["name"] or "Workshop profile"
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as w:
            def put(fname, body):
                info = zipfile.ZipInfo(fname, date_time=(1980, 1, 1, 0, 0, 0))
                info.compress_type, info.external_attr, info.create_system = zipfile.ZIP_DEFLATED, 0o600 << 16, 3
                w.writestr(info, body)
            for info in z.infolist():
                if info.filename in drop or info.filename in FOLDED:
                    continue
                put(info.filename, replace[info.filename].encode() if info.filename in replace else z.read(info.filename))
            put(FOLDED[0], _cfg(name, cont["machine"], cont["settingVersion"], dumped, ""))
            put(FOLDED[1], _cfg(name, cont["machine"], cont["settingVersion"], dumped, "position = 0\n"))
            for fname, body in extra.items():
                put(fname, body)
        return out.getvalue(), written
