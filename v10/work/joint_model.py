"""joint_model.py: how the parts of a design move, as joints (one record per joint), with named positions and timed motions.

One model serves the board's page (window.BOARD.kin.joints and the fields beside it), its exports and the projects' feature documents.
Units are mm, degrees and seconds; coordinates are in the model's frame as built, so the CAD as drawn is every joint at its home value.
Matrices here are 4x4 row-major lists (the page's joints.js keeps the page's column-major arrays). Pure Python (math only), so every
interpreter of the builder runs it.

A joint record:
  id        [a-z][a-z0-9_-]{0,39}
  name      plain words (a joint that follows another may leave it out: it has no row)
  type      fixed | revolute (turns, degrees) | continuous (spins, no limits) | prismatic (slides, mm); planar and floating are refused
            until a design needs one
  parent    the link it hangs from; child: the link it moves (on a project: the list of moving root components, each moving with its
            placement descendants). A link is a group of parts that moves as one; a link with no parts is fine (the floor)
  origin    a point on the axis (turning joints); axis: a unit vector, a positive value turns right-handed about it or slides along it
  limits    [lo, hi] (not for continuous or fixed); home: the value the CAD is drawn at (0 when left out)
  reach     [lo, hi] inside the limits: what a person sets on its row when that is narrower than the limits (a motion may use the limits)
  needs     [{joint, at, hint}]: the row moves only while each named joint is set at that value (at: a number, or a list of numbers of
            which one is enough), within NEED_TOL; otherwise the first unmet need's hint is shown
  follows   {joint, ratio} or {joint, table: [[x, y], ...]}: a driven joint with no row (ratio: home + ratio x (leader - leader's home);
            table: linear between its points, held at its ends)
  rests     {joint, table}: the lowest value the joint can take at the other joint's value (a slope or a cam): max(set value, table)
  stations  projects only: 2 to 32 increasing values including home; the server's checks and scenes run at every combination
Beside the joints, in a page document:
  springs   [{link, from: {link, point}, to: {link, point}}]: a coil or a band drawn from a point on one link to a point on another; it
            stretches and is not a joint
  base      {floor, up, round: [{link, centre, radius}], skip}: after posing, while a joint hung from a root link is away from home, the
            model is lifted along up until its lowest point touches the floor (never pushed down); a round link counts by its rim, and
            the parts named in skip (small repeated hardware, the wiring) do not count
  positions [{id, name, joints: {id: value}}]: named poses; joints not named are at home
  motions   [{id, name, keys: [{t, joints} | {t, position}]}]: t from 0, increasing; a key names the joints away from home (the others are
            at home) and values are linear between keys; followers, rests and springs are computed
Projects keep joints and positions in their feature document. The server's station model (project_positions) reads them through
axes(), which gives exactly the station records the earlier 'adjustments' field held (numbers as stored), so saved check signatures
stay valid; a document saved before joints existed is read through the same function. A save keeps those station records under
'adjustments' too, beside the joints, so a server still running the earlier code reads the same stations until its restart."""
import bisect
import math
import re

TYPES = ('fixed', 'revolute', 'continuous', 'prismatic')
LATER = ('planar', 'floating')          # (refused until a design needs one)
ID = re.compile(r'^[a-z][a-z0-9_-]{0,39}$')
LINK = re.compile(r'^[A-Za-z0-9][A-Za-z0-9_.@-]{0,95}$')
NEED_TOL = 1e-3          # (mm or degrees: a need is met this close to its value, far below any clearance the checks hold)
FLOOR_TOL = 0.005          # (how far a floor joint moves before the floor rule lifts: the board swings half its fold, and is lifted past 0.01 degrees)
MAX_JOINTS, MAX_COMBINATIONS, MAX_POSITIONS = 6, 256, 12          # (projects: the station grid the server renders and checks)
PAGE_FIELDS = {'id', 'name', 'type', 'parent', 'child', 'origin', 'axis', 'limits', 'home', 'reach', 'needs', 'follows', 'rests'}
PROJECT_FIELDS = {'id', 'name', 'type', 'parent', 'child', 'origin', 'axis', 'limits', 'home', 'stations'}


