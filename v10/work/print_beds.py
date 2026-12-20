"""Revision-pinned model selection, rectangular-bed nesting and STL export (millimetres)."""

import csv
import json
import math
import re
import struct
import zlib
from pathlib import Path

from fdm_recipe import PRESETS, fields as recipe_fields, floor_source, leveled, process_checks

import cad_history as CAD
import projects as P

ORDER = Path(CAD.__file__).resolve().parents[1] / "ORDER"


def order_list(release=""):
    """(12 Dec) the board's order list: v10/ORDER/order_list.csv (study/order_pack8.py), else this release's engineering review package
    (v10/ORDER/reviews/<release>/order_list.csv: order_pack8.py --review). Neither is in a fresh clone: a LookupError says how to make it
    (until 12 Dec the missing file reached the page as 'Project storage is unavailable')."""
    reviewed = ORDER / "reviews" / release / "order_list.csv" if re.fullmatch("[a-f0-9]{16}", release or "") else None
    for f in (ORDER / "order_list.csv", reviewed):
        if f and f.is_file():
            return f
    raise LookupError(
        "The board's order list is not made yet. With the CAD environment (README: The example), run "
        "~/.venvs/boardcad/bin/python v10/study/order_pack8.py --review for this design's review package, or the same without --review "
        "for the order once the design has no open hold."
    )
MANUFACTURING = Path(__file__).resolve().parents[1] / "manufacturing"
# the bed planner's own words for a filament, in this order first
PLANNER_WORDS = ("PLA", "PETG", "ABS", "ASA", "TPU", "PA6", "PA12", "PC", "PCTG", "PP", "PLA-CF", "PETG-CF", "PA6-CF", "PA12-CF")


def _shipped(name):
    """one of the tracked data files of v10/manufacturing; {} while a checkout has none yet (the planner then keeps its own words)"""
    try:
        return json.loads((MANUFACTURING / name).read_text())
    except (OSError, ValueError):
        return {}


# materials.json: the base a derived type takes its values from, other names of a type ('PET' is PETG), extra planner words, and the types
# that need a max flow before they slice
MATERIAL_RULES = _shipped("materials.json")


def _named(text, words):
    """the longest of `words` the text names as a word ('TPU 95A' is TPU), else the part before a hyphen ('PLA-Wood' is PLA); '' when none"""
    up = " ".join(str(text or "").upper().split())
    for candidate in (up, re.sub(r"(?<=[A-Z0-9+])-[A-Z0-9+]*", "", up)):
        found = next((m for m in sorted(words, key=len, reverse=True)
                      if re.search(r"(?<![\w-])" + re.escape(m) + r"(?![\w-])", candidate)), "")
        if found:
            return found
    return ""


def _aliased(text):
    """another name of a type in the planner's words (materials.json aliases: 'PET' is PETG), for the whole text or the part before a hyphen,
    as cura_materials.normalise reads it: a first word alone would make 'PET CF' (a filled material of its own) plain PETG; '' when none"""
    up = " ".join(str(text or "").upper().split())
    aliases = MATERIAL_RULES.get("aliases") or {}
    return next((aliases[c] for c in (up, up.split("-")[0].strip()) if c in aliases), "")


def _vocabulary():
    """the planner's words: its own, then every non-support type of Cura's generic materials (cura_materials.json), then the extra words of
    materials.json. Support materials stay out: a brief that mentions breakaway support would otherwise read as a printer's filament."""
    words = list(PLANNER_WORDS)
    library = _shipped("cura_materials.json")
    for entry in (library.get("materials") or []) if isinstance(library, dict) else library:
        if not isinstance(entry, dict) or entry.get("support"):
            continue
        text = entry.get("type") or entry.get("material") or ""
        word = _named(text, PLANNER_WORDS) or _aliased(text) or " ".join(str(text).upper().split())
        if word and word not in words:
            words.append(word)
    for word in MATERIAL_RULES.get("types") or []:
        word = " ".join(str(word).upper().split())
        if word and word not in words:
            words.append(word)
    return tuple(words)


MATERIALS = _vocabulary()


