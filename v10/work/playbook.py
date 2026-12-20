"""Which domain modules of the CAD playbook a project agent receives (9 Dec 2026): the core always, a module when the project's brief,
conversation, CAD or workshop shows its domain. The agent reads any other module with its playbook tool. Generic: keywords and the
saved design, never a project id (except the folding board's own module, which is the board's)."""
import re

import common as W
import joint_model

# Word stems that show a domain in the owner's words, the agent's records or the CAD (manufacturing process, material, stock).
SIGNS = {
    'fdm': r'3d[- ]?print|\bprint(ed|er|ing|s)?\b|\bfdm\b|\bpla\b|\bpetg\b|\basa\b|\babs\b|\btpu\b|filament|slicer|cura|prusa|bambu|snap[- ]?fit|nozzle',
    'wood': r'\bwood|plywood|\bmdf\b|\bosb\b|timber|lumber|\boak\b|\bpine\b|\bbirch\b|\bbeech\b|\bspruce\b|hardwood|softwood|\bjoinery|dowel|\bsaw(n|ed)?\b|\bplank|\bkart\b|furniture|cabinet|shelf|shelves|sheetstock|linearstock',
    'sheet_metal': r'laser|sheet[- ]?metal|\bbend(ing|s)?\b|\bbent\b|\bflange|\bdxf\b|pcbway|jlccnc|\b50\d\d\b|\b6061\b|\b5052\b|aluminium|aluminum|stainless|\bsteel\b|plasma|waterjet|\bpunch|press[- ]?brake',
    # (moving parts only: a static holder, clamp or bracket gets the core; the agent reads this module with the playbook tool when it needs it)
    'joints': r'hinge|pivot|\bslid(e|er|ing)\b|\brail\b|bearing|\baxle|\bshaft|\bgear|\bcam\b|latch|spring|lever|linkage|\bfold(s|ing|able)?\b|\brotat|\bwheel|caster|ratchet|mechanism|telescop|detent|actuat|steering|suspension|\bbrake',
    'electrical': r'electr|\bwire|\bwiring|cable|connector|\bbattery|\bcharger|\bvolt|\bamp(s|ere)?\b|\bled\b|\bpcb\b|controller|\bswitch|\bfuse|\bsolder|\busb\b|\bmotor\b|sensor|arduino|esp32|raspberry',
    # (how to judge a stress study: only for a design that is loaded or stress-checked, so it stays out of every other turn's prompt)
    'stress': r'stress|\bload(s|ed|ing)?\b|static[_ ]?study',
    # (a mill or a lathe, never 'millimetre' or an aluminium sheet's 'mill finish'; 'machine' alone names any machine)
    'cnc': r'cnc|machin(ed|ing|ists?)\b|\bmill(s|ed|ing)?\b(?![- ]?finish)|\blathes?\b',
}


def text_of(brief, doc, workshop=None):
    """the words a selection reads: the owner's brief and conversation, the saved CAD's manufacturing and names, the workshop machines"""
    parts = [str(brief or '')]
    for part in (doc or {}).get('parts', {}).values():
        m = part.get('manufacturing') or {}
        parts.append(' '.join(str(x) for x in (part.get('name'), m.get('material'), m.get('process'), m.get('finish')) if x))
        source = m.get('orderSource') or {}
        if source.get('sheetStock'): parts.append('sheetstock')
        if source.get('linearStock'): parts.append('linearstock')
        if m.get('print'): parts.append('3d print')
        if part.get('moves') or any(mt.get('travel') for mt in part.get('mates', []) if isinstance(mt, dict)): parts.append('mechanism')
        if part.get('loads'): parts.append('load')
    if joint_model.axes(doc): parts.append('mechanism slide pivot')          # (saved joints, or earlier station axes)
    if isinstance(workshop, dict) and (workshop.get('printers') or workshop.get('planningPrinter')):
        parts.append('3d printer')          # (the owner prints: printed parts are likely)
    return ' '.join(parts).lower()


def select(pid, brief, doc=None, workshop=None):
    """the module names for this project (the core is always given)"""
    words = text_of(brief, doc, workshop)
    chosen = [name for name, pattern in SIGNS.items() if re.search(pattern, words)]
    if pid == 'folding-board': chosen = list(W.PLAYBOOK_MODULES)
    return [m for m in W.PLAYBOOK_MODULES if m in chosen]


def instructions(modules):
    """the playbook text for the system prompt: core, the chosen modules, and an index of the others (read with the playbook tool)"""
    others = [(n, t, s) for n, t, s in W.playbook_index() if n not in modules]
    index = ''
    if others:
        index = ('\n\nOTHER PLAYBOOK MODULES (not loaded; read one with the playbook tool when the design needs it): ' +
                 '; '.join('%s: %s (%s)' % (n, t, s) for n, t, s in others) + '.')
    return W.cad_playbook(modules) + index
