"""One CAD prescription for the drawing, bed planner and Cura multipart request."""
import math
import re

PRESETS = {"Standard": (.50, 3, 25), "Fine detail": (.35, 3, 25), "Functional": (.45, 5, 40)}
# (19 Dec) every infill pattern the pinned CuraEngine prints (the printer page offers them all); the first seven are the ones a design note names
PATTERNS = ("gyroid", "grid", "lines", "cubic", "triangles", "zigzag", "concentric", "trihexagon", "cubicsubdiv", "tetrahedral", "quarter_cubic",
            "cross", "cross_3d", "lightning")
STRENGTH_KEYS = ("wall_line_count", "infill_sparse_density", "top_layers", "bottom_layers")
BOUNDS = {"layer_height": (.01, 5), "line_width": (.01, 10), "wall_line_count": (1, 100),
          "top_layers": (0, 100), "bottom_layers": (0, 100), "infill_sparse_density": (0, 100)}
# the seven keys of a bed's recipe: what a project's settings may set over it, the fields a hand-set slicer profile takes per slice, and the
# job values a made profile folds in (workshop.recipe_settings, workshop.profile_spec)
RECIPE_KEYS = (*BOUNDS, "infill_pattern")
PROFILE_FIELDS = ("Temperatures", "speeds", "supports", "bed adhesion", "initial layer")
# Select only complete advisory recipe sentences. Never drop a fit, strength or inspection instruction
# which happens to mention a wall, layer or percentage.
_SETTING = re.compile(r"(?:\d+(?:\.\d+)?\s*(?:mm\s+layers?|mm\s+line\s+width|(?:wall lines?|walls?|perimeters?)|(?:top/bottom|top and bottom|top|bottom)\s+(?:solid\s+)?layers?|%\s*(?:(?:gyroid|grid|cubic|lines|triangles|zigzag|concentric)(?:\s+infill)?|infill)))", re.I)
_ADVICE = re.compile(r"^(?:start with|suggested(?: starting)? (?:settings|recipe)\s*[:=]?|recommended(?: starting)? (?:settings|recipe)\s*[:=]?|as a starting point[,]? use)\s+", re.I)
_RECIPE_WORD = re.compile(r"(?:\b(?:infill|layer height|line width|perimeters?|top/bottom layers)\b|\d\s+(?:walls|wall lines|top layers|bottom layers)\b)", re.I)
_OTHER_BED = re.compile(r"\buse\s+bed\s+(?:[a-z]|\d+)(?:['’]s|['’])\s+(?:(?:[\w-]+)\s+)?settings\b", re.I)

def validated(overrides):
    if not isinstance(overrides,dict) or set(overrides) - (set(BOUNDS) | {"infill_pattern"}):
        raise ValueError("Choose supported Cura print overrides: "+", ".join([*BOUNDS,"infill_pattern"])+".")
    for key,value in overrides.items():
        if key == "infill_pattern":
            if value not in PATTERNS:raise ValueError("Choose a supported Cura infill pattern.")
        else:
            lo,hi=BOUNDS[key]
            if type(value) not in (int,float) or not math.isfinite(value) or not lo<=value<=hi:
                raise ValueError(f"{key} must be a finite number from {lo:g} to {hi:g}.")
            if key in ("wall_line_count","top_layers","bottom_layers") and type(value) is not int:
                raise ValueError(f"{key} must be a whole number.")
    return overrides

def fields(preset, nozzle=None, overrides=None, base=None):
    """(12 Dec) base: the printer's own slicer profile (workshop.py slicerProfile: layerHeight, lineWidth). With one, Standard prints the
    profile's layer height and line width, and the other presets keep their ratio to it (Fine detail 0.7x, Functional 0.9x); without one, the
    nozzle sets them. The preset's walls and infill are the design's (a strength prescription); a part's own override wins over both."""
    ratio,walls,infill=PRESETS[preset]
    base=base or {}
    own=base.get("layerHeight")
    layer=round(own*ratio/PRESETS["Standard"][0],3) if own else round(nozzle*ratio,3) if nozzle else None
    values=dict(layer_height=layer,
                line_width=base.get("lineWidth") or nozzle,wall_line_count=walls,top_layers=walls+1,bottom_layers=walls+1,
                infill_sparse_density=infill,infill_pattern="gyroid")
    values.update(validated(overrides or {}))
    return values

