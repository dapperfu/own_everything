# Sheet metal, laser and cut parts

<!-- summary: Laser cutting, real bends and their rules, captive nuts, DXF and location maps, cut profiles, quotes for cut parts. -->

Read the shop's published rules (guide and sourcing) before drawing a cut or bent part: material, temper and thickness offered, minimum flange, bend radius, hole-to-bend distance, corner relief, minimum web between cutouts and the cut tolerance. Flanges that meet at a corner cannot be formed without a relief.

**Bend with a radius.** A bent part starts as one flat sheet of thickness t, cut to shape and then bent along straight lines, so at every bend the sheet curves round one axis: radius r on its inside face and r + t on its outside face. A flange made as a pad or a block on the plate leaves a square corner with no radius and extra metal in it; the shop unfolds the STEP from its bend radii and cannot make that corner as drawn. Model the sheet as a `sweep` of its section along the middle of the sheet: a rectangular `rings` section t thick, centred on the path, with `bendRadius` = r + t/2, so that every bend, up or down, has the inside radius r. Ring points are [u, v] across the path's first segment, on the same in-plane axes as a face plane (a path that starts along ±X: u along Y, v along Z). Then put holes and cut-outs on the flat faces. A sheet with flanges on several edges is a `script` feature built the same way: flat flanges joined by arcs of radius r and r + t. Check each bend with a `section` render across it, and the flange lengths and hole-to-bend distances with `calculate`.

Worked example: a 2 mm L-bracket 25 mm wide, inside radius 2 mm (one thickness), with a 5.5 mm clearance hole for M5 (ISO 273 medium) in each flange. The builder's check `v10/study/check_playbook.py` builds it with the feature schema and measures it: the bend is two coaxial cylinders, R2 inside and R4 outside, every other face but the holes is flat, the volume is that of a 2 mm sheet, and its STEP passes the definition of done without a DXF.

```json
[{"id": "sheet", "type": "sweep", "path": [[0, 0, 0], [40, 0, 0], [40, 0, 30]],
  "args": {"rings": [[[0, -1], [25, -1], [25, 1], [0, 1]]], "bendRadius": 3}},
 {"id": "base-hole", "type": "hole", "plane": {"face": "-Z"}, "args": {"x": 15, "y": 12.5, "diameter": 5.5}},
 {"id": "upright-hole", "type": "hole", "plane": {"face": "+X"}, "args": {"x": 12.5, "y": 18, "diameter": 5.5}}]
```

Its outside faces reach 41 mm along X and 31 mm up Z; the bend starts r + t/2 = 3 mm before the path's corner, at X 37, so the base hole's edge is 19.25 mm from it.

**Figures scaled to the thickness t,** for when the chosen shop publishes none (name the source you used):
- Inside radius: the one the shop lists for the exact alloy, temper and thickness, the same for every bend of the part; 0.76 mm suits most parts, and 6061-T6 needs more or it cracks (Protolabs).
- Flange length: 4 t or more (Protolabs; PCBWay: 2.5 to 4 t, and more than half its punch tip).
- Holes and slots: t or wider; from an edge, 1.6 mm or more up to 0.9 mm thick and 3.2 mm above (Protolabs).
- Distance to a bend: holes 2 t or more (PCBWay); anything within about 4 t of a bend may distort (Protolabs).
- Bend relief (PCBWay): where a bend ends inside the sheet, cut a relief slot a little wider than t that reaches beyond the bend zone.
- Notches and tabs (Protolabs): a notch is at least t wide and never under 1 mm; a tab at least 2 t and never under 3.2 mm; either may be at most five times as long as it is wide.
- Hems (Protolabs): an open hem needs an inside diameter of at least t and a return of about 6 t. Bend angles hold to about ±1°.
- Blank length: a bend of A degrees takes BA = π·(r + K·t)·A/180 of it, with the shop's K-factor (PCBWay; Protolabs gives K 0.33 for air bending and 0.42 for bottoming when r < t).

