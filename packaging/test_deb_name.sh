#!/bin/bash
# test_deb_name.sh : checks deb_name.sh in throwaway repositories (the four filename rows, ancestor tag, several tags, no Git)
# Reference: plans/20261220_204311_makefile-and-deb-package.md (test_deb_name.sh TODO)
set -uo pipefail
N=$(cd "$(dirname "$0")" && pwd)/deb_name.sh; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; BAD=0
ok()   { if [ "$2" = "$3" ]; then echo "ok   $1"; else echo "FAIL $1: got '$2' want '$3'"; BAD=1; fi; }
fails(){ if "${@:2}" >/dev/null 2>&1; then echo "FAIL $1: did not fail"; BAD=1; else echo "ok   $1"; fi; }
R=$T/r; git init -q "$R"; g() { git -C "$R" -c user.name=t -c user.email=t@t "$@"; }
fails "missing Git metadata" "$N" pkg "$R"
echo a > "$R/f"; g add f; GIT_COMMITTER_DATE='2026-12-08T23:30:00-05:00' g commit -qm one   # 2026-12-09 in UTC
C=$(git -C "$R" rev-parse HEAD | cut -c1-12)
ok "untagged clean" "$("$N" pkg "$R")" "pkg~git20261209.$C.deb"
echo b > "$R/u"; ok "untagged dirty" "$("$N" pkg "$R")" "pkg~git20261209.$C.dirty.deb"; rm "$R/u"
g tag v1.0.0
ok "tagged clean" "$("$N" pkg "$R")" "pkg-v1.0.0~git20261209.$C.deb"
ok "version field" "$("$N" -v pkg "$R")" "1.0.0~git20261209.$C"
echo c >> "$R/f"; ok "tagged dirty" "$("$N" pkg "$R")" "pkg-v1.0.0~git20261209.$C.dirty.deb"
g commit -qam two; C2=$(git -C "$R" rev-parse HEAD | cut -c1-12); D2=$(TZ=UTC git -C "$R" log -1 --format=%cd --date=format-local:%Y%m%d)
ok "ancestor tag ignored" "$("$N" pkg "$R")" "pkg~git$D2.$C2.deb"
g tag a; g tag b
fails "several tags, none chosen" "$N" pkg "$R"
ok "several tags, DEB_TAG chosen" "$(DEB_TAG=b "$N" pkg "$R")" "pkg-b~git$D2.$C2.deb"
exit $BAD
