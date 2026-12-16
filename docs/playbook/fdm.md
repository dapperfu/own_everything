# FDM printing

<!-- summary: Printed parts: tolerance, layer strength, overhangs, snap and press fits, heat, slicer checks. -->

Design printed parts for the printer and filament the owner has, or the planning bed in the brief, and check them with print_plan.

- **Tolerance.** Expect about ±0.2 mm on outer dimensions from a tuned 0.4 mm nozzle printer, more on the first layers (elephant's foot) and on long parts. Holes print small: model a clearance hole 0.2 to 0.4 mm over the screw (about 3.4 mm for M3) and a sliding fit with about 0.3 mm of radial gap. Drill or ream a precision bore after printing, or use a heat-set insert; never rely on a printed thread for repeated assembly.
- **Strength follows the layers.** The layer bond is the weak plane: orient the part so the main load runs along the layers, not across them. Use walls of at least 1.2 mm (three perimeters), three to four perimeters around screw holes and 25 to 40 percent infill for functional parts. Save the print face, preset and reason in manufacturing.print.
- **Overhangs and bridges.** Keep overhangs within 45 degrees of vertical and bridges short (about 10 mm), or add supports and say so. Put a 45-degree chamfer, not a fillet, on downward-facing edges; a teardrop or flat top on a horizontal hole avoids supports.
- **Snap fits and press fits.** Size a cantilever snap from its strain: below about 2 percent for PETG and 1.5 percent for PLA, with the arm along the layers and a fillet at its root. Save the designed squeeze on the mate (mates[].interferenceMm) so the assembly check accepts it. Printed press fits creep: use a screw, or a snap with a positive stop, for anything that carries load over time.
- **Heat and sun.** PLA softens near 55 °C (a car in the sun, a dishwasher): use PETG (about 75 °C) or ASA for warm, wet or outdoor parts and check the material against the brief's environment.
- **Fine features.** Features under about 0.8 mm (two extrusion widths) do not print reliably; give text and fine ribs at least 0.6 mm of depth or height.

For a printed part, use its finished solid and the design's build face. Check that the part's native material, filament color and prescribed slicing settings survive a first-article export. Check the packed STL, then the actual outer-wall toolpaths and machine limits on the slicer's output. When the machine and filament profile requires a heated bed, verify the emitted startup commands or printer macro bring it and the nozzle to the intended first-layer temperatures before extrusion.
