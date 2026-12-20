"""The bends of a bent sheet, measured on its solid (the STEP a drawing carries): what the definition of done reads before it takes a bent
part's STEP as its fabrication file. Geometry only, in the CAD Python."""
import math


def bends(shape):
    """two cylindrical faces about one axis, the inside and the outside of the sheet, each less than a whole turn, both turning through
    the same angle and covering the same stretch of the axis; a hole, a boss, the steps of a counterbore or a lone fillet is none.
    [{insideMm, outsideMm, angleDeg}], one a bend"""
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.gp import gp_Lin
    arcs = []
    for face in shape.Faces():
        if face.geomType() != 'CYLINDER':
            continue
        u0, u1, v0, v1 = face._uvBounds()
        if u1 - u0 < 2 * math.pi - 1e-6:          # (a whole turn is a hole or a boss)
            cylinder = BRepAdaptor_Surface(face.wrapped).Cylinder()
            arcs.append((cylinder.Radius(), u1 - u0, cylinder.Axis(), v0, v1))
    found, axes = [], []
    for r, turn, axis, v0, v1 in arcs:
        for R, other_turn, other, w0, w1 in arcs:
            if R - r < 1e-6 or abs(turn - other_turn) > 1e-6 or not axis.IsParallel(other, 1e-9) or gp_Lin(axis).Distance(other.Location()) > 1e-6:
                continue
            shift = other.Location().XYZ().Subtracted(axis.Location().XYZ()).Dot(axis.Direction().XYZ())
            sign = axis.Direction().Dot(other.Direction())
            near, far = sorted((shift + sign * w0, shift + sign * w1))
            if min(max(v0, v1), far) - max(min(v0, v1), near) <= 1e-6:
                continue          # (one after the other along the axis)
            if not any(abs(b['insideMm'] - r) < 1e-4 and abs(b['outsideMm'] - R) < 1e-4 and a.IsParallel(axis, 1e-9) and gp_Lin(a).Distance(axis.Location()) < 1e-6
                       for b, a in zip(found, axes)):          # (a bend split into several faces is still one bend)
                found.append(dict(insideMm=round(r, 4), outsideMm=round(R, 4), angleDeg=round(math.degrees(turn), 2)))
                axes.append(axis)
    return found
