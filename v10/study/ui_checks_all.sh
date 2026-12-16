#!/bin/bash
# ui_checks_all.sh [code: a checkout or a worktree] : every browser check of the builder, on scratch dashboards (never :8765, never the live data):
# check_needs_inplace, the UX checks (tasks, tree, selection, layout, look, menu, manufacturing, dialogs), the assembly view and the project analysis view,
# Compute (check_ux_compute.mjs, then check_compute.py on the server side: the scratch dashboard runs with BOARD_COMPUTE_MOCK=1, so only a mock server
# acts and nothing real is ever contacted), then the approvals, questions and workbench flows. The checks come from the main checkout: they hold the decisions already made, and a branch is tested
# against them, never against its own copies of them; a check that a branch adds (not in main yet) runs from the branch. A worktree has none of the
# gitignored stress maps (v10/out/cases/*.npz): main's are cloned in (APFS, instant), so the Analysis views draw.
# Run it on your worktree before you report a change to the builder; merge_gate.sh runs it before a merge. Uses UI_PORT (default 8992) and the three
# ports below it, and the fourth below it for restart_check.sh (12 Dec: 'The builder was updated' and RESTART on a copy of the code). About 30 minutes. Logs: $BOARD_UI_SCRATCH/run_<port> (default ${TMPDIR:-/tmp}/board-ui). Exit 0 only when every check passes.
set -u
MAIN=$(git -C "$(dirname "$0")" worktree list --porcelain | awk 'NR==1{print $2}')
CODE=$(cd "${1:-$MAIN}" && pwd); T=$MAIN/v10/study; cd "$MAIN"          # (the checks run from the main checkout, as they always have)
P=${UI_PORT:-8992}; S=${BOARD_UI_SCRATCH:-${TMPDIR:-/tmp}/board-ui}; O=$S/run_$P; rm -rf "$O"; mkdir -p "$O"
for p in $P $((P-1)) $((P-2)) $((P-3)) $((P-4)); do
  [ "$p" = 8765 ] && { echo "REFUSED: 8765 is the live dashboard"; exit 2; }
  lsof -nP -iTCP:$p -sTCP:LISTEN >/dev/null 2>&1 && { echo "port $p busy (UI_PORT=<another> chooses others)"; exit 2; }
done
echo "code: $CODE · checks: $T · logs: $O"
has_maps() { [ -n "$(find "$1/v10/out/cases" -name '*.npz' -print -quit 2>/dev/null)" ]; }          # (the maps sit in cases/<front|rear|plain>/<case>.npz)
if [ "$CODE" != "$MAIN" ] && has_maps "$MAIN" && ! has_maps "$CODE"; then
  mkdir -p "$CODE/v10/out" && { cp -cR "$MAIN/v10/out/cases" "$CODE/v10/out/" 2>/dev/null || cp -R "$MAIN/v10/out/cases" "$CODE/v10/out/"; } && echo "main's stress maps cloned into $CODE/v10/out/cases (gitignored)"
fi
if [ "$CODE" != "$MAIN" ] && [ -d "$MAIN/v10/cad" ] && [ ! -d "$CODE/v10/cad" ]; then          # (12 Dec) the CAD outputs (gitignored, ~380 MB): without them the tablet MECHANISMS check fails in a worktree
  { cp -cR "$MAIN/v10/cad" "$CODE/v10/" 2>/dev/null || cp -R "$MAIN/v10/cad" "$CODE/v10/"; } && echo "main's CAD outputs cloned into $CODE/v10/cad (gitignored)"
fi
# main's copy; a check the branch adds runs from the branch; UI_ACCEPT="check_x.mjs ..." uses the branch's copy of a changed check, only after the
# coordinator has read that change against the decisions already made (merge_gate.sh lists every changed check)
chk() { case " ${UI_ACCEPT:-} " in *" $1 "*) if [ -f "$CODE/v10/study/$1" ]; then echo "$CODE/v10/study/$1"; return; fi;; esac
  if [ -f "$T/$1" ]; then echo "$T/$1"; elif [ -f "$CODE/v10/study/$1" ]; then echo "$CODE/v10/study/$1"; fi; }
