"""Quantity and annotation rules shared by project input, capture and engineering calculations."""
import math

LENGTH_GUIDES=('width','height','spacing','radius','diameter')
QUANTITIES={
    'length': ('Length',('mm','cm','in'),'positive'),
    'mass': ('Mass',('kg','g','lb'),'positive'),
    'force': ('Force magnitude',('N','kN','lbf'),'nonnegative'),
    'angle': ('Angle',('deg','rad'),'signed'),
    'friction': ('Static friction coefficient',('1',),'nonnegative'),
}
GUIDES=(*LENGTH_GUIDES,'mass','force','angle','friction')
UNITS=tuple(unit for _,units,_ in QUANTITIES.values() for unit in units)
UNIT_LABELS={'1':'unitless','deg':'°'}


def spec(guide):
    kind='length' if guide in LENGTH_GUIDES else guide
    if not isinstance(kind,str) or kind not in QUANTITIES:
        raise ValueError('Choose a supported measurement guide.')
    title,units,domain=QUANTITIES[kind]
    return dict(kind=kind,title=title,units=units,domain=domain)


def display(value,unit):
    digits=str(value).removesuffix('.0')
    return digits+('' if unit=='deg' else ' ')+UNIT_LABELS.get(unit,unit)


def validate_value(value,unit,quantity):
    if type(value) not in (int,float) or not math.isfinite(value):
        raise ValueError('Enter a finite '+quantity['title'].lower()+'.')
    if unit not in quantity['units']:
        raise ValueError('Choose a unit for '+quantity['title'].lower()+': '+', '.join(UNIT_LABELS.get(u,u) for u in quantity['units'])+'.')
    domain=quantity['domain']
    if domain=='positive' and value<=0:
        raise ValueError('Enter a positive '+quantity['title'].lower()+'.')
    if domain=='nonnegative' and value<0:
        raise ValueError('Enter zero or a positive '+quantity['title'].lower()+'.')


def validate_points(kind,points):
    lengths={'length':(4,),'mass':(2,),'friction':(2,),'force':(2,4),'angle':(2,6)}
    if points is None and kind!='length':return
    if not isinstance(points,(tuple,list)) or len(points) not in lengths[kind] or not all(
            type(n) in (float,int) and math.isfinite(n) and 0<=n<=1 for n in points):
        # (14 Dec, after review) the format in full: pairs [[x, y], [x, y]] read naturally and were refused without saying what is expected
        shapes={2:'[x, y]',4:'[x1, y1, x2, y2]',6:'[x1, y1, x2, y2, x3, y3]'}
        raise ValueError('Use normalized photo coordinates: ONE flat list of numbers from 0 to 1 ('+kind+': '+' or '.join(shapes[n] for n in lengths[kind])+
                         '), never pairs such as [[x1, y1], [x2, y2]].')
    pairs=list(zip(points[::2],points[1::2]))
    if any(a==b for a,b in zip(pairs,pairs[1:])):
        raise ValueError('Separate the photo annotation points.')
