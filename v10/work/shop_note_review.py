"""Bind authored dimensional shop notes to the local geometry on which they were written."""
from collections import OrderedDict
import hashlib
import json
import re
from threading import Lock
import zlib

import cad_history as cad

DIMENSION = re.compile(
    r'(?:\b[RM]\s*\d+(?:[.,]\d+)?\b|[Ø⌀±]\s*[-+]?\d|\b\d+(?:[.,]\d+)?\s*(?:mm|cm|inches|inch|in\.|degrees?\b|°)|'
    r'\(\s*[-+]?\d+(?:\.\d+)?\s*,\s*[-+]?\d|\d\s*[×x]\s*\d|'
    r'\b(?:height|width|depth|length|diameter|radius|clearance|thickness|travel|distance)\s*(?:of|=|:)?\s*[-+]?\d)',
    re.I,
)
_CACHE = OrderedDict()
_LOCK = Lock()


def local_geometry(resolved):
    # The component frame is independent of its manufacturing datum. Equivalent
    # geometry can be expressed with integer literals or resolved floating-point drivers.
    def normalize(value):
        if isinstance(value, dict):
            return {k: normalize(v) for k,v in value.items()}
        if isinstance(value, list):
            return [normalize(v) for v in value]
        if type(value) in (int,float):
            return round(float(value),8) or 0.
        return value
    return hashlib.sha256(cad.encode(normalize(resolved['features']))).hexdigest()


def note_key(text):
    return hashlib.sha256(text.encode()).hexdigest()


def dimensional_notes(part):
    return {i:note for i,note in enumerate((part.get('manufacturing') or {}).get('notes',[]),1)
            if DIMENSION.search(note)}


def stale_notes(db, pid, rid, parts):
    """Report unreviewed note numbers, including immutable snapshots predating note receipts."""
    targets={k:dimensional_notes(p) for k,p in parts.items() if p.get('tip') and not p.get('instanceOf')}
    targets={k:n for k,n in targets.items() if n}
    if not targets:
        return {}
    # Revisions are immutable. Never cache an uncommitted revision or an in-memory database.
    file=db.execute('PRAGMA database_list').fetchone()[2]
    cache_key=(file,pid,rid)
    cacheable=bool(file and not db.in_transaction)
    if cacheable:
        with _LOCK:
            if cache_key in _CACHE:
                _CACHE.move_to_end(cache_key)
                return _CACHE[cache_key]
    shapes={k:local_geometry(shape) for k,shape in cad.resolve(parts,list(targets)).items() if k in targets}
    pending={k:set(notes.values()) for k,notes in targets.items()}
    seen_notes={}
    rows=db.execute('SELECT id,changed FROM cad_revision WHERE project=? AND id<=? ORDER BY id',(pid,rid))
    for revision,changes in rows:
        relevant=pending.keys() & set(json.loads(changes))
        if not relevant:
            continue
        row=db.execute('SELECT snapshot FROM cad_revision WHERE project=? AND id=?',(pid,revision)).fetchone()
        history=json.loads(zlib.decompress(row[0]))['parts']
        for k in relevant:
            part=history.get(k) or {}
            notes=set((part.get('manufacturing') or {}).get('notes',[]))
            if not part.get('tip') or part.get('instanceOf'):
                continue
            # Reinstating old text (including a revision restore) does not reapprove it.
            seen=seen_notes.setdefault(k,set())
            introduced=(notes-seen) & pending[k]
            seen.update(notes)
            receipt=part.get('shopNoteReview') or {}
            if receipt.get('geometry')==shapes[k]:
                confirmed=receipt.get('confirmed',{})
                pending[k]-={note for note in pending[k] if note_key(note) in confirmed}
            if introduced and local_geometry(cad.resolve(history,[k])[k])==shapes[k]:
                pending[k]-=introduced
            if not pending[k]:
                del pending[k]
        if not pending:
            break
    result={}
    for k,part in parts.items():
        master=part.get('instanceOf') or k
        if master in pending:
            result[k]=[i for i,note in targets[master].items() if note in pending[master]]
    if cacheable:
        with _LOCK:
            _CACHE[cache_key]=result
            if len(_CACHE)>128:
                _CACHE.popitem(last=False)
    return result


def confirm(db, pid, rid, parts, key, checks):
    stale=stale_notes(db,pid,rid,parts).get(key,[])
    if not isinstance(checks,list) or not checks or len(checks)>len(stale):
        raise ValueError('Review current drawing-note numbers and record the measurement or requirement that confirms each one.')
    notes=dimensional_notes(parts[key])
    shape=local_geometry(cad.resolve(parts,[key])[key])
    receipt=parts[key].get('shopNoteReview') or {}
    confirmed=dict(receipt.get('confirmed',{})) if receipt.get('geometry')==shape else {}
    seen=set()
    for check in checks:
        if not isinstance(check,dict) or set(check)!={'number','evidence'}:
            raise ValueError('Supply the note number and its supporting evidence.')
        number=check['number']
        if type(number) is not int or number not in stale or number in seen:
            raise ValueError('Choose an unreconciled note in this component’s current drawing.')
        seen.add(number)
        evidence=cad.P.clean(check['evidence'],500,'evidence from the current drawing or process specification')
        confirmed[note_key(notes[number])]=evidence
    return dict(geometry=shape,confirmed=confirmed)


def explanation(numbers):
    return 'Review manufacturing '+('note ' if len(numbers)==1 else 'notes ')+', '.join(map(str,numbers))+'. Their dimensions were recorded on a different component geometry. Correct the specifications or confirm them against the current drawing.'
