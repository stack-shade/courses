#!/usr/bin/env bash
# lab.sh: run fragile.sh and robust.sh on the same inputs and compare.
#
# Each run gets a fresh sandbox (a mktemp -d directory, removed on exit):
#
#   important.tmp        a file that belongs to someone else: must survive
#   logs/                app.log (2 ERROR lines), db.log (1), scratch.tmp
#   my logs/             app.log (2), "web server.log" (1), cache.tmp
#
# Usage:
#   ./lab.sh            # all scenarios, summary table
#   ./lab.sh 2          # one scenario, with each script's full output
set -euo pipefail

here=$(cd "$(dirname "$0")" && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

# scenario number -> "name|SRC|DEST"
scenarios=(
  ""
  "normal names|logs|backup"
  "spaces in names|my logs|backup dir"
  "typo in SRC|logz|backup"
)

make_sandbox() {
  rm -rf "${work:?}/box"
  mkdir -p "$work/box/logs" "$work/box/my logs"
  local b="$work/box"
  echo "keep me" > "$b/important.tmp"
  printf 'INFO start\nERROR disk full\nERROR retry failed\n' > "$b/logs/app.log"
  printf 'INFO ok\nERROR timeout\n'                          > "$b/logs/db.log"
  echo scratch > "$b/logs/scratch.tmp"
  printf 'INFO start\nERROR disk full\nERROR retry failed\n' > "$b/my logs/app.log"
  printf 'ERROR 502 from upstream\nINFO ok\n'                > "$b/my logs/web server.log"
  echo scratch > "$b/my logs/cache.tmp"
}

# run_one SCRIPT N: run SCRIPT on scenario N in a fresh sandbox.
# Sets: rc out baks tmp_left important
run_one() {
  local script=$1 n=$2 name src dest
  IFS='|' read -r name src dest <<< "${scenarios[$n]}"
  make_sandbox
  set +e
  out=$(cd "$work/box" && LAB_SANDBOX="$work/box" "$here/$script" "$src" "$dest" 2>&1)
  rc=$?
  set -e
  out=${out//"$here/"/./}                 # shorten the script path in messages
  baks=$(find "$work/box" -name '*.bak' | wc -l | tr -d ' ')
  if [[ -d "$work/box/$src" ]]; then
    tmp_left=$(find "$work/box/$src" -name '*.tmp' | wc -l | tr -d ' ')
  else
    tmp_left="-"
  fi
  if [[ -e "$work/box/important.tmp" ]]; then important=kept; else important=DELETED; fi
}

summary() {
  printf '%-18s %-10s %4s  %-5s %-8s %-13s %s\n' \
    "scenario" "script" "exit" ".bak" "SRC .tmp" "important.tmp" "last line of output"
  printf '%s\n' "------------------------------------------------------------------------------------------------"
  local n script
  for n in 1 2 3; do
    for script in fragile.sh robust.sh; do
      run_one "$script" "$n"
      printf '%-18s %-10s %4s  %-5s %-8s %-13s %s\n' \
        "$(cut -d'|' -f1 <<< "${scenarios[$n]}")" "$script" "$rc" "$baks" "$tmp_left" \
        "$important" "$(tail -n 1 <<< "$out" | cut -c1-46)"
    done
  done
}

detail() {
  local n=$1 script name src dest
  IFS='|' read -r name src dest <<< "${scenarios[$n]}"
  echo "== scenario $n: $name   (SRC='$src'  DEST='$dest')"
  for script in fragile.sh robust.sh; do
    run_one "$script" "$n"
    echo
    echo "\$ ./$script '$src' '$dest'"
    sed 's/^/  | /' <<< "$out"
    echo "  exit status: $rc"
    echo "  .bak files created: $baks   .tmp left in SRC: $tmp_left   important.tmp: $important"
    echo "  files now in the sandbox:"
    (cd "$work/box" && find . -type f | LC_ALL=C sort | sed 's/^/    /')
  done
}

case "${1:-all}" in
  all) summary ;;
  1|2|3) detail "$1" ;;
  help|-h|--help) sed -n '2,12p' "$0" | sed 's/^# \{0,1\}//' ;;
  *) sed -n '2,12p' "$0" | sed 's/^# \{0,1\}//' >&2; exit 2 ;;
esac
