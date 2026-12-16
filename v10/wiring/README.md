# Own Everything wiring

Deterministic placement and wiring for any enclosure. One JSON file goes in. Out come:

- where each part goes;
- every wire as straight runs and circular bends, with no wire touching a part or another wire;
- 3-D cables (STL);
- a schematic (SVG and PDF);
- a cut list (CSV);
- a printable carrier that holds the parts and wires (STL);
- the assembly steps (JSON).

The same input always gives the same output.

    cd v10 && python -m wiring design.json out/
    python wiring/examples/bench_box/test_bench_box.py      # regression: a non-board box and a component swap

Units are mm, W, °C and A. The world axes are x, y, z.

## Design file

```json
{
  "name": "Bench box A",
  "space": {
    "bounds": [[x0, y0, z0], [x1, y1, z1]],
    "voxel_mm": 1.0,
    "obstacles": [
      {"id": "lid",  "box": [[..], [..]], "clearance": "hard"},
      {"id": "rail", "mesh": {"vertices": [[..]], "faces": [[..]]}, "clearance": "hard"},
      {"id": "seal", "mesh": "seal.stl", "clearance": "seal"}
    ],
    "surfaces": {
      "floor": {"normal": "+y", "at": 0.0, "region": [[u0, v0], [u1, v1]], "R_KW": 6.0, "ambient_C": 35,
                "exclude": [[[u0, v0], [u1, v1]]]}
    }
  },
  "components": {
    "psu": {
      "name": "AC-DC supply 12 V 15 W", "label": "PSU", "role": "convert",
      "size": [52, 27, 24],
      "mount": {"surfaces": ["floor", "back"], "pad_mm": 0.0, "rotations": [0, 90, 180, 270]},
      "heat": {"W": 2.5, "max_C": 70, "R_case_KW": 2.0},
      "pins": {"L": {"at": [0, 8, 12], "dir": [-1, 0, 0], "label": "AC L", "stub_mm": 3}},
      "keepclear": [{"box": [[..], [..]], "why": "connector mating room"}],
      "removable": {"dir": "-y", "travel_mm": 70},
      "clearance": "moving"
    },
    "inlet": {"size": [20, 28, 18], "mount": {"fixed": {"origin": [0, 44, 30], "x": [0, 0, 1], "z": [1, 0, 0]}}, "pins": {}}
  },
  "wires": [
    {"id": "A1", "from": "inlet.L", "to": "fuse.a", "gauge": "18 AWG", "od_mm": 2.4, "color": "brown",
     "bend_mm": 2.4, "bend_pref_mm": 4.8, "max_length_mm": 120, "current_A": 1.0, "priority": 1.0}
  ],
  "rules": {"stub_mm": 3.0, "bend_factor": 1.0, "wire_gap_mm": 0.0,
            "clearance": {"hard": 1.0, "moving": 2.0, "seal": 2.0}},
  "priorities": {"length": 1.0, "heat": 1.0, "safety": 1.0, "tidy": 0.3},
  "assembly": {"open_dir": "+y"},
  "carrier": {"surface": "floor", "thickness_mm": 1.6, "spacing_mm": 25, "max_reach_mm": 30},
  "search": {"step_mm": 1.0, "beam": 6, "per_state": 6, "rounds": 3, "attempts": 3,
             "max_rips": 4, "history": 0.5, "again": 2, "rank": false, "dir_search": false}
}
```

### Components

Each component is a box in its own frame: x in [0, L], y in [0, W], z in [0, H]. Its base is the z = 0 face, the face that
sits on a mounting surface.

- A **movable** part lists the surfaces it may sit on. The solver tries every quarter turn and every position, `step_mm`
  apart, inside the surface's region.
- A **fixed** part gives its pose. `origin` is where its local origin goes. `x` and `z` are its local axes in the world.
  Use it for panel parts: switches, ports, displays. An optional `surface` names the surface it sits on (its heat goes
  through it); a fixed part is not tested against the obstacles, the design puts it there.

Pins:

- `at` is the point in the part's frame where the wire leaves it.
- `dir` is the direction the wire leaves in.
- The wire runs straight out of the pin for `stub_mm`, then bends.
- `kind: "lead"` marks a factory pigtail. It is routed like a wire. Its `max_length_mm` is the lead's length.

`keepclear` boxes are volumes nothing may enter: plug mating room, a button's travel, an access path. Every pin also gets
its exit room automatically: stub + bend + wire radius + clearance.