# ---------------------------------------------------------------- numbers and matrices
def ident():
    return [[1.0 if i == j else 0.0 for j in range(4)] for i in range(4)]


def mul(a, b):
    return [[a[i][0] * b[0][j] + a[i][1] * b[1][j] + a[i][2] * b[2][j] + a[i][3] * b[3][j] for j in range(4)] for i in range(4)]


def apply(m, p):
    return [m[i][0] * p[0] + m[i][1] * p[1] + m[i][2] * p[2] + m[i][3] for i in range(3)]


def inverse(m):
    """inverse of a 4x4 [[R, t], [0, 1]] with R orthonormal: [[R^T, -R^T t], [0, 1]]"""
    r = [[m[j][i] for j in range(3)] for i in range(3)]
    t = [-(r[i][0] * m[0][3] + r[i][1] * m[1][3] + r[i][2] * m[2][3]) for i in range(3)]
    return [r[0] + [t[0]], r[1] + [t[1]], r[2] + [t[2]], [0.0, 0.0, 0.0, 1.0]]


def _unit(u):
    n = math.sqrt(u[0] * u[0] + u[1] * u[1] + u[2] * u[2])
    return [u[0] / n, u[1] / n, u[2] / n]


def rotation(origin, axis, degrees):
    """the 4x4 transform that rotates by degrees (right-hand rule) and holds the line origin + t * axis still"""
    x, y, z = _unit(axis); a = math.radians(degrees); c, s = math.cos(a), math.sin(a); d = 1 - c
    r = [[c + x * x * d, x * y * d - z * s, x * z * d + y * s], [y * x * d + z * s, c + y * y * d, y * z * d - x * s], [z * x * d - y * s, z * y * d + x * s, c + z * z * d]]
    p = origin
    return [r[i] + [p[i] - (r[i][0] * p[0] + r[i][1] * p[1] + r[i][2] * p[2])] for i in range(3)] + [[0.0, 0.0, 0.0, 1.0]]


def translation(axis, mm):
    u = _unit(axis); m = ident()
    for i in range(3): m[i][3] = u[i] * mm
    return m


def stretch(p, a, b):
    """a spring drawn from p along a, turned and stretched so that it ends at p + b: scaled along a by |b| / |a|, then turned from a onto b"""
    la = math.sqrt(sum(x * x for x in a)); lb = math.sqrt(sum(x * x for x in b))
    u = [x / la for x in a]; v = [x / lb for x in b]
    k = lb / la - 1.0
    s_ = [[(1.0 if i == j else 0.0) + k * u[i] * u[j] for j in range(3)] for i in range(3)]
    w = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]]
    sn = math.sqrt(sum(x * x for x in w))
    if sn < 1e-12: r = [[1.0 if i == j else 0.0 for j in range(3)] for i in range(3)]
    else: r = [row[:3] for row in rotation([0, 0, 0], w, math.degrees(math.atan2(sn, sum(u[i] * v[i] for i in range(3)))))[:3]]
    rs = [[sum(r[i][k_] * s_[k_][j] for k_ in range(3)) for j in range(3)] for i in range(3)]
    return [rs[i] + [p[i] - (rs[i][0] * p[0] + rs[i][1] * p[1] + rs[i][2] * p[2])] for i in range(3)] + [[0.0, 0.0, 0.0, 1.0]]


def table_at(table, x):
    """linear between the table's points, held at its ends"""
    xs = [q[0] for q in table]
    if x <= xs[0]: return table[0][1]
    if x >= xs[-1]: return table[-1][1]
    i = bisect.bisect_right(xs, x) - 1
    (x0, y0), (x1, y1) = table[i], table[i + 1]
    return y0 + (y1 - y0) * (x - x0) / (x1 - x0)


def motion(joint, amount):
    """the joint's own motion, amount away from home, in the as-built frame"""
    kind = joint['type']
    if kind in ('revolute', 'continuous'): return rotation(joint['origin'], joint['axis'], amount)
    if kind == 'prismatic': return translation(joint['axis'], amount)
    return ident()


# ---------------------------------------------------------------- the model: values, poses, needs, motions
def children(joint):
    c = joint['child']
    return list(c) if isinstance(c, list) else [c]


