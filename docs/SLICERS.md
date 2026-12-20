# Slicers

The builder slices with one engine: **Cura** (CuraEngine 5.6.0), run on your own computer through the open-source
[curaengine-slicer-api](https://github.com/makermate/curaengine-slicer-api). It is off by default. In Settings > Workshop > 3D printing >
Your printers, the Slicer's switch sets it up step by step: Docker, the download (its size is shown first), the slicer image, the slicer
on `127.0.0.1`.

## Your printer's Cura profile

The slicer needs a profile of your printer. Cura makes one for any printer it knows:

1. In UltiMaker Cura, add your printer and pick its nozzle, material and quality.
2. File > Save Project… saves them in one `.3mf`.
3. Import that `.3mf`: Settings > Workshop > 3D printing > Your printers, *Add a printer* or its *Replace its .3mf*.

That file gives the printer (its bed, nozzle, filament diameter and start G-code), the material it was saved with and your quality
settings. For each print the builder makes a slicer profile from it, the print's material and your settings (`POST /profiles/from-3mf`),
reads the profile back from the slicer and checks the sliced G-code against it before anything is sent to the printer. The full steps:
the repository's [Profile Management Workflow](https://github.com/makermate/curaengine-slicer-api#profile-management-workflow).

## Materials and settings

- **What a print is made of**: the material the design names, until the printer's page sets a bed's *Filament* (any of the printer's
  materials; its parts then print as prototypes in it, also after the next *Print*; their copies on other beds change too, asked first;
  its *+* adds a material). A part that is not 3D printed as designed starts in the printer's first material. Parts in different
  materials print on separate beds.
- **A printer's materials**: Settings > Workshop > 3D printing > Your printers, the printer, *Materials*. *Add a material* lists the ones
  Cura offers for that printer, and a Cura material file (`.xml.fdm_material`) adds any other. Each one shows its main values: nozzle and
  bed temperatures, fan, retraction and max flow; *More settings* finds the rest.
- **Where the values come from**: the material the `.3mf` was saved with keeps the values in that file. Any other material starts from
  [Cura's generic materials](https://github.com/Ultimaker/fdm_materials) (open data, CC0), with the values Cura gives your printer and
  its filament diameter. Your changes go on top, and *Back to …'s values* removes them. A material that took its values from another one
  (PLA-CF from Generic PLA) does not slice until you check them and choose *Use these values*; a flexible one such as TPU asks for its max
  flow first.
- **Any other setting of the printer**: the same printer, *Its settings*. *Find a setting* searches Cura's own names for its settings;
  one that lives somewhere else says where.
- **The settings of one project**: the printer's page, *Slicing*. *Detail* (a slider over its scale, 1 to 5: the layer height, from 1.5 to 0.5 times the printer
  profile's own, within 0.25 to 0.75 times the nozzle) and *Strength* (1 to 5: walls, top and bottom thickness, infill) each set several
  settings at once; a part the design marks load-bearing (Functional) never prints under its own recipe, whatever is chosen (its walls,
  top and bottom by thickness; nor in vase mode, with thinning or lightning infill). *More settings* holds 71 of Cura's settings in 11 groups (quality, walls, top and bottom, infill, material, speed, retraction, cooling, support,
  adhesion, special), each by its plain name, a picture for each option where one says it: a project's own values go over the printer's and
  the material's, and the material ones (temperatures, flow, cooling, retraction) are kept per material. The list is data
  (`v10/manufacturing/slicer_settings.json`, *panel*). A speed that would extrude more than the material's max flow, or, without one, more
  than the printer's own Cura profile does, is lowered to it (its row says so). The printer at the bottom of the panel (its name, its settings icon) opens the printer's own
  settings and materials. Slicing needs no printer: its connection shows once a bed is sliced.
- **Every setting reaches the print** (a profile the builder makes from the printer's `.3mf`): each slice asks the slicer for the profile's
  own values (`safe_profile=false`, curaengine-slicer-api since b03f637); only its centring and one extruder are the slicer's.
  `v10/study/check_slicing_settings.py` proves it with the real slicer on two printers: each setting the printer takes, changed alone,
  changes the G-code (a few with another one on first, such as supports for the support settings). A profile set by hand slices as it is,
  with the recipe's seven fields. An older slicer is refused: the printer's page then offers *Update the slicer*, which opens Settings > Workshop > Slicer.
- **The bed, the nozzle, the filament diameter and the start G-code** come only from the `.3mf`: change them in Cura, save the project
  again and use *Replace its .3mf*.

## Adding a slicer later

Engines are data: `v10/work/slicers.py` lists each one with its `id`, `name`, `install` (how it reaches the computer: a Docker build
of its public source at a pinned commit for a platform, its sizes, its port and the health address that answers when it is up),
`adapter` (the module that sets it up and runs it, with `state()`, `status()` and `request(action)`: `workshop_cura.py` for Cura, which
takes its source, commit, platform, sizes, port and health address from its entry), `api` (what the workshop speaks to it),
`profile` (how a person brings a printer's profile) and `settings` (the file naming every setting its engine reads, the values its image
sets on every slice, and the fields a slice request still carries). Settings reaches the slicer through `slicers.adapter()`. Cura is the
only entry today. A new slicer is one entry, its adapter module and its API calls in `workshop.py`; a new pin of the engine changes its
commit, its settings file and its values in that entry.

Both data files are generated. Cura's generic materials, from a checkout of
[fdm_materials](https://github.com/Ultimaker/fdm_materials) at a release tag:
`python3 v10/work/cura_materials.py --build <fdm_materials checkout> --tag <tag> --commit <sha> --products <Cura's resources/texts/product_to_id.json>`.
The names of the settings the pinned engine reads, from that Cura version's definitions:
`python3 v10/work/cura_materials.py --engine-keys <Cura's resources/definitions> --version <Cura version>`.