def floor_source(preset, floor_preset=None, panel=None):
    """(20 Dec) the load-bearing preset a part's floor holds (panel strength.floor): its design's own, else the one chosen for the print;
    None for a part that carries no load"""
    floors = ((panel or {}).get("strength") or {}).get("floor") or ()
    return floor_preset if floor_preset in floors else preset if preset in floors else None


def leveled(preset, nozzle=None, design=None, own=None, levels=None, panel=None, base=None, floor_preset=None, floor_design=None):
    """(19 Dec) a part's recipe as the printer page sets it: the design's preset with the design's own overrides, then the project's Detail
    and Strength levels (slicer_settings.json panel), then the project's own values. Detail sets the layer height (times the printer
    profile's own, within the nozzle's bounds); Strength the walls, the infill and the top and bottom layers (its thickness in whole layers);
    without a Strength level a new layer height keeps the recipe's top and bottom thickness. The floor: a load-bearing preset's recipe (panel
    strength.floor) and any value the design itself prescribes are never gone under, by a level or by the project's own values (wall, top
    and bottom thickness in mm, infill), nor printed with lightning infill (a load-bearing part's infill carries load). floor_preset: the
    design's own preset (20 Dec: a lower preset chosen for the print never lowers it; a load-bearing one chosen holds as well), with
    floor_design, the design's own values (its recipe as designed: a chosen preset drops them from the print, never from its floor). Top
    and bottom layers stay within their bounds (a very thin layer gives the most layers allowed, never a plan that fails). Returns (recipe,
    floor: {key: the least it holds this recipe to, at its layer height and line width})."""
    design, own, levels, panel = dict(design or {}), dict(own or {}), dict(levels or {}), dict(panel or {})
    recipe = fields(preset, nozzle, design, base)
    lh0 = recipe["layer_height"]
    floor, held = {}, None
    source = floor_source(preset, floor_preset, panel)
    if source:
        held = fields(source, nozzle, dict(floor_design) if source == floor_preset and floor_design is not None else design, base)
        floor = {k: held[k] for k in STRENGTH_KEYS}
    floor.update({k: design[k] for k in STRENGTH_KEYS if k in design})
    # (the floor's thicknesses in mm: top and bottom by its layer height; (20 Dec, the final review) its walls by its line width, so thinner
    # lines never make thinner walls)
    lhf, lwf = (held or recipe)["layer_height"], (held or recipe)["line_width"]
    floor_mm = {k: floor[k] * lhf for k in ("top_layers", "bottom_layers") if k in floor and lhf}
    if "wall_line_count" in floor and lwf:
        floor_mm["wall_line_count"] = floor["wall_line_count"] * lwf
    out = dict(recipe)
    d, s = levels.get("detail"), levels.get("strength")
    if d and panel.get("detail") and "layer_height" not in design:
        spec = panel["detail"]
        own_lh = (base or {}).get("layerHeight") or (nozzle * PRESETS["Standard"][0] if nozzle else None)
        if own_lh:
            lh = own_lh * spec["levels"][d - 1]["layer"]
            if nozzle:
                lh = min(max(lh, spec["min"] * nozzle), spec["max"] * nozzle)
            out["layer_height"] = round(lh, 3)
    lh = own.get("layer_height") or out["layer_height"]
    if s and panel.get("strength"):
        lv = panel["strength"]["levels"][s - 1]
        skin = max(2, math.ceil(lv["skin"] / lh - 1e-6)) if lh else out["top_layers"]
        out.update(wall_line_count=lv["walls"], infill_sparse_density=lv["infill"], top_layers=skin, bottom_layers=skin)
    elif lh and lh0 and not math.isclose(lh, lh0):
        for k in ("top_layers", "bottom_layers"):
            out[k] = max(1, math.ceil(recipe[k] * lh0 / lh - 1e-6))
    out.update(own)
    holds = {}          # (what the floor holds this recipe to: its counts at this layer height and line width)
    for k, least in floor.items():
        step, was = (out.get("line_width"), lwf) if k == "wall_line_count" else (lh, lhf)
        if k in floor_mm and step:
            thick = math.ceil(floor_mm[k] / step - 1e-6)
            # (20 Dec, the last review) walls keep the design's own count as well (its notes count walls); top and bottom follow the
            # thickness alone
            least = max(least, thick) if k == "wall_line_count" else max(least if math.isclose(step, was) else 0, thick)
        if k in BOUNDS:
            least = min(least, BOUNDS[k][1])          # (the most allowed: never a plan that fails)
        holds[k] = least
        if out.get(k) is not None and out[k] < least:
            out[k] = least
    if held is not None and out.get("infill_pattern") == "lightning":
        out["infill_pattern"] = held["infill_pattern"]
    for k in ("wall_line_count", "top_layers", "bottom_layers"):
        if type(out.get(k)) is int:
            out[k] = min(out[k], BOUNDS[k][1])
    validated({k: v for k, v in out.items() if k in RECIPE_KEYS and v is not None})
    return out, holds


