"""The board's assembly recipe finds every fastener from the model's joint data, never from its id.

9 Dec: the V9 release renamed the deck hardware (bhcs_M5x20_k -> bhcsf_M4x20_k, washer_M5_N / nyloc_M5_N shifted by 20) and the
hand-written recipe, which named those ids, broke. Two checks: (1) no fastener id appears in the recipe or in the guide compiler's
notes; (2) Guide.fasteners / Guide.stack resolve screws, washers and nuts by the parts they join, so renaming every fastener of a
synthetic joint leaves the result unchanged."""
from pathlib import Path
import re
import sys

PAGE = Path(__file__).resolve().parents[1] / "page"
sys.path.insert(0, str(PAGE))
from assembly_ops import Guide  # noqa: E402

FASTENER_ID = re.compile(r"['\"]\s*(?:[^'\"]*\s)?(?:shcs|bhcsf?|fhcs|lhcs|hbolt|hnut|fnut|nyloc|washerL?|tnut|rivnut)_M\d")
for name in ("assembly8.py", "assembly_fits.py"):
    text = (PAGE / name).read_text()
    hits = [line.strip()[:120] for line in text.splitlines() if FASTENER_ID.search(line) and not line.strip().startswith("#")]
    assert not hits, name + " names fastener ids:\n" + "\n".join(hits)


def part(pid, proto, allow, origin, axis):
    """A mesh record as the export writes it: id, proto, allow and the 3x4 transform (row-major, column 2 = the fastener axis)."""
    x = [1, 0, 0] if abs(axis[0]) < .9 else [0, 1, 0]
    m = [x[0], 0, axis[0], origin[0], x[1], 1 if x[0] else 0, axis[1], origin[1], x[2], 0, axis[2], origin[2]]
    return dict(id=pid, proto=proto, allow=allow, mesh=1, cg=list(origin), m=m, body="rear")


def joint(ids):
    """A deck bracket: a screw through the deck and bracket, a washer and a locknut under it; a side screw through bracket and rail."""
    deck_screw, washer, nut, side_screw, side_washer, side_nut = ids
    up, down = (0, 0, 1), (0, 0, -1)
    return [
        part("deck_f", "", [], (0, 0, 10), up), part("clip_1", "", [], (0, 0, 0), up), part("rail_fl", "", [], (10, 0, 0), up),
        part(deck_screw, "fhcs_M4x25", ["deck_f", "clip_1"], (0, 0, 12), up),
        part(washer, "washer_M4", ["clipr_1", deck_screw], (0, 0, -4), down),
        part(nut, "nyloc_M4", [deck_screw, washer], (0, 0, -6), down),
        part(side_screw, "bhcsf_M4x20", ["clip_1", "rail_fl"], (5, 0, 0), (1, 0, 0)),
        part(side_washer, "washer_M4", [side_screw, "clip_1", "rail_fl"], (14, 0, 0), (-1, 0, 0)),
        part(side_nut, "nyloc_M4", [side_screw, side_washer], (16, 0, 0), (-1, 0, 0)),
    ]


def resolve(parts):
    g = Guide(parts, dict(kit="mine", rear="frame"), None)
    deck = g.fasteners("deck_f deck_r", "clip_1")
    side = g.fasteners("clip_1", "rail_*")
    return [deck, g.stack(deck[0]), side, g.stack(side[0])]


original = resolve(joint(["fhcs_M4x25_1", "washer_M4_1", "nyloc_M4_1", "bhcsf_M4x20_1", "washer_M4_21", "nyloc_M4_21"]))
renamed = resolve(joint(["screw_a", "ring_b", "nut_c", "screw_d", "ring_e", "nut_f"]))
names = dict(zip(["fhcs_M4x25_1", "washer_M4_1", "nyloc_M4_1", "bhcsf_M4x20_1", "washer_M4_21", "nyloc_M4_21"],
                 ["screw_a", "ring_b", "nut_c", "screw_d", "ring_e", "nut_f"]))


def rename(value):
    if isinstance(value, list):
        return [rename(v) for v in value]
    if isinstance(value, dict):
        return {k: rename(v) for k, v in value.items()}
    return names.get(value, value)