def _order(joints):
    """the joints in the order their values can be worked out: a followed or rested-on joint before the joints that use it"""
    by = {j['id']: j for j in joints}; state, out = {}, []
    def visit(key):
        if state.get(key) == 2: return
        if state.get(key) == 1: raise ValueError('Joints follow or rest on each other in a loop (%s).' % key)
        state[key] = 1
        for dep in (j['joint'] for j in (by[key].get('follows'), by[key].get('rests')) if j):
            if dep not in by: raise ValueError('Joint %s uses an unknown joint %s.' % (key, dep))
            visit(dep)
        state[key] = 2; out.append(key)
    for key in by: visit(key)
    return out


def leaders(model):
    """the joints set directly rather than worked out from another joint (each one that moves has its own row): every joint without 'follows'"""
    return [j for j in model['joints'] if not j.get('follows')]


def values(model, given=None):
    """every joint's value: the given ones (others at home), then followers from their leaders, then rests (the higher of the set value
    and what the joint rests on)"""
    given = given or {}; by = {j['id']: j for j in model['joints']}; out = {}
    for key in _order(model['joints']):
        j = by[key]; home = j.get('home', 0); f = j.get('follows')
        if f:
            lead = out[f['joint']]
            v = table_at(f['table'], lead) if 'table' in f else home + f['ratio'] * (lead - by[f['joint']].get('home', 0))
        else:
            v = given.get(key, home)
        r = j.get('rests')
        if r: v = max(v, table_at(r['table'], out[r['joint']]))
        out[key] = v
    return out


def pose(model, given=None, vals=None):
    """{link: 4x4} for the given joint values (others at home): each child link is its parent's matrix times the joint's own motion,
    root links stay where they are drawn, and each spring is stretched between its two points"""
    joints = model['joints']; vals = values(model, given) if vals is None else vals
    owner = {}
    for j in joints:
        for c in children(j): owner[c] = j
    B = {}
    def link(name, path=()):
        if name in B: return B[name]
        if name in path: raise ValueError('The joints form a loop at link %s.' % name)
        j = owner.get(name)
        B[name] = ident() if j is None else mul(link(j['parent'], path + (name,)), motion(j, vals[j['id']] - j.get('home', 0)))
        return B[name]
    for j in joints:
        link(j['parent'])
        for c in children(j): link(c)
    for s in model.get('springs') or []:
        a, b = s['from'], s['to']
        base = link(a['link']); end = apply(mul(inverse(base), link(b['link'])), b['point']); p = a['point']
        B[s['link']] = mul(base, stretch(p, [b['point'][i] - p[i] for i in range(3)], [end[i] - p[i] for i in range(3)]))
    return B


def blocked(model, key, given=None):
    """None when the joint's row can move with these set values, else the first unmet need's hint (one plain word)"""
    given = given or {}; by = {j['id']: j for j in model['joints']}
    for need in by[key].get('needs') or []:
        other = by[need['joint']]; v = given.get(need['joint'], other.get('home', 0))
        targets = need['at'] if isinstance(need['at'], list) else [need['at']]
        if not any(abs(v - t) <= NEED_TOL for t in targets): return need.get('hint') or other.get('name') or need['joint']
    return None


def floor_lift(model, given, B, parts):
    """how far the base's floor rule lifts the posed model along its up direction: only while a joint hung from a root link is away from
    home, until the lowest point touches the floor (never pushed down); a round link counts by its rim, parts named in skip do not count.
    parts: [{body, lo, hi, small, bom}], each box in its body's frame"""
    base = model.get('base')
    if not base or not base.get('floor'): return 0.0
    vals = values(model, given); owned = {c for j in model['joints'] for c in children(j)}
    if not any(j['parent'] not in owned and abs(vals[j['id']] - j.get('home', 0)) > FLOOR_TOL for j in model['joints']): return 0.0
    up = _unit(base.get('up', [0, 1, 0])); skip = base.get('skip') or []; rnd = {r['link']: r for r in base.get('round') or []}
    height = lambda p: p[0] * up[0] + p[1] * up[1] + p[2] * up[2]; lo = math.inf
    for p in parts:
        if (p.get('small') and 'small' in skip) or p.get('bom') in skip or p['body'] not in B: continue
        M = B[p['body']]
        if p['body'] in rnd: lo = min(lo, height(apply(M, rnd[p['body']]['centre'])) - rnd[p['body']]['radius']); continue
        for i in range(8): lo = min(lo, height(apply(M, [(p['hi'] if i & 1 else p['lo'])[0], (p['hi'] if i & 2 else p['lo'])[1], (p['hi'] if i & 4 else p['lo'])[2]])))
    return -lo if lo < 0 else 0.0


