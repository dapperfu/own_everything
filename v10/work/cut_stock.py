"""Plan straight cuts across all occurrences sharing the same retail stock variant."""
from decimal import Decimal
import math
import re


def validate(spec):
    required={'sku','lengthMm','kerfMm','endLossMm','feature','parameter'}
    if not isinstance(spec,dict) or set(spec)!=required:
        raise ValueError('linearStock needs sku, lengthMm, kerfMm, endLossMm, feature and parameter.')
    for field in ('lengthMm','kerfMm','endLossMm'):
        value=spec[field]
        if type(value) not in (int,float) or not 0<=value<=1000000:
            raise ValueError(field+' must be a nonnegative dimension in mm.')
    if spec['lengthMm']<=2*spec['endLossMm'] or spec['kerfMm']>=spec['lengthMm']:
        raise ValueError('No usable stock after the stated trimming and blade losses.')
    if not isinstance(spec['sku'],str) or not spec['sku'].strip() or len(spec['sku'])>160:
        raise ValueError('Give the exact retail variant or SKU for this stock length.')
    for field in ('feature','parameter'):
        if not isinstance(spec[field],str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.@-]{0,95}',spec[field]):
            raise ValueError('Name the local CAD feature and parameter that define the blank length.')


def group_cuts(parts):
    by_variant={}
    material_links={}
    missing_variants={}
    for key,part in parts.items():
        spec=part.get('manufacturing') or {}
        order=spec.get('orderSource') or {}
        if order.get('kind')!='material':continue
        material_links.setdefault(order['url'],[]).append(key)
        bar=order.get('linearStock')
        if bar:
            by_variant.setdefault((order['url'],bar['sku']),[]).append((key,bar))
            continue
        # Older designs may explicitly state a saw operation on retail bar stock in plain language.
        # Flag the purchasing decision without inferring the stock length or cutting allowance.
        process=spec.get('process','').lower()
        catalog=spec.get('purchase') or {}
        if (catalog.get('mpn') and re.search(r'\b(saw|sawn|sawing|cut to length)\b',process)
                and re.search(r'\b(bar|rod|tube|dowel|extrusion|threaded stock)\b',process)):
            missing_variants.setdefault((order['url'],catalog['mpn']),[]).append(key)
    unknown=[dict(sku=sku,url=url,label=parts[keys[0]]['manufacturing']['orderSource']['label'],parts=keys,
                  bars=[],issues=['Specify the retail bar length, blank parameter, saw kerf and end losses.'])
             for (url,sku),keys in missing_variants.items() if not any(group[0]==url for group in by_variant)]
    if not by_variant:return unknown
    import cad_history
    resolved=cad_history.resolve(parts,[key for values in by_variant.values() for key,_ in values])
    groups=unknown
    for (url,sku),members in sorted(by_variant.items()):
        key,first=members[0]
        order=parts[key]['manufacturing']['orderSource']
        group=dict(sku=sku,url=url,label=order['label'],parts=[k for k,_ in members],lengthMm=first['lengthMm'],
                   kerfMm=first['kerfMm'],endLossMm=first['endLossMm'],bars=[],issues=[])
        groups.append(group)
        missing=[k for k in material_links[url] if 'linearStock' not in parts[k]['manufacturing']['orderSource']]
        if missing:group['issues'].append('Identify the retail variant and cut for '+', '.join(missing)+'.')
        cuts=[]
        for k,bar in members:
            if any(bar[p]!=first[p] for p in ('lengthMm','kerfMm','endLossMm')):
                group['issues'].append(k+' specifies different stock or tool allowances for the same retail variant.')
                continue
            length=None
            for authored,feature in zip(parts[k]['features'],resolved[k]['features']):
                if authored['id']==bar['feature']:
                    length=feature['args'].get(bar['parameter'],authored.get('dimensions',{}).get(bar['parameter']))
                    break
            if not type(length) in (int,float) or not math.isfinite(length) or length<=0:
                group['issues'].append(k+' has no positive, active blank-length parameter.')
            else:cuts.append((k,Decimal(str(length))))
        stock=Decimal(str(first['lengthMm']));kerf=Decimal(str(first['kerfMm']))
        available=stock-2*Decimal(str(first['endLossMm']))
        bars=[]
        # Longest first is a feasible deterministic plan. It does not assert optimality.
        for k,length in sorted(cuts,key=lambda x:(-x[1],x[0])):
            if length>available:
                group['issues'].append(k+' needs '+str(length)+' mm, longer than the usable stock.')
                continue
            bin_=next((b for b in bars if b['left']==length or b['left']>=length+kerf),None)
            if bin_ is None:
                if length<available<length+kerf:
                    group['issues'].append(k+' leaves insufficient material for the declared full kerf.')
                    continue
                bin_={'left':available,'cuts':[]};bars.append(bin_)
            blade=Decimal(0) if bin_['left']==length else kerf
            bin_['left']-=length+blade
            bin_['cuts'].append(dict(part=k,lengthMm=float(length),kerfMm=float(blade)))
        if not group['issues']:
            group['bars']=[dict(cuts=b['cuts'],offcutMm=float(b['left'])) for b in bars]
    return groups


