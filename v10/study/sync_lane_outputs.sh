#!/bin/bash
# sync_lane_outputs.sh <lane worktree> : after a CAD lane is merged into main, bring its git-ignored outputs for the SAME design into main.
# Why (10 Dec): out/viewer_meshes.bin, the check logs, the wiring caches, the CAD exports and the guide plan (cad/), the review pack
# (ORDER/reviews/<hash>) and the guide PDFs are ignored,
# so a merge leaves them in the lane's worktree. On main, check_assembly then read a 9 Dec mesh file against the new parts list (it failed),
# and the site held ordering because the current guide PDFs were missing from ORDER/Assembly.
# Rules: refuses when the lane's design hash is not main's; copies a file only when main lacks it or the lane's copy is newer (never older data
# over newer); the current guide PDFs (named in the review page) are taken from the review pack when ORDER/Assembly lacks them.
set -euo pipefail
W=${1:?usage: sync_lane_outputs.sh <lane worktree>}; W=${W%/}
M=$(cd "$(dirname "$0")/../.." && pwd); PY=${PY:-$(python3 "$M/v10/work/local_settings.py" BOARD_CAD_PYTHON)}          # (12 Dec: the CAD Python from the local settings)
hw=$(cd "$W/v10" && "$PY" study/design_hash.py | tail -1); hm=$(cd "$M/v10" && "$PY" study/design_hash.py | tail -1)
[ "$hw" = "$hm" ] || { echo "REFUSED: the lane's design is $hw, main's is $hm (merge it first, or run the checks on main)"; exit 2; }
n=0
cd "$W/v10"
while IFS= read -r f; do
  m="$M/v10/$f"
  if [ ! -e "$m" ] || { [ "$f" -nt "$m" ] && ! cmp -s "$f" "$m"; }; then mkdir -p "$(dirname "$m")"; cp -p "$f" "$m"; n=$((n+1)); fi
done < <(git ls-files -o -i --exclude-standard out ORDER cad)
cd "$M/v10"
"$PY" - "$hm" <<'EOF'
import json, os, re, shutil, sys
html = open('FOLDING_BOARD_V9_FINAL.html', encoding='utf-8').read()
board = json.JSONDecoder().raw_decode(html[re.search(r'window\.BOARD\s*=\s*(?=\{)', html).end():])[0]
for variant, pdf in sorted(board.get('assembly', {}).get('pdf', {}).items()):
    dst, src = os.path.join('ORDER', 'Assembly', pdf), os.path.join('ORDER', 'reviews', sys.argv[1], 'Assembly', pdf)
    if os.path.isfile(dst): continue
    if not os.path.isfile(src): sys.exit('MISSING: the %s guide %s is neither in ORDER/Assembly nor in the review pack' % (variant, pdf))
    os.makedirs(os.path.dirname(dst), exist_ok=True); shutil.copy2(src, dst); print('guide PDF placed:', dst)
EOF
echo "design $hm: $n lane outputs copied into main"