Sources: Protolabs, [Sheet metal fabrication design guidelines](https://www.protolabs.com/services/sheet-metal-fabrication/design-guidelines/) and [Sheet metal bend radius guidelines](https://www.protolabs.com/resources/design-tips/the-basics-of-bend-radii-in-sheet-metal/); PCBWay, [Sheet metal bending design guidelines](https://www.pcbway.com/blog/Bending/Sheet_Metal_Bending_Design_Guidelines_cbefb6cf.html).

**Files for a bent part.** The bent part's STEP is its fabrication file: PCBWay quotes a flat part from a 2D vector file (DXF, DWG) and a bent part from its 3D solid, one sheet-metal body of even thickness a file, and develops the blank itself ([Sheet cutting design guidelines](https://www.pcbway.com/blog/Sheet_Metal/Sheet_Cutting_Design_Guidelines_b0e8981b.html)). The drawing's inspection lists the bends it finds in the STEP (`bends`), and the definition of done takes that STEP without a DXF when the STEP has at least one bend and the part's process says bend, bent, press brake or folded sheet (the words the drawing reads as bending; it then embeds no DXF). A DXF of a pad or a face is not the blank: never add pads or a flat profile to get one. The builder exports no flat pattern yet; for a shop that asks for one, keep that order open and say why.

**Verify the fabrication files** as the core says. For a cut file (DXF), `inspect_export` kind drawing reopens the DXF the drawing embeds and reports three things to compare with the CAD:
- `unitCode`: 4 is millimetres and 1 inches; 0 means the file names no unit and the shop's software picks one, often inches, so state millimetres with the order.
- `span`: the flat size, equal to the part's size in the CAD at 1:1. If it differs from the part, the export is wrong: correct the model and export again; never resize the DXF. Ask the shop whether its machine already compensates for the beam width (kerf); offset the outline only when its guidelines tell you to, and note it on the order.
- `circularFeatures`: each round hole as a circle at the CAD's centre and diameter. A hole made of short straight segments is cut as a polygon.

`inspect_export` does not judge layers, lettering or line quality. Before ordering, load the file into the shop's own upload check or a DXF viewer and confirm: each outline is one closed loop, no two lines overlap, nothing has zero length, bend lines sit on their own layer as PCBWay asks, and lettering is converted to curves.

Make checks read the same feature dimensions as the CAD. For a fastener pocket, verify the insertion envelope, the metal supporting the fastener head or flange, and the remaining webs when you change its clearance. Rebuild the package in a staging area and validate it before replacing existing files.

**Keep release claims tied to evidence.** Close the fit, analysis, fabrication and sourcing checks required for the intended release. Verify the exact parts, specifications, quantities, availability and delivered cost when releasing an order package. Record open assumptions, supplier exceptions and any physical verification still required. For a proposed shop, verify that the buyer can order in their own capacity and destination. Record the eligibility source and check alloy, temper and thickness independently. For laser-cut retaining lips or open seats, check whether the shop’s nominal size and cut-edge class cover the full post-deburring profile at both faces. Record the first-article measurement where they do not. Keep retail and material order links separate from dimensional sources and private project notes. When switching fabricators, retain the drawing limits and distinguish the selected shop from the source cited for those limits on each relevant sheet. State which evidence supports the current release status.

For each manufacturing route, read the project’s allowed processes before comparing quotes. Carry the rule into the purchase decision and the feature that requires the operation. For folded sheets, use the actual fastener’s registered axis and feature to distinguish a clearance hole from an inserted nut. Check its location on the developed flange. For captive nuts, verify seated clearance, insertion, rotational restraint in both tightening directions, and access for the screw at the later assembly step.

Mark the coordinate origin, positive axes and viewing face on each location map. Locate the centre of every hole and slot, define profile lines and curves, and dimension open mouths, floors and bends from the exported geometry. Verify the printed locations and the embedded STEP or DXF against the same revision. Preserve fit tolerances and fabrication holds explicitly.

For a nut loaded sideways into a cut plate, find the broad faces of the actual receiver in its assembly pose. Test both entry sides against the installed subassembly and keep the obstruction if neither clears. Check tightening separately. For clamped sheet joints, use the minimum bearing diameter and maximum clearance hole. Test the torque range at both friction extremes, including the preload-only step.

For multi-position cut tracks, put the functional ends and a measured passage on a detail view. Locate the ends from the same origin as the full profile. Verify the as-cut DXF against the STEP without translating either file. Use the pinned assembly to count instances for each part drawing. Check functional clearances and tolerance limits separately before release.

For laser-cut parts, extract the 1:1 flat file from the delivered drawing and measure every through feature against the saved revision. Record the as-cut pilot separately from its finished bore limits. Check internal webs between cutouts against the supplier rule. For formed joints, measure the hole-to-bend distance in the developed sheet and verify the assembled fasteners through the full installation path.

For a laser job, reopen the delivered DXF at machine Z=0, extrude it by the stock thickness and measure it against the intended cutting blank.

Compare a previous supplier estimate with the solid, cutting profile, material, quantity and secondary operations supplied for pricing. Fit historical rate models with the original part areas. Distinguish a matching historical estimate, a model estimate and a firm delivered quotation.

For an open socket or a bore near an edge, classify the wires of the real cutting blank and the final machined part. A cutter can leave an arc on the outer perimeter. Check that the DXF, drawing and shop rule use the contour at the actual manufacturing operation. Locate partial conical cuts on the surviving face, mark their finished extent, and give the generating axis separately when it lies outside the material. For a service stroke, specify the moving group and any removed retainers, then verify the continuous translation against the remaining solids. Report a detected interference and an unverified stroke distinctly.

For an editable outline, name the functional sketch dimensions on the profile feature and bind its vertices, holes and dependent placements to those dimensions. Test an upstream dimension edit against the finished STEP, including the opposite edge and any repeated instances.

A tab or a step on a flat cut part, in the plane of the sheet, is part of its outline: draw it in the profile, never as a pad on top. Keep the one physical part in the BOM and the assembly guide.
