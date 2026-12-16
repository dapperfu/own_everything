# Wood

<!-- summary: Sold sizes, tolerances and movement, joints, screws in wood, grain, finish, cut lists. -->

- **Sold sizes.** Design to the board, sheet and timber sizes sold near the owner: an 18 mm sheet is about 18 ± 0.5 mm, and construction timber is sold planed (for example 44 x 95 mm, not its nominal size). Record each panel on orderSource.sheetStock and each length on orderSource.linearStock so the BOM gives the cut list and cutting diagrams.
- **Tolerances and movement.** Hand and circular-saw cuts hold about ±0.5 to 1 mm, a panel saw or CNC about ±0.2 mm. Solid wood moves with humidity across the grain (about 1 to 3 percent of the width), plywood very little: leave clearance in grooves and slotted holes for solid panels, and never glue a wide solid panel across the grain into a frame.
- **Joints.** Screwed butt joints with glue on long grain, pocket screws, dowels or biscuits suit cabinets; lap, mortise-and-tenon or bolted joints suit frames that carry load. Drill pilot holes of about 70 to 90 percent of the screw's core diameter in hardwood and a clearance hole in the top piece; keep screws at least 2.5 diameters from an edge and 10 from an end in solid timber. End grain holds screws poorly: do not rely on it for load.
- **Grain and strength.** Run the grain along the main bending stress. Check spans with the species' bending strength and the plywood grade's stiffness, with factors for moisture and long-term load (creep).
- **Finish and outdoor use.** Name the finish and whether the wood is treated for outdoor use; outdoor joints need drainage and stainless or galvanized fasteners.

For parts sawn from linear stock, identify the specific retail variant and length. Bind every occurrence’s cut blank to its native length parameter. Specify the blade kerf and the total trim loss at each end. Reconcile all cuts and offcuts against the number of bars to order.
