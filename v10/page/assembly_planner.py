"""Plan bench assemblies by checking receiver availability, retention and reversible access."""
from collections import deque


def preferred_order(base, items, parents, joints, prerequisites, captures):
    """Plan a forward order that closes temporary supports before opening another one.

    Bench-loaded parts move with their carrier. At the carrier's own bench they
    are separate operations. This is a preference; geometry still decides.
    """
    carrier = {}
    for key in items:
        head = key
        while head != base and parents[head] != base and joints[head].get('retention') == 'preload':
            head = parents[head]
        carrier[key] = head
    packets = {}
    for key, head in carrier.items():
        packets.setdefault(head, set()).add(key)

    needs = {head: set() for head in packets}
    closures = {head: set() for head in packets}
    for key, head in carrier.items():
        needs[head].update(carrier[p] for p in prerequisites[key] if p in carrier and carrier[p] != head)
        closures[head].update(carrier[p] for p in captures[key] if p in carrier and carrier[p] != head)

    # Fit the receiving structures before filling them with separate finished items.
    # An outstanding retainer or a blocked approach still takes precedence.
    receivers = {k for k in set().union(*needs.values()) if not closures[k]}
    ordered = [base]
    installed = {base}
    remaining = set(packets) - installed
    while remaining:
        # Distances to outstanding retainers, including pieces needed to fit one.
        goals = set().union(*(closures[k] for k in installed)) & remaining
        distance = dict.fromkeys(goals, 0)
        queue = deque(goals)
        while queue:
            k = queue.popleft()
            for dep in needs[k] & remaining:
                if dep not in distance:
                    distance[dep] = distance[k] + 1
                    queue.append(dep)
        ready = [k for k in remaining if needs[k] <= installed]
        if not ready:
            break
        chosen = min(ready, key=lambda k: (distance.get(k, len(items)+1), len(packets[k]), k not in receivers, k))
        ordered.append(chosen)
        installed.add(chosen)
        remaining.remove(chosen)
    rank = {key: n for n, head in enumerate(ordered) for key in packets[head]}
    return rank