def key_values(model, key):
    """a motion key's set values: its joints, or its named position's"""
    if 'position' in key: return dict(next(p for p in model.get('positions') or [] if p['id'] == key['position'])['joints'])
    return dict(key.get('joints') or {})


def at(model, motion_, t):
    """the set values of a motion (a record or its id) at time t: linear between its keys, held before the first and after the last"""
    m = motion_ if isinstance(motion_, dict) else next(x for x in model.get('motions') or [] if x['id'] == motion_)
    keys = m['keys']; times = [k['t'] for k in keys]
    if t <= times[0]: return key_values(model, keys[0])
    if t >= times[-1]: return key_values(model, keys[-1])
    i = bisect.bisect_right(times, t) - 1; f = (t - times[i]) / (times[i + 1] - times[i])
    a, b = key_values(model, keys[i]), key_values(model, keys[i + 1]); home = {j['id']: j.get('home', 0) for j in model['joints']}
    return {k: a.get(k, home[k]) + f * (b.get(k, home[k]) - a.get(k, home[k])) for k in set(a) | set(b)}


# ---------------------------------------------------------------- validation of a page document
def _number(v, what='a value'):
    if type(v) not in (int, float) or not math.isfinite(v) or abs(v) > 1e6: raise ValueError('Use finite numbers in mm, degrees or seconds for %s.' % what)
    return v


def _vector(v, what='a point'):
    if not isinstance(v, list) or len(v) != 3: raise ValueError('Supply %s as three numbers.' % what)
    return [_number(x, what) for x in v]


def _label(v, what='Give each joint a short name in plain words.'):
    if not isinstance(v, str) or not v.strip() or len(v) > 80: raise ValueError(what)
    return v.strip()


def _table(t, what):
    if not isinstance(t, list) or len(t) < 2 or any(not isinstance(q, list) or len(q) != 2 for q in t): raise ValueError('%s needs a table of at least two [x, y] points.' % what)
    for q in t: _number(q[0], what); _number(q[1], what)
    if any(b[0] <= a[0] for a, b in zip(t, t[1:])): raise ValueError('%s: the table\'s x values must increase.' % what)
    return t


def _within(j, v, what):
    lim = j.get('limits')
    if lim and not lim[0] - 1e-9 <= v <= lim[1] + 1e-9: raise ValueError('%s: %s is outside joint %s\'s limits %s.' % (what, v, j['id'], lim))