def material_named(text):
    """The filament a text names, in the bed planner's words: the longest of MATERIALS written as a word ('TPU 95A' is TPU), else the part
    before a hyphen ('PLA-Wood' is PLA); '' when none."""
    return _named(text, MATERIALS)


def material_type(text):
    """the planner's word for a material's own type (Cura's <material> text, a slicer project's filament): what it names, else another name of
    one (materials.json aliases: 'PET' is PETG); '' when the planner knows no such type (the caller refuses it with that reason)"""
    word = material_named(text) or _aliased(text)
    return word if word in MATERIALS else ""


def is_additive(process):
    return bool(re.search(
        r"\b(FDM|FFF|filament|SLS|MJF|SLA|DLP|DMLS|SLM|additive|stereolithography)\b|3[- ]?D[- ]?print|"
        r"\b(selective laser (sintering|melting)|direct metal laser sintering|fused deposition modell?ing|fused filament fabrication)\b",
        process or "", re.I,
    ))


def archived_print_rows(doc):
    """Recover the fabrication process from this release's own embedded BOM."""
    page = P.ROOT / "guides" / "releases" / doc["signature"] / "page.html"
    if not page.is_file():
        return {}
    source = page.read_text(encoding="utf-8")
    marker = re.search(r"window\.BOARD\s*=\s*(?=\{)", source)
    if not marker:
        return {}
    data, _ = json.JSONDecoder().raw_decode(source, marker.end())
    review = data["review"]
    if review["design"] != doc.get("release"):
        return {}
    rows = {}
    for part in data["parts"]["parts"]:
        key = review["pi"].get(part["id"], {}).get("m")
        made = review["made"].get(key)
        if not made or not is_additive(made["proc"]):
            continue
        kit = {"mine": "personal kit only", "public": "public kit only"}.get(part.get("kit"), "")
        rows[key] = dict(Part=key, Kind=made["proc"], Process=made["proc"],
                         Material=made.get("mat") or part.get("mat") or "",
                         Kit=kit, Quantity=made["qty"])
    return rows


def catalog(db, pid, revision, kit):
    if kit not in ("mine", "public"):
        raise ValueError("Choose a kit.")
    revision, doc = CAD.rev(db, pid, revision)
    board_rows = {}
    if pid == P.BOARD and doc.get("signature"):
        # The published release and its working descendants share the original
        # process specification until a CAD edit explicitly changes it.
        signature = doc["signature"]
        archived = db.execute(
            "SELECT data FROM workshop_config WHERE id=?", ("order-process/" + signature,)
        ).fetchone()
        current = db.execute("SELECT signature FROM cad_source WHERE project=?", (pid,)).fetchone()
        if archived:
            board_rows = json.loads(archived[0])
        elif current and current[0] == signature:
            release = doc.get('release', '')
            reviewed = ORDER / 'reviews' / release / 'order_list.csv' if re.fullmatch('[a-f0-9]{16}', release) else None
            source_csv = reviewed if reviewed and reviewed.is_file() else order_list(release)
            with source_csv.open(encoding="utf-8-sig", newline="") as f:
                board_rows = {
                    r["Part"]: {k: r[k] for k in ("Part", "Kind", "Material", "Kit", "Quantity")}
                    for r in csv.DictReader(f)
                    if r["Kind"].startswith("3D print")
                }
        else:
            board_rows = archived_print_rows(doc)
        if board_rows and not archived:
            db.execute(
                "INSERT OR IGNORE INTO workshop_config VALUES(?,1,?)",
                ("order-process/" + signature, json.dumps(board_rows)),
            )
            db.commit()
    result = {}
    import project_rules
    for key, part in doc["parts"].items():
        spec = part.get("manufacturing") or {}
        source = part.get("source")
        row = board_rows.get("public_pack_tray" if source == "public_tray" else source)
        if not part.get("mesh") or (pid == P.BOARD and not (row or spec.get("process"))):
            continue
        if pid != P.BOARD and project_rules.role(part) == "reference":
            continue          # (10 Dec) a reference object is never printed, cut or sliced: not on a bed, not in a print file
        if part.get("policy") == "fixed" and not row and not spec.get("process"):
            continue
        if row and ((kit == "mine" and "public kit only" in row["Kit"]) or
                    (kit == "public" and row["Kit"].lower() in ("your kit only", "personal kit only"))):
            continue
        process = spec.get("process") or (row.get("Process", row["Material"]) if row else "")
        raw = spec.get("material") or (row["Material"] if row else part.get("material") or "")
        material = material_named(raw)
        qty = int(row["Quantity"]) if row else 1
        preset = (
            "Functional"
            if part.get("loads")
            else (
                "Fine detail"
                if any(f.get("type") in ("hole", "countersink", "counterbore") for f in part.get("features", [])[:part.get("tip",0)])
                else "Standard"
            )
        )
        print_spec=spec.get('print') or {}
        # Retain saved workshop choices on older revisions. New print
        # specifications are expressed in the drawing’s component-local axes.
        print_frame=CAD.resolve(doc['parts'],[key])[key]['frame'] if print_spec and part.get('tip') else None
        color=spec.get("color")
        result[key] = dict(
            id=key,
            name=part["name"].split(" (")[0],
            definition=part.get("instanceOf") or key,
            material=material,
            designMaterial=raw,
            process=process,
            filamentColor=color.lower() if isinstance(color,str) and re.fullmatch(r"#[a-fA-F0-9]{6}",color) else "",
            hold=spec.get("hold", ""),
            mesh=part["mesh"],
            qty=qty,
            preset=print_spec.get('preset',preset),
            overrides=print_spec.get('overrides',{}), processNotes=spec.get('notes',[]),
            designFace=print_spec.get('face','-Z'), buildReason=print_spec.get('reason',''), printFrame=print_frame,
            fdm=bool(re.search(r"\b(FDM|FFF|filament)\b", process, re.I))
            and not re.search(r"\b(SLS|MJF)\b", process, re.I),
            additive=bool(row and not spec.get("process")) or is_additive(process),
            source="cad",
        )
    return revision, result