`cad` names the CAD model's part when the model names it otherwise than the component's id (a kit whose parts carry a prefix).
`result.json` keeps it on the part, and the assembly guide and its schematic show that CAD part instead of a drawn box.

### Surfaces and heat

A surface is an axis-aligned plane: its `normal` points into the free space, `at` is its coordinate, and `region` is the
rectangle on the plane over the other two axes, in x, y, z order. `R_KW` is the thermal resistance from a part's base to
ambient through that surface. A part runs at

    ambient + W × (R_case + R_KW)

A pose above `max_C` is not used. Heat sources near parts marked `"sensitive": true` (cells, electrolytics) cost extra.

### Clearances

Classes:

- `hard`: 1.0 mm by default;
- `moving`: 2.0 mm, for anything that moves past when the box is opened;
- `seal`: 2.0 mm, for closing lines that must not pinch a wire;
- `soft`: 0.3 mm, a layer a part may rest on (tape, foam);
- any other name (for example `cover`, a lid that is off before a part comes out) with its own values.

`clearance` is a wire's gap to each class; `part_clearance` a placed part's (default: the same). Wires may touch each other
(`wire_gap_mm` 0) but never overlap. Removable parts keep `moving` clearance, and their removal path (`removable.dir`,
`travel_mm`) must be free of `hard` and `seal` obstacles (not of a `cover` that comes off first).

## How it decides

1. **Placement.** A beam search over every legal pose, then refinement rounds where each part is re-placed against all
   the others.
   - A pose is dropped if it fails any rule: clearance, keep-clear room, pin exit room, removal path or temperature.
   - Two different wires may not leave into the same room.
   - The cost adds up:
     - wire length between pin exits (Manhattan), weighted by copper;
     - temperature against the limit;
     - closeness to moving and sealing parts;
     - tidiness.
   - Ties break in a fixed order.
2. **Routing.** Grid A* in the free space for each wire's radius and clearances (the scene's distance fields). With
   `search.dir_search: true` each search state is a cell and the direction it was entered by, so every arrival keeps its
   own straight run and a bend's fillet room is judged on the right one (the per-cell search stays as the fallback, and
   for regions too large for it).
   - The search favours straight runs, few bends, running along walls and beside other wires, and room for every bend.
   - Before searching it tries direct shapes: straight, one corner, a jog, a U.
   - A wire with no free path is routed through the others at a cost. The wires it crosses are ripped up and rerouted,
     with history costs, until nothing overlaps.
   - Wires go in order of their `priority` (highest first). With `search.rank: true` a wire may rip only wires of its own
     priority or lower: give the stiff, thick leads the highest priority and the thin signal leads the lowest, and the thin
     ones find their way round the thick ones. `max_rips`, `history` (the cost added where two wires fought) and `again`
     (more turns for the wires that failed, once the others have moved) tune the negotiation.
   - The path becomes straight runs and circular bends between `bend_mm` and `bend_pref_mm`.
   - It is checked again by interpolation, then wire against wire on exact distances.
3. **Feedback.** If a wire still has no path, its two pins get 4 mm more exit room and the layout is placed again (up to
   `attempts`).
4. **Outputs.**
   - The cut list is the routed length × `cut_factor` + `cut_allowance_mm`, rounded up to `round_to_mm`. A factory lead
     keeps its own length.
   - The carrier is a base on its surface, a nest round each part standing on it, and snap-in clips under straight runs.
     Each piece is kept only where it touches nothing but what it holds.
   - The steps place parts from the deepest out (seen through `assembly.open_dir`). Each wire comes after the wires it
     lies on.

## Output folder

- `result.json`:
  - every pose, with each part's box and its world pins;
  - every route: points, bend radii, length;
  - the audit: overlaps, bend problems, failed wires;
  - the cut list, the steps, the carrier report and the placement report (including what limited a part that found no
    place).
- `cables.stl`, `carrier.stl`.
- `schematic.svg`, `schematic.pdf`.
- `cut_list.csv`.

## Limits

- Surfaces and rotations are axis-aligned.
- Parts are boxes. A mesh can be given for obstacles.
- The grid errs by up to 0.87 cell, so the router keeps a margin (`margin_mm`, default 0.6 cell). Projects should check
  the final solids exactly. The board does this in `study/cables8.py`.