def validate_model(model):
    """refuse a page document whose joints are not a tree of known types, refer to unknown joints or links, have tables that do not
    increase, values outside their limits, or motions whose times do not increase. Returns the model."""
    if not isinstance(model, dict) or not isinstance(model.get('joints'), list) or len(model['joints']) > 256: raise ValueError('kin.joints: a list of joint records.')
    joints = model['joints']; by = {}; owner = {}
    for j in joints:
        if not isinstance(j, dict): raise ValueError('Each joint is a record (id, name, type, parent, child, ...).')
        if set(j) - PAGE_FIELDS: raise ValueError('Unknown joint field: %s.' % ', '.join(sorted(set(j) - PAGE_FIELDS)))
        key = j.get('id')
        if not isinstance(key, str) or not ID.fullmatch(key) or key in by: raise ValueError('Each joint needs a distinct id (lower-case letters, digits, - and _).')
        kind = j.get('type')
        if kind in LATER: raise ValueError('Joint %s: %s joints are not supported yet.' % (key, kind))
        if kind not in TYPES: raise ValueError('Joint %s: the type is one of %s.' % (key, ', '.join(TYPES)))
        if not j.get('follows') or 'name' in j: _label(j.get('name'), 'Joint %s needs a short name in plain words.' % key)
        for end in (j.get('parent'), j.get('child')):
            if not isinstance(end, str) or not LINK.fullmatch(end): raise ValueError('Joint %s: parent and child are link names.' % key)
        if j['parent'] == j['child']: raise ValueError('Joint %s moves its own parent.' % key)
        if j['child'] in owner: raise ValueError('Link %s is moved by two joints (%s and %s).' % (j['child'], owner[j['child']], key))
        owner[j['child']] = key
        if kind != 'fixed' or 'axis' in j:
            axis = _vector(j.get('axis'), 'joint %s\'s axis' % key)
            if abs(math.sqrt(sum(x * x for x in axis)) - 1) > 1e-6: raise ValueError('Joint %s: the axis must be a unit vector.' % key)
        if kind in ('revolute', 'continuous') or 'origin' in j: _vector(j.get('origin'), 'joint %s\'s origin' % key)
        if kind in ('revolute', 'prismatic'):
            lim = j.get('limits')
            if not isinstance(lim, list) or len(lim) != 2 or _number(lim[0]) >= _number(lim[1]): raise ValueError('Joint %s needs limits [low, high].' % key)
        elif 'limits' in j or 'reach' in j: raise ValueError('Joint %s: a %s joint has no limits.' % (key, kind))
        _within(j, _number(j.get('home', 0)), 'joint %s\'s home' % key)
        if 'reach' in j:
            r = j['reach']
            if not isinstance(r, list) or len(r) != 2 or _number(r[0]) >= _number(r[1]): raise ValueError('Joint %s: reach is [low, high].' % key)
            _within(j, r[0], 'reach'); _within(j, r[1], 'reach')
            if not r[0] <= j.get('home', 0) <= r[1]: raise ValueError('Joint %s: its reach must hold its home value.' % key)
        by[key] = j
    for j in joints:          # (references, once every joint is known)
        key = j['id']; f, r = j.get('follows'), j.get('rests')
        if f:
            if not isinstance(f, dict) or f.get('joint') not in by or f['joint'] == key or ('ratio' in f) == ('table' in f) or set(f) - {'joint', 'ratio', 'table'}:
                raise ValueError('Joint %s: follows is {joint, ratio} or {joint, table}.' % key)
            _number(f['ratio']) if 'ratio' in f else _table(f['table'], 'joint %s follows' % key)
            if j.get('needs') or 'reach' in j: raise ValueError('Joint %s follows another: it has no row, so no needs or reach.' % key)
        if r:
            if not isinstance(r, dict) or set(r) != {'joint', 'table'} or r['joint'] not in by or r['joint'] == key: raise ValueError('Joint %s: rests is {joint, table}.' % key)
            _table(r['table'], 'joint %s rests' % key)
            if f: raise ValueError('Joint %s follows another: it cannot also rest.' % key)
        needs = j.get('needs')
        if needs is not None:
            if not isinstance(needs, list): raise ValueError('Joint %s: needs is a list of {joint, at, hint}.' % key)
            for n in needs:
                if not isinstance(n, dict) or set(n) - {'joint', 'at', 'hint'} or n.get('joint') not in by or n['joint'] == key: raise ValueError('Joint %s: each need names another joint.' % key)
                if by[n['joint']].get('follows'): raise ValueError('Joint %s needs %s, which follows another joint: name its leader.' % (key, n['joint']))
                ats = n.get('at') if isinstance(n.get('at'), list) else [n.get('at')]
                if not ats: raise ValueError('Joint %s: a need is at a value or a list of values.' % key)
                for v in ats: _within(by[n['joint']], _number(v), 'joint %s\'s need' % key)
                if 'hint' in n: _label(n['hint'], 'Joint %s: a need\'s hint is a short plain word.' % key)
    _order(joints)
    roots = {j['parent'] for j in joints} - set(owner)
    for name in owner:          # (every link reaches a root link: the joints form a tree)
        seen = set(); x = name
        while x in owner:
            if x in seen: raise ValueError('The joints form a loop at link %s.' % name)
            seen.add(x); x = by[owner[x]]['parent']
    links = set(owner) | roots
    for s in model.get('springs') or []:
        if not isinstance(s, dict) or set(s) != {'link', 'from', 'to'} or not isinstance(s['link'], str) or not LINK.fullmatch(s['link']): raise ValueError('A spring is {link, from: {link, point}, to: {link, point}}.')
        if s['link'] in links: raise ValueError('Spring %s: its link is moved by a joint already.' % s['link'])
        for end in (s['from'], s['to']):
            if not isinstance(end, dict) or set(end) != {'link', 'point'} or end['link'] not in links: raise ValueError('Spring %s: each end is {link, point} on a link of the joints.' % s['link'])
            _vector(end['point'], 'spring %s\'s end' % s['link'])
        links = links | {s['link']}
    base = model.get('base')
    if base is not None:
        if not isinstance(base, dict) or set(base) - {'floor', 'up', 'round', 'skip'} or not isinstance(base.get('floor'), bool): raise ValueError('base is {floor, up, round, skip}.')
        if 'up' in base: _vector(base['up'], 'base up')
        for r in base.get('round') or []:
            if not isinstance(r, dict) or set(r) != {'link', 'centre', 'radius'} or r['link'] not in links or _number(r['radius']) <= 0: raise ValueError('base.round: {link, centre, radius} on a link of the joints.')
            _vector(r['centre'], 'base.round centre')
    def check_values(vals, what):
        if not isinstance(vals, dict): raise ValueError('%s: joints is {joint id: value}.' % what)
        for k, v in vals.items():
            if k not in by or by[k].get('follows'): raise ValueError('%s names %s, which is not a joint with a row.' % (what, k))
            _within(by[k], _number(v), what)
    names = set()
    for p in model.get('positions') or []:
        if not isinstance(p, dict) or set(p) != {'id', 'name', 'joints'} or not isinstance(p['id'], str) or not ID.fullmatch(p['id']) or p['id'] in names: raise ValueError('Each position is {id, name, joints} with a distinct id.')
        _label(p['name'], 'Position %s needs a short name.' % p['id']); check_values(p['joints'], 'position ' + p['id']); names.add(p['id'])
    seen = set()
    for m in model.get('motions') or []:
        if not isinstance(m, dict) or set(m) != {'id', 'name', 'keys'} or not isinstance(m['id'], str) or not ID.fullmatch(m['id']) or m['id'] in seen: raise ValueError('Each motion is {id, name, keys} with a distinct id.')
        _label(m['name'], 'Motion %s needs a short name.' % m['id']); seen.add(m['id'])
        keys = m['keys']
        if not isinstance(keys, list) or len(keys) < 2: raise ValueError('Motion %s needs at least two keys.' % m['id'])
        for i, k in enumerate(keys):
            if not isinstance(k, dict) or set(k) - {'t', 'joints', 'position'} or ('joints' in k) == ('position' in k): raise ValueError('Motion %s: a key is {t, joints} or {t, position}.' % m['id'])
            _number(k.get('t'), 'motion %s\'s time' % m['id'])
            if 'position' in k and k['position'] not in names: raise ValueError('Motion %s names an unknown position %s.' % (m['id'], k['position']))
            if 'joints' in k: check_values(k['joints'], 'motion %s' % m['id'])
        if keys[0]['t'] != 0 or any(b['t'] <= a['t'] for a, b in zip(keys, keys[1:])): raise ValueError('Motion %s: times start at 0 and increase.' % m['id'])
    return model


