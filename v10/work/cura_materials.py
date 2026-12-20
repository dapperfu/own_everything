"""cura_materials.py — Cura's material profiles (.xml.fdm_material) as the builder uses them, for any printer Cura knows.

Three sources give a printer its materials: the generic materials Cura ships (Ultimaker/fdm_materials, CC0, generated once into
v10/manufacturing/cura_materials.json), a material file the owner brings, and the material inside the printer's own Cura project (.3mf).
Each is read the way Cura's XmlMaterialProfile reads it, so a value means the same here as in Cura:
  - the file's own settings (the mapped XML names and every <cura:setting>), then the <machine> block of the printer (its product names
    mapped to Cura's printer ids by Cura's own rule; the last matching block wins, as in Cura), then that block's <hotend> for the printer's
    nozzle variant;
  - "hardware compatible = no" at any of those levels means Cura does not offer it there;
  - the filament diameter is never a material value: the printer's own (its .3mf) is the one a slice uses.
Offered for a printer as Cura offers it: the same rounded filament diameter, none of the printer's excluded materials, compatible with its
nozzle, and no support material on a printer that prints with one extruder.

  library()                        the shipped generic materials {source, materials: [entry, ...]}
  entry(id)                        one of them by its id (the file's stem), None when there is none
  parse(data, name="")             a material file the owner brings, as an entry of the same shape (refused with a plain reason)
  parse_file(data, name)           the same
  values(entry, facts)             (its values for the printer as text, whether Cura offers it there)
  for_printer(entry, facts, schema)  those values typed by the printer's settings, None when Cura marks it not for that printer or nozzle
  offers(facts)                    the library entries Cura offers for the printer
  for_type(type, facts, schema)    a planner type's material by the derived-type rule (materials.json), with why it needs checking
  project(z, facts, schema)        the .3mf's own material: its entry, and its values as the project set them
  normalise(text, words)           the bed planner's word for a material's type

facts is what a printer's Cura project fixes: definition (Cura's printer id), variant (its nozzle's name), diameter (mm), exclude (the
materials its definition excludes), extruders (count).

The data files are made with:
  python3 v10/work/cura_materials.py --build <fdm_materials checkout> --tag 5.14.1 --commit <sha> [--products <Cura's resources/texts/product_to_id.json>]
  python3 v10/work/cura_materials.py --engine-keys <Cura's resources/definitions> --version 5.6.0
"""

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from xml.etree import ElementTree

MANUFACTURING = Path(__file__).resolve().parents[1] / "manufacturing"
LIBRARY = MANUFACTURING / "cura_materials.json"
RULES = MANUFACTURING / "materials.json"
ENGINE_KEYS = MANUFACTURING / "cura_engine_keys.json"
SOURCE_REPO = "https://github.com/Ultimaker/fdm_materials"
CURA_REPO = "https://github.com/Ultimaker/Cura"

# Cura's XmlMaterialProfile maps (identical in Cura 5.6.0 and 5.14.1): the XML's setting names and the Cura setting each one sets
SETTING_MAP = {
    "print temperature": "default_material_print_temperature",
    "heated bed temperature": "default_material_bed_temperature",
    "standby temperature": "material_standby_temperature",
    "processing temperature graph": "material_flow_temp_graph",
    "print cooling": "cool_fan_speed",
    "retraction amount": "retraction_amount",
    "retraction speed": "retraction_speed",
    "adhesion tendency": "material_adhesion_tendency",
    "surface energy": "material_surface_energy",
    "build volume temperature": "build_volume_temperature",
    "anti ooze retract position": "material_anti_ooze_retracted_position",
    "anti ooze retract speed": "material_anti_ooze_retraction_speed",
    "break preparation position": "material_break_preparation_retracted_position",
    "break preparation speed": "material_break_preparation_speed",
    "break preparation temperature": "material_break_preparation_temperature",
    "break position": "material_break_retracted_position",
    "flush purge speed": "material_flush_purge_speed",
    "flush purge length": "material_flush_purge_length",
    "end of filament purge speed": "material_end_of_filament_purge_speed",
    "end of filament purge length": "material_end_of_filament_purge_length",
    "maximum park duration": "material_maximum_park_duration",
    "no load move factor": "material_no_load_move_factor",
    "break speed": "material_break_speed",
    "break temperature": "material_break_temperature",
}
METADATA_MAP = {"GUID": "material_guid", "material": "material_type", "brand": "material_brand"}
# the keys a material made for another filament diameter lends: its temperatures, fan and retraction (its other values were made for that
# filament: the printer's own stay)
REUSED = re.compile(r"^(default_material_(print|bed)_temperature|material_(print|bed)_temperature(_layer_0)?|material_(initial|final|standby)_print_temperature"
                    r"|material_standby_temperature|build_volume_temperature|cool_\w+|retraction_\w+)$")