[ -n "${UI_ACCEPT:-}" ] && echo "the branch's own copies, accepted after review: $UI_ACCEPT"
( BOARD_COMPUTE_MOCK=1 UI_REPO=$CODE BOARD_UI_SCRATCH=$S bash "$T/ui_serve.sh" $P > "$O/serve.log" 2>&1 & )          # (in a subshell: stopping it at the end prints no "Terminated")
trap 'pkill -f "serve.py --port $P" 2>/dev/null' EXIT
for i in $(seq 1 90); do curl -s -o /dev/null "http://127.0.0.1:$P/p/folding-board/" && break; sleep 1; done          # (13 Dec: the board's page, at its project path; '/' opens the Projects page)
U="http://127.0.0.1:$P/"; PNG=$(ls "$MAIN"/v10/out/*.png | head -1)
run() { local n=$1; shift; nice -n 5 "$@" > "$O/$n.log" 2>&1; echo "rc=$?" >> "$O/$n.log"; }
run needs node "$(chk check_needs_inplace.mjs)" "$U"
BOARD_WORK_DATA=$S/serve_$P/data BOARD_WORK_EVENTS=$S/serve_$P/events.jsonl python3 "$T/seed_tasks_ui.py" "$PNG" "$S/serve_$P" > "$O/seed.json" 2> "$O/seed.err"          # (12 Dec: the scratch dashboard's own event log; unset, the seeded mock approvals went into the live one)
run tasks node "$(chk check_ux_tasks.mjs)" "$U" "$O/seed.json"
UX=$( (ls "$T"/check_ux_*.mjs "$CODE"/v10/study/check_ux_*.mjs) 2>/dev/null | xargs -n1 basename | sed 's/^check_ux_//;s/[.]mjs$//' | grep -vxE 'tasks|compute' | sort -u | tr '\n' ' ')          # (every UX check in main or in the branch; compute runs last on this dashboard, below)
for c in $UX; do f=$(chk check_ux_$c.mjs); [ -n "$f" ] && run $c node "$f" "$U"; done
run assembly node "$(chk check_assembly_view.mjs)" "${U%/}"
run analysis_view node "$(chk check_project_analysis_view.mjs)" "${U}p/242e8009a6cf0e091c3f/" "${U}p/c40265cef1f317115fef/"          # (12 Dec: its own log; check_ux_analysis writes analysis.log)
f=$(chk check_ux_compute.mjs); [ -n "$f" ] && run compute node "$f" "$U"          # (last on this dashboard: it adds servers and runs one on the mock)
f=$(chk check_compute.py); [ -n "$f" ] && run computepy python3 "$f"          # (its own throwaway data folder)
pkill -f "serve.py --port $P" 2>/dev/null; trap - EXIT
UI_REPO=$CODE BOARD_UI_SCRATCH=$S run approvals bash "$T/ui_check.sh" approvals $((P - 1))
UI_REPO=$CODE BOARD_UI_SCRATCH=$S run questions bash "$T/ui_check.sh" questions $((P - 2))
UI_REPO=$CODE BOARD_UI_SCRATCH=$S run workbench bash "$T/ui_check.sh" workbench $((P - 3))
f=$(chk restart_check.sh); [ -n "$f" ] && BOARD_UI_SCRATCH=$S UI_SCREENSHOTS=$O/shots_restart run restart bash "$f" "$CODE" $((P - 4))          # (12 Dec) its own copy of the code and port
bad=0
for n in needs tasks $UX assembly analysis_view compute computepy approvals questions workbench restart; do
  [ -f "$O/$n.log" ] || continue
  r=$(grep -h '^rc=' "$O/$n.log" | tail -1); echo "$n: $(grep -c '^PASS' "$O/$n.log") passed, $(grep -c '^FAIL' "$O/$n.log") failed ($r)"
  [ "$r" = rc=0 ] || { bad=1; grep -hE '^FAIL|Error|Timed out' "$O/$n.log" | head -5 | cut -c1-240 | sed 's/^/   /'; }
done
[ $bad = 0 ] && echo "ALL PASS" || echo "FAILED (logs: $O)"; exit $bad
