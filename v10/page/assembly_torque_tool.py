"""Access, counterhold and return stroke for a torque wrench whose socket comes in from the side onto a nut that no straight tool reaches (the strut
pivots' M12 nuts between the rear rails). (10 Dec, final fix round; order review fasteners:F4, assembly-guide:F8) the wrench, its socket and the
counterhold are the tools the tools list buys (model/sourcing8.TOOLS, their 'envelope'), so the guide names a tool whose access was checked: until
10 Dec the check modelled a HAZET 5122-3CT with a 1/2" 900-19 socket while the list bought a Proxxon MicroClick MC 100 and a 3/8" Wera socket, and the
guide asked for 'a second 19 mm socket' the list did not have.

Every solid here is an envelope at least as large as the tool: the socket is a cylinder of its maker's largest diameter over its whole length; the
wrench's ratchet head a Ø50 x 24 cylinder (Proxxon publishes no head size; a 3/8" 100 N·m ratchet head is about Ø35 x 20); its shaft a 32 mm wide
bar to the wrench's full length; the hand round its grip a 70 mm wide bar over its last 150 mm."""
import math
import cadquery as cq
import numpy as np


def tool_specs():
    """the wrench, its socket for each size and the counterhold spanner, from the tools list (sourcing8.TOOLS 'envelope'), as {'wrench', 'sockets', 'hold'}"""
    import sourcing8
    out = dict(sockets={})
    for t in sourcing8.TOOLS:
        e = t.get('envelope') or {}
        if e.get('kind') == 'ratchet wrench' and e.get('lateral'):
            out['wrench'] = dict(e, name=t['mpn'], torque=t['torque'], url=t.get('url'))
        elif e.get('kind') == 'socket':
            out['sockets'][float(e['af'])] = dict(e, name=t['mpn'], url=t.get('url'))
        elif e.get('kind') == 'combination spanners':
            out['hold'] = dict(e, name=t['mpn'], url=t.get('url'))
    return out


def wrench_envelope(face, axis, side, engagement, wrench, socket, lift=0, axial_travel=0, lateral_travel=0, swing=0):
    # The handle points up through the open frame and rotates about the fastener axis.
    up = side
    front = cq.Vector(*(face + axis * lift))
    direction = cq.Vector(*axis)
    plane = cq.Plane(front, cq.Vector(*up), direction)

    def capsule(radius, lower, upper):
        height = upper - lower + axial_travel
        base = front + direction * lower
        original = cq.Solid.makeCylinder(radius, height, base, direction)
        if lateral_travel == 0:
            return original
        shifted = original.translate(cq.Vector(*(up * lateral_travel)))
        bridge = (cq.Workplane(plane).workplane(offset=lower).center(lateral_travel / 2, 0)
                  .rect(lateral_travel, 2 * radius).extrude(height).val())
        return original.fuse(bridge, shifted).clean()

    def bar(start, end, halfwidth, lower, upper):
        # Enclose the corner motion through the full ratchet stroke, including grip space.
        first = halfwidth + max(abs(start), 0) * math.tan(math.radians(swing / 2))
        last = halfwidth + (end + 4) * math.tan(math.radians(swing / 2))
        points = ((start - 4, -first), (end + 4 + lateral_travel, -last),
                  (end + 4 + lateral_travel, last), (start - 4, first))
        return (cq.Workplane(plane).workplane(offset=lower).polyline(points).close()
                .extrude(upper - lower + axial_travel).val())

    socket_low = -engagement
    socket_high = socket_low + socket['length']
    head_high = socket_high + wrench['head_h']
    length = wrench['length']
    return cq.Compound.makeCompound([
        capsule(socket['d'] / 2, socket_low, socket_high), capsule(wrench['head_d'] / 2, socket_high, head_high),
        bar(-8, length + 3, wrench['shaft_w'] / 2, socket_high - 1, head_high + 1),
        bar(length - wrench['grip'], length + 13, wrench['hand_w'] / 2, socket_high - 27, head_high + 27),
    ])