# ---------------------------------------------------------------- projects: joints in the feature document
def _placement_parent(parts, key):
    return ((parts.get(key) or {}).get('placement') or {}).get('parent')


def moved_by(parts, key, roots):
    """does the station model move this component with a joint of these roots: is it one of them or placed (at any depth) on one"""
    seen = set()
    while key and key not in roots:
        if key in seen: raise ValueError('Cyclic placement in adjustable project.')
        seen.add(key); key = _placement_parent(parts, key)
    return bool(key)


def hung_from(parts, roots):
    """the component a joint of these roots hangs from: the first root's placement parent, or further up when that one moves with the
    joint itself; '' for the assembly's own frame"""
    key = _placement_parent(parts, roots[0]) if roots else None; seen = set()
    while key and key not in seen and moved_by(parts, key, roots):
        seen.add(key); key = _placement_parent(parts, key)
    return key if key and key in parts else ''


def from_adjustment(axis, parts):
    """the joint record of an earlier station axis (label, slide or pivot, pivot, roots, reference), numbers kept exactly as stored"""
    rec = dict(id=axis['id'], name=axis['label'], type='prismatic' if axis['kind'] == 'slide' else 'revolute', parent=hung_from(parts, axis['roots']),
               child=list(axis['roots']), axis=list(axis['axis']), home=axis['reference'], stations=list(axis['stations']),
               limits=[axis['stations'][0], axis['stations'][-1]])
    if 'pivot' in axis: rec['origin'] = list(axis['pivot'])
    return rec


