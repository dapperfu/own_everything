"""Resolve a display swatch from the physical specification. RGB is normalized sRGB."""
import math
import re

NEUTRAL = [.60, .61, .62]
BLACK = [.14, .15, .16]
NATURAL_NYLON = [.90, .89, .85]
ALUMINIUM = [.76, .78, .80]
ZINC = [.69, .71, .72]
COLORS = {'black': BLACK, 'white': [.93, .93, .92], 'red': [.73, .13, .11],
          'blue': [.12, .32, .62], 'green': [.15, .45, .26], 'yellow': [.92, .74, .15],
          'orange': [.91, .42, .12], 'grey': [.48, .49, .49], 'gray': [.48, .49, .49],
          'purple': [.43, .28, .55], 'brown': [.43, .30, .20]}


def rgb(value):
    if isinstance(value, str) and re.fullmatch(r'#[\da-fA-F]{6}', value):
        return [int(value[i:i+2], 16)/255 for i in (1, 3, 5)]
    if isinstance(value, (tuple, list)) and len(value) == 3 and all(
            type(x) in (float, int) and math.isfinite(x) and 0 <= x <= 1 for x in value):
        return list(value)
    return None


def material_color(material, process=''):
    name = str(material or '').lower()
    if re.search(r'alumin(?:i)?um|\bal\s*[- ]?\d{4}\b|\ben aw[- ]?\d', name): return ALUMINIUM
    if 'stainless' in name: return [.73, .75, .76]
    if 'steel' in name or name in ('st235','s235'): return [.56, .58, .60]
    if 'brass' in name: return [.76, .60, .31]
    if 'bronze' in name: return [.61, .43, .24]
    if 'copper' in name: return [.74, .44, .31]
    if 'rubber' in name or 'epdm' in name or 'neoprene' in name: return BLACK
    # (9 Dec) wood and wood panels in their natural colours (a plywood kart was drawn steel grey)
    if re.search(r'\bmdf\b|hardboard', name): return [.62, .50, .37]
    if re.search(r'\bosb\b', name): return [.78, .64, .42]
    if re.search(r'walnut', name): return [.42, .29, .19]
    if re.search(r'\b(?:oak|beech|buche|eiche|ash|maple|birch|birke|multiplex|plywood|sperrholz|spruce|fichte|pine|kiefer|fir|timber|lumber|wood|holz|bamboo)\b', name):
        return [.80, .66, .47] if re.search(r'beech|buche|oak|eiche|walnut', name) else [.86, .74, .55]
    if re.search(r'\b(?:pa|nylon)[ -]?12\b', name):
        return [.40, .41, .42] if 'mjf' in process.lower() and 'sls' not in process.lower() else NATURAL_NYLON
    return None


def coating(text):
    text = str(text or '').lower()
    for name, swatch in COLORS.items():
        if re.search(r'\b'+name+r'\b', text): return swatch
    if re.search(r'zinc[ -]plat|galvani[sz]ed', text): return ZINC
    if 'nickel plat' in text or 'chrome plat' in text: return [.77, .78, .78]
    return None


def natural_color(part, style=None, *, board=False):
    style = style or {}
    spec = part.get('manufacturing') or {}
    finish = spec.get('finish') or part.get('finish')
    authored = rgb(spec.get('color')) or coating(finish)
    if authored: return authored
    if spec.get('material'):
        material = spec['material']
        chosen = coating(material) or material_color(material, str(spec.get('process','')))
        if chosen: return chosen
    native = rgb(style.get('naturalColor')) or rgb(part.get('naturalColor'))
    if native: return native
    material = part.get('mat') or part.get('material') or style.get('mat')
    name = str(part.get('name') or style.get('name') or '').lower()
    source = style.get('src') or part.get('src')
    original = rgb(style.get('color')) or rgb(part.get('color'))
    # Older board exports used role colors for fabricated plates. Bought assemblies
    # also contain actual wire insulation, connectors, and load-rated spring colors.
    if board or source in ('MAKE','BUY','REUSE','PUBLIC'):
        if 'iglidur g' in name or 'igus gfm-' in name: return [.29, .29, .27]
        if 'zinc plated' in name or (material == 'st235' and source=='MAKE'): return ZINC
        if 'in heat shrink' in name or 'in-line holder' in name or 'fuse holder' in name: return BLACK
        if 'remote receiver (yours' in name: return NEUTRAL
        if '5952f' in name: return BLACK
        if material=='pa12' or '3d-printed pa12' in name: return NATURAL_NYLON
        if material=='rubber': return BLACK
        if source=='MAKE' or (material and str(material).startswith('al') and ('cut flat' in name or 'laser' in name)):
            return material_color(material) or original or NEUTRAL
        if original: return original
    return original or material_color(material) or NEUTRAL


def project_part_color(part, style):
    return natural_color(part, style, board=bool(part.get('source_id') and part.get('mat')))