def read_mesh(db, item):
    row = db.execute("SELECT payload FROM cad_asset WHERE hash=?", (item["mesh"],)).fetchone()
    if row is None:
        raise ValueError("This revision has no printable geometry.")
    geo = json.loads(zlib.decompress(row[0]))
    vertices, faces = geo["v"], geo["f"]
    if not vertices or not faces:
        raise ValueError("This component has no solid geometry.")
    frame=item.get('printFrame')
    if frame:
        # Mesh vertices are in assembly coordinates. Undo the rigid transform
        # before comparing local build faces or writing the packed STL.
        origin=[row[3] for row in frame[:3]]
        def local(v):
            d=[v[i]-origin[i] for i in range(3)]
            return [sum(frame[i][j]*d[i] for i in range(3)) for j in range(3)]
        vertices=[local(v) for v in vertices]
    lo = list(map(min, zip(*vertices)))
    hi = list(map(max, zip(*vertices)))
    dims = [b - a for a, b in zip(lo, hi)]
    if not all(math.isfinite(x) and x > 0 for x in dims):
        raise ValueError("Select a three-dimensional solid.")
    return [[v[i] - lo[i] for i in range(3)] for v in vertices], faces, dims


def orientations(vertices, dims, face):
    # Right-handed frames for the six supported build faces. Preserve the CAD
    # orientation by default; changing the build face is an explicit user decision.
    axes = {
        "-Z": (1, 2, 3),
        "+Z": (1, -2, -3),
        "-X": (2, 3, 1),
        "+X": (2, -3, -1),
        "-Y": (3, 1, 2),
        "+Y": (3, -1, -2),
    }
    if face not in axes:
        raise ValueError("Choose a build face.")
    basis = axes[face]
    size = [dims[abs(a) - 1] for a in basis]

    def transform(v):
        return [v[a - 1] if a > 0 else dims[-a - 1] - v[-a - 1] for a in basis]

    return size, transform


