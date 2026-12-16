"""cura_profile.py (12 Dec) — a printer's Cura project (.3mf) read the way Cura reads it, and made ready for the local slicer (workshop_cura.py).

Cura resolves every setting through a stack of containers, highest first: user, quality_changes, intent, quality, material, variant,
definition_changes, definition. The project lists that order in its .global.cfg (the printer) and .extruder.cfg (each extruder). The slicer API
(makermate/curaengine-slicer-api) reads only the definition, definition_changes and quality_changes: a layer height kept in the quality container
(Cura's 'Standard Quality': 0.2 mm) or a filament's temperatures kept in the material are lost, and CuraEngine falls back to its own defaults
(0.1 mm layers). fold() writes the whole stack into the quality_changes the API reads, so what reaches CuraEngine is what Cura would slice.

It also does what Cura's front end does before it calls CuraEngine: when the printer's start G-code passes the temperatures to the printer
({material_print_temperature_layer_0} in 'START_PRINT EXTRUDER_TEMP=...'), Cura does not heat and wait before it (material_print_temp_prepend and
material_bed_temp_prepend are false). CuraEngine alone always does: a printer that probes its bed with the nozzle then oozes onto the bed.

  stack(zipfile)   {global, extruder, machine, variant, material, start}: the resolved values of each stack and the raw start G-code
  summary(zipfile) what the workshop keeps of a printer's Cura profile (name, build volume, nozzle, layer height, line width, start macro)
  start_facts(start_gcode)  the start macro's name and whether the start G-code passes the nozzle and bed temperatures
  fold(data)       the .3mf with its stack written into quality_changes (and the two prepend settings), for POST /profiles/from-3mf
"""

import configparser
import io
import re
import zipfile
from pathlib import PurePosixPath
from urllib.parse import unquote
from xml.etree import ElementTree

SUFFIXES = (".inst.cfg", ".xml.fdm_material", ".def.json", ".global.cfg", ".extruder.cfg", ".cfg")
# Cura's XmlMaterialProfile: the material's settings and the Cura setting each one sets
MATERIAL_KEYS = {"print temperature": "default_material_print_temperature", "heated bed temperature": "default_material_bed_temperature",
                 "standby temperature": "material_standby_temperature", "print cooling": "cool_fan_speed",
                 "retraction amount": "retraction_amount", "retraction speed": "retraction_speed",
                 "adhesion tendency": "material_adhesion_tendency", "surface energy": "material_surface_energy",
                 "build volume temperature": "build_volume_temperature", "shrinkage percentage": "material_shrinkage_percentage"}
NOZZLE_TEMPS = ("material_print_temperature", "material_print_temperature_layer_0", "default_material_print_temperature",
                "material_initial_print_temperature", "material_final_print_temperature", "material_standby_temperature", "print_temperature")
BED_TEMPS = ("material_bed_temperature", "material_bed_temperature_layer_0")
GCODE_WORD = re.compile(r"^[GMT]\d")
MACRO = re.compile(r"^([A-Z][A-Z0-9_]{2,})(?:\s|$)")


def _ini(text):
    c = configparser.RawConfigParser(strict=False)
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


def _material(z, entry, machine, variant):
    """a .fdm_material's settings as Cura applies them: its own, then its machine's, then that machine's nozzle (hotend)"""
    try:
        root = ElementTree.fromstring(z.read(entry))
    except ElementTree.ParseError:
        return {}
    tag = lambda e: e.tag.rsplit("}", 1)[-1]
    out = {}
    kind = next((m.text for m in root.iter() if tag(m) == "material" and (m.text or "").strip()), "")
    if kind:
        out["__material_type"] = kind.strip().upper()

    def take(parent):
        for s in parent:
            if tag(s) == "setting" and s.get("key") in MATERIAL_KEYS and (s.text or "").strip():
                out[MATERIAL_KEYS[s.get("key")]] = s.text.strip()
    for e in root:
        if tag(e) == "properties":
            for p in e:
                if tag(p) == "diameter" and (p.text or "").strip():
                    out["material_diameter"] = p.text.strip()
        elif tag(e) == "settings":
            take(e)
            for m in e:
                if tag(m) != "machine":
                    continue
                products = {i.get("product") for i in m if tag(i) == "machine_identifier"}
                if machine in products:
                    take(m)
                    for h in m:
                        if tag(h) == "hotend" and h.get("id") == variant:
                            take(h)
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
        entry = ids.get(cid)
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
    import json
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


def start_facts(start):
    """the printer's start macro (a Klipper macro such as START_PRINT or PRINT_START: the first word of the start G-code that is not a G, M or T
    code) and whether the start G-code passes the nozzle and the bed temperature to the printer (Cura's own test, StartSliceJob)"""
    macro = ""
    for line in (start or "").splitlines():
        code = line.split(";", 1)[0].strip()
        if not code or GCODE_WORD.match(code):
            continue
        m = MACRO.match(code)
        if m:
            macro = m.group(1)
            break
    nozzle = re.search(r"\{(%s)(,\s?\w+)?\}" % "|".join(NOZZLE_TEMPS), start or "") is not None
    bed = re.search(r"\{(%s)(,\s?\w+)?\}" % "|".join(BED_TEMPS), start or "") is not None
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
        skip = ("machine_start_gcode", "machine_end_gcode", "machine_extruder_start_code", "machine_extruder_end_code")
        g = {k: v for k, v in s["globalValues"].items() if k not in skip}
        e = {k: v for k, v in s["extruderValues"].items() if k not in skip}
        if facts["startTemps"]:
            g["material_print_temp_prepend"] = "False"
        if facts["startBedTemps"]:
            g["material_bed_temp_prepend"] = "False"
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as w:
            for info in z.infolist():
                if info.filename not in drop:
                    w.writestr(info, z.read(info.filename))
            for fname, values, extra in (("Cura/workshop_folded_global.inst.cfg", g, ""),
                                         ("Cura/workshop_folded_extruder.inst.cfg", e, "position = 0\n")):
                w.writestr(fname, _cfg(name or s["name"] or "Workshop profile", s["machine"], s["settingVersion"], values, extra))
        return out.getvalue()


def _cfg(name, definition, version, values, extra):
    lines = ["[general]", "version = 4", "name = " + name.replace("\n", " "), "definition = " + (definition or "fdmprinter"), "",
             "[metadata]", "type = quality_changes", "quality_type = normal", "setting_version = " + (version or "22")]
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
