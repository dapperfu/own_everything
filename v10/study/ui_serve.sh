#!/bin/bash
# ui_serve.sh <port> : a scratch dashboard that STAYS UP, for the browser checks and for probing by hand: never :8765, never the real data folder.
# Code from UI_REPO (default: the main checkout; a worktree to test that worktree's code). Data: an APFS clone (instant, copy-on-write) of the live
# v10/work/data INCLUDING the projects (the UX fixtures: kart 7da6624172abd9a7db09, tray 242e8009a6cf0e091c3f, camera mount c40265cef1f317115fef,
# clip 667627d5c232027d2909, empty f93aa664fc2e8e65f4c7: pages at /p/<id>/, the board at /p/folding-board/), minus the live approvals queue, job registry, tasks and browser
# profiles. No agents start (BOARD_GENERATOR_PYTHON=/usr/bin/false, BOARD_CONSOLE=off), nothing goes out (approvals offline, no quote drivers, printers looked for on 127.0.0.1 only), no LAN. Runs until killed.
# Its folder: $BOARD_UI_SCRATCH/serve_<port> (default ${TMPDIR:-/tmp}/board-ui).
# (13 Dec, NEXT 5.10) BOARD_MOCK_PRINTER_PORT=<port>: its Find looks for the checks' mock K2 there instead of 4408; run check_ux_bom_status with the same
# variable, so two runs at once never find each other's printer (the gate keeps 4408).
set -u
PORT=${1:?usage: ui_serve.sh <port>}
[ "$PORT" = 8765 ] && { echo "REFUSED: 8765 is the live dashboard"; exit 2; }
MAIN=$(git -C "$(dirname "$0")" worktree list --porcelain | awk 'NR==1{print $2}')          # (the main checkout holds the live data, also when this runs from a worktree)
R=${UI_REPO:-$MAIN}; LIVE=$MAIN/v10
S=${BOARD_UI_SCRATCH:-${TMPDIR:-/tmp}/board-ui}/serve_$PORT
lsof -nP -iTCP:$PORT -sTCP:LISTEN >/dev/null 2>&1 && { echo "port $PORT busy"; exit 2; }
rm -rf "$S"; mkdir -p "$S/data" "$S/reg" "$S/repo/v10/study" "$S/shots"
if [ -d "$LIVE/work/data" ]; then cp -cR "$LIVE/work/data/." "$S/data/" 2>/dev/null || cp -R "$LIVE/work/data/." "$S/data/"; fi          # (an APFS clone on a Mac, a plain copy elsewhere; a fresh clone has no data yet)
rm -rf "$S/data/approvals" "$S/data/jobs" "$S/data/tasks" "$S/data/quote_browser" "$S/data/logins" "$S/data/serve.log" "$S/data/projects/slicer-service"; mkdir -p "$S/data/approvals" "$S/data/jobs" "$S/data/tasks"          # (12 Dec: no live task either: a lane working tonight must not show in a check's Activity; no saved supplier login: this copy keeps its own in a throw-away keychain, logins.py)          # (14 Dec: nor this computer's own slicer, its state and its container: a copy's slicer starts off)
/usr/bin/python3 "$(dirname "$0")/fixtures_import.py" "$S/data"          # (13 Dec) the checks' fixture projects the live data lost at 21:28, put back in this copy only (fixtures_import.py)
echo '{}' > "$S/repo/v10/study/joint_approved.json"
# (11 Dec) the dashboard serves pictures only from the folders in data/watch.json: this copy also lists this scratch folder (a seeded task's picture lives here)
/usr/bin/python3 - "$S/data/watch.json" "$(cd "$S" && pwd -P)" <<'PY'
import json, os, sys
p, s = sys.argv[1], sys.argv[2]
d = json.load(open(p)) if os.path.exists(p) else {}
d['roots'] = [r for r in d.get('roots', []) if r.get('label') != 'uiscratch'] + [dict(label='uiscratch', path=s)]
json.dump(d, open(p, 'w'))
PY
touch "$S/.nofeed"          # (12 Dec) the live dashboard's picture feed skips this folder (screenshots, seeded pictures); this copy still serves it as its own root
# (13 Dec, NEXT 2.4) the supplier catalog: a throw-away copy of its own, in this folder and empty at each start (offline, so the builder's fallback
# serves): every Mac runs the checks on the same catalog, whether or not it has a copy of the suppliers repository, and this copy never reads or writes it
export BOARD_WORK_DATA="$S/data" BOARD_WORK_EVENTS="$S/events.jsonl" BOARD_QUOTE_REGISTERS="$S/reg" BOARD_DECISION_ROOT="$S/repo" BOARD_SUPPLIER_CACHE="$S/supplier-cache" \
       BOARD_APPROVALS_OFFLINE=1 BOARD_QUOTE_DRIVERS=none BOARD_PRINTER_DISCOVERY=127.0.0.1 BOARD_GENERATOR_PYTHON=/usr/bin/false BOARD_QUESTIONS_TIMER=off BOARD_CONSOLE=off BOARD_WATCH_SCAN=uiscratch BOARD_JOB='' UI_SCREENSHOTS="$S/shots"
echo "scratch dashboard: http://127.0.0.1:$PORT/  code: $R  data: $S/data  (kill this process to stop it)"
cd "$R" && exec /usr/bin/python3 v10/work/serve.py --port "$PORT" --no-browser --no-lan