def describes(preset, overrides=None, nozzle=None):
    values=fields(preset,nozzle,overrides)
    height=values["layer_height"]
    width=values["line_width"]
    return (f"{height:g} mm layers" if height is not None else f"layer height {PRESETS[preset][0]:g} × nozzle") + ", " + (
        f"{width:g} mm line width" if width is not None else "line width = nozzle") + (
        f", {values['wall_line_count']} walls, {values['top_layers']}/{values['bottom_layers']} top/bottom layers, "
        f"{values['infill_sparse_density']:g}% {values['infill_pattern']} infill")

def process_checks(notes, resolved):
    """Flag explicit numerical slicer requirements whose active value is unknown or incompatible."""
    found=[]
    for note in notes:
        for sentence in re.split(r"(?<=[.!?])\s+",note):
            if not re.search(r"\b(?:must|required|minimum|maximum|at least|at most|no more than|no fewer than|exactly|do not exceed|never exceed)\b",sentence,re.I):
                continue
            matches=list(_SETTING.finditer(sentence))
            # Explicit requirements in prose may specify a range, an unsupported variant,
            # or place the unit before its value. Leave those open instead of treating them as passed.
            if not matches and _RECIPE_WORD.search(sentence):
                found.append(sentence)
            for match in matches:
                text=match.group().lower();number=float(re.match(r"\d+(?:\.\d+)?",text).group())
                if 'mm layer' in text:keys=('layer_height',)
                elif 'line width' in text:keys=('line_width',)
                elif 'top/bottom' in text or 'top and bottom' in text:keys=('top_layers','bottom_layers')
                elif 'top' in text:keys=('top_layers',)
                elif 'bottom' in text:keys=('bottom_layers',)
                elif '%' in text:
                    keys=('infill_sparse_density',)
                    pattern=next((p for p in PATTERNS if re.search(r'\b'+p+r'\b',text)),None)
                    if pattern and pattern!=resolved['infill_pattern']:found.append(sentence)
                else:keys=('wall_line_count',)
                prefix=re.split(r"[,;]", sentence[:match.start()].lower())[-1]
                for key in keys:
                    actual=resolved.get(key)
                    if actual is None:ok=False
                    elif re.search(r"at least|minimum|no fewer than|at or above",prefix):ok=actual>=number
                    elif re.search(r"at most|maximum|no more than|(?:do |must )?not exceed|never exceed|at or below",prefix):ok=actual<=number
                    else:ok=math.isclose(actual,number,abs_tol=1e-6)
                    if not ok:found.append(sentence);break
    return list(dict.fromkeys(found))

def drawing_notes(notes, setup):
    result=[]
    for note in notes:
        sentences=re.split(r"(?<=[.!?])\s+",note)
        keep=[]
        for sentence in sentences:
            sentence=_OTHER_BED.sub("Use the print setup on this drawing",sentence)
            prefix=_ADVICE.match(sentence)
            if prefix:
                remaining=_SETTING.sub("",sentence[prefix.end():].strip(" .;:"))
                if not re.sub(r"\b(?:and|with)\b|[,;\s]+","",remaining,flags=re.I):
                    continue
            if _RECIPE_WORD.search(sentence) and re.search(r"\d",sentence):
                # Authored requirements can include unsupported machine variables, inequalities, or
                # a separate qualification procedure. Preserve their complete original wording.
                sentence="Process requirement to verify against selected print setup: "+sentence
            if re.match(r"^(?:Bed\s+(?:[A-Z]|\d+)\s*:|(?:For )?manual (?:layout|placement)\b)",sentence,re.I):
                sentence="Manual layout example: "+sentence
            keep.append(sentence)
        if keep:result.append(" ".join(keep))
    face=setup["face"];preset=setup["preset"];overrides=setup.get("overrides")
    return [f"FDM design setup · {face} on bed · {preset}. {setup['reason']}",
            describes(preset,overrides)+". The selected printer and any workshop changes are recorded in its bed setup file.",
            ", ".join(PROFILE_FIELDS)+" use the selected Cura profile. Confirm process-specific requirements before printing.",*result]
