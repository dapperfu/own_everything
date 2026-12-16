# The folding board and builder procedures

<!-- summary: The board's own procedures and the builder's dashboard, drawing, guide and review conventions. -->

These procedures belong to the folding board project and to agents that change the builder itself (its drawings, guides, reviews and dashboard). Read AGENTS.md, and the board's page or its check results in v10/out, for the board's current state.

Size aligned orthographic views from projected solid extents and allowances for dimensions. Check page bounds at print size and label a different pictorial scale. For a CAD timeline, regenerate each selected prefix with the production kernel and preserve the saved model. Verify the starting solid, an intermediate machining operation, the saved shape and an older revision. Attach a stable project, revision, component and feature when asking about a change.

Keep the working design visible in the project. Load the selected project into the shared CAD workspace and open the whole assembly by default. Keep the same component tree, viewport, tools and timeline when changing projects. Tie sketches, calculations, rejected options and check results to the saved revision. Keep a way to step through the revisions while viewing both the rough layout and assembled CAD. Verify that path in the dashboard before reporting the update.

For illustrated assembly steps, inspect the moving hardware from two camera angles in the main model. Check that the inset shows the same hardware, and that the insertion arrow meets its mating feature throughout playback. When checking manufacturing highlights, compare the rendered parts with the BOM for that exact revision and kit.

On macOS 26 with the Swift toolchain, the dashboard uses Apple SpeechTranscriber on the host. A new language may require downloading its public model. Set `CAD_SPEECH_OFFLINE_ONLY=1` to use only installed Apple models. Other hosts can install ffmpeg, ffprobe and whisper.cpp's `whisper-cli` and set `CAD_WHISPER_MODEL` to their local multilingual model file. The project generator receives the requested frame and locally produced transcript.

Launch long CAD rebuilds and analysis with `v10/work/job_run.py --project <project-id> --kind check --title <operation> -- <command>`. Publish the resulting geometry, drawing or measured finding to the same project revision. Verify its 3D view, Activity and revision selection by opening the project from the dashboard library.

On each revision of a connected assembly, show seated conflicts, blocked tool approaches and missing retention in Activity → Overview on the right. Link each finding to its revision, kit and illustrated step. The left BOM panel identifies parts, quantities and purchasing information and follows selection in the viewer. Recompute the guide after modifying the joint and retain the original result in its history.

Attach the actual review drawing or test PDF to its open BOM item using `python3 v10/work/projects.py attach-bom-pdf PROJECT REVISION TASK FILE --title "Review drawing" --kit mine`. Select `public` for that kit. The project keeps the exact document on that revision and shows its link next to the engineering finding. Add the source and uncertainty to the finding. Attaching evidence leaves the finding open.

Use a consistent wide/narrow line pair in overview, profile, feature and detail views. At A3, use 0.50 mm continuous visible edges and 0.25 mm dimension and extension lines, with arrowheads and a gap where extension lines leave the part. When an extremum is an entire edge, start the extension at the endpoint nearest the dimension line. Keep dimension strokes opaque and check their legibility in monochrome. Start part drawings with the orthographic views and an index to the detail sheets. For cut parts, follow with the complete oriented profile and its inspection dimensions. Key hole and slot positions and machining operations to the corresponding view in a ruled table with explicit axes, origin and units. Report slot positions and bend endpoints from the same left and bottom limits even when the exported DXF has an offset origin. Keep the exact register in its labeled DXF frame. Show an enlarged detail beside a full-part locator. Keep the exact element register at the back and the 1:1 DXF with the drawing. Match the projected perimeter and hole centres before transferring machining callouts between the STEP and DXF frames.

Locate each hole from the datum of the view that shows its axis end-on, with its diameter, through or blind depth, and thread; give an axis that no standard view shows end-on as a point and direction in the STEP frame. Dimension a revolved profile by its diameters and axial lengths from a datum end face, a pattern by its count and spacing, and each fillet by its radius.

Group independently installable receivers before loading removable contents when the paths still clear. Close outstanding retainers first. Check that the overall view and the joint close-up show the incoming piece, its receiving surface and the same direction of travel.

For a hand-authored assembly path, save the receiving station, participating part IDs and waypoints on the matching revision. Check every stroke against all components already installed at that station. A clear final seat alone does not establish an insertion path. Keep a blocked or unverified movement in the illustrated step and the Activity overview.

For a revision-bound assembly review in the BOM, publish the compiled plan, original mesh index, mesh binary and matching variant PDFs together with `v10/work/assembly_review.py`. Verify one moving step on desktop and phone, switch kit, and open the PDF from that view. If a straight torque tool is blocked, model the alternate entry, socket depth, working stroke and counterhold together at the actual station. For a taped enclosure, check the side plates before closing the end walls and recheck both subsequent wall transfers.

Identify every component in a motion or tool check by its full configuration-specific identifier. Load the solid for the chosen kit and mounting option. Test a point or volume that differs between configurations and assert the detector reports only the solid containing it.

For a temporarily held subassembly, name its receiving members and the part that captures it. Verify the guide builds those receivers, closes their mounting joints, transfers the supported unit and installs its retainer. Show the hardware on every receiving member it actually engages. Keep incompatible ordering constraints visible as a hold.

Check vertical load views against both the CAD up direction and the actual silhouette. In the assembly guide, check the installed pieces on both panels of a step. An approach can be clear while the seated part is clipped or incorrectly drawn through a receiver.
