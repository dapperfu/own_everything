#!/bin/bash
# deb_name.sh NAME [REPO] : prints the .deb filename for the commit checked out in REPO (default: here)
#   NAME[-TAG]~gitYYYYMMDD.COMMIT[.dirty].deb
#   TAG    only a tag on that exact commit (never an ancestor's); several tags: set DEB_TAG to one of them
#   DATE   the committer date in UTC          COMMIT  the first 12 hex digits of the object id
#   .dirty staged, unstaged, untracked or submodule changes
# With -v it prints the Debian Version field instead (TAG without a leading v, else 0), ~gitDATE.COMMIT[.dirty] after it.
# Reference: plans/20261220_204311_makefile-and-deb-package.md (deb_name.sh TODO)
set -euo pipefail
MODE=file; [ "${1:-}" = -v ] && { MODE=version; shift; }
NAME=${1:?usage: deb_name.sh [-v] NAME [REPO]}; REPO=${2:-.}
fail() { echo "deb_name.sh: $*" >&2; exit 1; }
git -C "$REPO" rev-parse --verify -q HEAD >/dev/null 2>&1 || fail "no Git commit in $REPO: cannot name the package"
COMMIT=$(git -C "$REPO" rev-parse HEAD | cut -c1-12)
DATE=$(TZ=UTC git -C "$REPO" log -1 --format=%cd --date=format-local:%Y%m%d HEAD)
mapfile -t TAGS < <(git -C "$REPO" tag --points-at HEAD)
TAG=""
if [ -n "${DEB_TAG:-}" ]; then
  printf '%s\n' "${TAGS[@]}" | grep -qxF -- "$DEB_TAG" || fail "DEB_TAG=$DEB_TAG is not a tag on $COMMIT"
  TAG=$DEB_TAG
elif [ ${#TAGS[@]} -gt 1 ]; then
  fail "several tags on $COMMIT (${TAGS[*]}): choose one with DEB_TAG"
elif [ ${#TAGS[@]} -eq 1 ]; then
  TAG=${TAGS[0]}
fi
DIRTY=""; [ -n "$(git -C "$REPO" status --porcelain --ignore-submodules=none)" ] && DIRTY=.dirty
GIT="~git$DATE.$COMMIT$DIRTY"
if [ $MODE = version ]; then V=${TAG#v}; echo "${V:-0}$GIT"
else echo "$NAME${TAG:+-$TAG}$GIT.deb"; fi