MAX_BYTES = 2 * 1024 * 1024


def _tag(e):
    return e.tag.rsplit("}", 1)[-1]


def _ns(e):
    return e.tag[1:].split("}", 1)[0] if e.tag.startswith("{") else ""


def _text(e):
    return (e.text or "").strip() if e is not None else ""


def _compatible(text):
    """Cura's reading of 'hardware compatible': yes and unknown are offered, anything else is not"""
    return str(text).strip() in ("yes", "unknown")


def _child(parent, name):
    return next((c for c in parent if _tag(c) == name), None)


def _settings(node):
    """the settings of one level of a material file (the file, a machine block, a hotend), as Cura reads them: its mapped XML settings, its
    <cura:setting> entries (yes/no read as booleans), and whether it says the hardware is compatible (None when it does not say)"""
    out, compatible = {}, None
    for s in node:
        if _tag(s) != "setting":
            continue
        key = s.get("key") or ""
        if "cura" in _ns(s):
            value = _text(s)
            out[key] = "True" if value.lower() == "yes" else "False" if value.lower() == "no" else value
        elif key in SETTING_MAP:
            if key == "processing temperature graph":
                points = [[float(p.get("flow") or 0), float(p.get("temperature") or 0)] for p in s if _tag(p) == "point"]
                out[SETTING_MAP[key]] = str(points)
            elif _text(s):
                out[SETTING_MAP[key]] = _text(s)
        elif key == "hardware compatible":
            compatible = _compatible(_text(s))
    out.pop("material_diameter", None)
    return out, compatible


def _variants(name):
    """Cura's guesses of the printer ids a <machine_identifier product> names when product_to_id.json does not list it
    (XmlMaterialProfile.getPossibleDefinitionIDsFromName)"""
    parts, merged = name.lower().split(" "), []
    for part in parts:
        if not part:
            continue
        if merged and part.isdigit():
            merged[-1] += part
        else:
            merged.append(part)
    return sorted({name.lower().replace(" ", ""), name.lower().replace(" ", "_"), "_".join(merged), name.replace(" ", ""), name.replace(" ", "_")})


def _product_ids(product, known=None):
    """the printer ids a product name stands for: Cura's own map of product names (as the library recorded it), else its name variants"""
    mapped = (known or {}).get(product)
    return sorted(set(mapped)) if mapped else _variants(product)


def _name(brand, color, material, label):
    """how the builder names a material: its label when it has one, else its brand, its colour (not 'Generic') and its material"""
    if label:
        return label[:60]
    words = [w for w in (brand, color if color and color != "Generic" else "", material) if w]
    out = []
    for w in words:
        if w not in out:
            out.append(w)
    return " ".join(out)[:60] or "Unknown material"