# ---- Sheet goods (plywood, MDF, sheet metal cut at home): a guillotine cutting diagram per retail sheet (8 Dec) ----
SHEET_FIELDS = {'sku', 'lengthMm', 'widthMm', 'kerfMm', 'edgeTrimMm', 'feature'}


def validate_sheet(spec):
    if not isinstance(spec, dict) or not SHEET_FIELDS <= set(spec) or set(spec) - SHEET_FIELDS - {'grain'}:
        raise ValueError('sheetStock needs sku, lengthMm, widthMm, kerfMm, edgeTrimMm and feature (optional grain: length or any).')
    for field in ('lengthMm', 'widthMm', 'kerfMm', 'edgeTrimMm'):
        value = spec[field]
        if type(value) not in (int, float) or not 0 <= value <= 100000:
            raise ValueError(field + ' must be a nonnegative dimension in mm.')
    if min(spec['lengthMm'], spec['widthMm']) <= 2 * spec['edgeTrimMm'] or spec['kerfMm'] >= min(spec['lengthMm'], spec['widthMm']):
        raise ValueError('No usable sheet after the stated edge trim and saw kerf.')
    if spec.get('grain', 'any') not in ('any', 'length'):
        raise ValueError("grain is 'length' (the part's length runs along the sheet's length) or 'any'.")
    if not isinstance(spec['sku'], str) or not spec['sku'].strip() or len(spec['sku']) > 160:
        raise ValueError('Give the exact retail sheet variant or SKU.')
    if not isinstance(spec['feature'], str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.@-]{0,95}', spec['feature']):
        raise ValueError('Name the local CAD feature whose outline is cut from the sheet.')


def blank_size(feature):
    """(length, width) of the rectangle a sheet part is cut from: a block's two largest sides, a profile's or pad's outer-ring bounds,
    a cylinder's diameter; longest side first."""
    args = feature.get('args', {})
    kind = feature.get('type')
    if kind == 'block':
        sides = [args.get(k) for k in ('width', 'depth', 'height')]
        if not all(type(v) in (int, float) and math.isfinite(v) and v > 0 for v in sides):
            return None
        a, b = sorted(sides)[1:]          # (9 Dec) its thickness is its smallest side, however it was drawn (a panel modelled standing up)
    elif kind in ('profile', 'pad') and args.get('rings'):
        ring = args['rings'][0]
        xs = [p[0] for p in ring]; ys = [p[1] for p in ring]
        a, b = max(xs) - min(xs), max(ys) - min(ys)
    elif kind == 'cylinder':
        a = b = args.get('diameter')
    else:
        return None
    if not all(type(v) in (int, float) and math.isfinite(v) and v > 0 for v in (a, b)):
        return None
    return (max(a, b), min(a, b))


