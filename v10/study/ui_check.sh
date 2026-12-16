#!/bin/bash
# ui_check.sh approvals|questions|workbench [port] : one browser flow against a fresh scratch dashboard (never 8765, never the real data folder).
# UI_REPO=<a worktree>: test that code; the data and the order files always come (read only) from the main checkout. Its folder:
# $BOARD_UI_SCRATCH/<mode>_<port> (default ${TMPDIR:-/tmp}/board-ui), one per port, so parallel runs never delete each other's.
set -u
MODE=${1:?usage: ui_check.sh approvals|questions|workbench [port]}; PORT=${2:-8781}
[ "$PORT" = 8765 ] && { echo "REFUSED: 8765 is the live dashboard"; exit 2; }
MAIN=$(git -C "$(dirname "$0")" worktree list --porcelain | awk 'NR==1{print $2}')
R=${UI_REPO:-$MAIN}; V=$R/v10; LIVE=$MAIN/v10; T=$MAIN/v10/study          # (the flows themselves come from the main checkout: they hold the decisions already made)
S=${BOARD_UI_SCRATCH:-${TMPDIR:-/tmp}/board-ui}/${MODE}_$PORT
rm -rf "$S"; mkdir -p "$S/data" "$S/reg" "$S/repo/v10/study" "$S/shots"
rsync -a --exclude projects --exclude quote_browser --exclude '*_res' --exclude serve.log --exclude jobs --exclude approvals --exclude 'events*.jsonl' "$LIVE/work/data/" "$S/data/"
echo '{}' > "$S/repo/v10/study/joint_approved.json"
# (11 Dec) pictures are served only from the folders in data/watch.json: this copy also lists this scratch folder
[ -f "$S/data/watch.json" ] && /usr/bin/python3 - "$S/data/watch.json" "$(cd "$S" && pwd -P)" <<'PY'
import json, sys
p, s = sys.argv[1], sys.argv[2]
d = json.load(open(p))
d['roots'] = [r for r in d.get('roots', []) if r.get('label') != 'uiscratch'] + [dict(label='uiscratch', path=s)]
json.dump(d, open(p, 'w'))
PY
export BOARD_WORK_DATA="$S/data" BOARD_WORK_EVENTS="$S/events.jsonl" BOARD_QUOTE_REGISTERS="$S/reg" BOARD_DECISION_ROOT="$S/repo" BOARD_SUPPLIER_CACHE="$S/supplier-cache" \
       BOARD_APPROVALS_OFFLINE=1 BOARD_QUOTE_DRIVERS=none BOARD_GENERATOR_PYTHON=/usr/bin/false BOARD_QUESTIONS_TIMER=off BOARD_JOB='' UI_SCREENSHOTS="$S/shots"          # (13 Dec, NEXT 2.4: the catalog's throw-away copy, as ui_serve.sh)
lsof -nP -iTCP:$PORT -sTCP:LISTEN >/dev/null 2>&1 && { echo "port $PORT busy"; exit 2; }
if [ "$MODE" = questions ] || [ "$MODE" = workbench ]; then
  PNG=$(ls "$LIVE"/out/*.png 2>/dev/null | head -1); [ -n "$PNG" ] || PNG=$(find "$V/page" -name '*.png' | head -1)
  BOARD_CAD_PYTHON=$(/usr/bin/python3 "$V/work/local_settings.py" BOARD_CAD_PYTHON 2>/dev/null || echo "$HOME/.venvs/boardcad/bin/python") /usr/bin/python3 "$V/study/seed_questions_ui.py" "$PNG" > "$S/seed.json" || { echo SEED FAILED; exit 3; }
fi
( cd "$R" && exec /usr/bin/python3 v10/work/serve.py --port $PORT --no-browser --no-lan > "$S/serve.log" 2>&1 < /dev/null & )          # (in a subshell: stopping it prints no "Terminated")
trap 'pkill -f "serve.py --port $PORT" 2>/dev/null' EXIT
for i in $(seq 1 60); do curl -s -o /dev/null "http://127.0.0.1:$PORT/p/folding-board/" && break; sleep 0.5; done          # (13 Dec: the board's page, at its project path)
A="$LIVE/ORDER/4 OPTION plain rear plates/right_plate_PLAIN.step"; B="$LIVE/ORDER/4 OPTION plain rear plates/left_plate_PLAIN.step"; P="$LIVE/ORDER/3 3D-printed parts/radio_window.pdf"
if [ "$MODE" = approvals ]; then node "$T/check_approvals_ui.mjs" "http://127.0.0.1:$PORT/" "$A" "$P" "$B"; rc=$?
elif [ "$MODE" = workbench ]; then node "$T/check_workbench_ui.mjs" "http://127.0.0.1:$PORT/" "$(/usr/bin/python3 -c "import json;print(json.load(open('$S/seed.json'))['project'])")"; rc=$?
else node "$T/check_questions_ui.mjs" "http://127.0.0.1:$PORT/" "$S/seed.json" "$PNG"; rc=$?; fi
echo "exit $rc · screenshots: $S/shots"; exit $rc