def _parse_root(root, products=None):
    """an entry from a parsed material file: identity, properties, its own settings, and its machine blocks with their hotends"""
    if _tag(root) != "fdmmaterial":
        raise ValueError("This is not a Cura material file (.xml.fdm_material).")
    meta = _child(root, "metadata")
    name = _child(meta, "name") if meta is not None else None
    if name is None:
        raise ValueError("This Cura material file has no name: export it again from Cura.")
    brand, material = _text(_child(name, "brand")), _text(_child(name, "material"))
    color, label = _text(_child(name, "color")), _text(_child(name, "label"))
    found = _child(root, "properties")
    props = {_tag(p): _text(p) for p in (found if found is not None else [])}

    def number(text):
        try:
            x = float(text)
        except (TypeError, ValueError):
            return None
        return x if x == x and 0 < x < 1e4 else None

    entry = dict(brand=brand, material=material, name=_name(brand, color, material, label), color=color,
                 guid=_text(_child(meta, "GUID")), version=_text(_child(meta, "version")),
                 diameter=number(props.get("diameter")), density=number(props.get("density")),
                 inherits=_text(_child(root, "inherits")), settings={}, compatible=True, machines=[])
    settings_node = _child(root, "settings")
    for k, v in METADATA_MAP.items():
        value = entry["guid"] if k == "GUID" else entry["brand"] if k == "brand" else entry["material"]
        if value:
            entry["settings"][v] = value
    if settings_node is not None:
        own, compatible = _settings(settings_node)
        entry["settings"].update(own)
        entry["compatible"] = True if compatible is None else compatible
        for m in settings_node:
            if _tag(m) != "machine":
                continue
            block, compatible = _settings(m)
            names = [i.get("product") or "" for i in m if _tag(i) == "machine_identifier" and i.get("product")]
            hotends = {}
            for h in m:
                if _tag(h) == "hotend" and h.get("id"):
                    hs, hc = _settings(h)
                    hotends[h.get("id")] = dict(settings=hs, compatible=hc)
            entry["machines"].append(dict(products=names, ids=sorted({i for n in names for i in _product_ids(n, products)}), settings=block,
                                          compatible=compatible, hotends=hotends))
    entry["support"] = str(entry["settings"].get("material_is_support_material", "")).lower() in ("true", "yes", "1")
    return entry


def parse(data, name=""):
    """a material file the owner brings (at most 2 MB), read as Cura reads it, as an entry of the library's shape (its id is the file's
    name without its extension, its type the bed planner's word); refused, with what is wrong, when it is not one Cura would read"""
    e = read(data, name)
    e["type"] = normalise(e["material"])
    return e


def read(data, name=""):
    """a material file read as Cura reads it (the same as parse, without the planner's word for its type)"""
    if not isinstance(data, (bytes, bytearray)) or not data:
        raise ValueError("Choose a Cura material file (.xml.fdm_material).")
    if len(data) > MAX_BYTES:
        raise ValueError("Choose a material file of up to 2 MB.")
    if b"<!ENTITY" in data or b"<!DOCTYPE" in data:          # (a material file never declares entities: refusing them keeps the reader safe)
        raise ValueError("This file is not a Cura material file (it declares XML entities).")
    try:
        root = ElementTree.fromstring(bytes(data))
    except ElementTree.ParseError as exc:
        raise ValueError("This is not a Cura material file (.xml.fdm_material): its XML could not be read.") from exc
    e = _parse_root(root, _known_products())
    if e["inherits"]:          # (Cura merges a file that builds on another with it: its own settings and machine blocks over the other's)
        base = entry(e["inherits"])
        if base is None:
            raise ValueError("This material builds on %s, which is not one of Cura's generic materials: export it again from Cura." % e["inherits"][:60])
        e["settings"] = dict(base["settings"], **e["settings"])
        e["machines"] = base["machines"] + e["machines"]
    stem = re.sub(r"(\.xml)?\.fdm_material$|\.xml$", "", Path(str(name or "")).name)
    e["id"] = re.sub(r"[^\w.+-]", "_", stem)[:120] or "material"
    e["sha256"] = hashlib.sha256(bytes(data)).hexdigest()
    return e


