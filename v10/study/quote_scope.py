"""Bind historical pricing evidence to a solid, cut profile and fabrication instructions."""
import hashlib
import json
from pathlib import Path
import re


def step_digest(path):
    # The timestamp and the export-session counter carry no manufacturing information.
    raw = Path(path).read_bytes().replace(b'\r\n', b'\n')
    _, begin, payload = raw.partition(b'\nDATA;\n')
    if not begin or b'END-ISO-10303-21;' not in payload:
        raise ValueError(f'Incomplete STEP master: {path}')
    payload = re.sub(rb"'Open CASCADE STEP translator ([0-9.]+) [0-9]+'", rb"'Open CASCADE STEP translator \1'", payload)
    return hashlib.sha256(payload).hexdigest()


def fabrication_scope(drawing, profile, step):
    import shapely
    features = drawing['features']
    name = drawing['name'].lower().replace('-', ' ')
    norm = shapely.normalize(shapely.set_precision(profile, .001))
    return dict(solid=step_digest(step), profile=hashlib.sha256(shapely.to_wkb(norm, byte_order=1)).hexdigest(),
                material=drawing['mat'], thickness=drawing['t'], quantity=drawing['qty'], process=drawing['proc'],
                features=features, needsInsert=bool(features.get('pem') or 'pressed in' in name),
                needsThreads=bool(features.get('thread') or features.get('tap')))


def compare(scope, reference, quote):
    if not reference or not quote:
        return ['No historical price for this part.']
    mismatches = [key for key, value in scope.items() if reference['scope'].get(key) != value]
    if scope['needsInsert'] and quote.get('inserts','').casefold() != 'yes':
        mismatches.append('insert installation excluded')
    if scope['needsThreads'] and quote.get('threads','').casefold() != 'yes':
        mismatches.append('tapping excluded')
    if quote.get('not_in_price'):
        mismatches.append('supplier exclusions')
    return mismatches


def read_reference(path, quote):
    data = json.loads(Path(path).read_bytes())
    if data['quoteSha256'] != hashlib.sha256(Path(quote).read_bytes()).hexdigest():
        raise ValueError('Historical quote changed. Reconcile the supplier evidence before calculating prices.')
    return data['parts']