def shape(vertices, dims, face, turn=0.0, scale=1.0, tilt=None):
    """(14 Dec) a part as it lies on the bed: on its face, turned by `turn` degrees about Z, (15 Dec) then tilted by `tilt` = [about X, about Y] in
    degrees about the bed's axes (counter-clockwise looking down each axis, as the turn), scaled by `scale`; its points from the corner of its
    footprint (x, y, z >= 0: a tilted part rests on its lowest point) and its size. The bed planner (its footprint, its fit) and the bed's mesh (stl)
    use this one shape: what the page shows is what is sliced."""
    size, put = orientations(vertices, dims, face)
    rx, ry = (tilt or (0, 0))[:2]
    turned, scaled, tilted = bool(turn % 360), scale != 1, bool(rx % 360 or ry % 360)
    pts = [put(v) for v in vertices]
    if turned:
        a = math.radians(turn)
        c, s = math.cos(a), math.sin(a)
        pts = [(x * c - y * s, x * s + y * c, z) for x, y, z in pts]
    if rx % 360:
        a = math.radians(rx)
        c, s = math.cos(a), math.sin(a)
        pts = [(x, y * c - z * s, y * s + z * c) for x, y, z in pts]
    if ry % 360:
        a = math.radians(ry)
        c, s = math.cos(a), math.sin(a)
        pts = [(x * c + z * s, y, -x * s + z * c) for x, y, z in pts]
    if scaled:
        pts = [(x * scale, y * scale, z * scale) for x, y, z in pts]
    if turned or scaled or tilted:
        low = [min(p[i] for p in pts) for i in range(3)]
        pts = [(x - low[0], y - low[1], z - low[2]) for x, y, z in pts]
        size = [max(p[i] for p in pts) for i in range(3)]
    return pts, size


def build_face(mesh, printer):
    """Of the six faces that fit (14 Dec: code, never AI, finds each part's best way to print): the least support (surfaces facing
    down more than 45 degrees, off the bed: the support a slicer adds, its scars and its time), then a large flat contact patch (it stays put),
    then a short build. A part whose design gives its face with a reason (its strength: the layers along its load) keeps that face (plan)."""
    vertices, faces, dims = mesh
    area = {face: 0.0 for face in ("-Z", "+Z", "-Y", "+Y", "-X", "+X")}
    over = dict.fromkeys(area, 0.0)
    for tri in faces:
        a, b, c = (vertices[i] for i in tri)
        for i, axis in enumerate("XYZ"):
            for sign, level in (("-", 0), ("+", dims[i])):
                if all(abs(v[i] - level) < 0.015 for v in (a, b, c)):
                    j, k = (i + 1) % 3, (i + 2) % 3
                    area[sign + axis] += (
                        abs((b[j] - a[j]) * (c[k] - a[k]) - (b[k] - a[k]) * (c[j] - a[j])) / 2
                    )
        n = ((b[1] - a[1]) * (c[2] - a[2]) - (b[2] - a[2]) * (c[1] - a[1]),
             (b[2] - a[2]) * (c[0] - a[0]) - (b[0] - a[0]) * (c[2] - a[2]),
             (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]))
        size = (n[0] * n[0] + n[1] * n[1] + n[2] * n[2]) ** .5
        if not size:
            continue
        for i, axis in enumerate("XYZ"):
            for sign, level in (("-", 0), ("+", dims[i])):
                down = (n[i] if sign == "+" else -n[i]) / size          # (the face on the bed points down: its outward normal along the build's -Z)
                if down > 0.7072 and not all(abs(v[i] - level) < 0.015 for v in (a, b, c)):
                    over[sign + axis] += size / 2
    x, y, z = printer["volume"]
    gap = 2 * printer["clearance"]

    def score(face):
        (u, v, h), _ = orientations(vertices, dims, face)
        fits = h <= z and ((u <= x - gap and v <= y - gap) or (v <= x - gap and u <= y - gap))
        return fits, -round(over[face]), round(area[face], 3), -h

    return max(area, key=score)


