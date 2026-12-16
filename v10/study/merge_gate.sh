#!/bin/bash
# merge_gate.sh <branch> : run before a branch of the builder is merged into main. It refuses a branch that does not contain main (made from an older
# main, it would undo what main holds), or whose worktree has uncommitted changes (the checks would test something else than what is merged); it
# names the checks the branch changes (review each against the decisions already made); then it runs main's browser checks on the branch's code (ui_checks_all.sh)
# and, at the same time, the builder's Python checks on the branch's code (check_builder.py: the agent SDK's Python and the CAD Python). It refuses the
# merge when either fails (12 Dec, NEXT 4.4: two Python checks had failed unnoticed since 11 Dec).
# The Python checks are main's copies too, check_builder.py and its list among them: a Python check tests the code beside it, so they run in a clone
# of the branch's files (APFS, instant: $BOARD_UI_SCRATCH/python_<UI_PORT>) with main's v10/study/check_*.py laid over the branch's. PY_ACCEPT="check_x.py ..."
# keeps the branch's copy of a changed one, only after the coordinator has read that change (the UI_ACCEPT rule); a check the branch adds runs once a list
# names it (the branch's list: PY_ACCEPT=check_builder.py), and until then the run names it NOT RUN.
# Python: BOARD_AGENT_PYTHON (default: main's v10/work/.venv), BOARD_CAD_PYTHON (default ~/.venvs/boardcad); GATE_PY_JOBS checks at a time (default 2).
# Logs: the browser checks' as ui_checks_all.sh says; the Python checks' in $BOARD_UI_SCRATCH/python_<UI_PORT>.log (default ${TMPDIR:-/tmp}/board-ui).
set -u
B=${1:?usage: merge_gate.sh <branch>}
MAIN=$(git -C "$(dirname "$0")" worktree list --porcelain | awk 'NR==1{print $2}'); cd "$MAIN"
git rev-parse --verify -q "refs/heads/$B" >/dev/null || { echo "no branch $B"; exit 2; }
git merge-base --is-ancestor main "$B" || { echo "REFUSED: $B does not contain main ($(git rev-parse --short main)). In its worktree run git merge main, keep main's behaviour in every conflict, commit, then run this again."; exit 1; }
W=$(git worktree list --porcelain | awk -v b="branch refs/heads/$B" '/^worktree /{w=substr($0,10)} $0==b{print w}')
[ -n "$W" ] || { echo "REFUSED: no worktree has $B checked out (the checks run on a worktree's files)"; exit 2; }
[ -z "$(git -C "$W" status --porcelain --untracked-files=no)" ] || { echo "REFUSED: $W has uncommitted changes; commit them first"; exit 1; }
CH=$(git diff --name-only "main...$B" -- 'v10/study/check_*.mjs' 'v10/study/ux_cdp.mjs' 'v10/study/ui_*.sh' 'v10/study/merge_gate.sh')
[ -n "$CH" ] && { echo "the branch changes these checks (main's copies are used; after reading a change against the decisions already made, UI_ACCEPT=\"<names>\" uses the branch's copy):"; echo "$CH" | sed 's/^/   /'; }
PY=$(git diff --name-only "main...$B" -- 'v10/study/check_*.py')
[ -n "$PY" ] && { echo "the branch changes these Python checks (main's copies run; after reading a change against the decisions already made, PY_ACCEPT=\"<names>\" uses the branch's copy):"; echo "$PY" | sed 's/^/   /'; }
S=${BOARD_UI_SCRATCH:-${TMPDIR:-/tmp}/board-ui}; mkdir -p "$S"; PL=$S/python_${UI_PORT:-8992}.log; PC=$S/python_${UI_PORT:-8992}
# (12 Dec, the first run: a plain copy is no checkout to the login guard, which knows a file by its place in a checkout, so check_login_guard refused 8 of
# its everyday cases there) a detached git worktree of the branch's commit (what is merged; the worktree is clean), removed at the end; then main's
# gitignored CAD outputs and stress maps, the only untracked files a branch's worktree holds
git worktree remove --force "$PC" >/dev/null 2>&1; rm -rf "$PC"; git worktree prune
git worktree add -q --detach "$PC" "$B" || { echo "REFUSED: could not make a worktree of $B in $PC"; exit 2; }
for d in v10/cad v10/out/cases; do [ -d "$MAIN/$d" ] && [ ! -d "$PC/$d" ] && mkdir -p "$PC/${d%/*}" && cp -cR "$MAIN/$d" "$PC/$d"; done
for f in "$MAIN"/v10/study/check_*.py; do n=${f##*/}; case " ${PY_ACCEPT:-} " in *" $n "*) [ -f "$PC/v10/study/$n" ] && continue;; esac; cp "$f" "$PC/v10/study/$n"; done
[ -n "${PY_ACCEPT:-}" ] && echo "the branch's own Python copies, accepted after review: $PY_ACCEPT"
AP=${BOARD_AGENT_PYTHON:-$MAIN/v10/work/.venv/bin/python}; CP=${BOARD_CAD_PYTHON:-$HOME/.venvs/boardcad/bin/python}
echo "python checks: main's, on a worktree of $B's commit ($PC) · agent $AP · CAD $CP · log $PL"
( cd "$PC/v10/study" && exec nice -n 10 python3 check_builder.py --jobs "${GATE_PY_JOBS:-2}" --agent-python "$AP" --cad-python "$CP" ) > "$PL" 2>&1 &
PJ=$!; trap 'kill $PJ 2>/dev/null; git worktree remove --force "$PC" >/dev/null 2>&1' EXIT
bash "$MAIN/v10/study/ui_checks_all.sh" "$W"; UI=$?
wait $PJ; PR=$?; trap - EXIT; git worktree remove --force "$PC" >/dev/null 2>&1
SUM=$(grep -h 'checks passed\.' "$PL" | tail -1)          # (check_builder's last line names the failed checks; their own output is in the log)
echo "python: ${SUM:-no summary, the log ends: $(tail -n 1 "$PL" | cut -c1-200)} (rc=$PR)"
grep -hE '^(NOT RUN|WAITING)' "$PL" | cut -c1-240 | sed 's/^/   /'
grep -q '^NOT RUN' "$PL" && echo "   (main's list ran: a check the branch adds and lists runs with PY_ACCEPT=check_builder.py, once that list change is read)"
[ $UI = 0 ] && [ $PR = 0 ] && { echo "GATE PASS: the browser and the Python checks"; exit 0; }
echo "REFUSED: $([ $UI = 0 ] || echo "the browser checks failed (rc=$UI) ")$([ $PR = 0 ] || echo "the Python checks failed (rc=$PR, log $PL)")"; exit 1