def nest_sheet(pieces, length, width, kerf, trim, grain):
    """Guillotine first-fit-decreasing: each piece goes into the first free rectangle it fits (turned 90° when grain allows),
    and the rest of that rectangle splits into the strip beside it and the strip above it, a kerf away. Feasible, not optimal."""
    usable = (length - 2 * trim, width - 2 * trim)
    sheets, issues = [], []
    for part, (l, w) in sorted(pieces, key=lambda p: (-p[1][0] * p[1][1], -p[1][0], p[0])):
        options = [(l, w, False)] + ([] if grain == 'length' or l == w else [(w, l, True)])
        if not any(a <= usable[0] + 1e-9 and b <= usable[1] + 1e-9 for a, b, _ in options):
            issues.append(f'{part} ({l:g} × {w:g} mm) is larger than the usable sheet.')
            continue
        placed = False
        for sheet in sheets + [None]:
            if sheet is None:
                sheet = dict(free=[(trim, trim, usable[0], usable[1])], pieces=[]); sheets.append(sheet)
            for i, (fx, fy, fw, fh) in enumerate(sheet['free']):
                fit = next(((a, b, r) for a, b, r in options if a <= fw + 1e-9 and b <= fh + 1e-9), None)
                if not fit:
                    continue
                a, b, rotated = fit
                sheet['pieces'].append(dict(part=part, x=round(fx, 2), y=round(fy, 2), lengthMm=round(a, 2), widthMm=round(b, 2), rotated=rotated))
                del sheet['free'][i]
                right = (fx + a + kerf, fy, fw - a - kerf, b)            # beside the piece, as tall as the piece
                above = (fx, fy + b + kerf, fw, fh - b - kerf)            # the full-width strip above
                sheet['free'] += [r for r in (right, above) if r[2] > 1 and r[3] > 1]
                sheet['free'].sort(key=lambda r: (r[1], r[0]))
                placed = True
                break
            if placed:
                break
    out = []
    for sheet in sheets:
        used = sum(p['lengthMm'] * p['widthMm'] for p in sheet['pieces'])
        out.append(dict(pieces=sheet['pieces'], usedPercent=round(100 * used / (length * width), 1)))
    return out, issues


def group_sheets(parts):
    """Cutting diagrams for every retail sheet variant that parts declare in manufacturing.orderSource.sheetStock."""
    by_variant = {}
    for key, part in parts.items():
        order = (part.get('manufacturing') or {}).get('orderSource') or {}
        if order.get('kind') == 'material' and order.get('sheetStock'):
            by_variant.setdefault((order['url'], order['sheetStock']['sku']), []).append((key, order['sheetStock']))
    if not by_variant:
        return []
    import cad_history
    resolved = cad_history.resolve(parts, [k for members in by_variant.values() for k, _ in members])
    groups = []
    for (url, sku), members in sorted(by_variant.items()):
        key, first = members[0]
        order = parts[key]['manufacturing']['orderSource']
        group = dict(sku=sku, url=url, label=order['label'], parts=[k for k, _ in members], lengthMm=first['lengthMm'], widthMm=first['widthMm'],
                     kerfMm=first['kerfMm'], edgeTrimMm=first['edgeTrimMm'], grain=first.get('grain', 'any'), sheets=[], cuts=[], issues=[])
        pieces = []
        for k, sheet in members:
            if any(sheet[f] != first[f] for f in ('lengthMm', 'widthMm', 'kerfMm', 'edgeTrimMm')):
                group['issues'].append(k + ' gives different sheet or saw allowances for the same retail variant.')
                continue
            feature = next((f for a, f in zip(parts[k]['features'], resolved[k]['features']) if a['id'] == sheet['feature']), None)
            size = blank_size(feature) if feature else None
            if not size:
                group['issues'].append(k + ': its feature ' + sheet['feature'] + ' gives no cut outline (use a block, profile, pad or cylinder).')
                continue
            pieces.append((k, size))
            group['cuts'].append(dict(part=k, name=parts[k].get('name', k), lengthMm=round(size[0], 2), widthMm=round(size[1], 2)))
        group['sheets'], issues = nest_sheet(pieces, first['lengthMm'], first['widthMm'], first['kerfMm'], first['edgeTrimMm'], group['grain'])
        group['issues'] += issues
        groups.append(group)
    return groups