def station(rec):
    """the station record the server's checks read (the earlier 'adjustments' form), numbers kept exactly as stored"""
    out = dict(id=rec['id'], label=rec['name'], kind='slide' if rec['type'] == 'prismatic' else 'pivot', axis=rec['axis'], roots=rec['child'],
               stations=rec['stations'], reference=rec['home'])
    if rec['type'] == 'revolute': out['pivot'] = rec['origin']
    return out


def axes(doc):
    """the station records of a revision for every server reader: from its joints whenever the field exists (even when empty: an empty
    save retires them all), else its earlier adjustments as stored"""
    doc = doc or {}
    if 'joints' in doc: return [station(r) for r in doc['joints']]
    return doc.get('adjustments', [])


def of(doc):
    """the joint records of a revision for the page and the agent: its joints, or its earlier adjustments read as joints"""
    doc = doc or {}
    if 'joints' in doc: return [dict(r) for r in doc['joints']]
    return [from_adjustment(a, doc.get('parts') or {}) for a in doc.get('adjustments', [])]


def positions_of(doc):
    """the named positions saved with the joints"""
    return [dict(p, joints=dict(p['joints'])) for p in (doc or {}).get('positions', [])]


def _positions(raw, records, strict):
    by = {r['id']: r for r in records}; out = []; seen = set()
    if not isinstance(raw, list): raise ValueError('positions: a list of {id, name, joints}.')
    for p in raw:
        problem = None
        if not isinstance(p, dict) or set(p) - {'id', 'name', 'joints'} or not isinstance(p.get('joints'), dict):
            problem = 'Each position is {id, name, joints: {joint id: station value}}.'
        elif not isinstance(p.get('id'), str) or not ID.fullmatch(p['id']) or p['id'] in seen:
            problem = 'Each position needs a distinct id: lower-case letters, digits, - and _, starting with a letter.'
        elif not isinstance(p.get('name'), str) or not p['name'].strip() or len(p['name']) > 80:
            problem = 'Give each position a short name in plain words.'
        elif any(k not in by or type(v) not in (int, float) or v not in by[k]['stations'] for k, v in p['joints'].items()):
            problem = 'Position %s: each joint it names must be at one of that joint\'s stations.' % p['id']
        if problem:
            if strict: raise ValueError(problem)
            continue          # (an earlier position that no longer fits the new stations is dropped)
        out.append(dict(id=p['id'], name=p['name'].strip(), joints=dict(p['joints']))); seen.add(p['id'])
    if len(out) > MAX_POSITIONS: raise ValueError('Save at most %d named positions.' % MAX_POSITIONS)
    return out


