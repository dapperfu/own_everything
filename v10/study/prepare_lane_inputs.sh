#!/bin/bash
# prepare_lane_inputs.sh <lane worktree> : give a lane's git worktree the main checkout's git-ignored outputs it lacks, BEFORE it builds anything.
# Why (10 Dec): the stress maps (out/fea8_maps_*.npz) and the per-case stress files (out/cases/) come only from the stress server and are
# git-ignored, so a new worktree has none; every review page built in a worktree since 8 Dec shipped without them (no stress colours, no
# per-case loads), while its header still read STRESS 22/22. build8 checks each map against the sha256 its run recorded, so a lane whose
# structure changed gets them refused, not wrongly shown. The other ignored outputs (meshes, CAD exports, logs) are rebuilt by a check round.
# Copies only what the worktree lacks (never overwrites), as APFS clones (instant, no space). The reverse, after a merge: sync_lane_outputs.sh.
set -euo pipefail
W=${1:?usage: prepare_lane_inputs.sh <lane worktree>}; W=${W%/}
M=$(cd "$(dirname "$0")/../.." && pwd)
[ "$(cd "$W" && pwd)" = "$M" ] && { echo "REFUSED: that is the main checkout"; exit 2; }
n=0
cd "$M/v10"
while IFS= read -r f; do
  t="$W/v10/$f"
  if [ ! -e "$t" ]; then mkdir -p "$(dirname "$t")"; cp -c -p "$f" "$t" 2>/dev/null || cp -p "$f" "$t"; n=$((n+1)); fi
done < <(git ls-files -o -i --exclude-standard out | grep -v '^out/wiring/_cache/')
echo "$n of main's ignored outputs copied into $W (stress maps: $(ls "$W"/v10/out/fea8_maps_*.npz 2>/dev/null | wc -l | tr -d ' '), stress cases: $(find "$W/v10/out/cases" -name '*.npz' 2>/dev/null | wc -l | tr -d ' '))"
