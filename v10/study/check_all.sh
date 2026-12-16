#!/bin/bash
# all geometry checks of V10 (the manual board), one after another; prints each one's result. Exit code = how many failed
# (6 Dec) a registered job of the dashboard (v10/work/job_run.py: "Check round", workspace design, the parts of the CAD files changed against HEAD)
if [ -z "$BOARD_JOB" ] && [ -f "$(dirname "$0")/../work/job_run.py" ]; then exec python3 "$(dirname "$0")/../work/job_run.py" --title "Check round" --kind check --tags "ws=design" --changed-parts -- bash "$0" "$@"; fi
python3 "$(dirname "$0")/../parts/fetch_vendor_parts.py" --check >/dev/null || { echo "the board's CAD needs a vendor file that is not shipped: python3 v10/parts/fetch_vendor_parts.py"; exit 1; }          # (12 Dec, the public example)
P=${PY:-$(python3 "$(dirname "$0")/../work/local_settings.py" BOARD_CAD_PYTHON)}; cd "$(dirname "$0")"; mkdir -p ../out; n=0; rm -f ../out/checked.json; h=$($P design_hash.py)          # (12 Dec: PY, else the CAD Python of the local settings)
wlog() { [ -f ../work/log.py ] && "$P" ../work/log.py event --actor checks --kind check --stage checks --text "$1: $([ "$2" = 0 ] && echo pass || echo "fail ($2)")" --result "$([ "$2" = 0 ] && echo pass || echo fail)" >/dev/null 2>&1; return 0; }          # the work dashboard (v10/work/log.py); never fails a check
# (10 Dec, final fix round D7) crown_nuts_room.py joins the loop: the crown's M5 fallback nuts (the order's conditional lines) are measured on every design
# (9 Dec) the files PCBWay gets are made first and checked at the end by dxf_check.py: every hole, thread and countersink of each flat part in the CAD, its STEP, its DXF and its drawing's hole table
#    (EXPORTED=1: the files were just made by hand from this very code, so the round skips making them again)
if [ "$EXPORTED" = 1 ]; then echo "=== export8.py + drawings8.py: made before this round (EXPORTED=1)"
else echo "=== export8.py + drawings8.py"; if (cd ../model && $P -u export8.py > ../out/export8.log 2>&1) && $P -u drawings8.py > ../out/drawings8.log 2>&1; then wlog "export8 + drawings8" 0; else echo '    -> failed (out/export8.log, out/drawings8.log)'; n=$((n+1)); F="$F export8+drawings8"; wlog "export8 + drawings8" 1; fi; fi
for c in "mass8.py" "springs10.py" "../model/screws8.py" "hand8.py" "rules_check.py" "dfm8.py" "dfm8_regress.py" "panels8.py" "seal8.py" "seal8_regress.py" "leaf_bolts8.py" "folded_stand8.py" "public_kit.py" "cables8.py" "hatch8.py" "leaks8.py" "heat8.py" "wiring8.py" "crown_nuts_room.py"; do echo "=== $c"; l=../out/$(basename ${c%.py}).log; $P -u $c > $l 2>&1; r=$?; grep -vE "^note" $l | tail -8; [ $r -ne 0 ] && { echo "    -> exit $r"; n=$((n+1)); F="$F $c"; }; wlog "$c" $r; done
cd ../model
echo "=== check8_holes.py"; $P -u check8_holes.py > ../out/holes8.log 2>&1; grep -E "^FAIL|^holes checked|Error" ../out/holes8.log | cut -c1-200; grep -q "failures 0," ../out/holes8.log || { echo '    -> failed'; n=$((n+1)); F="$F check8_holes.py"; }; grep -q "failures 0," ../out/holes8.log; wlog check8_holes.py $?
echo "=== collide8.py"; $P -u collide8.py > ../out/collide8.log 2>&1 && wlog collide8.py 0 || { echo '    -> failed'; n=$((n+1)); F="$F collide8.py"; wlog collide8.py 1; }; cut -c1-420 ../out/collide8.log
cd ../study
echo "=== gaps8.py"; $P -u gaps8.py > ../out/gaps8.log 2>&1 && wlog gaps8.py 0 || { echo '    -> failed'; n=$((n+1)); F="$F gaps8.py"; wlog gaps8.py 1; }; grep -E "FAIL|GROWN|GAPS|Error" ../out/gaps8.log | cut -c1-150
echo "=== plain_plates.py"; $P -u plain_plates.py > ../out/plain_plates.log 2>&1 && wlog plain_plates.py 0 || { echo '    -> failed'; n=$((n+1)); F="$F plain_plates.py"; wlog plain_plates.py 1; }; tail -2 ../out/plain_plates.log
for k in mount plain; do echo "=== dxf_check.py ($k rear plates)"; if REAR_PLATES=$k $P -u dxf_check.py > ../out/dxf_check_$k.log 2>&1; then wlog "dxf_check.py $k" 0; else echo '    -> failed'; n=$((n+1)); F="$F dxf_check.py:$k"; wlog "dxf_check.py $k" 1; fi; tail -4 ../out/dxf_check_$k.log | cut -c1-300; done
$P design_hash.py write $n "$h" || { n=$((n+1)); F="$F design_hash"; }
# (9 Dec) which checkers failed, for the order pack: a round whose only failure is rules_check's joint exceptions passes once the owner signs them off (study/joint_approved.json)
fl=$(for x in $F; do printf '"%s",' "$x"; done); printf '{"design": "%s", "failed": [%s]}\n' "$h" "${fl%,}" > ../out/checked_fails.json
echo "FAILED CHECKS: $n"; wlog "check_all.sh: all checks" $n; exit $n
