# CAD generator trial briefs

Create a project with either generator. Upload the listed reference, save the brief when provided, then send the request through the project console. Each follow-up is a separate turn. The references and dimensions in these examples are synthetic.

Verify the result independently. Open the saved revision, reopen its STEP and DXF, and compare measurements to the original brief. Check the actual PDF and the full assembly or service stroke. For repeated components, edit a shared parameter and compare every occurrence and the previous revision. The tension coupon provides a known hand calculation for comparison with the displayed solver result.

The [exact inputs](briefs.json) include owner messages and reference filenames. A `projectNotes` entry records an intake note received during the specified follow-up, numbered from one. In the six-vial trial, submit that note while the first-article request is running. In **Brief**, open the active turn and check that its inputs stop at that request. The next turn should include the room-temperature check. Asking which samples to check must preserve the CAD revision and the previously agreed requirements.

The bench lever uses one mass measurement card for two loads. Enter each `ownerReadings` value in its original unit before sending the numbered follow-up. For the second reading, edit the existing answer in the project brief. Open **Original reading** in each resulting calculation to check its source.

## What to check

| Trial | Independent check |
| --- | --- |
| Adjustable document camera stand | Measure all nine lens positions from the actual desk and rear-base datums. Check the unobstructed 70° × 50° field, captive locks and stops, cable exit and removable carrier. Check the 2 N tug against the support polygon, available friction and the real center of mass. Verify the revised 3.0 kg limit with camera and ballast, the full travel between stations and the delivered bed files. |
| Steel setup puck nest | Reopen both STEP attachments. Measure the overlap of the two opposed planar faces and compare it with the force footprint in Analysis. At the nominal printed bore, check both limits of the owner’s puck diameter and sweep the full puck straight out of the pocket. The physical print still needs measurement. |
| Bench lever calibration | Check `mass × 9.80665 m/s² × 0.1200 m` for the two masses. The 2.5 lb weight gives 1.33446648 N·m. The replacement at 365 g gives 0.42953127 N·m. Verify that only the first result is tagged **Earlier owner reading** and that its source still shows 2.5 lb. |

Run `python v10/study/check_builder.py` from the repository root for the deterministic checks. Supply `--cad-python` and `--agent-python` for custom environments. The workspace fixture runs without provider accounts. It exercises Codex and, when installed, the Claude SDK. Real provider turns use the project console and the host's provider accounts. The [owner measurement regression](../check_project_measurement_quantities.py) follows both lever readings through their individual brief snapshots and source citations. For a print trial, use a test printer profile and inspect the resulting G-code before considering a physical print.

To check the files delivered by Manufacturing, download all bed ZIPs for the same project revision and kit. Run the following in the CAD Python environment, substituting the actual paths.

```sh
python v10/study/generator_trials/check_bed_downloads.py print-bed1.zip print-bed2.zip
```

This opens the exported binary STLs and measures every placement, height, bed margin and part-to-part spacing against the printable volume and setup file. Compare the reported copy count with the project's requested parts.

For a revision-bound delivery audit in a running builder, run the command below in the CAD Python environment with Poppler on the path. Substitute the project URL and revision. It downloads the public part PDFs, reopens each attached STEP, compares its enclosed volume with the actual viewer mesh for each occurrence, and checks whether the assembly PDF opens. Add `--part COMPONENT` to check a single drawing, or `--pose POSITION` to repeat the mesh comparison in another configuration. The command reports missing drawings and CAD/mesh discrepancies. Inspect dimensions, fits and manufacturing requirements separately.

```sh
python v10/study/generator_trials/check_project_downloads.py http://127.0.0.1:8765/p/PROJECT_ID/ --revision 1 --assembly
```