def stations(root, members, parents, joints, inspect, *, mates=None):
    """Choose feasible unit withdrawals, then reverse them into build instructions."""
    members = set(members)
    children = {key: [] for key in members}
    prerequisites = {key: set() for key in members}
    captures = {key: set() for key in members}
    temporary = {}
    counterheld = {key: set() for key in members}
    for key in sorted(members):
        parent = parents[key]
        if parent in members:
            children[parent].append(key)
            prerequisites[key].add(parent)
        contacts = mates.get(key, []) if mates is not None else [joints[key]]
        retainers = {m['retainedBy'] for m in contacts if m.get('retainedBy') in members}
        if retainers and any(m.get('retention') == 'held' for m in contacts):
            temporary[key] = retainers
        for target in retainers - {parent}:
            prerequisites[target].add(key)
            captures[key].add(target)
        for contact in contacts:
            counterhold=contact.get('counterhold',{}).get('part')
            if counterhold in members:prerequisites[key].add(counterhold);counterheld[key].add(counterhold)
            receiver = contact.get('part')
            if receiver in members and receiver not in retainers:
                prerequisites[key].add(receiver)
            # A fixed fastener mating to a held piece makes a useful next action,
            # even if no explicit retainer was declared. Never infer a fit proof.
            if (receiver in members and contact.get('retention') == 'fixed' and
                    joints[receiver].get('retention') == 'held' and not joints[receiver].get('retainedBy')):
                captures[receiver].add(key)

    dependents = {key: set() for key in members}
    for owner, requirements in prerequisites.items():
        for requirement in requirements:
            dependents[requirement].add(owner)

    def branch(key, remaining):
        unit = [key]
        for part in unit:
            unit.extend(child for child in children[part] if child in remaining)
        return unit

    def solve(base, items):
        remaining = set(items)
        rank = preferred_order(base, remaining, parents, joints, prerequisites, captures)
        reverse = []
        while len(remaining) > 1:
            candidates = [branch(k, remaining) for k in remaining - {base}]
            # Prefer removing a scheduled placement to inventing a new bench
            # assembly. Preloaded washers/journals are already one placement.
            candidates.sort(key=lambda unit: (
                sum(joints[k].get('retention') != 'preload' for k in unit[1:]),
                -rank.get(unit[0], -1), len(unit), unit[0]))
            best = None
            clear = None
            ordering_hold = None
            for unit in candidates:
                key = unit[0]
                fixed = remaining - set(unit)
                if joints[key].get('retention') == 'preload' and parents[key] != base:
                    continue
                waiting = next(((p, d) for d in unit for p in sorted(dependents[d] & fixed)), None)
                if waiting:
                    if ordering_hold is None:
                        p, d = waiting
                        ordering_hold = (unit, dict(mode='alignment', accessHold=(
                            f'Review the assembly order. {d} must be in place before {p}.')))
                    continue
                check = inspect(key, unit, fixed)
                loose = [c for c in unit[1:] if joints[c].get('retention', 'review') in ('held', 'review')
                         and joints[c].get('retainedBy') not in unit and not joints[c].get('support')]
                if loose:
                    check = dict(check, accessHold='Support this unit before transferring it. Loose components: '+', '.join(loose)+'.')
                # (9 Dec) a unit is built on the bench only when its own fastening can be done there: a member tightened against
                # a counterhold outside it (the kart's wheel nut against the clamp nut on the axle) is fitted in place. A member
                # that merely seats on the receiving structure is the unit's interface (a camera plate into its T-slot) and stays.
                outside = sorted({p for d in unit[1:] for p in counterheld[d]} - set(unit))
                if outside:
                    check = dict(check, accessHold='Fit these parts in place, not as a bench unit: '+', '.join(
                        d for d in unit[1:] if counterheld[d] - set(unit))+' are tightened against '+', '.join(outside)+'.')
                candidate = (unit, check)
                if not check.get('obstruction') and not check.get('accessHold'):
                    best = candidate
                    break
                # Geometry decides the order: a clear path with an open note (support, retention) beats an obstructed path.
                # (8 Dec: every washer carried a 'how is it supported' note, so no candidate was clean and the guide fell back
                # to name order: the thrust washer went on after the wheel that blocks it.)
                if clear is None and not check.get('obstruction'):
                    clear = candidate
                if best is None:
                    best = candidate
            if clear is not None and best is not None and best[1].get('obstruction'):
                best = clear
            if best is None:
                best = ordering_hold
            if best is None:
                best = (candidates[0], dict(mode='alignment', accessHold='Review the declared preload and retaining order before assembly.'))
            unit, check = best
            reverse.append((unit, check))
            remaining.difference_update(unit)
        panels = []
        before = []
        installed = {base}
        last_supports = []
        for unit, check in reversed(reverse):
            required = set().union(*(prerequisites[key] for key in unit)) & set(items)
            absent = sorted(required - installed - set(unit))
            if absent:
                reason = 'Fit the required receivers or retained parts first: '+', '.join(absent)+'. Review the declared assembly order.'
                check = dict(check, accessHold=reason)
            if len(unit) > 1:
                sub = solve(unit[0], unit)
                before.extend(sub)
                if any(op.get('obstruction') or op.get('accessHold') for _, steps in sub for _, op in steps):
                    check = dict(check, accessHold='Resolve the held bench steps before transferring this unit.')
            installed.update(unit)
            supports = sorted(k for k in installed - {base} if k in temporary and temporary[k] - installed)
            if len(supports) > 1:
                check = dict(check, context=list(dict.fromkeys([*check.get('context', [parents[unit[0]]]),
                             *(k for k in supports if k not in unit)])))
                if supports != last_supports:
                    check['supportGroup'] = supports
            last_supports = supports
            panels.append((unit, check))
        return before + [(base, panels)]

    return solve(root, members)
