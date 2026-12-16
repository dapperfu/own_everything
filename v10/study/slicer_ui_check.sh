#!/bin/bash
# slicer_ui_check.sh <code: a checkout or worktree> [port] : the slicer's guided setup in the page (check_slicer_ui.mjs) on a scratch dashboard
# whose docker is fake_docker.py (never the real Docker: BOARD_DOCKER points at the fake, no fallbacks), its source a tiny local archive, its
# engines folder and state in the scratch folder. Pictures in $SLICER_SHOTS (default: the scratch folder's shots). Exit 0 when the check passes.
set -u
CODE=$(cd "${1:?usage: slicer_ui_check.sh <code> [port]}" && pwd); P=${2:-8905}
[ "$P" = 8765 ] && { echo "REFUSED: 8765 is the live dashboard"; exit 2; }
T=$CODE/v10/study; S=${BOARD_UI_SCRATCH:-${TMPDIR:-/tmp}/board-ui}/slicer_$P; rm -rf "$S"; mkdir -p "$S/bin" "$S/src/curaengine-slicer-api-x"
ln -s "$T/fake_docker.py" "$S/bin/docker"; chmod +x "$T/fake_docker.py"
printf 'FROM scratch\n' > "$S/src/curaengine-slicer-api-x/Dockerfile"; tar -czf "$S/source.tar.gz" -C "$S/src" curaengine-slicer-api-x
FIRST=$((P + 30)); [ $FIRST = 8765 ] && FIRST=$((FIRST + 1))
export FAKE_DOCKER_STATE=$S/docker.json SLICER_FAKE_BIN=$S/bin BOARD_DOCKER=$S/bin/docker BOARD_DOCKER_FALLBACKS= \
       BOARD_DOCKER_START="/usr/bin/python3 $T/fake_docker.py --start-daemon" BOARD_ENGINES=$S/engines BOARD_SLICER_SOURCE=$S/source.tar.gz \
       BOARD_SLICER_NAME=slicer-ui-check BOARD_SLICER_PORT=$FIRST SLICER_SHOTS=${SLICER_SHOTS:-$S/shots}
( UI_REPO=$CODE BOARD_UI_SCRATCH=$S bash "$T/ui_serve.sh" $P > "$S/serve.log" 2>&1 & )
trap 'pkill -f "serve.py --port $P" 2>/dev/null; python3 -c "import json,os;[os.kill(c[\"pid\"],15) for c in json.load(open(\"$S/docker.json\")).get(\"containers\",{}).values() if c.get(\"pid\")]" 2>/dev/null' EXIT
for i in $(seq 1 90); do curl -s -o /dev/null "http://127.0.0.1:$P/" && break; sleep 1; done
nice -n 10 node "$T/check_slicer_ui.mjs" "http://127.0.0.1:$P/"
