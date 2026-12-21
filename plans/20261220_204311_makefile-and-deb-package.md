# Makefile and Debian package

Prompt: "makefile to run everything. 'make deb' target to install into /opt/own_everything/. Package everything. Add appropriate (in readme) package dependencies."

## TODO

- [x] Save this plan to `plans/` and commit it
- [x] `packaging/deb_name.sh`: the `.deb` filename from Git (`<name>[-<tag>]~git<YYYYMMDD>.<commit>[.dirty].deb`, packaging rule)
- [x] `packaging/test_deb_name.sh`: tests for the four filename rows, ancestor tag, several tags, missing Git
- [x] `packaging/own-everything`: launcher that runs the dashboard from `/opt/own_everything`, data in `~/.local/share/own_everything`
- [ ] `Makefile`: `run`, `venvs`, `check`, `ui-checks`, `page`, `service`, `deb`, `test`, `clean`, `help`
- [ ] README: `make` targets, the package and its Debian dependencies

## Questions (answered with defaults; the user asked for the work, not a review)

1. Package name? `own-everything` (Debian names take no `_`); install path `/opt/own_everything` as asked.
2. What goes in? Every tracked file except the agent rules (`.rules`, `.claude`, `plans/`, `CLAUDE.md`).
3. Where do projects live when `/opt` is read-only? `BOARD_WORK_DATA=~/.local/share/own_everything/data` set by the launcher.
4. Python venvs inside the package? No: 1.7 GB, platform specific. `make venvs` builds them in the checkout.
5. Hard dependencies? `python3 (>= 3.9)` only (the dashboard is stdlib).
6. Recommends? python3.12, python3.12-venv, poppler-utils, chromium, nodejs, ffmpeg (README's table).
7. Architecture? `all` (pure Python and data).
8. Debian `Version`? `0~git<YYYYMMDD>.<commit>`, or the tag without `v` when the commit is tagged.
9. A launcher on PATH? `/usr/bin/own-everything` links to `/opt/own_everything/bin/own-everything`.
10. A system service? No; `install_service.sh` stays a per-user choice.
11. Dirty tree? Built from the working tree, the filename gets `.dirty`.
12. Rebuild targets that write into `v10/` (check round, page) need the checkout, not `/opt`: documented.