def subtract(free, used):
    x, y, w, h = used
    result = []
    for a, b, c, d in free:
        if x >= a + c or x + w <= a or y >= b + d or y + h <= b:
            result.append((a, b, c, d))
            continue
        if x > a:
            result.append((a, b, x - a, d))
        if x + w < a + c:
            result.append((x + w, b, a + c - x - w, d))
        if y > b:
            result.append((a, b, c, y - b))
        if y + h < b + d:
            result.append((a, y + h, c, b + d - y - h))
    unique = sorted(set(result))
    return [
        r
        for r in unique
        if not any(
            r != s
            and r[0] >= s[0]
            and r[1] >= s[1]
            and r[0] + r[2] <= s[0] + s[2]
            and r[1] + r[3] <= s[1] + s[3]
            for s in unique
        )
    ]


def nest(items, machine):
    width, depth, height = machine["volume"]
    clearance = machine["clearance"]
    usable = (clearance, clearance, width - clearance, depth - clearance)

    def pack(order):
        bins = []
        # (14 Dec) a copy the owner moved on the build plate keeps its place
        # (its pin: (15 Dec) its footprint's middle, before the bed is centred, so a turn or a scale keeps it where it was put, and the bed of its
        # group it was put on, 0 the first) and the others are packed round it. A pin past the plate's usable edge (dragged beyond it, or the part
        # grown since) is held at that edge; a part larger than the plate, or over another pinned one, is packed as any other. The beds are
        # centred after, as Cura centres the whole bed.
        kept = set()
        for item in sorted((it for it in order if it.get("pin")), key=lambda it: it["pin"][2]):
            w, h, z = item["size"]
            if item.get("quarter"):
                w, h = h, w          # (15 Dec: that copy's own quarter turn, as it lay when the owner first set the part)
            a, b = w + clearance, h + clearance
            px = min(max(item["pin"][0] - w / 2, clearance), width - a)          # (the packer's bound: a part and the gap after it end at the plate's edge)
            py = min(max(item["pin"][1] - h / 2, clearance), depth - b)
            while len(bins) <= item["pin"][2]:
                bins.append(([], [usable]))
            placed, free = bins[item["pin"][2]]
            inside = px >= clearance - 1e-6 and py >= clearance - 1e-6 and px + a <= width + 1e-6 and py + b <= depth + 1e-6
            clear = all(px + a <= q["x"] - 1e-6 or q["x"] + q["w"] + clearance <= px + 1e-6 or py + b <= q["y"] - 1e-6 or q["y"] + q["d"] + clearance <= py + 1e-6 for q in placed)
            if not (inside and clear):
                continue
            placed.append(dict(id=item["id"], face=item["face"], turn=item.get("turn", 0), tilt=item.get("tilt"), scale=item.get("scale", 1), copy=item["copy"],
                               x=px, y=py, w=w, d=h, h=z, rotate=bool(item.get("quarter")), pinned=True))
            bins[item["pin"][2]] = (placed, subtract(free, (px, py, a, b)))
            kept.add((item["id"], item["copy"]))
        order = [it for it in order if (it["id"], it["copy"]) not in kept]
        for item in order:
            w, h, z = item["size"]
            best = None
            for i, (_, free) in enumerate(bins + [(None, [usable])]):
                for x, y, rw, rh in free:
                    # (15 Dec) a part the owner turned, scaled or moved lies as set, each copy with its own frozen quarter (quarter): the packer
                    # gives it no turn of its own; one code places may lie either way
                    for rotation, (sx, sy) in (((1, (h, w)),) if item.get("quarter") else ((0, (w, h)),)) if item.get("fixed") else enumerate(((w, h), (h, w))):
                        a, b = sx + clearance, sy + clearance
                        if a > rw + 1e-8 or b > rh + 1e-8:
                            continue
                        score = (
                            i == len(bins),
                            min(rw - a, rh - b),
                            rw * rh - a * b,
                            i,
                            y,
                            x,
                            rotation,
                        )
                        if best is None or score < best[0]:
                            best = score, (x, y, a, b), sx, sy
            if best is None:
                raise ValueError("Part exceeds the usable bed.")
            score, rect, sx, sy = best
            i = score[3]
            if i == len(bins):
                bins.append(([], [usable]))
            placed, free = bins[i]
            x, y = rect[:2]
            placed.append(
                dict(
                    id=item["id"],
                    face=item["face"], turn=item.get("turn", 0), tilt=item.get("tilt"), scale=item.get("scale", 1),
                    copy=item["copy"],
                    x=x,
                    y=y,
                    w=sx,
                    d=sy,
                    h=z,
                    rotate=bool(score[-1]),
                )
            )
            bins[i] = (placed, subtract(free, rect))
        # A bed code packed alone is centred on the plate. (15 Dec: four particles too small to print at the plate's corners (stl: anchors) make the
        # slicer's own centring move nothing) a bed with a part the owner placed keeps every place as it is: what the bed shows is where it prints
        beds = []
        for placed, _ in bins:
            if not placed:
                continue          # (a bed opened for a copy put on a later bed, then left empty: the beds close up)
            own = any(p.get("pinned") for p in placed)
            cx = 0 if own else (width - min(p["x"] for p in placed) - max(p["x"] + p["w"] for p in placed)) / 2
            cy = 0 if own else (depth - min(p["y"] for p in placed) - max(p["y"] + p["d"] for p in placed)) / 2
            for p in placed:
                p["x"] += cx
                p["y"] += cy
            beds.append(placed)
        return beds

    sorters = (lambda s: s[0] * s[1], lambda s: max(s[:2]), lambda s: min(s[:2]))
    candidates = [
        pack(sorted(items, key=lambda i: (-fn(i["size"]), i["id"], i["copy"]))) for fn in sorters
    ]
    return min(
        candidates,
        key=lambda b: (
            len(b),
            sum(
                (max(p["x"] + p["w"] for p in bed) - min(p["x"] for p in bed))
                * (max(p["y"] + p["d"] for p in bed) - min(p["y"] for p in bed))
                for bed in b
            ),
        ),
    )