def validate_document(raw, parts, positions=None, previous=()):
    """-> (joint records, named positions) for a project revision, checked against its components. A project joint slides or turns
    through its stations; parents come before the joints they carry, so the server's station poses (composed in list order) are the
    joints' poses. positions=None keeps the earlier named positions (previous) that still fit the new stations."""
    if not isinstance(raw, list) or len(raw) > MAX_JOINTS: raise ValueError('Supply at most six joints, as a list.')
    records = []; seen = set()
    for j in raw:
        if not isinstance(j, dict): raise ValueError('Each joint is a record: id, name, type, parent, child, axis, origin (turning joints), home and stations.')
        extra = set(j) - PROJECT_FIELDS
        if extra & {'needs', 'follows', 'rests', 'reach'}:
            raise ValueError('Project joints do not take %s yet: save each joint with its own stations.' % ', '.join(sorted(extra & {'needs', 'follows', 'rests', 'reach'})))
        if extra: raise ValueError('Unknown joint field: %s.' % ', '.join(sorted(extra)))
        key = j.get('id'); kind = j.get('type')
        if not isinstance(key, str) or not ID.fullmatch(key) or key in seen:
            raise ValueError('Each joint needs a distinct id: lower-case letters, digits, - and _, starting with a letter.')
        if kind in ('fixed', 'continuous') + LATER:
            raise ValueError('A project joint slides (prismatic) or turns (revolute) through its stations; %s joints are not taken yet.' % kind)
        if kind not in ('prismatic', 'revolute'): raise ValueError('Each joint needs a type: prismatic (slides, mm) or revolute (turns, degrees).')
        name = _label(j.get('name'))
        child = j.get('child')
        if not isinstance(child, list) or not child or any(not isinstance(k, str) or k not in parts or not parts[k].get('tip') for k in child) or len(set(child)) != len(child):
            raise ValueError('Supply distinct moving root component IDs with native geometry.')
        axis = _vector(j.get('axis'), 'the joint axis')
        if abs(math.hypot(*axis) - 1) > 1e-6: raise ValueError('The joint axis must be a unit vector in the assembled frame.')
        if kind == 'prismatic' and 'origin' in j: raise ValueError('A prismatic joint has no origin.')
        stations = j.get('stations')
        if not isinstance(stations, list) or not 2 <= len(stations) <= 32: raise ValueError('Specify between two and 32 ordered station values per joint.')
        stations = [_number(v, 'stations') for v in stations]; home = _number(j.get('home', 0), 'home')
        if home not in stations or any(v >= w for v, w in zip(stations, stations[1:])): raise ValueError('Station values must increase and include the home value.')
        limits = j.get('limits', [stations[0], stations[-1]])
        if not isinstance(limits, list) or len(limits) != 2 or _number(limits[0], 'limits') > stations[0] or _number(limits[1], 'limits') < stations[-1]:
            raise ValueError('limits are [low, high] around every station.')
        parent = j['parent'] if 'parent' in j else hung_from(parts, child)
        if not isinstance(parent, str) or (parent and parent not in parts): raise ValueError('parent is an existing component, or "" for the assembly frame.')
        if parent and moved_by(parts, parent, child): raise ValueError('Joint %s moves its own parent %s: hang it from a component it does not move.' % (name, parent))
        rec = dict(id=key, name=name, type=kind, parent=parent, child=child[:], axis=axis, home=home, stations=stations, limits=list(limits))
        if kind == 'revolute': rec['origin'] = _vector(j.get('origin'), 'the joint origin')
        records.append(rec); seen.add(key)
    for i, rec in enumerate(records):          # (a joint's roots ride on exactly the joints that move its parent, listed before it)
        for k, other in enumerate(records):
            if other is rec: continue
            carries = bool(rec['parent']) and moved_by(parts, rec['parent'], other['child'])
            riding = [r for r in rec['child'] if moved_by(parts, r, other['child'])]
            if carries and k > i: raise ValueError('List joint %s before %s: it moves %s, which carries %s.' % (other['name'], rec['name'], rec['parent'], rec['name']))
            if carries and len(riding) < len(rec['child']):
                loose = [r for r in rec['child'] if r not in riding]
                raise ValueError('%s must be placed on %s (or under it) to move with joint %s.' % (', '.join(loose), rec['parent'], other['name']))
            if riding and not carries:
                raise ValueError('Joint %s hangs from %s, but %s moves with joint %s: hang it from a component that joint moves.' % (
                    rec['name'], rec['parent'] or 'the assembly frame', ', '.join(riding), other['name']))
    if math.prod(len(r['stations']) for r in records) > MAX_COMBINATIONS: raise ValueError('At most 256 combined operating positions can be saved per revision.')
    named = _positions(positions, records, True) if positions is not None else _positions(list(previous or []), records, False)
    return records, named
