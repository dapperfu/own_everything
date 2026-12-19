# What worked (and what didn't) doing creative CAD with AI

Notes from building the folding board and the builder: only what really happened, what worked and what did not. Short on purpose; each line comes from something that happened in this project.

The [CAD design and verification playbook](CAD_PLAYBOOK.md) carries the reusable procedure into future projects.

## Owner readings in engineering calculations

The bench-lever trial used a 120.0 mm horizontal arm and standard gravity. The owner entered a 2.5 lb hanging mass, then entered 365 g for a replacement. The generator recorded 1.33446648 N·m and 0.42953127 N·m. Each Analysis result reopened its own original reading. Keeping the original value and unit in the saved calculation made both results reproducible after the correction.

## Spoken measurements in project videos

An uploaded template video carried its 64 × 32 × 3 mm stock size and both hole offsets only in narration. Frame inspection alone omitted those requirements. The local recognizer recovered the numbers and units, but heard “height” as “hide” once. The same test with speech beginning after 48 seconds required the second transcript window. Keep source timestamps, check language and verify consequential interpretations against the recording.

## Release verification findings

- **Compare the feature itself across exports.** The V9 hinge STEP had 15.0 mm countersinks where the PDF called for 17.9 mm. The left and right leaves also needed opposite faces. The old check counted holes and seats and passed. Comparing diameter, position and face exposed the mismatch. The same check now compares those features in the revised STEP and PDF.
- **Check the full tolerance range.** A lower-profile deck-bracket screw cleared all ten nominal CAD locations by 0.50 mm. The available dimensions could not establish clearance at the tolerance extremes. The candidate stayed out of the purchasing list pending tolerance evidence.
- **Test the whole assembly operation.** All four revised hinge screws cleared their seated positions. The straight insertion check also needed to account for the conical heads. The candidate then passed the swept geometry check through the leaf, rail, shim and outer leaf.
- **Stage a replacement before publishing it.** The order-pack generator cleared its existing output before checking the inputs. The revised generator builds a replacement first. A stale-PDF regression preserved every existing file byte for byte.

- **Verify the full fastener stack from the locating datum.** A V9 M8 head seats in a countersink and locates the screw. A minimum Ø8.2 mm through-bore leaves 0.100 mm radial clearance. Two independently positioned features at ±0.2 mm per axis can differ by 0.566 mm. The four nominal insertion checks passed. The fabricator still needs to demonstrate the relative coaxial fit of each assembled stack.

- **Establish inventory before packaging.** Check the inventory and the dimensional evidence before choosing a substitute or issuing a request.

At r249 the two camera height guides had six 5.6 mm wide seating floors. They appeared only as individual lines in the DXF register. Measuring the cut void at both sides of each floor and matching the unshifted DXF extrusion to the STEP established their locations. The ballast family had 21 occurrences in the same revision. The sheet now lists that model quantity independently of any authored stack note.

At camera stand r249, 101 illustrated moves contained no tool checks. Five hex nuts fit keyed handwheel pockets, five socket screws pass through to later nuts, and 20 locking nuts are separate tightening operations. Their modeled across-flats dimensions are 7 and 8 mm. Inspecting the installed parts distinguishes a socket approach from the separate means of holding the shaft against rotation.

## Process that worked

- **Measure drawings on paper and verify replay against the saved solid.** Fitting the orthographic views to their actual extents enlarged 36 of 48 board drawings. The motor plate grew from 78 mm to 156 mm on A3. The 47 recorded component trees rebuilt through 241 operations. A separate plate fixture checked the stock, hole and chamfer volumes and retained its original revision while scrubbing.

- **Check a load diagram against the selected solver case.** The front-standing view colored the unsolved rear half, and a nominal foot square missed both the deck opening and the raised nose. Verify the resultant, moment, surface loops and solved bodies in model coordinates. A case or revision without a matching field stays neutral.
- **Order: rules, hand math, CAD, cheap checks, expensive runs.** Small models first (beam, plate, 2D slice), then the CAD, then the checks that take seconds (overlaps, gaps,
  holes, shop rules), and the server stress run last. Every server run that came before the cheap checks passed was wasted.
- **The requirements, verbatim and dated, in one rules file**, re-read before every change. When that wasn't done, the design drifted (V7 slid into milled parts that had been ruled out).
- **Every result carries the design's fingerprint** (a hash of the model files). The page shows a stress result only if its fingerprint matches the parts drawn. This stopped stale "passes".
- **Checks must move things.** A hatch that no check had ever moved turned out to be impossible to open. Folding, steering, the wheel shift, the battery coming out and the pan going on
  are each checked step by step against every part.
- **Real shapes, not nominal ones:** tyres grown by wear and knobs, wires at their real diameter and bend, nuts at their real size, seals squeezed. The crown was 1.0 mm from the real tyre
  while the nominal one looked fine.