def parse_file(data, name):
    return parse(data, name)


_LIB = {}


def library():
    """the generic materials shipped with the builder ({} entries when a checkout has no data file yet)"""
    path = LIBRARY
    try:
        stamp = path.stat().st_mtime_ns
    except OSError:
        return dict(source={}, materials=[])
    if _LIB.get("stamp") != stamp:
        _LIB.update(stamp=stamp, data=json.loads(path.read_text(encoding="utf-8")))
    return _LIB["data"]


def entry(eid):
    return next((e for e in library().get("materials") or [] if e.get("id") == eid), None)


def _known_products():
    """product name -> printer ids where Cura's own map differs from its name guesses, as the shipped library recorded it (so a file the
    owner brings maps those names the way Cura does)"""
    return ((library().get("source") or {}).get("products") or {}).get("map") or {}


def rules():
    """materials.json: the derived-type bases, other names of a type, the planner's extra words, the types that need a max flow"""
    try:
        return json.loads(RULES.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _block(entry_, definition):
    """the machine block Cura uses for this printer: the last one that names it (a later block for the same printer replaces an earlier
    one in Cura)"""
    found = None
    for m in entry_.get("machines") or []:
        if definition and (definition in (m.get("ids") or []) or definition in (m.get("products") or [])):
            found = m
    return found


def values(entry_, facts):
    """the entry's values for this printer as text, and whether Cura offers it there: its own settings, then the printer's machine block,
    then that block's hotend for the printer's nozzle variant"""
    out = dict(entry_.get("settings") or {})
    compatible = entry_.get("compatible", True)
    block = _block(entry_, (facts or {}).get("definition") or "")
    if block is not None:
        out.update(block.get("settings") or {})
        if block.get("compatible") is not None:
            compatible = block["compatible"]
        hot = (block.get("hotends") or {}).get((facts or {}).get("variant") or "")
        if hot is not None:
            out.update(hot.get("settings") or {})
            if hot.get("compatible") is not None:
                compatible = hot["compatible"]
    out.pop("material_diameter", None)
    return out, bool(compatible)


def for_printer(entry_, facts, schema=None):
    """the entry's values for this printer, typed by its settings schema (keys the printer's Cura does not know are left out); None when
    Cura marks the material not for this printer or its nozzle"""
    text, compatible = values(entry_, facts)
    if not compatible:
        return None
    if schema is None:
        return text
    return {k: schema.typed(k, v) for k, v in text.items() if schema.has(k)}


def _round(d):
    try:
        return round(float(d))
    except (TypeError, ValueError):
        return None


def _excluded(entry_, facts):
    return any(x and x in entry_.get("id", "") for x in (facts or {}).get("exclude") or [])


def usable(entry_, facts):
    """'' when Cura would let this printer use the material, else why not (in plain words): a support material on one extruder, a material
    its definition excludes, one Cura marks not for its nozzle"""
    if entry_.get("support") and int((facts or {}).get("extruders") or 1) < 2:
        return "%s is a support material: this printer prints with one extruder." % (entry_.get("name") or "It")
    if _excluded(entry_, facts):
        return "Cura leaves %s out for this printer." % (entry_.get("name") or "this material")
    if not values(entry_, facts)[1]:
        return "Cura marks %s as not for this printer's nozzle." % (entry_.get("name") or "this material")
    return ""


def offers(facts):
    """the generic materials Cura offers for this printer: its rounded filament diameter (Cura's approximate diameter), then usable()"""
    want = _round((facts or {}).get("diameter"))
    return [e for e in library().get("materials") or []
            if _round(e.get("diameter") or 2.85) == want and not usable(e, facts)]


def _pick(cands, t):
    """among entries of one type, the plain one first ('PLA' before 'Tough PLA'), then by id"""
    return sorted(cands, key=lambda e: (" ".join(str(e.get("material") or "").upper().split()) != t, e.get("id", "")))[0]


def for_type(t, facts, schema=None):
    """a material of planner type t for this printer, by the derived-type rule: Cura's generic material of that type at the printer's
    filament diameter; else one at another diameter (only its temperatures, fan and retraction carry over); else, by the same rule, the
    material of its base type (materials.json base: PLA-CF takes PLA's values); None when the library has none. Only materials this printer
    may use count (its exclusions, its nozzle, no support material). Returns {entry, values, check}: check says why the values need the
    owner's look ('' when they are that type's own for this filament)."""
    want = _round((facts or {}).get("diameter"))
    pool = [e for e in library().get("materials") or [] if not usable(e, facts)]

    def find(typ):
        exact = [e for e in pool if e.get("type") == typ]
        same = [e for e in exact if _round(e.get("diameter") or 2.85) == want]
        if same:
            return _pick(same, typ), False
        if exact:
            return _pick(exact, typ), True
        return None, False

    e, other = find(t)
    base = ""
    if e is None:
        base = (rules().get("base") or {}).get(t) or ""
        if not base:
            return None
        e, other = find(base)
        if e is None:
            return None
    vals = for_printer(e, facts, schema) or {}
    if other:
        vals = {k: v for k, v in vals.items() if REUSED.match(k)}
    why = []
    if base:
        why.append("Its values come from %s" % (e.get("name") or e["id"]))
    if other:
        why.append("made for %g mm filament" % float(e.get("diameter") or 2.85))
    check = (", ".join(why) + ": check its temperatures.") if why else ""
    return dict(entry=e, values=vals, check=check[0].upper() + check[1:] if check else "")


def project(z, facts=None, schema=None):
    """the printer's .3mf's own material: its entry (read from the file in the archive) and its values as the project set them (the material
    settings its containers set explicitly, at the level Cura gives them, and the rest of its material file's values for this printer);
    None when the project has no material file"""
    import cura_profile
    import cura_settings
    cont = cura_profile.containers(z)
    own = cont.get("material")
    if not own:
        return None
    schema = schema or cura_settings.Schema.from_zip(z, cont["extruderDefinition"])
    return dict(entry=dict(own, type=normalise(own.get("material"))), values=cura_settings.harvest(schema, cont))


def normalise(text, words=None):
    """the bed planner's word for a material's type: the longest planner word it names ('TPU 95A' is TPU, 'Tough PLA' is PLA), else the
    part before a hyphen ('PLA-Wood' is PLA), else another name of a type (materials.json aliases: 'PET' is PETG, for the whole text or the
    part before a hyphen), else the text itself in capitals ('Nylon' is NYLON)"""
    up = " ".join(str(text or "").upper().split())
    if not up:
        return ""
    if words is None:
        import print_beds
        words = getattr(print_beds, "MATERIALS", ())
    words = sorted(words, key=len, reverse=True)

    def named(s):
        return next((w for w in words if re.search(r"(?<![\w-])" + re.escape(w) + r"(?![\w-])", s)), "")

    head = up.split("-", 1)[0].strip()
    aliases = rules().get("aliases") or {}
    return named(up) or (named(head) if head != up else "") or aliases.get(up) or aliases.get(head) or up


def planner_words():
    """the planner's own words (the 14 it plans beds in), in its order"""
    import print_beds
    return tuple(getattr(print_beds, "PLANNER_WORDS", None) or print_beds.MATERIALS[:14])


# ---- the data files


def build(folder, tag, commit, products_file=None, out=LIBRARY):
    """cura_materials.json from an fdm_materials checkout: one entry per generic material file, sorted, with the source it came from"""
    folder = Path(folder)
    products = {}
    if products_file:
        text = ""
        for line in Path(products_file).read_text(encoding="utf-8").splitlines(True):          # (Cura expands '#' to 1..11: FormatMaps)
            text += line if "#" not in line else "".join(line.replace("#", str(n)) for n in range(1, 12))
        products = {k: [v] for k, v in json.loads(text).items()}
    words = planner_words()
    entries = []
    for path in sorted(folder.glob("generic_*.xml.fdm_material")):
        data = path.read_bytes()
        e = _parse_root(ElementTree.fromstring(data), products)
        e.pop("inherits", None)
        e.update(id=path.name[: -len(".xml.fdm_material")], sha256=hashlib.sha256(data).hexdigest(), type=normalise(e["material"], words))
        entries.append({k: e[k] for k in ("id", "sha256", "brand", "material", "type", "name", "color", "guid", "version", "diameter", "density",
                                          "support", "compatible", "settings", "machines")})
    licence = (folder / "LICENSE").read_text(encoding="utf-8", errors="replace") if (folder / "LICENSE").is_file() else ""
    source = dict(repo=SOURCE_REPO, tag=tag, commit=commit, licence="CC0-1.0" if "CC0" in licence else "see repo",
                  files="generic_*.xml.fdm_material", read=__import__("datetime").date.today().isoformat())
    if products_file:
        seen = {n for e in entries for m in e["machines"] for n in m["products"]}
        source["products"] = dict(file="resources/texts/product_to_id.json", repo=CURA_REPO,
                                  sha256=hashlib.sha256(Path(products_file).read_bytes()).hexdigest(),
                                  use="the printer ids Cura maps these product names to, where its name guesses differ",
                                  map={n: products[n] for n in sorted(seen) if n in products and not set(products[n]) <= set(_variants(n))})
    Path(out).write_text(json.dumps(dict(source=source, materials=entries), indent=1, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    return len(entries)


def engine_keys(folder, version, out=ENGINE_KEYS):
    """cura_engine_keys.json: the names of every setting in Cura's fdmprinter and fdmextruder definitions for the engine version the slicer
    pins (names only), with where they came from"""
    folder = Path(folder)
    names, files = set(), {}
    for fname in ("fdmprinter.def.json", "fdmextruder.def.json"):
        data = (folder / fname).read_bytes()
        files[fname] = hashlib.sha256(data).hexdigest()
        todo = [json.loads(data).get("settings") or {}]
        while todo:
            node = todo.pop()
            for k, v in node.items():
                if isinstance(v, dict):
                    if v.get("type") and v.get("type") != "category":
                        names.add(k)
                    if isinstance(v.get("children"), dict):
                        todo.append(v["children"])
    source = dict(repo=CURA_REPO, tag=version, path="resources/definitions", files=files, use="setting names only")
    Path(out).write_text(json.dumps(dict(source=source, keys=sorted(names)), indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return len(names)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Make the builder's Cura material and engine-key data files.")
    ap.add_argument("--build", metavar="FDM_MATERIALS", help="an fdm_materials checkout: writes cura_materials.json")
    ap.add_argument("--tag")
    ap.add_argument("--commit")
    ap.add_argument("--products", help="Cura's resources/texts/product_to_id.json (maps product names to printer ids)")
    ap.add_argument("--engine-keys", metavar="DEFINITIONS", help="Cura's resources/definitions for the pinned engine: writes cura_engine_keys.json")
    ap.add_argument("--version")
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    if a.build:
        if not (a.tag and a.commit):
            ap.error("--build needs --tag and --commit")
        print("materials", build(a.build, a.tag, a.commit, a.products, Path(a.out) if a.out else LIBRARY))
    elif a.engine_keys:
        if not a.version:
            ap.error("--engine-keys needs --version")
        print("keys", engine_keys(a.engine_keys, a.version, Path(a.out) if a.out else ENGINE_KEYS))
    else:
        ap.error("choose --build or --engine-keys")


if __name__ == "__main__":
    sys.exit(main())
