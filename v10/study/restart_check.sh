#!/bin/bash
# restart_check.sh <code: a checkout or worktree> [port] : (12 Dec) the NEEDS YOU item 'The builder was updated' and its RESTART,
# end to end (check_restart_ui.mjs), on a scratch dashboard that runs a COPY of the code (an APFS clone in the scratch folder): the check edits
# modules of the copy, never the code under test. Never 8765, never the live data (ui_serve.sh clones it). The check starts its own consoles on
# that scratch data (console.py of the copy with the agent SDK Python, which never talks to a model unless a message is sent, and none is; and a
# fake one of an earlier build) and stops them by PID; the dashboard is stopped by its PID at the end. The check, ui_serve.sh and the fake console
# come from this script's folder (main's copies when ui_checks_all.sh runs it). Pictures in $UI_SCREENSHOTS (default: the scratch folder's shots).
# Exit 0 when the check passes.
set -u
CODE=$(cd "${1:?usage: restart_check.sh <code> [port]}" && pwd); P=${2:-8896}
[ "$P" = 8765 ] && { echo "REFUSED: 8765 is the live dashboard"; exit 2; }
T=$(cd "$(dirname "$0")" && pwd); S=${BOARD_UI_SCRATCH:-${TMPDIR:-/tmp}/board-ui}/restart_$P
MAIN=$(git -C "$T" worktree list --porcelain | awk 'NR==1{print $2}')
PY=${BOARD_AGENT_PYTHON:-$MAIN/v10/work/.venv/bin/python}          # (the console's own Python: the agent SDK)
[ -x "$PY" ] || { echo "the console's Python is missing: $PY (BOARD_AGENT_PYTHON=<it>)"; exit 2; }
lsof -nP -iTCP:$P -sTCP:LISTEN >/dev/null 2>&1 && { echo "port $P busy"; exit 2; }
rm -rf "$S"; mkdir -p "$S/code"
if ! cp -cR "$CODE/v10" "$S/code/" 2>/dev/null; then          # (12 Dec) an APFS clone: instant and no disk (a real copy of main's v10 was ~3.2 GB a gate)
  rm -rf "$S/code/v10"; rsync -a --exclude /v10/work/data "$CODE/v10" "$S/code/"
fi
rm -rf "$S/code/v10/work/data"          # (never a data folder: the dashboard runs on ui_serve.sh's scratch copy)
for d in docs suppliers; do [ -d "$CODE/$d" ] && cp -cR "$CODE/$d" "$S/code/"; done
cp -c "$CODE"/*.md "$S/code/" 2>/dev/null
# (the dashboard's PID: this shell's, kept through ui_serve.sh's exec of serve.py and serve.py's own re-run on RESTART)
bash -c 'echo $$ > "$0/serve.pid"; UI_REPO="$0/code" BOARD_UI_SCRATCH="$0" exec bash "$1/ui_serve.sh" "$2"' "$S" "$T" "$P" > "$S/serve.log" 2>&1 &
trap 'kill $(cat "$S/serve.pid" 2>/dev/null) 2>/dev/null' EXIT
for i in $(seq 1 90); do curl -s -o /dev/null "http://127.0.0.1:$P/p/folding-board/" && break; sleep 1; done          # (13 Dec: the board's page, at its project path)
UI_SCREENSHOTS=${UI_SCREENSHOTS:-$S/shots} nice -n 5 node "$T/check_restart_ui.mjs" "http://127.0.0.1:$P/" "$S/code" "$S/serve_$P/data" "$PY" "$(cat "$S/serve.pid")"