def lateral_torque_socket(space, installed, nut_id, bolt_id, nut_pose, bolt_pose, engagement, bolt_height, torque, af=19):
    """Check the listed wrench and socket on the nut and the listed counterhold on the bolt head, in the installed geometry. Return a path only for the
    wrench's working range."""
    spec = tool_specs()
    wrench, socket, hold = spec.get('wrench'), spec['sockets'].get(float(af)), spec.get('hold')
    if not wrench or not socket or not wrench['torque'][0] <= torque <= wrench['torque'][1]:
        return None
    nut_face, axis = (np.asarray(v, dtype=float) for v in nut_pose)
    bolt_face, opposite = (np.asarray(v, dtype=float) for v in bolt_pose)
    if np.dot(axis, opposite) > -.99999 or np.linalg.norm(np.cross(nut_face - bolt_face, axis)) > .05:
        return None
    if np.dot(bolt_face - nut_face, axis) >= -engagement - bolt_height - 1:
        return None
    tip = max(np.dot(np.array(v.toTuple()) - nut_face, axis) for v in space.shapes[bolt_id].Vertices())
    # the socket's usable depth (its maker's hex depth; a deep socket takes the bolt's tip inside), less 0.3 mm at its bottom
    if engagement + max(0, tip) > socket['depth'] - .3:
        return None
    keys = set(installed) | {nut_id, bolt_id}

    def sideways(normal):
        side = np.array((0., 1., 0.))
        side -= np.dot(side, normal) * normal
        if np.linalg.norm(side) < .1:
            side = np.array((1., 0., 0.))
            side -= np.dot(side, normal) * normal
        return side / np.linalg.norm(side)

    def clear(face, normal, grip, seated_id, mate_id, swing):
        side = sideways(normal)
        # Start beyond the last seated part, allowing for the swept socket and hand.
        travel = 55.
        for key in keys:
            bounds = space.bounds[key]
            far = [getattr(bounds, c + ('max' if a >= 0 else 'min')) for c, a in zip('xyz', side)]
            travel = max(travel, float(np.dot(np.asarray(far) - face, side)) + 40.)
        grip = grip - .05
        lift = grip + max(0., tip if seated_id == nut_id else 0.) + 2.
        if space.collisions(wrench_envelope(face, normal, side, grip, wrench, socket, lift=lift, lateral_travel=travel), keys):
            return None
        # The target hex and the coaxial screw fit inside the socket.
        obstacles = keys - {seated_id, mate_id}
        if space.collisions(wrench_envelope(face, normal, side, grip, wrench, socket, axial_travel=lift), obstacles):
            return None
        if space.collisions(wrench_envelope(face, normal, side, grip, wrench, socket, swing=swing), obstacles):
            return None
        return dict(side=side.round(6).tolist(), liftMm=round(lift, 2), entryMm=round(travel, 2),
                    toolPath=[(face + side * min(travel, 55.) + lift * normal).round(3).tolist(),
                              (face + lift * normal).round(3).tolist(), face.round(3).tolist()])

    driving = clear(nut_face, axis, engagement, nut_id, bolt_id, wrench['swing'])
    if driving is None:
        return None
    # the bolt's head is held by the listed combination spanner's ring end, put straight onto it from outside (it only holds: no swing), its handle
    # resting on the board or held by hand: the ring and its full-length handle swept round the head to find a free direction
    holding = None
    if hold:
        holding = space.indexed_tool(installed=keys - {bolt_id, nut_id}, face=bolt_face, axis=opposite, af=af, external=True, engagement=bolt_height,
                                     reach=hold['length'], turn=0)
        if holding:
            holding.update(tool='combination spanner', model=hold['name'], hexMm=af)
    if holding is None:
        return None
    return dict(tool='torque wrench', model='%s + %s' % (wrench['name'], socket['name']), hexMm=af, swing=wrench['swing'],
                toolLength=wrench['length'], headDiameter=wrench['head_d'], toolWidth=wrench['shaft_w'], torqueNm=torque,
                socketLengthMm=socket['length'], socketDiameterMm=socket['d'],
                counterholdId=bolt_id, counterhold=holding, counterholdTool='the %g mm combination spanner\'s ring end (%s)' % (af, hold['name']),
                tipProjectionMm=round(float(tip), 3), socketSource=socket.get('url'), source=wrench.get('url'), **driving)
