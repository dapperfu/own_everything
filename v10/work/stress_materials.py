"""Elastic materials for stress studies: a short named library and checked custom entries.

Units: modulus and yield in MPa, density in kg/m3. The yield is the specified minimum, never a
typical value, so a factor of safety read against it holds for any batch the standard allows.
The named entries carry the same numbers as the board's own design data (design8.MAT), so both
read one source; check_stress_assembly compares them."""
import math
from urllib.parse import urlsplit

LIBRARY = {
    '6061-T6': dict(modulusMPa=68900.0, poisson=0.33, yieldMPa=240.0, densityKgM3=2700.0,
                    source='ASTM B209M (sheet and plate): minimum yield 240 MPa; modulus, Poisson ratio and density are the alloy\'s handbook values',
                    key='al6061'),
    '5052-H32': dict(modulusMPa=70300.0, poisson=0.33, yieldMPa=160.0, densityKgM3=2680.0,
                     source='ASTM B209M (sheet and plate): minimum yield 160 MPa; modulus, Poisson ratio and density are the alloy\'s handbook values',
                     key='al5052'),
    'S235': dict(modulusMPa=210000.0, poisson=0.30, yieldMPa=235.0, densityKgM3=7850.0,
                 source='EN 10025-2 structural steel S235 (also Q235 and A36 class): minimum yield 235 MPa up to 16 mm thick; E and Poisson ratio as EN 1993-1-1',
                 key='st235'),
}
FIELDS = ('name', 'modulusMPa', 'poisson', 'yieldMPa', 'densityKgM3', 'source')


def number(value, label, low, high, *, low_open=True):
    if type(value) not in (int, float) or not math.isfinite(value) or not (low < value if low_open else low <= value) or not value <= high:
        raise ValueError(f'{label} must be a number between {low:g} and {high:g}.')
    return float(value)


def material(spec):
    """A study's material: a library name, or an object with every number and a public source."""
    if isinstance(spec, str):
        if spec not in LIBRARY:
            raise ValueError('Unknown material ' + repr(spec)[:60] + '. Use one of ' + ', '.join(LIBRARY) +
                             ', or give name, modulusMPa, poisson, yieldMPa, densityKgM3 and source (HTTPS).')
        entry = LIBRARY[spec]
        return dict(name=spec, **{k: entry[k] for k in FIELDS[1:]}, library=True)
    if not isinstance(spec, dict):
        raise ValueError('A material is a library name or an object.')
    extra = set(spec) - set(FIELDS)
    if extra:
        raise ValueError('Unknown material fields: ' + ', '.join(sorted(extra)) + '. Supported: ' + ', '.join(FIELDS) + '.')
    missing = [k for k in FIELDS if k not in spec and k != 'densityKgM3']
    if missing:
        raise ValueError('A custom material needs ' + ', '.join(missing) + ' (densityKgM3 too when the study has a weight or acceleration).')
    name = spec['name']
    if not isinstance(name, str) or not 0 < len(name.strip()) <= 80:
        raise ValueError('Name the material (up to 80 characters).')
    out = dict(name=name.strip(),
               modulusMPa=number(spec['modulusMPa'], 'modulusMPa', 0, 2_000_000),
               poisson=number(spec['poisson'], 'poisson', -1, .495),
               yieldMPa=number(spec['yieldMPa'], 'yieldMPa', 0, 20_000),
               densityKgM3=None if spec.get('densityKgM3') is None else number(spec['densityKgM3'], 'densityKgM3', 0, 50_000),
               library=False)
    source = spec['source']
    if not isinstance(source, str) or len(source) > 1200:
        raise ValueError('Give the material data source as one HTTPS link.')
    parts = urlsplit(source.strip())
    if parts.scheme != 'https' or not parts.hostname or parts.username or parts.password:
        raise ValueError('Give the material data source as one public HTTPS link.')
    out['source'] = source.strip()
    return out


def tonnes_per_mm3(m):
    """Density in the solver's units: t/mm3 times mm/s2 gives N/mm3."""
    if m.get('densityKgM3') is None:
        raise ValueError('The material ' + m['name'] + ' needs densityKgM3 for a weight or acceleration load.')
    return m['densityKgM3'] * 1e-12
