# Slicers

The builder slices with one engine: **Cura** (CuraEngine 5.6.0), run on your own computer through the open-source
[curaengine-slicer-api](https://github.com/makermate/curaengine-slicer-api). It is off by default. Settings > WORKSHOP > CURA SLICING >
Enable sets it up step by step: Docker, the download (its size is shown first), the slicer image, the slicer on `127.0.0.1`.

## Your printer's Cura profile

The slicer needs a profile of your printer. Cura makes one for any printer it knows:

1. In UltiMaker Cura, add your printer and pick its nozzle, material and quality.
2. File > Save Project… saves them in one `.3mf`.
3. Import that `.3mf` in the printer's settings here: Settings > WORKSHOP, the printer, *Import its slicer profile (.3mf)*.

The slicer reads the printer and extruder definitions and your quality settings from that file and keeps them as a reusable profile
(`POST /profiles/from-3mf`). The full steps: the repository's
[Profile Management Workflow](https://github.com/makermate/curaengine-slicer-api#profile-management-workflow).

## Adding a slicer later

Engines are data: `v10/work/slicers.py` lists each one with its `id`, `name`, `install` (how it reaches the computer: a Docker build
of its public source at a pinned commit for a platform, its sizes, its port and the health address that answers when it is up),
`adapter` (the module that sets it up and runs it, with `state()`, `status()` and `request(action)`: `workshop_cura.py` for Cura, which
takes its source, commit, platform, sizes, port and health address from its entry), `api` (what the workshop speaks to it) and
`profile` (how a person brings a printer's profile). Settings reaches the slicer through `slicers.adapter()`. Cura is the only entry
today. A new slicer is one entry, its adapter module and its API calls in `workshop.py`.
