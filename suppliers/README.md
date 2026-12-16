# The builder's built-in supplier fallback

The supplier catalog lives in its own repository, https://github.com/makermate/own_everything_public_suppliers_list (private for now).
Suppliers add and change themselves there by pull request; its `CONTRIBUTING.md` says how. This folder is **not** the catalog.

The builder reads a copy of that repository kept on this computer, outside the builder (`v10/work/supplier_catalog.py`):

- **Where:** macOS `~/Library/Application Support/Own Everything/suppliers`, Windows `%LOCALAPPDATA%\Own Everything\suppliers`, Linux
  `~/.local/share/own-everything/suppliers` (`BOARD_SUPPLIER_CACHE`: another folder).
- **When:** on first use, on demand (`python3 v10/work/log.py suppliers refresh`), and once a day while the builder reads it.
- **How:** anonymously first, which is all a public repository needs. While it is private: a token you give the builder
  (`BOARD_SUPPLIER_CATALOG_TOKEN`), sent only to GitHub's API, or the GitHub CLI's own sign-in (`gh api`), which keeps its token to itself.
- **Checked:** every entry is validated before use (`python3 v10/work/log.py suppliers check`). A broken entry is refused with its reason,
  and the builder's own copy of it stands in when this folder has one.
- **Status:** `python3 v10/work/log.py suppliers status` says where the catalog came from, when, and what was refused.

This folder is the small fallback the builder uses when it has no copy and cannot reach the repository (a fresh install offline), and
in place of a repository entry that fails the check. It holds the 21 suppliers the builder's checks name: the 8 makers (247TailorSteel,
Dynamic Parts, JLCCNC, JLCPCB, Laserboost, Laserteile4you, PCBWay, SendCutSend) and 13 shops for Germany, the UK and the US. They were copied
from the catalog repository on 12 Dec 2026, laid out exactly as there and passing the same check.

It is not the whole catalog. Two checks need the repository's: `check_sourcing.py` (at least 60 shops) and `check_supplier_choice.py`.
They read a throw-away copy of this computer's copy, or fetch the repository into a throw-away folder (`v10/study/catalog_copy.py`),
so they never write your copy. On a computer with no copy they need the network, and `gh auth login` while the repository is private.
Without both they stop at once with the reason.

- `BOARD_SUPPLIER_CATALOG=fallback` reads only this folder.
- `BOARD_SUPPLIER_CATALOG=<folder>` reads a clone of the repository (a contributor's check before a pull request).
- `BOARD_SUPPLIER_CATALOG_OFFLINE=1` never fetches. Neither does `BOARD_APPROVALS_OFFLINE=1` or `BOARD_QUOTE_OFFLINE=1`, which scratch
  dashboards set. Any other run of the builder, including a check run without these, fetches the copy when it is missing or a day old,
  just as the dashboard does.

Change a supplier in the repository, not here. Update this copy only when the builder's checks need a supplier it lacks.
