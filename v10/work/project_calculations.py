"""Evaluate and retain dimension-checked engineering calculations for a CAD revision."""
import ast
import math
import json
import re

import cad_history as cad
import projects


# Value in SI base units and powers of length, mass, time.
UNITS = {
    '1': (1,(0,0,0)), 'mm': (.001,(1,0,0)), 'm': (1,(1,0,0)),
    'mm2': (1e-6,(2,0,0)), 'm2': (1,(2,0,0)), 'mm3': (1e-9,(3,0,0)),
    'm3': (1,(3,0,0)), 'mm4': (1e-12,(4,0,0)), 'm4': (1,(4,0,0)),
    'g': (.001,(0,1,0)), 'kg': (1,(0,1,0)), 's': (1,(0,0,1)),
    'N': (1,(1,1,-2)), 'kN': (1000,(1,1,-2)), 'N*m': (1,(2,1,-2)),
    'N*mm': (.001,(2,1,-2)), 'Pa': (1,(-1,1,-2)), 'MPa': (1e6,(-1,1,-2)),
    'cm': (.01,(1,0,0)), 'in': (.0254,(1,0,0)), 'lb': (.45359237,(0,1,0)),
    'lbf': (.45359237*9.80665,(1,1,-2)), 'deg': (math.pi/180,(0,0,0)), 'rad': (1,(0,0,0)),
    'GPa': (1e9,(-1,1,-2)), 'kg/m3': (1,(-3,1,0)), 'm/s2': (1,(1,0,-2)),
    # Motion, energy, power, stiffness and time (8 Dec: a downhill kart's speed could not be recorded).
    'm/s': (1,(1,0,-1)), 'km/h': (1/3.6,(1,0,-1)), 'mm/s': (.001,(1,0,-1)), 'min': (60,(0,0,1)), 'h': (3600,(0,0,1)),
    'J': (1,(2,1,-2)), 'kJ': (1000,(2,1,-2)), 'W': (1,(2,1,-3)), 'kW': (1000,(2,1,-3)), 'N/mm': (1000,(0,1,-2)), 'N/m': (1,(0,1,-2)),
    'Hz': (1,(0,0,-1)), 'rpm': (2*math.pi/60,(0,0,-1)), 'kPa': (1e3,(-1,1,-2)), 'bar': (1e5,(-1,1,-2)), 'g/cm3': (1000,(-3,1,0)),
}
SCALAR=(0,0,0)


def finite(value):
    if type(value) not in (int,float) or abs(value)>1e100 or not math.isfinite(value):
        raise ValueError('Calculation exceeded the finite numeric range.')
    return float(value)


