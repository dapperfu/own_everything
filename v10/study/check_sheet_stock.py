"""Plywood and other sheet parts get a guillotine cutting diagram per retail sheet, a cut list and the sheets to buy.

Run with BOARD_WORK_DATA in a scratch folder (check_builder.py does)."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "work"))
import cut_stock as C  # noqa: E402

# Nesting: no overlaps, inside the trimmed sheet, a kerf between neighbours, grain respected.
pieces = [("side-l", (1200, 300)), ("side-r", (1200, 300)), ("floor", (1100, 380)), ("seat", (400, 350)), ("nose", (380, 150))]
sheets, issues = C.nest_sheet(pieces, 2500, 1250, 3, 10, "length")
assert not issues and len(sheets) == 1, (sheets, issues)
placed = sheets[0]["pieces"]
assert sorted(p["part"] for p in placed) == sorted(k for k, _ in pieces)
for p in placed:
    assert not p["rotated"], "grain=length never turns a part"
    assert p["x"] >= 10 and p["y"] >= 10 and p["x"] + p["lengthMm"] <= 2490 + 1e-6 and p["y"] + p["widthMm"] <= 1240 + 1e-6, p
for i, a in enumerate(placed):
    for b in placed[i + 1:]:
        apart = (a["x"] + a["lengthMm"] + 3 <= b["x"] + 1e-6 or b["x"] + b["lengthMm"] + 3 <= a["x"] + 1e-6 or
                 a["y"] + a["widthMm"] + 3 <= b["y"] + 1e-6 or b["y"] + b["widthMm"] + 3 <= a["y"] + 1e-6)
        assert apart, ("overlap or no kerf", a, b)
# Too many parts for one sheet: a second sheet; a part larger than the sheet: an issue, never a silent drop.
more, issues = C.nest_sheet([("panel-%d" % i, (1200, 600)) for i in range(5)] + [("huge", (2600, 100))], 2500, 1250, 3, 10, "any")
assert len(more) == 2 and [len(s["pieces"]) for s in more] == [4, 1] and any("huge" in m for m in issues), (more, issues)

# Validation and the project path: a block blank cut from a declared plywood sheet.
for bad in (dict(), dict(sku="x", lengthMm=2500, widthMm=1250, kerfMm=3, edgeTrimMm=700, feature="blank"),
            dict(sku="x", lengthMm=2500, widthMm=1250, kerfMm=3, edgeTrimMm=10, feature="blank", grain="diagonal")):
    try:
        C.validate_sheet(bad)
    except ValueError:
        continue
    raise AssertionError("accepted an invalid sheetStock: %r" % bad)
spec = dict(sku="Birch plywood 18 mm, 1250 x 2500 mm", lengthMm=2500, widthMm=1250, kerfMm=3, edgeTrimMm=10, feature="blank", grain="length")
C.validate_sheet(spec)
order = dict(kind="material", label="Plywood shop", url="https://www.example.com/plywood-18", sheetStock=spec)


def panel(name, width, depth):
    return dict(name=name, policy="parametric", tip=1, features=[dict(id="blank", type="block", args=dict(width=width, depth=depth, height=18))],
                manufacturing=dict(material="Birch plywood 18 mm", process="Circular saw", orderSource=order))


parts = {"side-l": panel("Side left", 1200, 300), "side-r": panel("Side right", 1200, 300), "seat": panel("Seat", 350, 400)}
groups = C.group_sheets(parts)
assert len(groups) == 1 and not groups[0]["issues"], groups
g = groups[0]
assert len(g["sheets"]) == 1 and sorted(c["part"] for c in g["cuts"]) == ["seat", "side-l", "side-r"]
assert next(c for c in g["cuts"] if c["part"] == "seat")["lengthMm"] == 400, "longest side first"
standing = {"back": dict(panel("Backrest", 464, 18), features=[dict(id="blank", type="block", args=dict(width=464, depth=18, height=331))])}
assert C.group_sheets(standing)[0]["cuts"][0]["lengthMm"] == 464 and C.group_sheets(standing)[0]["cuts"][0]["widthMm"] == 331, "a panel drawn standing up"

print("sheet stock: cutting diagrams, cut list and sheet count from the CAD blanks")
