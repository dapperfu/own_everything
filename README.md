# Own Everything

Design the things you want to own with an AI agent, and get everything you need to make them: the 3D model (CAD), the checks and stress
tests, the parts list with shops and prices, drawings for the shops, and an assembly guide. It runs on your own computer. What you write to
the agent (your messages, a saved brief and its pictures) goes to the model's provider at once, as it does in Claude Code or Codex; anything
an agent wants to send anywhere else (a quote upload, a form on a shop's website) waits for your OK.

![The builder with its example project, Universal Commuter](docs/screenshot.png)

## See it work

The example project, the Universal Commuter (a folding electric board), from a request in the chat to an assembly guide (a replay of how
it was made; the screens change from release to release):

**Design.** From a request in the chat, the agent draws the board's side profile, then builds the 3D model section by section and folds it.

![Design: from a request in the chat, the agent draws the board's side profile, then builds the 3D model section by section and folds it](docs/media/01-design.gif)

**Stress test.** Every load case runs on the model; all 55 pass, shown as a colour map of how loaded each part is.

![Stress test: every load case runs on the model; all 55 pass, shown as a colour map of how loaded each part is](docs/media/02-stress.gif)

**Manufacturing.** Every part sorted by how it is made (laser cut, laser cut and bent, 3D printed, bought), with the cost.

![Manufacturing: every part sorted by how it is made (laser cut, laser cut and bent, 3D printed, bought), with the cost](docs/media/03-manufacturing.gif)

**Assembly.** The guide puts the board together step by step, from the parts to the finished board.

![Assembly: the guide puts the board together step by step, from the parts to the finished board](docs/media/04-assembly.gif)

## What is in it

- **The dashboard** (`v10/work/serve.py`): a page in your browser with your projects. Each project has its 3D model, its checks, its
  parts and how to make or buy them, and a chat with the agent that designs it.
- **The agent** (Claude through the Claude Agent SDK, or Codex) writes the CAD in Python ([CadQuery](https://cadquery.readthedocs.io)),
  runs the checks, and asks you only for what only you know: a measurement, a choice.
- **Approvals.** A quote upload to a shop, a form on a website, a decision about the design: each one waits in Activity until you approve it.
- **The making methods** (`v10/manufacturing`): 3D printing, laser cutting, sheet metal and more, with a catalog of suppliers (`suppliers/`).
- **The example project: Universal Commuter** by Own Everything, a folding electric board for the daily commute, built from parts anyone
  can buy and flat-cut or bent metal, screwed together. Its CAD, checks, stress results, parts list and assembly guide come with it.
- **The checks** (`v10/study`): the browser checks and the Python checks that hold every decision made so far.

## Quick start

You need Python 3.9 or newer for the dashboard. Nothing else to install for this part.

```sh
git clone https://github.com/makermate/own_everything.git own-everything
cd own-everything
python3 v10/work/serve.py
```

Open http://127.0.0.1:8765/: the Projects page opens; it lists your projects and the example, Universal Commuter. The first start makes the
data folder `v10/work/data` (git ignores it: your projects stay on your computer). Stop the dashboard with Ctrl-C.
`python3 v10/work/serve.py --help` lists its options (another port, no Wi-Fi listener with `--no-lan`).

### Create a project

On the Projects page press **New project**: show what you want with the camera (a tap takes a photo, holding it records a video while you
explain) or choose pictures and files, add a few words if you like, and send. The agent's model writes the project's name and its brief
(the requirements) from what you sent; click the name to change it, and add to the brief at any time: words, photos, videos, measurements.
Send also starts the agent: the project opens on its 3D view, and the agent reads what you sent, says by when it expects the first model
and asks in the chat only what it must know. The name, the brief and the agent need the agent set up first (the next section).
On a phone over the Wi-Fi the browser has no live camera on a plain http page, so the shutter opens the phone's own camera.

### Let the agent design it

The agent needs two Python 3.12 environments, once:

```sh
# the CAD (about 1.7 GB): CadQuery, the meshers, the stress solver
python3.12 -m venv ~/.venvs/boardcad && ~/.venvs/boardcad/bin/pip install -r requirements.txt
# the agent: the Claude Agent SDK
python3.12 -m venv v10/work/.venv && v10/work/.venv/bin/pip install claude-agent-sdk==0.2.190
```

`requirements.txt` pins the versions this release was tested with, on **macOS on Apple silicon**. At those versions the CAD environment
also installs on Linux x86-64 with Python 3.12. It does not install on an Intel Mac (NLopt 2.11.0 has no package for it and no source to
build) or on Linux arm64 (Gmsh 4.15.2 has none for it either).

The agent runs on your own account. For Claude, set `ANTHROPIC_API_KEY` to your own API key from the
[Claude Console](https://console.anthropic.com), as the [Agent SDK quickstart](https://code.claude.com/docs/en/agent-sdk/quickstart)
describes. To use Codex instead, install the Codex command line, sign in to it, and pick Codex when you create the project
(`BOARD_CODEX_BIN` if it is somewhere unusual). A new project's agent starts with Send; after that, write to it in the project's chat.

### What else the tools use

| | macOS (Homebrew) | Linux (Debian, Ubuntu) |
|---|---|---|
| Python 3.12 | `brew install python@3.12` | `sudo apt install python3.12 python3.12-venv` (Ubuntu 24.04; elsewhere python.org) |
| PDF tools (drawings, reading PDFs) | `brew install poppler` | `sudo apt install poppler-utils` |
| Chrome (quotes, reading pages, the browser checks) | Google Chrome | `sudo apt install chromium` (or Google Chrome; `CHROME_BIN` for another place) |
| Node 22 or newer (the browser checks) | `brew install node` | from nodejs.org |
| ffmpeg (videos, optional) | `brew install ffmpeg` | `sudo apt install ffmpeg` |

On Linux the agent's CAD scripts run with resource limits only; on macOS they also run in the system sandbox ([SECURITY.md](SECURITY.md)). This first
release was tested on macOS; the Linux steps use the same tools but have not been run end to end yet.

### With make, and as a Debian package

`make help` lists every target. The usual ones: `make run` (the dashboard; `PORT=8800`, `ARGS=--no-lan`), `make venvs` (both Python 3.12
environments above), `make check` (the example's check round), `make ui-checks`, `make page`, `make service`.

`make deb` builds `build/deb/own-everything[-<tag>]~git<date>.<commit>[.dirty].deb` from the tracked files (it needs `git`, `dpkg-deb` and
`fakeroot`); `make install-deb` builds it and installs it with apt. It installs into `/opt/own_everything` and adds the command
`own-everything`, which starts the dashboard and keeps your projects in `~/.local/share/own_everything` (`/opt` is read-only for you).
The rebuild targets (`check`, `page`) write into `v10/`, so run them in a checkout, not in `/opt`. The Python environments are not in the
package: build the CAD one with `make cad-venv`, and the agent's one as root with
`sudo python3.12 -m venv /opt/own_everything/v10/work/.venv && sudo /opt/own_everything/v10/work/.venv/bin/pip install claude-agent-sdk==0.2.190`.

| Package relation | Debian packages |
|---|---|
| Depends | `python3 (>= 3.9)` |
| Recommends | `python3.12`, `python3.12-venv`, `poppler-utils`, `chromium` or `google-chrome-stable`, `nodejs (>= 22)`, `ffmpeg` |
| Suggests | `docker.io` (the slicer) |
| To build it | `git`, `dpkg-dev`, `fakeroot`, `make` |

## The example

Universal Commuter is the folding board in `v10/model` (its CAD), `v10/study` (its checks and studies) and `v10/out` (their results), with
the public kit: four removable packs, a controller and a charge port that anyone can buy. Its rear plates come in two shapes: plain (shown
first) and with the kickstand frame; the switch is in Design > Configurations. The page you open (`v10/FOLDING_BOARD_V9_FINAL.html`) and
its CAD history (`v10/cad/cache/board-history.zip`) were made from them by its check round, so it opens without the CAD environment.
The page's status line says what is still open on the design (a check, a stress case or a part to confirm): read it before you order anything.
Two things the page shows are worth knowing. The stress runs modelled the front panel with one cut-out more and a shorter bottom flange than the
panel the board is built with; `v10/study/public_kit.py` checks that the modelled panel lies inside the built one, so the runs hold for it. The board's
weight counts the packs at their listed 430 g and the kit's other parts by their volume (an estimate until they are weighed).

To check and rebuild it yourself (with the CAD environment above; about an hour, most of it the clash check):

```sh
python3 v10/parts/fetch_vendor_parts.py            # one bracket's CAD comes from its maker (Motedis), checked byte for byte
bash v10/study/check_all.sh                         # builds the CAD files and drawings, then runs every geometry and hand check
cd v10/page && BOARD_PAGE_WITHOUT_STRESS=1 ~/.venvs/boardcad/bin/python build8.py && cd ../..
```

Then restart the dashboard. The stress colours need the stress runs' maps, which are too large for the repository; run them yourself
(Optional, below) or build without them as shown.

**The files for the shops** (DXF, STEP, drawings) and the assembly guide's PDF are made on your computer, not stored here; only the order
list that Manufacturing reads is (`v10/ORDER/reviews/<design>/order_list.csv`). After the check round, `~/.venvs/boardcad/bin/python v10/study/order_pack8.py --review`
makes this design's whole review package in `v10/ORDER/reviews/<design>/` (the BOM's file links read it) and the page build above adds the guide's PDF to it;
`order_pack8.py` without `--review` makes the order itself in `v10/ORDER`, and refuses while the design has an open hold.

## Optional

- **Your settings.** What differs from one computer to the next (where your Claude Code sessions run, extra picture folders, your
  delivery country, a stress server for your own scripts) goes in one local file outside the repository: copy
  [`config.example.env`](config.example.env) to `~/Own-Everything-local/config.env` and edit it. `python3 v10/work/local_settings.py`
  shows every setting and where it comes from.
- **The slicer** for 3D printing: install Docker, then press Enable in Settings > Workshop. It downloads
  [curaengine-slicer-api](https://github.com/makermate/curaengine-slicer-api) at a pinned commit, builds it and runs it as a CuraEngine
  service on 127.0.0.1 (port 8000, or the next free one), each step with its progress.
- **Your 3D printer.** Settings > Workshop > 3D printing > Add a printer: its name and its slicer project (`.3mf` from Cura, Creality
  Print or OrcaSlicer). Its bed, nozzle and filaments come from the file; then type its IP to connect it (Klipper / Moonraker
  printers, such as the Creality K2), or press Find on my network.
- **A stress server.** The full stress runs need about 60 GB of memory. Add your own server in Settings > Compute (an SSH host, or a
  cloud machine started and stopped for each run, with a spending cap). On a Linux server install `requirements-server.txt`.
- **Start at login.** `bash v10/work/install_service.sh` installs a macOS LaunchAgent or a Linux systemd user service (`--print` shows it first).
- **Your phone.** Settings > Devices makes a one-time pairing link for a phone on the same Wi-Fi.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md): how changes are tested (`v10/study/ui_checks_all.sh`) and merged (`v10/study/merge_gate.sh`),
and the decisions the checks hold. Agents read [AGENTS.md](AGENTS.md) and the [CAD playbook](docs/CAD_PLAYBOOK.md).

## Licence

Two licences, both permissive: use it, change it, sell what you make with it, as long as the copyright and licence notices stay with it.

- **The code** (the builder, its checks and everything else not listed below): [Apache License 2.0](LICENSE). It is the common permissive
  licence for software, and it also grants the contributors' patent rights for their contributions, so a user cannot be sued over them.
- **The example's hardware design** (Universal Commuter's CAD in `v10/model`, its parts' data in `v10/parts`, its results in `v10/out`, and
  every file made from them: STEP, DXF, STL, drawings, the assembly guide and its page): [CERN Open Hardware Licence v2, Permissive
  (CERN-OHL-P-2.0)](LICENSE-HARDWARE). It gives the same freedom as Apache 2.0, written for hardware: it covers making, selling and
  modifying the physical product made from the design, which a software licence does not speak to.

Third-party parts and their licences: [NOTICE](NOTICE). Security: [SECURITY.md](SECURITY.md).