def formula(expression,inputs):
    """Interpret only basic arithmetic; reject incompatible units and unused evidence."""
    expression=projects.clean(expression,320,'an arithmetic expression')
    try:tree=ast.parse(expression,mode='eval').body
    except SyntaxError:raise ValueError('Invalid arithmetic expression.') from None
    if sum(1 for _ in ast.walk(tree))>128:raise ValueError('Use a shorter arithmetic expression.')
    used=set()
    def evaluate(n):
        if isinstance(n,ast.Constant):return finite(n.value),SCALAR
        if isinstance(n,ast.Name):
            if n.id=='pi':return math.pi,SCALAR
            if n.id not in inputs:raise ValueError('Unknown input '+n.id)
            used.add(n.id)
            return inputs[n.id]
        if isinstance(n,ast.UnaryOp) and isinstance(n.op,(ast.UAdd,ast.USub)):
            v,dim=evaluate(n.operand)
            return (-v if isinstance(n.op,ast.USub) else v),dim
        if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id in ('abs','sqrt') and len(n.args)==1 and not n.keywords:
            v,dim=evaluate(n.args[0])
            if n.func.id=='abs':return abs(v),dim
            if any(d%2 for d in dim) or v<0:raise ValueError('Square root needs a nonnegative value and even unit powers.')
            return math.sqrt(v),tuple(d//2 for d in dim)
        if not isinstance(n,ast.BinOp):raise ValueError('Only +, -, *, /, integer powers, sqrt, abs and pi are supported.')
        x,xd=evaluate(n.left);y,yd=evaluate(n.right)
        if isinstance(n.op,(ast.Add,ast.Sub)):
            if xd!=yd:raise ValueError('Addition and subtraction require matching dimensions.')
            return finite(x+y if isinstance(n.op,ast.Add) else x-y),xd
        if isinstance(n.op,ast.Mult):return finite(x*y),tuple(i+j for i,j in zip(xd,yd))
        if isinstance(n.op,ast.Div):
            if not y:raise ValueError('Cannot divide by zero.')
            return finite(x/y),tuple(i-j for i,j in zip(xd,yd))
        if isinstance(n.op,ast.Pow) and yd==SCALAR and y.is_integer() and abs(y)<=8:
            try:value=x**int(y)
            except (OverflowError,ZeroDivisionError):raise ValueError('Power exceeds the supported range.') from None
            return finite(value),tuple(i*int(y) for i in xd)
        raise ValueError('Use a supported operation and integer powers from -8 to 8.')
    result=evaluate(tree)
    if inputs.keys()-used:raise ValueError('Remove unused inputs from the calculation.')
    return result


def calculate(db,pid,data,*,message=None):
    if type(data.get('revision')) is not int:raise ValueError('Supply the saved CAD revision (0 for a new project).')
    rid,doc=cad.rev(db,pid,data['revision'])
    title=projects.clean(data.get('title'),100,'a calculation title')
    inputs=data.get('inputs');values={};rows=[]
    if not isinstance(inputs,dict) or not 1<=len(inputs)<=20:raise ValueError('Supply 1–20 named inputs.')
    target=data.get('outputUnit')
    if not isinstance(target,str) or target not in UNITS:raise ValueError('Choose an output unit from '+', '.join(UNITS))
    keys={v['part'] for v in inputs.values() if isinstance(v,dict) and isinstance(v.get('part'),str)}
    if keys-doc['parts'].keys():raise ValueError('Unknown component for this revision.')
    solids=cad.resolve(doc['parts'],sorted(keys))
    tagged=set(keys)
    measurements={}
    if any(isinstance(item,dict) and 'measurement' in item for item in inputs.values()):
        import project_brief
        if message is None:raise ValueError('A saved owner reading requires a pinned project conversation.')
        pinned=db.execute('''SELECT v.sources,v.version FROM brief_turn t JOIN brief_version v ON v.project=t.project AND v.version=t.version
                             WHERE t.project=? AND t.message=?''',(pid,message)).fetchone()
        if not pinned:raise ValueError('No owner readings were pinned to this turn.')
        readings=project_brief.current_readings(json.loads(pinned['sources']),db,pid)
        measurements={reading['source']:reading for reading in readings if 'value' in reading}
    for name,item in inputs.items():
        if not re.fullmatch('[A-Za-z][A-Za-z0-9_]{0,31}',name) or name in ('abs','sqrt','pi') or not isinstance(item,dict):
            raise ValueError('Use distinct input names such as thickness or force.')
        if 'study' in item:
            if set(item)!={'study','metric'} or not isinstance(item['metric'],str):raise ValueError('Study inputs take a saved study ID and a metric.')
            from project_studies import recorded_metric
            part,value,unit=recorded_metric(pid,rid,doc['parts'],item['study'],item['metric'])
            tagged.add(part)
            row=dict(name=name,value=value,unit=unit,part=part,**item)
        elif 'measurement' in item:
            if set(item)!={'measurement'} or not isinstance(item['measurement'],str) or item['measurement'] not in measurements:
                raise ValueError('Choose an actual owner reading from this turn’s workingBrief.readings.')
            reading=measurements[item['measurement']];value,unit=reading['value'],reading['unit']
            if unit not in UNITS:raise ValueError('The recorded measurement unit is unavailable for calculation.')
            row=dict(name=name,value=value,unit=unit,measurement=reading['source'],briefVersion=pinned['version'],
                     basis='Owner measurement · '+reading['title'])
        elif 'part' in item:
            if set(item)!={'part','feature','parameter'} or not all(isinstance(v,str) for v in item.values()):raise ValueError('CAD inputs take only part, feature and parameter.')
            part=doc['parts'][item['part']]
            index=next((i for i,f in enumerate(part['features'][:part['tip']]) if f['id']==item['feature']),None)
            if index is None:raise ValueError('Unknown or suppressed feature.')
            value=part['features'][index].get('dimensions',{}).get(item['parameter'])
            if value is None:value=solids[item['part']]['features'][index]['args'].get(item['parameter'])
            if type(value) not in (int,float):raise ValueError('Select a numeric CAD length parameter.')
            unit='mm';row=dict(name=name,value=value,unit=unit,**item)
        else:
            if set(item)!={'value','unit','basis'} or not isinstance(item['unit'],str) or item['unit'] not in UNITS:raise ValueError('Constant inputs require value, supported unit and basis.')
            value=finite(item['value']);unit=item['unit']
            row=dict(name=name,value=value,unit=unit,basis=projects.clean(item['basis'],360,'the source or assumption for this input'))
        scale,dim=UNITS[unit];values[name]=(finite(value*scale),dim);rows.append(row)
    result,dim=formula(data.get('expression'),values)
    scale,expected=UNITS[target]
    if dim!=expected:raise ValueError('The requested output unit does not match the formula dimensions.')
    return dict(kind='calculation',title=title,revision=rid,inputs=rows,expression=data['expression'],
                value=finite(result/scale),unit=target,parts=sorted(tagged))
