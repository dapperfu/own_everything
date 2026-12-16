"""One CAD prescription for the drawing, bed planner and Cura multipart request."""
import math
import re

PRESETS = {"Standard": (.50, 3, 25), "Fine detail": (.35, 3, 25), "Functional": (.45, 5, 40)}
PATTERNS = ("gyroid", "grid", "lines", "cubic", "triangles", "zigzag", "concentric")
BOUNDS = {"layer_height": (.01, 5), "line_width": (.01, 10), "wall_line_count": (1, 100),
          "top_layers": (0, 100), "bottom_layers": (0, 100), "infill_sparse_density": (0, 100)}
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
