"""Run the CAD builder's independent regression fixtures from any checkout."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import os
import shutil
from pathlib import Path
import subprocess
import sys
import tempfile
import time

STUDY = Path(__file__).resolve().parent
WORK = STUDY.parent / "work"
sys.path.insert(0, str(WORK))
from cad_history import cad_python

AGENT_CHECKS = {"generator_queue", "project_workspace", "hook_tags", "hook_waiting", "answer_followup", "assembly_planner", "page_reader", "approvals", "agent_cad_tools", "typed_questions", "turn_flow", "quote_drivers",
                "confirmed_final", "console_brief", "slicer_registry",          # (12 Dec)
                "login_guard", "agent_shells", "turn_task", "bom_xlsx",          # (12 Dec: the login guard, which agents have a shell, a turn as a task, the BOM workbook)
                "gcode_ready", "slicer_setup", "supplier_choice",          # (11-12 Dec checks that no list ran)
                "brief_agent_folder",          # (12 Dec, NEXT 4.1b: the brief agent's own folder)
                "supplier_catalog_source", "component_progress",          # (12 Dec, NEXT 2.4: the catalog's one source is the suppliers repository; JLCPCB's provider.json read from the catalog in use)
                "page_sources",          # (13 Dec: a server not restarted after a merge serves the pages of its own code)
                "phone_landing",          # (13 Dec: a paired phone opens the Projects page, this Mac what it opened before)
                "pwa",          # (13 Dec: the builder installs as an app on a phone, a PWA; an installed app pairs with the code under the QR)
                "new_project",          # (13 Dec: a new project from what is sent, named by the brief agent, renamed by the owner; Delete)
                "quit_stops_agents",          # (15 Dec: quitting the builder stops its agents)
                "start_lock",          # (16 Dec: a start or RESTART during an agent's CAD step reads only, never waits on its write lock)
                "questions_skip", "owner_place",          # (16 Dec: Skip and answers in words from the question pop-up; where the owner is, only when it matters)
                "joint_model",          # (18 Dec: joints read the earlier station axes alike, refuse what projects cannot take yet, pose as worked by hand)
                "cura_settings"}          # (16 Dec: a Cura project's settings read, resolved and folded as Cura does; its materials from Cura's own data)
CAD_CHECKS = [
    "project_brief", "project_import", "operating_positions", "field_of_view", "support_stability", "feature_timeline", "profile_dimensions", "sketch_pad", "component_instances", "component_removal",
    "dashboard_document", "project_cad", "cad_undo", "part_drawing", "conical_relief", "drawing_notes", "perimeter_dimensions", "closed_channels",
    "guide_projection", "guide_jobs", "assembly_pdf_depth", "native_shoulders", "fastening", "service_loads", "continuous_sweep", "adjustment_travel",
    "calculation_trace", "analysis_result_links", "project_analysis_panel", "project_measurement_quantities", "stress_section", "native_stress", "project_print_plan", "fdm_recipe",
    "workshop", "chat_artifacts", "manufacturers", "sourcing", "purchase_documents", "cut_stock", "sheet_stock", "guide_fasteners", "installed_fit", "video_narration", "wiring_guide", "designed_fit", "guide_merges", "done_gate", "design_step",
    "feature_3d", "cad_script", "drawing_3d", "project_render", "part_roles", "authored_guide", "quote_scope",
    "wiring_cad_ids",          # (12 Dec, NEXT 5.1: a kit's wiring parts are its CAD parts)
    "example_edition",          # (12 Dec, the release: the published edition holds only the public kit)
    "playbook",          # the project agent's playbook: its modules load and stay true (check_playbook.py says what it proves)
    "printer_materials", "print_tool_materials",          # (16 Dec: a printer's materials and settings, each slice from a profile made for it; the agent's same actions)
    "board_joints",          # (18 Dec: the board's joints give its frames, and a person reaches only poses the clash check ran)
    "project_joints",          # (18 Dec: projects save and serve joints; the earlier adjustments still save, as the same stations and signatures)
    "requirements",          # (18 Dec: each requirement in numbers with the check that proves it; a stale or missing check never shows as met)
    "stress_assembly",          # (18 Dec: a stress study of several touching parts, bonded where they touch, one material per part)
    "stress_study",          # (18 Dec: the study form through the agent's static_study tool, its record and page fields; the old form still taken)
    "stress_known_answers",          # (18 Dec: the stress study against textbook answers: beams, a bar, a plate with a hole, a thick tube, bonded blocks, self-weight)
    "process_rules",          # manufacturing rules for 3D printing and CNC milling: known parts give known verdicts, and nothing unmeasured passes
    "process_measuring",          # undercuts a side cutter reaches warn and closed-in surfaces fail; the milling size by material; one slow part holds up no other
    "cad_engine",          # (every cache of what the kernel makes names the CadQuery and OCP versions: another engine never gets its shapes)
    "exports",          # (a project's whole model and one part as STEP, STL, 3MF and GLB, read back by other readers)
    "chat_view",          # (parts put on a message carry the view they were seen in, to the agent; its render draws that view as the page did)
    "chat_view_words",          # (that render puts no words of its own on the screen, and names what it could not draw)
    "kernel_log", "kernel_log_store", "kernel_log_hooks",          # (every CAD kernel failure is logged in this copy only, with its input; nothing is sent)
]
BOARD_CHECKS = ["analysis_geometry", "assembly_sections", "assembly", "board_draft"]          # (10 Dec: board_draft needs the local CAD bundle and the published page of the same design)
NOT_HERE = {          # (12 Dec) the Python checks this runner leaves out, and why; any other check_*.py in no list is named at the end of a run
    "builder": "this runner",
    "compute": "ui_checks_all.sh runs it after the Compute browser check",
    "logins": "the login lane's own check (a throw-away keychain, Chrome): run by hand",
    "pcbway_signin": "the login lane's own check (a throw-away keychain, Chrome): run by hand",
    "slicer_e2e": "needs Docker and a built slicer image (--image, --profile, --stl)",
}
PENDING = {          # (12 Dec) listed above before the branch that adds it is merged: it runs from that merge on, and is named until then (any other listed check that is missing fails)
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    default_agent = WORK / ".venv/bin/python"
    parser.add_argument("--agent-python", default=str(default_agent) if default_agent.exists() else sys.executable)
    parser.add_argument("--cad-python", default=cad_python())
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--include-board", action="store_true", help="Also check the existing board release fixtures.")
    options = parser.parse_args()
    if options.jobs < 1:
        parser.error("--jobs must be positive")
    # Each fixture changes directory. Resolve from the invoking shell and preserve venv symlinks.
    for attr in ('agent_python', 'cad_python'):
        value = getattr(options, attr)
        executable = shutil.which(os.path.expanduser(value))
        if not executable:
            parser.error(f"Cannot execute interpreter {value}")
        setattr(options, attr, os.path.abspath(executable))
    waiting = [name for name in PENDING if not (STUDY / ("check_" + name + ".py")).is_file()]
    checks = [name for name in sorted(AGENT_CHECKS) + CAD_CHECKS if name not in waiting]
    if options.include_board:
        checks += BOARD_CHECKS
    for name in waiting:
        print(f"WAITING {name}: {PENDING[name]}", flush=True)

    def run(name):
        interpreter = options.agent_python if name in AGENT_CHECKS else options.cad_python
        script = STUDY / ("check_" + name + ".py")
        if not script.is_file():          # (12 Dec) a listed check that is gone fails: a deleted check never passes unnoticed
            print(f"FAIL {name}: listed in check_builder.py, but {script.name} is not in this checkout", flush=True)
            return 1
        start = time.monotonic()
        with tempfile.TemporaryDirectory(prefix="builder-check-") as tmp:
            env = dict(os.environ, BOARD_CAD_PYTHON=options.cad_python,
                       BOARD_WORK_DATA=str(Path(tmp) / "data"), BOARD_WORK_EVENTS=str(Path(tmp) / "events.jsonl"),
                       MPLCONFIGDIR=str(Path(tmp) / "mpl"), OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1",
                       PYTHONDONTWRITEBYTECODE="1", BOARD_QUOTE_DRIVERS="none", BOARD_QUOTE_OFFLINE="1")  # no fixture reaches a live quote form
            result = subprocess.run([interpreter, str(script)],
                                    cwd=STUDY, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        print(("PASS " if result.returncode == 0 else "FAIL ") + f"{name} ({time.monotonic() - start:.0f} s)", flush=True)
        if result.returncode:
            print(result.stdout, flush=True)
        return result.returncode

    with ThreadPoolExecutor(max_workers=options.jobs) as pool:
        results = list(pool.map(run, checks))
    failed = [name for name, code in zip(checks, results) if code]
    print(f"{results.count(0)}/{len(results)} checks passed." + (" Failed: " + ", ".join(failed) + "." if failed else "")
          + (" Waiting for their merge: " + ", ".join(waiting) + "." if waiting else ""))
    unlisted = sorted({p.stem[len("check_"):] for p in STUDY.glob("check_*.py")} - set(AGENT_CHECKS) - set(CAD_CHECKS) - set(BOARD_CHECKS) - set(NOT_HERE))
    if unlisted:          # (12 Dec, NEXT 4.4: two Python checks had failed unnoticed) a new check belongs in a list above, or in NOT_HERE with why
        print("NOT RUN, in no list of check_builder.py: " + ", ".join("check_" + n + ".py" for n in unlisted))
    return int(any(results))


if __name__ == "__main__":
    raise SystemExit(main())
