"""The assembly order follows geometry even when every step carries an open note.

8 Dec: each washer had a 'how is this supported' note, so no withdrawal was clean and the planner fell back to name order:
the thrust washer was fitted after the wheel that blocks its path."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "page"))
from assembly_planner import stations  # noqa: E402

members = ["pin", "a-wheel", "b-thrust-washer", "c-outer-washer", "d-split-pin"]
parents = {"pin": None, "a-wheel": "pin", "b-thrust-washer": "pin", "c-outer-washer": "pin", "d-split-pin": "pin"}
joints = {k: dict(part=parents[k], retention="held") for k in members if parents[k]}
joints["pin"] = {}
stack = ["b-thrust-washer", "a-wheel", "c-outer-washer", "d-split-pin"]          # inner to outer along the pin


def inspect(key, unit, fixed):
    # Withdrawing a part slides it off the pin's free end: everything outboard of it that is still fitted blocks it.
    outboard = stack[stack.index(key) + 1:]
    blocked = [k for k in outboard if k in fixed]
    op = dict(mode="slide", accessHold="Specify how this loose part is supported until the retaining joint is engaged.")
    if blocked:
        op.update(mode="seated", obstruction=blocked[0])
    return op


plan = stations("pin", members, parents, joints, inspect, mates={k: [joints[k]] for k in members})
(_, panels), = plan
order = [unit[0] for unit, _ in panels]
assert order == stack, "build order must follow the free path along the pin: %s" % order
assert not any(op.get("obstruction") for _, op in panels), "no step may be planned through an obstruction"
print("assembly planner: geometry orders the stack (%s)" % " > ".join(order))

# 9 Dec (kart): a wheel nut whose primary mate is its washer, tightened against the clamp nut on the axle, was planned as a
# bench unit 'washer + nut' (its own withdrawal carried a tool note), so its counterhold was checked before the clamp nut existed.
# A unit is built on the bench only when it holds together there: the nut is fitted in place, after its washer.
members = ["rod", "clamp", "wheel", "washer", "nut"]
parents = {"rod": None, "clamp": "rod", "wheel": "rod", "washer": "wheel", "nut": "washer"}
joints = {"rod": {}, "clamp": dict(part="rod", retention="fixed"), "wheel": dict(part="rod", retention="fixed"),
          "washer": dict(part="wheel", retention="held", retainedBy="nut"),
          "nut": dict(part="washer", retention="fixed", counterhold=dict(part="clamp"))}
order_out = ["nut", "washer", "wheel", "clamp"]          # withdrawal order along the rod


def inspect_nut(key, unit, fixed):
    blocked = [k for k in order_out[:order_out.index(key)] if k in fixed]
    if blocked:
        return dict(mode="seated", obstruction=blocked[0])
    return dict(mode="slide", accessHold="Counterhold: check the spanner swing.") if key == "nut" else dict(mode="slide")


plan = stations("rod", members, parents, joints, inspect_nut, mates={k: [joints[k]] for k in members})
assert len(plan) == 1, "no bench unit for the washer and its nut: %s" % [p[0] for p in plan]
order = [unit[0] for unit, _ in plan[0][1]]
assert order == ["clamp", "wheel", "washer", "nut"], order
print("assembly planner: a nut tightened against a part outside its unit is fitted in place (%s)" % " > ".join(order))

# ... while a unit whose member only seats on the receiving structure stays a bench unit (the camera mount: the quick-release
# plate screwed to the camera on the bench, then the camera slid into the clamp's T-slot by its plate)
members = ["clamp", "camera", "plate"]
parents = {"clamp": None, "camera": "clamp", "plate": "camera"}
joints = {"clamp": {}, "camera": dict(part="clamp", retention="fixed"), "plate": dict(part="camera", retention="fixed")}
mates = {"clamp": [{}], "camera": [joints["camera"]], "plate": [joints["plate"], dict(part="clamp", retention="held")]}
# (the plate cannot leave the slot on its own while the camera is still fitted: the camera and its plate leave as one)
plan = stations("clamp", members, parents, joints,
                lambda key, unit, fixed: dict(mode="seated", obstruction="camera") if key == "plate" and {"camera", "clamp"} <= fixed else dict(mode="slide"),
                mates=mates)
assert len(plan) == 2 and [u[0] for u, _ in plan[-1][1]] == ["camera"], plan
assert not any(op.get("accessHold") for _, steps in plan for _, op in steps), plan
print("assembly planner: a unit seated on its receiver by one of its members is still prepared on the bench")
