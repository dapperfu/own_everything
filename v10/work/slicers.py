"""slicers.py (12 Dec 2026) — the slicer engines the workshop can set up and slice with, described as data.

(12 Dec) Only Cura (CuraEngine) for now, built so that the community can add more slicers later: the registry holds one engine
today. Each entry says:
  id, name   how the platform and the page name it
  install    how it reaches the user's computer: kind 'docker' (its public source at a pinned commit, built for a platform, its sizes said
             before the download, the port it serves on and the address that answers when it is up); the adapter reads them from here
  adapter    the module that sets it up and runs it, with state() (its saved phase), status() (the page's view: its steps, phase and words)
             and request(action) (enable, consent, disable, check): workshop_cura.py for Cura. Settings reaches it through adapter()
  api        the HTTP interface the workshop speaks to it (workshop.py: profiles from a .3mf, slice start, status, result)
  profile    how a person brings their own printer's profile: the file it reads, short steps for the page, and the full guide
  settings   what its engine takes as settings: the file naming every setting the pinned engine reads (others are hidden from editing:
             it would ignore them), the values its image forces on every slice (shown locked: an edit would never reach a print), and the
             fields a slice request still carries; every other setting reaches it in a profile made for the job (workshop.ensure_profile)
To add a slicer: one entry here, its adapter module with the same two functions, and its API in workshop.py's slicing calls. A new pin of the
engine changes its commit, its settings file and its forced values here, nothing else. Docs: docs/SLICERS.md."""

CURA_SOURCE = "https://github.com/makermate/curaengine-slicer-api"

REGISTRY = (
    dict(id="cura", name="Cura (CuraEngine 5.6.0)",
         install=dict(kind="docker", source=CURA_SOURCE, commit="b03f63751a101cb41b211dc4df6cb904989b3cec",          # (19 Dec 2026: its safe_profile option)
                      platform="linux/amd64", downloadMB=400, diskMB=1000, port=8000, health="/version"),
         adapter="workshop_cura",
         api="curaengine-slicer-api",
         profile=dict(format=".3mf",
                      steps=("In UltiMaker Cura, add your printer and pick its nozzle, material and quality.",
                             "File > Save Project… saves them in one .3mf.",
                             "Import that .3mf in the printer's settings here."),
                      guide=CURA_SOURCE + "#profile-management-workflow"),
         # (19 Dec) a slice sent with safe_profile=false (workshop.profile_fields) gets only the structural settings of the image's
         # resources/quality/claw3d/safe_normal.inst.cfg over the profile, the others only where the profile has none (a newer Cura's
         # project lacks two the engine reads): every setting a person changes is the profile's own (before b03f637 it forced six more)
         settings=dict(engineKeys="cura_engine_keys.json",
                       forced=dict(center_object=True, machine_extruder_count=1),
                       perSlice=("run_bed_autocalibration", "safe_profile"))),
)


def get(sid="cura"):
    for entry in REGISTRY:
        if entry["id"] == sid:
            return entry
    raise LookupError("No slicer " + str(sid) + " in this builder.")


def adapter(sid="cura"):
    """the module that sets this slicer up and runs it"""
    import importlib
    return importlib.import_module(get(sid)["adapter"])


def public(sid="cura"):
    """what the page shows of a slicer: its name and how to bring a printer's own profile"""
    entry = get(sid)
    return dict(id=entry["id"], name=entry["name"], source=entry["install"]["source"], profile=dict(entry["profile"], steps=list(entry["profile"]["steps"])))
