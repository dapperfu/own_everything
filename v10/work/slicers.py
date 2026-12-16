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
To add a slicer: one entry here, its adapter module with the same two functions, and its API in workshop.py's slicing calls. Docs:
docs/SLICERS.md."""

CURA_SOURCE = "https://github.com/makermate/curaengine-slicer-api"

REGISTRY = (
    dict(id="cura", name="Cura (CuraEngine 5.6.0)",
         install=dict(kind="docker", source=CURA_SOURCE, commit="341951b7243cb69698ac0e014d786ec227a35d73",          # (its main on 12 Dec 2026)
                      platform="linux/amd64", downloadMB=400, diskMB=1000, port=8000, health="/version"),
         adapter="workshop_cura",
         api="curaengine-slicer-api",
         profile=dict(format=".3mf",
                      steps=("In UltiMaker Cura, add your printer and pick its nozzle, material and quality.",
                             "File > Save Project… saves them in one .3mf.",
                             "Import that .3mf in the printer's settings here."),
                      guide=CURA_SOURCE + "#profile-management-workflow")),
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