def copy_pins(at, qty):
    """(15 Dec) where the owner put a part's copies: `at` is [x, y] (its first copy's middle on its group's first bed, mm before the bed is
    centred) or a list with one entry per copy, each null (placed by code), [x, y] or [x, y, bed] (bed 0: its group's first). {copy: (x, y, bed)}"""
    if not at:
        return {}
    if type(at[0]) in (int, float):
        at = [at]
    return {i + 1: (float(p[0]), float(p[1]), int(p[2]) if len(p) > 2 else 0) for i, p in enumerate(at[:qty]) if p}


def owned(choice):
    """(15 Dec) the owner set how the part lies on the bed (turned, scaled or moved it, on the printer's page or through the agent): the packer
    keeps that and gives it no quarter turn of its own (nest)"""
    return "turn" in choice or "scale" in choice or "tilt" in choice or bool(choice.get("at"))


def plan(db, items, settings, printer):
    """(19 Dec) settings: parts (each part's choices), overrides (the project's own recipe values), levels (the project's Detail and
    Strength: slicer_settings.json panel; fdm_recipe.leveled, with a load-bearing part's floor)"""
    from manufacturers import route
    rows = []
    groups = {}
    floors = {}
    holders = {}
    count = 0
    choices = settings.get("parts", {})
    levels = {k: v for k, v in (settings.get("levels") or {}).items() if v}
    panel = _shipped("slicer_settings.json").get("panel") or {}          # (its floor holds with no level set too: the owner's own values)
    for k, item in items.items():
        choice = choices.get(k, {})
        prototype = bool(choice.get("prototype"))
        material = choice.get("material", item["material"]) if prototype else item["material"]
        use_design_setup = not prototype or (item["fdm"] and material == item["material"])
        color = item.get("filamentColor", "") if use_design_setup else ""
        preset = choice.get("preset") or item["preset"]
        design=dict(item.get("overrides",{})) if use_design_setup and preset==item["preset"] else {}
        own=dict(settings.get("overrides") or {})
        overrides=dict(design,**own)          # (14 Dec) the owner's slicing settings over the design's (a design note they break keeps the part off its bed)
        face = choice.get("face",item.get("designFace","-Z") if use_design_setup else "auto")
        qty = choice.get("qty", item["qty"])
        if type(qty) != int or not 1 <= qty <= 100 or preset not in PRESETS:
            raise ValueError("Check the quantity and print preset.")
        # (19 Dec) at the project's Detail and Strength, a load-bearing part never under its own recipe (fdm_recipe.leveled); (20 Dec) its
        # design's own preset holds, with its own values while it prints in its designed material, whatever preset is chosen for the print
        recipe,floor=leveled(preset,(printer or {}).get("nozzle"),design,own,levels,panel,(printer or {}).get("slicerProfile"),item["preset"],
                             dict(item.get("overrides") or {}) if use_design_setup else {})
        checks=process_checks(item.get("processNotes",[]),recipe) if item["fdm"] and use_design_setup else []
        selected = choice.get("selected", True)
        reason = ""
        if not prototype and item["hold"]:
            reason = "Design on hold"
        elif not prototype and not item["fdm"]:
            reason = item["process"] or "Manufacturing process unspecified"
        elif not printer:
            reason = "Choose a workshop printer"
        elif checks:
            reason = "Review design print requirement: "+checks[0]
        elif material not in printer["profiles"]:          # (a printer with none yet, as one whose Cura definition takes no material file)
            reason = "Filament unavailable" if printer["profiles"] else "Add a material to this printer in Settings > Workshop"
        if not reason and printer:
            mesh = read_mesh(db, item)
            placed_face = build_face(mesh, printer) if face == "auto" else face
            turn, scale, tilt = choice.get("turn", 0), choice.get("scale", 1), choice.get("tilt")          # (14 Dec: as the owner turned and scaled it on the bed)
            size = shape(mesh[0], mesh[2], placed_face, turn, scale, tilt)[1] if (turn % 360 or scale != 1 or tilt) else orientations(None, mesh[2], placed_face)[0]
            w, h, z = size
            x, y, height = printer["volume"]
            margin = printer["clearance"] * 2
            # (15 Dec, the review) a part the owner set lies as set, each copy with the quarter turn the packer had given it then (quarters,
            # frozen when first set: workshop.change): it must fit so (nest gives it no other); one code places may be turned to fit
            fixed, quarters = owned(choice), choice.get("quarters") or []
            quarter = lambda i: fixed and i < len(quarters) and bool(quarters[i])
            fits = lambda a, b: a <= x - margin and b <= y - margin
            if z > height or not (all(fits(*((h, w) if quarter(i) else (w, h))) for i in range(qty)) if fixed else fits(w, h) or fits(h, w)):
                reason = "Exceeds build volume"
            if not reason and selected:
                count += qty
                if count > 300:
                    raise ValueError("Plan up to 300 copies at once.")
                # Only identical effective recipes may occupy a single slicer request.
                gkey = (material,preset,prototype,color,tuple(recipe.items()))
                group = groups.setdefault(gkey, [])
                least = floors.setdefault(gkey, {})
                for fk, fv in floor.items():          # (a bed's floor: the highest of its parts')
                    least[fk] = max(fv, least.get(fk, fv))
                held = floor_source(preset, item["preset"], panel)          # (20 Dec, the review: the preset it holds, named on the page)
                if floor and held:
                    holders.setdefault(gkey, set()).add(held)
                group.extend(
                    dict(id=k, copy=i + 1, size=size, face=placed_face, turn=turn, tilt=tilt, scale=scale, fixed=fixed, quarter=quarter(i), **({"pin": pins[i + 1]} if i + 1 in pins else {}))
                    for pins in [copy_pins(choice.get("at"), qty)] for i in range(qty)
                )
        rows.append(
            dict(
                id=k,
                name=item["name"],definition=item.get("definition") or k,
                specified=item["material"],
                process=item["process"],
                method="printing" if item["additive"] else route(item["process"]),
                designMaterial=item.get("designMaterial") or item["material"],
                additive=item["additive"],fdm=item["fdm"],
                material=material,
                filamentColor=color,overrides=overrides,
                recipe=recipe,processChecks=checks,floor=floor,
                qty=qty,
                face=face, turn=choice.get("turn", 0), tilt=choice.get("tilt"), scale=choice.get("scale", 1), at=choice.get("at"),          # (14 Dec: as the owner turned and scaled it)
                fixed=owned(choice),          # (15 Dec: set by the owner: the packer gives it no quarter turn)
                preset=preset,
                recommended=item["preset"],designFace=item.get("designFace","-Z"),
                hold=bool(item["hold"]),          # (20 Dec, the last review: a design on hold, as its prototype's row says no reason for it)
                buildReason=item.get("buildReason",""),localAxes=bool(item.get("printFrame")),
                prototype=prototype,
                selected=selected,
                reason=reason,
            )
        )
    beds = []
    for (mat,preset,proto,color,recipe), group in groups.items():
        for placed in nest(group, printer):
            bed=dict(material=mat,preset=preset,prototype=proto,placed=placed,recipe=dict(recipe),
                     floor=dict(floors.get((mat,preset,proto,color,recipe)) or {}))          # (19 Dec: what Strength never goes under on it)
            held = sorted(holders.get((mat,preset,proto,color,recipe)) or ())
            if held:bed["floorPreset"]=", ".join(held)          # (20 Dec: the load-bearing preset its floor holds, as its parts' designs give it)
            if color:bed["filamentColor"]=color
            beds.append(bed)
    return rows, beds