- **2D slices at the problem spot** (matplotlib sections with the parts' names) plus a table of the smallest gaps by part beat 3D renders for finding clearance problems.
- **Joints modelled as built** (bolts with preload and slip, contact, no glued faces). Glued joints gave false passes. Stress peaks at rigid ties and contact edges are not read.
- **Shop rules as code** (a check against the supplier's published cutting and bending rules) plus a rules check (no milling, no threads in edges). What a check can't measure is listed as not checked.
- **Look at a long server run two minutes after starting it.** A file the runs exchange still carried the old model version: all three died in their first second, and the server's idle
  timer switched it off, which looked like "still running" from outside. Every version bump must update or clear the files that carry it, in the same step.
- **Check that a part is sold in ones before designing it in.** An 18 x 25 wave washer, a class-05 thin nut and long countersunk M10 turned out to be packs of 50 or special orders;
  an O-ring and an ordinary nut did the same job. Search the shop first, then draw.
- **Price checks need a real browser.** Most shops render prices with scripts or block plain downloads; reading prices from a script works for few of them. Plan a browser pass.
- **Pictures of the real CAD, before and after,** for every visible change. A person looking at them caught real problems the checks had missed (tyre too close).

## What gave bad results
- **Numbers promised before they were computed** (a weight target given, then corrected an hour later). Compute first, then promise.
- **"Done" or status lines written before the check that proves them.** Write them after.
- **Changing a pass criterion after seeing the result.** If it is right to change, say so openly next to the result (done twice here, both disclosed).
- **Asking for approval of mechanisms that cannot be judged yet** cost days. Decide against the written rules and show the final, checked result.
- **A criterion's shortcut carried to a new geometry** (3 Dec): the flop rule 'spring >= 1.2 x flop' had been written as 'spring >= 12', a number true only at the old trail. At a
  longer trail the 130 kg flop stiffness was 12.7 and the recommended option had no margin. Compute the criterion itself every time; never a number derived from it once.
- **'Fits' judged in one pose** (3 Dec): an option was called a fit from the riding pose (ring top under the deck); folded, the lifted head hit the rear half. Every 'fits'
  claim goes through all the motions (riding, steering, fold, folded) on the real meshes before it is told.
- **Mechanism concepts proposed from a mental picture** of a crowded joint (the hinge) lasted hours each before failing. Slicing the real meshes at several depths
  through the whole motion (in the moving half's frame) showed in minutes where nothing can go. Do that first.

- **A fold with two degrees of freedom** (7 Dec). Measure combined joint positions and bound the intervals before assigning the capture range of a guide.

- **Purchased bearing loads** (7 Dec). V9’s axle bending checks passed, but the paired 6200 bearings reach 2.74 kN at the front and 2.91 kN at the rear in the existing cornering case. Calculate component reactions at the real seat positions and check each part’s ratings and contact dimensions. A common bearing size can have different shoulder limits across manufacturers.

- **An omitted solid in a motion check** (7 Dec). Define which solids each test covers and include all retained parts in the assembly sweep.

- **Turning a nut inside a frame** (7 Dec). The V9 axial socket path hit the opposite rail. An 18 mm socket on a sideways-entering torque wrench cleared the entry, engagement and 12° ratchet stroke, with a second socket holding the bolt outside. Check both tools at the intended assembly step.

- **Axle preload and bending** (7 Dec). V9’s frame model uses a solid axle plug that also represents spacers. An independent bolt-only screen using the real rear bearing centers, belt force and installed clamp gives about 940 MPa on the Ø10 axle where the run calls for a 1.5 yield factor. Verify that the real spacer contacts can carry moment, or provide a journal that passes the combined load on its own. See the V9 axle-load review.

- **Captive nut pockets and cut webs** (7 Dec). Widening the V9 flange pockets cleared the nuts and left six narrow webs. The revision added material only where the rib and lock-bar outline allowed it and checked the seat and the full projected nut against the changed cutout. The hole checker needed the same pocket profile used by the geometry. The combined revision cleared 14 bare-plate insertion paths through the tested ±0.30 mm shifts and 323 hole checks.

## Decisions and handoffs
- Decide from the written requirements instead of asking; answer status questions in a few bullets and keep working.
- When a requirement changes, write the new rule with its date into the requirements at once, so the next session continues correctly.
- Deliver results where the person who asked can open them (files on that person's computer, one self-contained page), with their full paths.

## Verification lessons of 7 Dec
- **Installed retaining-ring clearance** (7 Dec). The size 32 V9 bearing seat has a bearing seal recess around Ø27.7 and the screened clip has Ø22.91 clearance between its installed lugs. CAD must include the lugs when it verifies the seal, clip installation and removal. Adding the missing axial allowance changes the bearing positions and requires recalculating the bearing loads and shaft demand. See the V9 wheel bearing review.
- **Centering timing in a fold** (7 Dec). Verify the angle at which the guides engage against the first interference over the full incoming travel. A final centered pose alone cannot qualify an automatic fold.
- **Structural continuity through stops and bearing supports** (7 Dec). Check the actual contact-to-support load path and resolve local transitions before assigning a yield factor.

- **Expose the assembled CAD and its reasoning** (7 Dec). Publish and open the whole saved geometry independently of assembly instructions. Use the same revision controls for the rough layout, calculations and all verified positions.

- **Fasteners in the assembly view** (7 Dec). During belt-guard assembly, opening the preparation inset hid the actual bolt and washer from the main scene. Check both rendered meshes against the saved insertion path while rotating the main model. A target marker can remain visible even when the hardware is missing.

- **Manufacturing in an older revision** (7 Dec). V9 revision 1 retained eight public-kit print parts in its saved BOM. The workshop showed none because that release predated the print catalog. Recover the process, quantity and kit membership from the selected release and verify the resulting highlights against its own BOM.
- **Retain both sides of a folding stop in the fit model** (7 Dec). Include the pin supports, mounting bosses and moving blade in the initial sweep and use their real mounting faces.
- **Sense the load-bearing shoulder of an interlock** (7 Dec). Check the entire retracted-to-seated stroke, the worst-tolerance false indication and the physical load reaction before using a position signal to release another joint.

- **Match mounting circles to real tapped material** (7 Dec). Check each seat and thread at its actual position and the tool path with all earlier components installed.
- **Reconcile CAD instances to purchase units** (7 Dec). Use the supplier’s order unit for bearings and hardware stacks. Check which rings, cages and washers each order unit includes.

- **Check the drive behind the animation** (7 Dec). Calculate available stroke, force ratio, compliance and lost motion at each stage of the drive.

- **Check the full sensing path** (7 Dec). Verify the sensing surface throughout travel, including openings, edges, assembly tolerances and the intervals between samples.

- **Check the clamp stack and the removal path** (7 Dec). Verify contact between the clamping faces, then check whether the assembled part can pass the surrounding hardware during removal.
- **Test the assumed bore tractions** (7 Dec). The real contact solution and bench fixture govern design release. Compare idealized support conditions against the possible contact pressures.

- **Check the moving tool path and screw head seat** (7 Dec). Sweep the driver relative to the moving hardware and verify the bearing area under the head throughout adjustment.
- **Check local stiffness in both contact partners** (7 Dec). Record the reaction wrench, position, fit and convergence on both components before using a contact peak for release.

- **Separate mount torque, shear and face opening** (7 Dec). Check each local joint wrench and measure the real support conditions before assigning production limits.

- **Separate material, fit and contact resolution** (7 Dec). Record whether the critical result follows a physical radius, a bore edge or a numerical idealization, and correlate the contact model with measurements before release.

- **Keep the external datum in moving-assembly checks** (7 Dec). Check clearance to external surfaces such as the road throughout the motion as well as contacts within the assembly.

- **Attach supplier hardware before accepting its route** (7 Dec). Check the terminal, fitting, housing, insertion path and tool envelope at the assembly step where each is needed.
- **Verify relieved journal geometry in both models** (7 Dec). Compare the actual profile in the assembled solid with the geometry used for the contact mesh. Verify fit, preload, strain and fatigue against physical evidence.

### V9 sheet-metal quote scope

The December 5 JLCCNC basket priced 15 component kinds. Its 5052 selection used O temper, its galvanized stock had a different minimum yield strength from the drawing, and its initial price omitted 16 pressed-in nuts. Compare stock, certified temper and secondary operations at the drawing revision before ranking a delivered quote.

The part-specific Lee LCF04010063S stock record gives a ±3.665 N tolerance on 18.33 N and a dimensioned end hole. Using a generic ±10% allowance made a failing wheel-deployment check appear to pass. Use the exact ordered variant’s lower and upper limits in the corresponding load cases, and keep physical acceptance separate from unit price.

The V9 matched guide plates require 23.000–23.021 mm after profile cutting. A nominal CAD cylinder or profile-cutting tolerance alone loses that requirement. The four installed polymer guide bearings also appeared to intersect the meshed plates by roughly 7.8 mm³ each. Exact installed solids had zero intersection. The collision report now records independent mesh and solid results for seated hits with identity transforms.

V9’s Ø23 H7 carriage trial passed 121 hand checks but violated its fabrication rules. A normal M5 clearance and an M4 insert also shared a nominal hole diameter on a formed clip. The actual hole role on the developed flange distinguished the two. On the latch, the M4 nut enters its revised pocket without intersection and interferes with the pocket when rotated ±10°. Printed tolerance and tightening torque still need physical verification.

The V9 lock bar (8c301bbeeef8) showed only its 195.4 × 49.7 mm envelope prominently. Its four hole locations were on another sheet and the 17.6 mm guide slot was implicit in the cut profile. Measuring the exported DXF puts its walls at X 93.5 and 111.1 mm, with the floor at Y 39.2 mm. The generator now prints the setup coordinates, slot dimensions and numbered profile geometry with the PDF.

A reconstructed Ø11 pin in a Ø8 fixture bore overlapped its receiving plate by 358 mm³. Its revision-specific BOM link opened the same measured interference in the 3D assembly step. Editing the pin to Ø7.8 cleared that revision. Removing its retaining method raised a separate assembly hold.

A deck clip can clear its perpendicular screw yet leave too little sheet between a hole and an outer edge after bending. Check finished hole centres, flat patterns, each installed fastener stack and tool approach on the same revision. A clamp model that fixes the whole rear face can understate stress. Compare screw-head and rail-contact support and verify preload, friction and slip before qualifying a friction-supported joint.

A socket’s outside envelope and head bearing diameter serve different purposes. For ISO 7380‑1 M5, the maximum outside diameter is 9.50 mm and the 2022 minimum bearing diameter is 8.41 mm. Use the former for access and the latter for pressure. Check both ends of a torque-derived preload range against the actual materials and load direction. Publish the drawing with its BOM finding on a specific CAD revision.

On V9 lock bar 8c301bbeeef8e56a, the four holes and the 17.6 × 39.2 mm guide slot can be checked on the whole contour. The 100 cut elements fit on two reference sheets. Matching the two Ø11.5 mm countersinks to A3 and A4 removes the need to translate the supplier note’s rounded coordinates by hand.

V9 deck revision 163e72c42e161fea cleared all ten side approaches yet the local S235 check predicted 409 MPa under the original M5 head during tightening, against 235 MPa yield. A wider ISO 7380-2 head fit all stations but reached 298 MPa on its high-clamp case. In the same revision two lock-bar nuts had a clear sideways approach along the actual pocket normal. The global approach axis had incorrectly marked both blocked.

The lock bar at revision 8c301bbeeef8 has four front-view hole centres and two back-face countersinks. A principal-view sheet followed by the complete oriented cut profile and a keyed hole table lets the shop identify the countersink face before reading the detailed registers. The STEP, DXF and coordinate attachments were compared byte for byte across all 48 packaged drawings after reordering the sheets.

In the lock-bar PDF, converting sheet 2 to vector paths confirmed 0.50 mm contour strokes and 0.25 mm dimension strokes. Selecting the end of each extremal edge nearest its dimension removed all four measured collinear overlaps between straight outline segments and extension lines on the cut profile.

A gauge pin can seat in a fixture and still pass through the fixture wall on an intermediate leg of an authored animation. In the new-project regression, both native CAD and the imported triangle model clear the approach above the fixture and flag the sideways path at bore height. The original component list and final pose match in both cases.

A notched coupon with a left limit at DXF X −20 mm has notch walls at drawing X 20 and 32 mm. Keeping the offset in the test exposed slot coordinates that previously happened to agree on the lock bar. The revised detail and bend schedules name their origin on the sheet.

A two-hole laser-cut part was drawn with both holes while its embedded DXF contained only the stock outline. The regression now extracts and measures both circles. For a Ø6.000–6.012 mm finished bore, an explicitly specified Ø5.75 pilot appears in the DXF and in shop rule checks. The V9 3 mm S355MC clip also clears its neighbouring hardware in selected orientations while the hole edge remains only 5.12 mm from the bend line, against the supplier’s approximately 10.5 mm guidance.

The Tensility 54-00181 uses a two-flat cutout. Its overall length is 21.5 mm and its nose projects 11.7 mm from the seat before fitting the cap. On the folding board, the straight mating plug passed only 0.5 mm from the grip in the first recessed layout. Moving the socket axis 1.5 mm inside the keyed carrier increased the simulated clearance to 2.0 mm. The assembled grip, coupling, gasket and retaining ring still require physical checks.

December 8, 2026 · V9 fuse shelf and assembly revision aa43424c24b4f8ba. The shelf screw head cleared its seated neighbours yet struck the M12 pivot on entry. Two flush screws in clinching nuts removed that interference. Check the raised leg, bend allowance, worst-case hardware, key and moving assembly together. At each 90 N·m pivot a straight socket hit the opposite structure. The HAZET 5122-3CT and 900-18 cleared by entering laterally above the nut, then moving axially. The outside holding socket required axial entry because the deck clip blocked the lateral route. At the enclosure the sides had 16 mm of entry space with the end walls absent, against only 0.35 mm with both walls installed. All four generated guides include the reordered steps. The reviewed revision still has eight personal and six public operations open.

## Configuration-specific assembly geometry

The public and personal front panels shared a base ID. Removing the variant suffix made the fit checker evaluate the personal panel for both. In each rear-plate build, a 361.8447 mm³ witness intersected the recessed public panel alone. The solver now retains full identifiers and excludes the other mounting option from its solid map.

## Reusing fabrication prices

The flat-panel cost model previously reused a 5 December automatic price whenever quantity and stock thickness matched. The quote names an earlier source commit and design 3f6891da2de177a8. Rebuilding the 29 quoted flat parts made it possible to detect changes inside an unchanged envelope and to price current geometry using rates from the historical parts.

## Surface clearance at a packaged controller

On review 9171b6fb7d007ed3 the controller passes the nominal interference check, yet its nearest enclosure screw is only 0.03509 mm away. The hole position is allowed to vary by ±0.2 mm. Moving the four panel inserts to meet the bend rule and translating the controller produced 3.56 mm³ of common material. Measure both limiting surfaces after any change. Native projects now retain the two closest points, the required clearance and the overlap volume with the checked revision.

8 Dec 2026 · Folding Board controller integration, CAD 111d3e75bbc6cb39. The three broad-face Spintend leads intersect the four-pack layout even though the rigid case clears the enclosure screws. The alternative Classic supplier STEP names GC4011-F while the sold unit specifies 5.5 mm bullets. The personal HD75 record marks its four case screw positions as photo estimates and its thread as a guess. A separate two-screw wall adapter fits without relying on those threads. See the Controller installation evidence in the folding-board Activity overview.

## CAD generator trials

A photographed two-hole gauge exported a four-page A3 shop drawing, although the generator described an A4 sheet. Reopening its embedded STEP and DXF confirmed the geometry and caught the sheet-size error. A two-roll stand trial also exposed a conflict between the advertised purchased-part fields and the validator, and an envelope that erased a supplier nut’s bearing shoulder. Publish the exact schema to the generator and compare functional geometry to the dimensioned drawing.

8 Dec 2026 · Folding Board V9 deck access, CAD 9171b6fb7d007ed3. A 36 mm outboard entry then a 13.7 mm axial stroke placed the M5 washer with 1.296 mm nominal clearance to the neighboring M6 screw. A straight STAHLWILLE 41050809 ring holding the nut while the screw turns from above cleared three formerly blocked deck stations with either rear-plate option and either kit. The two front stations still interfere with the lock-bar screws. See the updated integrated assembly review in Activity.

## An open axle seat in the ribbon stand

At stand revision 43 the laser cheek drawing described a third through-hole and the supplier check reported a negative edge distance. The setup DXF and finished STEP both had two closed Ø7.8 mm holes, an R7.9 perimeter seat and an 8.4 mm throat. The finished boundary measured 8.1 mm from the nearest bore to the outer edge. At revision 51 a Ø6 axle lifted 75 mm through the two cheeks with 1.2 mm minimum nominal clearance. An independent swept capsule and the continuous CAD distance check agreed. A discrete test with a 0.11 mm diameter obstacle demonstrated why isolated collision-free samples cannot certify a stroke.

## Retaining the frame before loading a held cartridge

The ribbon stand at r63 had clear CAD insertion paths, but its original guide lowered the loaded cartridge before the second cheek was fitted, then placed a locking bush before its shaft. Both receivers and retainers were present in the component mates. Using all of those relationships, the regenerated guide closes the rear and front frame ties before lowering the cartridge. The stud follows through both cheeks and the carrier; each locking bush then receives its own hand nut. All 19 movements passed the geometric check. The two loose cheeks require temporary support until the first tie clamps them.

## Rechecking identical geometry on different interpreters

On revision 96 of the ribbon stand the CAD worker accepted seven verified strokes while the dashboard flagged all seven as stale. The composed X translation of one nut was −5.4 mm in one Python interpreter and −5.400000000000001 mm in the other. Checks now identify the stored geometry, uncomposed placements and exact dimensions, and verify historical digests on their original revisions. On revision 98 of the vial organizer, fourteen obsolete names referred to the same twelve newly verified physical strokes. Check identity includes the moving parts, exclusions, pose, purpose and complete travel vector.

## From printable bed to real toolpaths

The six-vial organizer at revision 98 produced two beds with a 0.4 mm nozzle and 0.18 mm layers. CuraEngine 5.6 generated 150 layers for the six inserts and 154 for the tray. On the first layer, the outer-wall centerlines lay within 0.203 mm of the STL cross sections, as expected for a 0.4 mm line. The native API's stale-job calculation interpreted UTC timestamps as local time on a host outside UTC. A second simultaneous submission could delete the first job. Running the managed service in UTC allowed both jobs to reach Ready. The workshop permits retry after a confirmed missing job and retains the current job across temporary service failures.

The ribbon stand first article exposed a separate orientation issue. Enabling a PETG prototype discarded the base's authored face and laid the tie bores sideways. A first article of the specified filament now retains the component's face, colour and print prescription. The laser cheeks also showed why the DXF must be cut on Z=0. Extruding the corrected 3 mm contour reproduced the shop STEP with zero symmetric-difference volume.

The ribbon stand sourced laser-cut parts for Germany. The original provider, 247TailorSteel, delivers there but limits registration to business buyers. Dynamic Parts accepts individuals and companies; its published alloy and thickness range alone does not establish an H111 temper. The supplier directory records the source of each buyer restriction, and the BOM can retain a separate material confirmation even after a destination and buyer match.

In the public-buyer gauge trial, investigating the shipping address alone proposed a business-only shop. At revision 129 the eligible shop advertised the exact 3 mm H111 sheet, but its ±0.25 mm published tolerance exceeded the ±0.20 mm requirement on the Ø12 hole and its 16 mm and 18 mm locations. Record each mismatch in the drawing and BOM. A sourcing-only edit preserves the material, temper and cutting specification. A fresh workshop recovered the original stock sheet directly from 247TailorSteel. Other supplier pages returned different bytes; a read-only archive of the reviewed originals reproduced both the LaserBoost stock and Dynamic Parts buyer documents without another fetch.

At gauge revision 135 the generator found a second consumer shop whose standard nominal cut tolerances meet the existing drawing. Laserteile4you lists 3 mm EN AW-5754-H111 and private registration. The 20-part ribbon stand at revision 143 still has a separate requirement on both faces of its two identical cheeks. A nominal in-plane tolerance and the published cut-perpendicularity class do not establish the entry and exit envelope after deburring. Two-sided brushing can also alter the specified mill finish. Both occurrences keep this shop/first-article condition. Three retail studs, six nuts and seven printed components share four public procurement links including the fabricator. The two owner-provided rolls need no purchase.

The cut-profile sheet and the requirements table now identify the selected fabricator separately from a shop named in the recorded tolerance. This preserves the drawing limits when sourcing changes and lets the next shop see where those limits came from.

For the organizer at revision 148, both final bed STLs matched the previously sliced meshes byte for byte. The first test machine profile supplied a bed temperature but did not enable the heated-bed capability. Its toolpaths had no bed-heating command. The second test profile set that capability and the first-layer temperatures explicitly. Both final beds sliced through the workshop API and both emitted M190 S75 and M109 S235 before layer zero. These temperatures describe the test machine and filament only.

The organizer's Ø54 conical tool at X58 Y−23.5 intersects only 3.5 mm of the front edge. The finished part has an open scallop. Its drawing now puts the leader on that scallop and records the generating axis separately. Retaining the numerical operation alone previously pointed the reader outside the material.

A rotating instrument carriage with a nested radial slide clears its obstacle at the reference station and overlaps it by 4 mm³ in another station. Check the same composed rigid transforms in exact CAD, the visible model, and the force anchors. A world-directed cable pull keeps its direction when the carriage rotates. A part-local load rotates with its support. Recheck stored clearance and service evidence after changing the stations.

8 Dec 2026 · Folding Board V9. The original controller layout cleared the case and blocked the stock phase exits. Turning the four unchanged packs created a 42.5 mm aisle. Three 120 mm routes fit at an assumed 16.5 mm minimum bend radius. The rerouted public candidate needs a new carrier and enclosure. The stock 6200 support reactions were unchanged across five axle-support locations.

The camera stand’s closed J slots required a staged adjustment. On a separate instrument-stage fixture a 14 mm straight stroke hits an obstruction, while a 22 mm three-leg path reaches the same final position clear. The saved service proof and Activity trace now retain the intermediate waypoints.

The document-camera trial modeled one owner-held molded enclosure as a body and two ears because the native builder supported only round bosses. A closed sketch pad now builds that shape as one solid. An independent stepped flange regression reopens the paper drawing, 1:1 sketch and STEP and checks top and bottom additive directions plus a driven dimension edit.

The r148 organizer originally alternated glass vials and unfinished sockets. All six insert paths and all six subsequent vial paths clear in the revised sequence. On the r143 ribbon stand, each locking bush still needs its nut before the other bush is fitted. The main and close-up 3D views use the same insertion path.

The six-vial organizer’s first-article request at r148 returned the two existing insert PDFs with Ø17.6 and Ø24.9 mm guide bores. While it was running, the workshop added a room-temperature hand fit check. The running request kept its v2 sources, the new requirement appeared in v3, and a later status question referred to both samples and that fit check. The saved requirements compared byte for byte before and after the status question. The geometric revision stayed at r148. This exercised the same project console and brief drawer used by a project owner.

The loaded camera stand’s forward limit is the 30 mm front edge of the actual contact strip, despite the larger overhanging geometry. Tipping and sliding are different conditions. For the r194 intermediate stand, a 2 N horizontal pull used 0.558 N·m at the forward edge. Check each mass bound according to which side of that edge the component occupies, including the moving cable allowance.

The document-camera stand used eight threaded rod blanks from one retail variant. The CAD occurrence count was eight, while three 200 mm, two 148 mm and three 120 mm blanks fit in two 1000 mm bars with a 2 mm kerf and 2 mm trim allowance at each end. Bind the cut list to the blank dimensions so edits or a different saw update the shopping quantity.

The camera stand’s r249 geometry cleared the optical field in nine positions yet shared nearly 6 mm³ of material between its cable tray floor and bend former in every position. An independent native-solid check located this seated collision. Check all installed pairs as well as insertion and service paths.

In the steel puck nest trial, r252, a new project's first generator turn placed a 110 g puck on a recessed floor. Reopening both STEP files gave an actual Ø32 × 18 mm puck, Ø32.8 mm pocket, 3 mm floor, 3.6 mm radial wall and 8 mm exposed height. Intersecting the opposed faces returned 804.2477 mm² at Z = 3 mm, the same surface and centroid as the 1.0787315 N load displayed in Analysis. A 25 mm straight extraction sweep was collision-free. The centered clearance of 0.375–0.425 mm assumes the nominal printed bore. A physical measurement is still needed for a finished PETG part.

In camera r276, independent solid sweeps verified a 385 mm two-leg camera-carrier removal and 126 mm and 76 mm detent adjustments. Signed cylindrical patches and separating-plane bounds certified the tangent slides. The same check retained the earlier r249 reach collision.

The steel puck nest's follow-up returned a revision-bound ZIP with a 404-triangle STL, located centrally on the stated 150 × 150 mm bed. Its setup carries the 0.4 mm nozzle and explicitly asks the owner to confirm PETG compatibility. The generator delivered the same mesh and setup bytes as the dashboard download, with no physical printer selected. A known bed envelope can support a dimensional layout even before a filament is confirmed.

In the two-position native coupon fixture, the 120 N axial load applied at [60, 10, 1.5] mm produces [0, 0.18, −0.60] N·m about [0, 5, 0] mm. Changing the reference to the CAD origin gives [0, 0.18, −1.20] N·m for the same force. The dashboard regression follows the stored load check at its original revision and position and projects the recorded moment reference into the model.

The camera trial at r276 needed 12 adjacent transitions for its two three-position slides. The native swept solids verified both directions of all 12 physical paths. A separate three-stop fixture had clear endpoints at every setting and still hit a stop only between its second and third positions with its other axis down.

## 2026-12-08 — service envelopes, native wire geometry and carriage guides

On the public V9 enclosure candidate service-084e31111d86, the installed tray cleared its neighbors. Two packs still caught the front panel during a straight removal. Lowering each 1 mm, moving it longitudinally 2 mm inboard, then lowering it through the hatch cleared the continuous pack envelopes after the tray came out. Testing under the disconnects with the fuses, splices and other plugs installed exposed an inaccessible charge plug. Moving its mated pair 19 mm longitudinally and 32 mm down cleared the rigid approach. On that same model the closest phase insulation had 2.25 mm to a pack and the bullet withdrawal envelope had 1.50 mm. The three stock-length bends and a clear terminal launch do not establish the rest of the harness.

OpenCascade can report a nonzero shell distance between a smaller solid completely inside another. Check containment before accepting a material clearance. Reopen named wire solids from the delivered STEP. A centered clamp needs the cable to actually traverse its aperture as well as clearing the clamp material. Attribute the wire mesh shown in the viewer, the claimed length, the schematic pins and any remaining open connections to the same circuit and component poses.

On the revised folding carriage, all sixteen fasteners had full seats and the guide hardware cleared the 87.1 mm travel. One 20 mm guide still carried 9.41 kN factored, or 19.60 MPa at an assumed 24 mm effective width. MISUMI's bronze and graphite-plugged copper-alloy compact flanges share nominal geometry but have different load and lubrication limits. Four clamping screws alone could not transfer this load at the assumed friction. Verify the positive load path, alignment and the separate deployment duty.

## 2026-12-09 — round features off the Z axis, and an agent that could not see its CAD

The handlebar camera mount at r776 held a Ø31.8 mm bar in two clamp halves whose bores were ten stacked 1.5 mm pads each, because every builder feature acted along the part's local Z. A clip's round pin came out the same way, as a stepped prism. The project agent never saw the result: it had no render of its own CAD and only a 960 px copy of each photo. A front render of that revision shows the saw-tooth bore around the bar at once. The builder now places features on any face or axis, so the same bore is one hole on the +X face with a single cylindrical face of radius 15.9 mm, checked by face type and not only by volume. The agent renders each saved revision (view sheet, exploded, sections) and zooms into renders and photos at full resolution before it replies. All 779 saved revisions rebuilt with identical kernel inputs, volumes and bounding boxes after the change.

The first front render of that lower clamp half also showed only one side of its saddle. Each 1.5 mm pad listed two disjoint rings, and every ring after the first is a cut-out, so the +X island was never built: the half holds 12,657 mm³ left of its centre plane and 4,625 mm³ right of it (upper half 21,374 and 9,670). In the Bike lock holder at r586, nine pads of the abus-lock body have the same disjoint second ring, which adds nothing. A volume or a hole count did not reveal it; a picture did. The builder now refuses a new or edited ring that lies wholly outside the first ring, and both saved designs still need their geometry rebuilt.

## 2026-12-09 — shops follow the delivery country

An audit of the builder's test projects found sourcing that ignored where the owner lives. A clip project for a buyer in the EU had no delivery country, and its agent bought hardware from a UK fastener shop because the catalog listed mostly the board's own suppliers and UK and US fastener shops. A configurator pin turned out to be made to order and not returnable. A laser shop's EUR 95 net minimum order surfaced only after the shop was chosen. A kart project linked its washers to eBay. A lookup hint for one test pin (an ISO 2341 B size) sat in the shared catalog.

The shop catalog now records 70 storefronts across Germany and the EU, the UK, the US and international services. Each entry lists what the shop sells, who may buy, where it dispatches from and delivers to, its minimum order and small-order fee, its lead time, its returns of custom items, and whether a script can read its prices. Every recorded policy quotes the shop's own site. Research on 9 Dec found MISUMI Europe, igus, norelem, KIPP, Würth, Gutekunst, Farnell Germany, Protolabs and 247TailorSteel selling only to businesses. McMaster-Carr delivers outside the US and Canada only to business addresses. Cut and configured goods are excluded from returns at most DIY stores and cut-to-size shops. Home Depot, Lowe's, Wickes, Bolt Depot, MISUMI USA, Kugellager-Express, Mouser and RS Americas blocked automated reading, so their terms stay unverified.

Ask for the delivery country before choosing any shop. Rank shops that ship from inside the destination's customs area first, and list an import only for item kinds no local shop sells. Never list a marketplace for an item kind that a maker or distributor sells. Put the lines at the fewest shops. Show the owner the minimum orders, small-order fees, made-to-order items that cannot be returned, business-only terms, import charges and blocked price pages before anyone chooses a shop.

## A project agent that designs first and asks later

A review of four test projects on 9 Dec (a dishwasher clip, a bike-lock holder, a wooden kart, a camera mount) found the same pattern. The agent designed on an assumed value and asked afterwards, so the bike-lock holder's first version used a 98 mm lock width the owner never gave and was infeasible. Its only question was a number card, a prose question inside one was never answered, and the next turn waited for every card, so an unanswered one stalled the project. It skipped buying and the simplest part (a made-to-order pin for a clip; 10 kg of steel ballast for a 180 g camera), ended turns while the guide still built, wrote "the order is correct" without opening the guide, and saved one revision per edited part (315 in the kart). The procedure now asks first in one typed batch with a deadline, records concepts before CAD, checks the definition of done in code with an independent reviewer before the reply, saves one revision per design step and shows each turn live; the fixtures check_typed_questions, check_done_gate, check_turn_flow and check_design_step cover it.

## 2026-12-09 — public kit option 1: stretched poses, plug pulls and lead exits

A moving-parts check that applies a kinematic pose through `gp_Trsf` silently orthogonalises a pose that scales. The push-out spring's band (kin8 body `ribbon`) shortens along z by 0.35 when the wheel is out. study/public_kit.py drew it, folded, at x 499, y 92–107 inside the bay's nose instead of x 239, y 52–68, and failed the public fuse shelf and holder at 176–180° on that ghost. collide8 moves meshes by the whole matrix and never saw it. Apply a non-rigid pose with `gp_GTrsf` (`BRepBuilderAPI_GTransform`) or on a mesh.

A free column from a plug to the opening does not prove that a person can pull it. The public kit's XT90-S pair has 5.8 mm of its 10.2 mm depth over the front panel's bottom flange, 0.5 mm above it, with 0.15–0.22 mm to the tray's wires behind it. Its mating axis runs along the gap. No finger reaches it, and its battery half cannot leave with the tray. study/hatch8.py passed it for days because its tray lift left that half out. Check the pull at the step where it happens, with everything still in place: the mating axis towards the opening (pulled like the XT60s), or grip room on both sides.

Moving a block of parts moves the leads that leave it. The option-1 shift of the four packs (13.85 mm) put their lead exits over balance sockets 2 and 3, so the plug rows have to move with them. A wiring solver cannot route a Ø4.2 lead out of an 8.74 mm end gap either: a 2.6 mm stub, a 4.4 mm minimum bend and 1 mm clearance need 10.1 mm. Re-lay the connectors with the parts whose leads reach them.

A bought part's envelope is the maker's drawing with every cover fitted, not the body dimension a listing or a first read gives. The personal kit's main fuse holder (Optifuse LPX-01B-8R) was drawn 79.5 × 32 × 12 "closed" from the data sheet (Rev F 11/2026), but that sheet's 1.26 in is the holder with its splash cap off; cap on, it stands 2.09 in (53 mm). The wiring solver placed the 32 mm box with its cap end 7 mm over the pan, so the real cap would have gone 14 mm through the pan, and no check could see it. Cap up, between the switch's plugs, five solver trials failed on the out lead's climb past IN − (W4 155 mm against its 152 mm lead, W5 without a path): the fix was to fit it capless inside the sealed box with a foam stop on the pan. Read the envelope from the drawing view that shows the part as installed, and model removable covers and their removal room.

## 2026-12-10 — public kit layout: true-size housings, a flying disconnect, the guide's own placements

A connector or fuse holder is drawn at the size its maker's drawing gives, in one place, and every part built from it reads that place. The public kit's 6S balance pairs were drawn 12 mm wide; JST's XH data sheet (eXH.pdf, read 10 Dec 2026) gives 2.5 (n - 1) + 4.8 for the XHP housing and 2.5 (n - 1) + 4.9 for the B#B-XH-A header: 19.9 mm for 7 pins. `cad8_public.jst_xh_width()` now sets both gaps' sockets and their PTC bundles. The same audit found the tray's five fuse holders still drawn as a 32 V Littelfuse holder (50 × 17 × 12) after the order list had changed to the Optifuse LPM-01 (40.5 × 11 × 24.6 with its cap, data sheet Rev E 10/2025): 7.6 mm wider than drawn on a tray with no spare millimetre. When a sourcing change swaps a part, the CAD envelope changes in the same commit, and the order line names the size.

A disconnect that must be taken apart at every pack swap and for storage needs two hands round it, which a 16 mm gap cannot give. No place in a packed bay leaves 8 mm beside both broad faces of a mated XT90-S, so the public kit's pair now flies: it lies on edge in the 14.35 mm lane between the Ubox and the packs, at the pan, and is lifted out of the box on its leads to be parted in the hand. `study/hatch8.py` checks the lift (clear of everything but its own leads), each lead's length (route plus declared slack, less 6 mm of solder at each end, against the straight distance at the end of the lift plus 10 mm), the grip outside the box, and 2 mm from every pack lead and balance plug. A lead whose fixed end is level with its cup always comes up about 10 mm short of a straight lift, so its slack is designed, cut and stated on the cut list, not assumed.

A guide chapter that fits parts without a step of its own (a wiring chapter fits its solve's wires, plugs and splices) declares them in the plan (`placed`), and `study/check_assembly.py` counts them like a step's. Checking every part against a step list was right until the wiring chapters arrived; an exception list would have hidden the next chapter that does the same.

The same physical part has the same pin layout in every solve. The public kit's grommet had its four leads 4.2 mm apart with the sensor cable at the bottom, under three Ø5.5 phase leads; the solver found no way out for the sensor. The personal kit's solve (6 mm square, the sensor at the top on the controller's side) routes it. Copy the proven component definition instead of writing a second one.

A part's role is stated once, on the part, and every output reads it. The camera mount's handlebar (r776) was named "owner's, reference" and the done-gate knew it was a phantom, yet the BOM, the print plan, the drawing list and the guide all listed it, because each read only the process or the mesh. Since 10 Dec every saved component carries `role` (made, bought or reference) and each generator filters at the source: `bom_tasks`, `print_beds.catalog`, `manufacturers.parts`, `project_drawing.drawing`, `approvals` (quotes) and the guide planner. The done-gate's `reference_misuse` stays as the net. Names and process texts are hints only for revisions saved before the field: 14 of the 23 owned objects in the saved test projects used words the first hint pattern missed ("Owner’s" with a typographic apostrophe, "Owned camera", "Owner supplied").

A reference object is a station the parts are fitted to, never a step. The planner reads the guide tree from each part's primary receiver; with the owner's camera under the camera plate, the camera became a part to install. References are now detached roots: what sits on them is fitted to them, they stay in view as context (dashed ghosts in the PDF, X-ray ghosts in the viewer), and the installed-fit and insertion checks still collide with them (the fixture's 31.0 mm bore on a 31.8 mm bar is found). A made part that also mates a part on another station still holds ("Connect ... clamp-upper" on the camera plate); give it the receiver it really slides into as its primary mate.

The agent writes the guide's order and words; the builder still checks every step. An authored guide (chapters with a base, steps with parts, text, fastener, tool, torque and a hold note) is saved in the CAD revision and travels with later revisions. Each step runs the planner's own insertion and tool-access checks with what the authored order has in place, so "screws before the collar they pass through" holds instead of printing a confident wrong step. When a later revision removes a named part, the guide falls back to the planned order with a hold that says to update it.

Datasheet columns are mapped once, against a row you already trust. STAHLWILLE publishes d1, d2, d3, t1 and t2 without saying which is which; the 40L 10 mm row on its page (14.3, 14.3, 9, 9, 41.9) matched the library's existing (max OD, through bore, hex depth, usable depth), so the 1/2-inch No. 51 rows (14 to 32 mm, L 83 mm, read 10 Dec 2026) went in with the same mapping and their page as the source. The ratchet's swing beyond the 509/5 extension is a conservative 270 mm envelope, stated as such.

`study/check_board_draft.py` depends on two local artefacts agreeing: the CAD bundle `v10/cad/cache/board-history.zip` (not in git) and the published `FOLDING_BOARD_V9_FINAL.html`. When their designs differ, the release archive is never written and the check fails with "The published assembly source for this revision is unavailable." The check now names both designs before it runs, `board_draft.derive` says why, and it runs with the board fixtures (`check_builder.py --include-board`).

## 2026-12-10 — what a merge does not carry, and a gate that only sees its own checks

A git merge carries only tracked files. The stress maps, per-case loads, mesh files, CAD exports, guide plan and review packs are git-ignored, so a page built in a lane worktree silently lacked them: a review page read STRESS 22/22 with no stress maps and no per-case loads, and it was merged without opening the stress view. Three fixes held up: `build8.py` refuses to write a page whose counted stress run lacks its maps or loads; `study/prepare_lane_inputs.sh` gives a lane main's ignored outputs before it builds; `study/sync_lane_outputs.sh` brings the lane's outputs for the same design hash into main after the merge (it refuses on any other hash). Before merging a page, open the views it claims, not only its header.

A release gate knows only the checks it reads. The public tray fix left the gate empty for design 36ffa03b while an independent order review of the same frame, screws and guide had 66 confirmed findings in a fix campaign. The findings became a hold record for the affected designs (`study/mechanical_holds.json`), and a refused release now leaves `ORDER/ON_HOLD.txt` beside the files of the previous release, so a folder that looks complete cannot be ordered from by mistake.

Comparing fabrication files across revisions needs the stamps removed: DXF headers carry `$TDCREATE`, the OBJECTS section carries the writer's version and time, and every drawing's title block carries the first 12 characters of the design hash. STEP `DATA;` sections, DXF entities with the version-and-time lines removed, and `pdftotext` text with the hash removed compared equal for all 98 geometry files and 53 drawings of an unchanged kit.

## 2026-12-10 — the order review's fixes

Fastener data must be the standard the order buys. The CAD drew the M10 and M12 hex bolts and nuts to ISO 4014 / 4032 (16 and 18 across flats) while every order line bought DIN 931 / 933 / 934 / 985 (17 and 19), so the guide named 16 and 18 mm sockets that fit no ordered part and its torque-wrench access was checked with the wrong socket (order review, 10 Dec, fasteners:F4). The library now carries the ordered sizes, screws8 their bearing faces, and the torque-wrench code takes its socket size from the part.

Every nut needs the screw's full thread past it, not just its tip. A screw's end is chamfered to below its minor diameter, so a tip 0.4 mm past a nut leaves the nut's last thread unloaded; check8_holes allowed 0.35 mm although its own rule said 0.7. The rule is now past ≥ max(0.7, (d − d3)/2 + 0.2), with a stated exception beside the screw when a nut runs far below its proof load (fasteners:F9).

A pressed-in nut in a flat part must be on its drawing and in the quote. The grip end plates' PEM CLS-M6-2 was in the CAD but drawn as a plain hole, and the order text's wording ('one M6 nut pressed in') did not match the quote tool's pattern, so PCBWay would have quoted the plates without inserts (fasteners:F1). Drawings now label each pressed-in nut found by the nut itself, and the quote tool takes every insert count from drawings8.json and stops when the drawing PDF disagrees.

A fuse's interrupting rating is checked against what the source can drive into a short at the fuse, at the system's DC voltage. The personal kit's display fuse was first a PICO II 1 A (125 V DC, 300 A DC breaking); a 10S4P pack can drive an estimated 370-480 A into a short at the switch's output, so the fuse became a Littelfuse 0477.500MXEP (400 V DC, 1500 A), in the same 1 kA class as the 50 A main fuse (integration, 10 Dec; electrical:F4).

## 2026-12-10 — the personal kit's bay re-laid round its given parts

A disconnect that is parted in the hand needs the floor open under it, not only a free column in the CAD. The personal kit's XT90-S stood in the 11 mm passage in front of the battery, 5.8 mm of it over the front panel's bottom flange: with the pan off only 5.2 mm of that passage was open, so neither the pair nor its charge leads (W15) could come out. The flange of that panel now starts level with the front returns (6 mm shorter; the pan's seal is pressed 3 mm wide there, as the returns press it beside the legs), and both disconnects (the XT90-S and a new XT30 in the charge leads) fly at the pan on leads cut 25 mm longer than their routes. `study/hatch8.py` (mine_flying) lifts each one out of the box, checks every lead's cut length against the straight distance plus 10 mm, the grip outside (8 mm all round) and 15 mm to pull it apart along its axis.

A bought part with its cover on decides where it goes, and its leads decide what can share the space round it. The main fuse holder with its splash cap (53 mm) only fits standing on the switch's lid, cap up; its out lead then runs back under the HD75 and the switch, which needs its pins (6 mm over its base) 1 mm under the HD75's underside: at a base 2 mm higher the solver found no path. Four stiff leads (8 and 10 AWG) and two thin ones then share the 17 mm pocket in front of the switch: routed by priority, a thin lead took the only path an 8 AWG lead had. Give the stiffest leads that must pass a pocket the highest priority, and turn a connector over (its + cups low) when two of its leads would otherwise have to cross there.

A cable gland needs room on both sides of its wall. LAPP's 4-hole insert (SKINTOP DIX-M 20440) needs an M20 gland: 28 mm of body on one side and a locknut on the other. A grid probe of the bulkhead (y 100 to 124, z -68 to -20) found no place: behind it the belt guard, belt and pulley 21 mm away, the hatch lug and the left plate; in front the battery 3.3 mm away. Check a gland's body and locknut against the CAD before naming it; a one-cable closed grommet in its place is used outside its rating.

The VESC firmware starts to cut the current earlier while accelerating: its default 85 °C start, less 15 % of the way to 25 °C, is 76 °C (`mcconf_default.h`, `mc_interface.c`; the HD75's `hw_hd75.h` keeps the defaults). heat8 now holds the controller 10 °C under that. On its hook-and-loop alone the HD75 reached 79 °C; a 4 mm pad beside the strips and three 0.5 mm layers between the side plate and the rail bring it to about 60 °C (estimate).

Check which side of a joint an undrawn part sits on before measuring its room. In `B.HOLES` a screw's `p` is its head's seat and `a` points out of the joint, towards the head: the crown's fallback nuts belong along -a. A first probe put them along +a, above the heads, and reported them touching the yoke and the steering's centring die spring; listing the solids along the axis (the bearing's outer ring, its spacer, the crown) showed the side. `study/crown_nuts_room.py` now places the six washers, class 10 nuts and M5 x 30 tips under the crown and poses them through every collide8 motion: 1.5 mm from the fork legs, which turn with the crown, and at least 8.6 mm from every other part (the rear half, folded).

## 2026-12-11 — the final fix round's integration

A wording change in a wiring spec (a pin label, a wire's spec text) changes the solve's key, so the stored layout looks stale, but the solver is deterministic and its placement and routes read only geometry: re-solved into a scratch folder first (`wiring.solve.solve(design, scratch)`), the personal kit came back with every pose and route identical to the stored one (346 s), and only then was `wiring8.py solve mine` run for real. Never patch a label into `model/wiring/mine.json` by hand. A wire's gauge string is not wording: the placement weighs wires by it (`spec._awg_mm2`; '2 x 18 AWG' even reads as AWG 2), so it stays as solved.

A cut length in the cut list is the route plus 5 % plus 15 mm for two new ends. A part's own lead that keeps its factory ends (the HD75's phase leads with their bullets) needs only its route plus 5 %: the arrival check asked for 140 mm, more than the 125 mm the solve allows those leads, and a lead that fits would have read as too short. The same holds for a conductor that runs on past an in-line fuse: the cut list's `through_mm` gives it as one piece, and the steps and the thin-wire count must use that piece, not the two rows.

A pad squeezed by design pushes back on whatever holds the part. The HD75's 6 mm TG-A3500 squeezed to 4 mm (33 %) needs about 15 psi by t-Global's table (10 psi at 30 %, 30 psi at 42 %): about 59 N on its 574 mm² (heat8 reads the area from the CAD), against the two hook-and-loop strips (1236 mm²) that hold the HD75. Common hook-and-loop is held to roughly 5 to 10 psi (35 to 70 kPa) in tension, 43 to 87 N here (a general estimate: the strips' make is not known), so check the squeeze's force against the fastening, not only the squeeze against the maker's range.

## Bent sheet in the feature schema

The sheet-metal module told project agents to build integral flanges from sketch pads. A pad fused onto a plate makes the sharp-cornered box the board's own bent parts were once modelled as: no radius, metal thicker at the corner, nothing a shop can unfold. In the feature schema a `sweep` of a rectangular section centred on its path, with `bendRadius` = r + t/2, gives one sheet: every face is a plane or a cylinder, each bend is two coaxial cylinders of radius r and r + t, and the volume is the middle line's length times the section, less the holes. `v10/study/check_playbook.py` builds the module's own example (2 mm, R2 inside and R4 outside, the bend's axis at X 37) and refuses the two wrong forms: the same path with a zero `bendRadius` leaves a surface of revolution at the corner, and the pad-built L has no arc at all. The builder exports no flat pattern of a bent part: its drawing embeds a DXF only for a laser-cut flat blank, a profile base or a pad's or pocket's sketch, so a bent part's drawing carries its STEP alone, while the done gate asked a 1:1 DXF of every part whose process names sheet, laser or bend. PCBWay quotes a bent part from its 3D solid and develops the blank itself (its sheet cutting design guidelines: vector files for flat parts, a 3D solid for bent parts, one body a file), so the gate now takes the STEP alone when the part's process is bending and the drawing's inspection finds a bend in that STEP (`sheet_bends.py`: two coaxial cylinders, less than a whole turn, through the same angle over the same stretch of the axis). Whether a process is bending is decided once, by the router the drawing reads (`manufacturers.route` gives 'bend' for bend, bending, bent, press brake and folded sheet): a first version of the gate kept its own list without 'folded sheet', so a part made by 'Laser cut, folded sheet' got no DXF from its drawing and still owed one to the gate. `check_playbook.py` runs the module's example through it, with each of the module's bending words; a part cut flat, or a STEP with no bend, still needs its DXF. A flat-pattern export, for shops that ask for one, is still missing.