assert original[0] == ["fhcs_M4x25_1"] and original[2] == ["bhcsf_M4x20_1"], original
assert original[1] == dict(head=[], far=["washer_M4_1"], nuts=["nyloc_M4_1"]), original[1]
assert original[3] == dict(head=[], far=["washer_M4_21"], nuts=["nyloc_M4_21"]), original[3]
assert renamed == rename(original), (renamed, original)
# A joint made another way (bonded, slipped on, captured later) has no fastener: an empty answer, never an error.
g = Guide(joint(["s1", "w1", "n1", "s2", "w2", "n2"]), dict(kit="mine", rear="frame"), None)
assert g.fasteners("deck_f", "rail_fl") == [], "no screw joins the deck to the rail directly"

# Every screw kind gets its thread core against its own nut (a flanged button head's nut was flagged as a 9 mm³ overlap).
import assembly_ops  # noqa: E402
for path in (PAGE / "assembly_clearance.py", PAGE / "assembly_ops.py"):
    for pattern in re.findall(r"fullmatch\(r'(\(\?:[^)]*\))_M", path.read_text()):
        assert all(re.fullmatch(pattern, kind) for kind in assembly_ops.SCREWS), (path.name, pattern, assembly_ops.SCREWS)

# A stroke that only rubs within the cut tolerance passes; a real collision does not (9 Dec: flange nuts on pocket fillets).
import cadquery as cq  # noqa: E402
from assembly_fits import tolerance_path  # noqa: E402
wall = cq.Workplane().box(40, 10, 10).val()
nut = cq.Workplane().box(8, 8, 8).val()
rubbing = nut.translate((0, 8.97, 0))          # 0.03 mm into the wall's face, all along a 20 mm slide
deep = nut.translate((0, 8.0, 0))              # 1 mm into it
assert tolerance_path(rubbing, wall, (20, 0, 0)), "a 0.03 mm rub along the slide is within tolerance"
assert not tolerance_path(deep, wall, (20, 0, 0)), "a 1 mm overlap along the slide is a collision"
# Faces the prism sweep cannot take (a cone): the obstacle shrunk by the tolerance, then a continuous distance proof.
cone = cq.Solid.makeCone(4, 3, 8, cq.Vector(0, 8.97, -4))             # its base rim 0.03 mm into the wall (y 4.97)
assert tolerance_path(cone, wall, (20, 0, 0)), "a cone rubbing 0.03 mm along the slide is within tolerance"
assert not tolerance_path(cone.translate((0, -1, 0)), wall, (20, 0, 0)), "a cone 1 mm into the wall is a collision"
# Neither part sweepable: the obstacle shrunk by the tolerance, then a continuous distance proof.
import assembly_sweep  # noqa: E402
sweep = assembly_sweep.boundary_sweep
assembly_sweep.boundary_sweep = lambda shape, offset: None
try:
    assert tolerance_path(rubbing, wall, (20, 0, 0)), "shrunk-obstacle proof: a 0.03 mm rub is within tolerance"
    assert not tolerance_path(deep, wall, (20, 0, 0)), "shrunk-obstacle proof: a 1 mm overlap is a collision"
finally:
    assembly_sweep.boundary_sweep = sweep
# A screw behind a rib with a Ø6.5 access hole (9 Dec, the carriage bearing's inner screws): the slim 4 mm hex shaft passes, a
# 1/4-inch bit holder does not, so the step names a hex screwdriver; without the rib the bit holder is fine.
from assembly_access import ToolSpace  # noqa: E402
rib = cq.Workplane().box(60, 60, 4).translate((0, 0, 22)).faces(">Z").workplane().hole(6.5).val()
space = ToolSpace({'rib': rib})
face, axis, radius = (0, 0, 0), (0, 0, 1), 4 / 3 ** .5 + .25
assert not space.blockers({'rib'}, face, axis, radius, 75, 12), "the slim 4 mm hex shaft passes the Ø6.5 hole"
assert space.bit_holder({'rib'}, face, axis, 75) == ['rib'], "a 1/4-inch bit holder meets the rib"
assert space.bit_holder(set(), face, axis, 75) == [], "nothing in the way: a bit holder is fine"
print("guide fasteners: found by the parts they join; renaming every fastener changes nothing; a bonded joint is no error; every screw kind threads; tolerance rubs pass; a screw behind an access hole takes a hex screwdriver")