def anchors(width, depth):
    """(15 Dec) four particles at the plate's bottom corners, 0.1 mm across and 0.05 mm tall: thinner than half a first layer, so the slicer never
    cuts them (and its minimum polygon drops anything that small), while the model it receives spans the whole plate, so its centring (the
    curaengine-slicer-api forces center_object) moves nothing. Tested on that slicer: a 20 mm block placed at 30-50 mm printed there (25-55 with its
    skirt), the same 25 layers, nothing extruded near a corner; without them it printed in the plate's middle. Only on top: none at the top corners,
    which would make it slice up to the volume's height."""
    def tetra(x, y, s=0.1, h=0.05):
        p = [(x, y, 0.0), (x + s, y, 0.0), (x, y + s, 0.0), (x + s / 3, y + s / 3, h)]
        return [(p[0], p[2], p[1]), (p[0], p[1], p[3]), (p[1], p[2], p[3]), (p[2], p[0], p[3])]
    return [t for x, y in ((0.5, 0.5), (width - 0.6, 0.5), (0.5, depth - 0.6), (width - 0.6, depth - 0.6)) for t in tetra(x, y)]


def stl(db, items, bed, plate=None):
    """the bed's parts as one binary STL, where the bed shows them; plate ([width, depth]): with the corner particles (anchors), for the slicer"""
    data = bytearray(84)
    cache = {}
    count = 0
    for a, b, c in anchors(*plate) if plate else ():
        u = [b[i] - a[i] for i in range(3)]
        v = [c[i] - a[i] for i in range(3)]
        n = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
        length = math.sqrt(sum(i * i for i in n))
        data.extend(struct.pack("<12fH", *(i / length for i in n), *a, *b, *c, 0))
        count += 1
    particles = count
    for p in bed["placed"]:
        k = p["id"]
        if k not in cache:
            cache[k] = read_mesh(db, items[k])
        vertices, faces, dims = cache[k]
        pts, size = shape(vertices, dims, p["face"], p.get("turn", 0), p.get("scale", 1), p.get("tilt"))          # (14 Dec: its face, its turn, its scale)
        vs = []
        for x, y, z in pts:
            if p["rotate"]:
                x, y = size[1] - y, x
            vs.append((x + p["x"], y + p["y"], z))
        for f in faces:
            a, b, c = (vs[i] for i in f)
            u = [b[i] - a[i] for i in range(3)]
            v = [c[i] - a[i] for i in range(3)]
            n = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
            length = math.sqrt(sum(i * i for i in n))
            if length:
                data.extend(struct.pack("<12fH", *(i / length for i in n), *a, *b, *c, 0))
                count += 1
                if count > 1500000:
                    raise ValueError("Slice fewer parts on one bed.")
    if count == particles:
        raise ValueError("No printable triangles on this bed.")
    struct.pack_into("<I", data, 80, count)
    return bytes(data)
